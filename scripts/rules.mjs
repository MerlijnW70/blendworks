import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { docProblems, projectPaths } from "./lib/doc-guard.mjs";

const root = process.cwd();
const problems = [];

function walk(dir) {
  if (!existsSync(dir)) return [];
  const out = [];
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name === "dist" || name === "__pycache__" || name === "target") continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) out.push(...walk(path));
    else out.push(path);
  }
  return out;
}

const STRINGS = /("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)/g;
const REGEX_LITERAL = /\/(?![/*])(?:\\.|[^/\n])+\/[a-z]*/g;
const MAX_LINES = 400;
const SIZED = [
  { dir: "src", files: /\.(ts|py|mjs)$/ },
  { dir: "bridge", files: /\.(ts|py|mjs)$/ },
  { dir: "test", files: /\.(ts|py|mjs)$/ },
  { dir: "kernels", files: /\.rs$/ },
  { dir: "scripts", files: /\.(ts|py|mjs|js|cjs|sh)$/ },
  { dir: "scenes", files: /\.(ts|py|mjs|js)$/ },
  { dir: "bench", files: /\.(ts|py|mjs|js|cjs|rs|sh)$/ },
];
for (const { dir, files } of SIZED) {
  for (const file of walk(join(root, dir))) {
    const rel = relative(root, file).split(sep).join("/");
    if (!files.test(rel)) continue;
    const lines = readFileSync(file, "utf8").split("\n").length;
    if (lines > MAX_LINES) problems.push(`${rel}: ${lines} lines, at most ${MAX_LINES}`);
  }
}

for (const file of [...walk(join(root, "src")), ...walk(join(root, "bridge")), ...walk(join(root, "test"))]) {
  const rel = relative(root, file).split(sep).join("/");
  if (!/\.(ts|py|mjs)$/.test(rel)) continue;
  const text = readFileSync(file, "utf8");
  const code = text.replace(STRINGS, '""');
  const python = rel.endsWith(".py");
  const commented = python ? /(^|\s)#/m.test(code) : /\/\/|\/\*/.test(code.replace(REGEX_LITERAL, "/r/"));
  if (commented) problems.push(`${rel}: has a code comment`);
  if (python && /\b(exec|eval)\s*\(/.test(code) && !rel.includes("run_python")) problems.push(`${rel}: exec or eval outside the gated run_python command`);
}

const strictUtf8 = new TextDecoder("utf-8", { fatal: true });
const textFiles = [...readdirSync(root).map((name) => join(root, name)).filter((path) => statSync(path).isFile()), ...["src", "bridge", "test", "scenes", "templates", "data", "jobs", "schemas", "scripts"].flatMap((dir) => walk(join(root, dir)))];
for (const file of textFiles) {
  const rel = relative(root, file).split(sep).join("/");
  if (!/\.(ts|py|mjs|js|json|md|toml)$/.test(rel)) continue;
  try {
    strictUtf8.decode(readFileSync(file));
  } catch {
    problems.push(`${rel}: not valid UTF-8`);
  }
}

const FORBIDDEN_NAMES = new RegExp(["sol" + "ive", "intent" + "-engine", "intent" + "Engine", "es" + "crow", "\\bhir" + "ers?\\b", "paid" + " (?:work|job)"].join("|"), "i");
const tracked = execFileSync("git", ["ls-files", "-z"], { cwd: root, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).split(String.fromCharCode(0)).filter((name) => name !== "");
for (const rel of tracked) {
  if (!existsSync(join(root, rel)) || !/\.(ts|py|mjs|js|json|md|toml|yml|yaml|txt|rs|sh|html|css)$|(^|\/)(Dockerfile|LICENSE)[^/]*$/.test(rel)) continue;
  const lines = readFileSync(join(root, rel), "utf8").split("\n");
  lines.forEach((line, index) => {
    if (FORBIDDEN_NAMES.test(line)) problems.push(`${rel}:${index + 1}: names a forbidden marketplace or build-process term`);
  });
}

problems.push(...docProblems(projectPaths(root).filter((rel) => existsSync(join(root, rel)))));

const pkg = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
const allowedRuntime = ["@modelcontextprotocol/sdk", "zod", "gltf-validator", "@anthropic-ai/sdk", "gltfpack"];
const pinnedRuntime = { "gltf-validator": "2.0.0-dev.3.10", "@anthropic-ai/sdk": "1.3.0", gltfpack: "1.3.0" };
const allowedDev = ["@types/node", "tsx", "typescript", "vitest"];
for (const name of Object.keys(pkg.dependencies ?? {})) if (!allowedRuntime.includes(name)) problems.push(`package.json: ${name} is not an allowed runtime dependency`);
for (const [name, version] of Object.entries(pinnedRuntime)) if (pkg.dependencies?.[name] !== undefined && pkg.dependencies[name] !== version) problems.push(`package.json: ${name} must be pinned to ${version}`);
for (const name of Object.keys(pkg.devDependencies ?? {})) if (!allowedDev.includes(name)) problems.push(`package.json: ${name} is not an allowed dev dependency`);

if (problems.length > 0) {
  for (const problem of problems) console.error(problem);
  process.exit(1);
}
console.log("rules ok");
