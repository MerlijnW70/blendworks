import { spawnSync } from "node:child_process";
import { existsSync, statSync } from "node:fs";
import { delimiter, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { homedir } from "node:os";
import { resolveBlender } from "../blender.js";
import { DEFAULT_WORKSPACE } from "./workspace.js";

export const MCP_NAME = "blendworks";

export interface InstallPlan {
  claude: string;
  args: string[];
}

export interface InstallInput {
  claude: string;
  serverPath: string;
  workspace: string;
  allowPython: boolean;
  blender: string | undefined;
}

export function findClaude(env: NodeJS.ProcessEnv = process.env, platform: NodeJS.Platform = process.platform): string | undefined {
  const names = platform === "win32" ? ["claude.exe", "claude.cmd", "claude.bat"] : ["claude"];
  const path = env["PATH"] ?? env["Path"] ?? "";
  for (const dir of path.split(platform === "win32" ? ";" : delimiter)) {
    if (dir === "") continue;
    for (const name of names) {
      const candidate = join(dir, name);
      if (existsSync(candidate) && statSync(candidate).isFile()) return candidate;
    }
  }
  return undefined;
}

export function planInstall(input: InstallInput): InstallPlan {
  const env = input.blender === undefined ? [] : [`--env=BLENDER=${input.blender}`];
  const serverArgs = ["--workspace", input.workspace, ...(input.allowPython ? ["--allow-python"] : [])];
  return { claude: input.claude, args: ["mcp", "add", MCP_NAME, "--scope", "user", ...env, "--", "node", input.serverPath, ...serverArgs] };
}

export function explain(plan: InstallPlan, input: InstallInput): string {
  return [
    `This adds the Blendworks MCP server to Claude Code for your user, under the name "${MCP_NAME}".`,
    `Claude Code will start it as: node ${input.serverPath} --workspace ${input.workspace}${input.allowPython ? " --allow-python" : ""}`,
    `It uses a desktop Blender add-on on 127.0.0.1:${process.env["BLENDWORKS_PORT"] ?? "9876"} when one answers, and otherwise starts a headless Blender (${input.blender ?? "the default path, or set BLENDER"}).`,
    `Imports, exports and saves stay inside ${input.workspace}.`,
    input.allowPython ? "run_python is enabled: the agent can run arbitrary Python code inside Blender." : "run_python stays off; pass --allow-python to enable it.",
    `Running: claude ${plan.args.join(" ")}`,
  ].join("\n");
}

const CMD_SPECIAL = ['"', "%", "^", "&", "|", "<", ">", "!", "\r", "\n"];

function quoteForCmd(arg: string): string {
  if (CMD_SPECIAL.some((special) => arg.includes(special))) throw new Error(`cannot pass ${JSON.stringify(arg)} safely through cmd.exe; use a path without quotes or special characters`);
  return `"${arg}"`;
}

export function runClaude(plan: InstallPlan, env: NodeJS.ProcessEnv = process.env): number {
  const isScript = /\.(cmd|bat)$/i.test(plan.claude);
  const outcome = isScript
    ? spawnSync([plan.claude, ...plan.args].map(quoteForCmd).join(" "), { stdio: "inherit", shell: true, env })
    : spawnSync(plan.claude, plan.args, { stdio: "inherit", env });
  if (outcome.error !== undefined) throw outcome.error;
  return outcome.status ?? 1;
}

export interface InstallDeps {
  findClaude: () => string | undefined;
  run: (plan: InstallPlan) => number;
  log: (line: string) => void;
  cwd: string;
  serverPath: string;
  blender: string | undefined;
}

export function install(argv: string[], deps: InstallDeps): number {
  const { values } = parseArgs({
    args: argv,
    options: { workspace: { type: "string" }, "allow-python": { type: "boolean" } },
    strict: true,
    allowPositionals: false,
  });
  const claude = deps.findClaude();
  if (claude === undefined) {
    deps.log("Refused: the claude command is not on PATH. Install Claude Code first (https://docs.claude.com/en/docs/claude-code), then run npm run install-claude again.");
    return 1;
  }
  if (!existsSync(deps.serverPath)) {
    deps.log(`Refused: ${deps.serverPath} does not exist. Run npm run build first.`);
    return 1;
  }
  const input: InstallInput = {
    claude,
    serverPath: deps.serverPath,
    workspace: resolve(deps.cwd, values.workspace ?? DEFAULT_WORKSPACE),
    allowPython: values["allow-python"] ?? false,
    blender: deps.blender,
  };
  const plan = planInstall(input);
  deps.log(explain(plan, input));
  const status = deps.run(plan);
  if (status === 0) deps.log(`Done. Restart Claude Code, then ask it to build something in Blender; /mcp shows the ${MCP_NAME} server.`);
  else deps.log(`claude mcp add failed with exit code ${status}. If ${MCP_NAME} is already added, remove it with: claude mcp remove --scope user ${MCP_NAME}`);
  return status;
}

export function installMain(): void {
  const here = dirname(fileURLToPath(import.meta.url));
  try {
    process.exitCode = install(process.argv.slice(2), {
      findClaude: () => findClaude(),
      run: runClaude,
      log: (line) => console.log(line),
      cwd: process.cwd(),
      serverPath: join(here, "index.js"),
      blender: process.env["BLENDER"],
    });
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}

export const CAD_ENV_VARIABLE = "BLENDWORKS_CAD_ENV";
export const CAD_SETUP_SCRIPT = fileURLToPath(new URL("../../bridge/blendworks_bridge/packs/cad/runner/cad_setup.py", import.meta.url));
const PYTHON_MARK = "BLENDWORKS_PYTHON=";

export function cadEnvironmentDir(env: NodeJS.ProcessEnv = process.env, platform: NodeJS.Platform = process.platform, home: string = homedir()): string {
  const requested = env[CAD_ENV_VARIABLE]?.trim();
  if (requested) return resolve(requested);
  if (platform === "win32") return join(env["LOCALAPPDATA"] || join(home, "AppData", "Local"), "blendworks", "cad-env");
  if (platform === "darwin") return join(home, "Library", "Caches", "blendworks", "cad-env");
  const cache = env["XDG_CACHE_HOME"] ?? "";
  return join(cache.startsWith("/") ? cache : join(home, ".cache"), "blendworks", "cad-env");
}

export function blenderPython(blender: string): string {
  const probe = spawnSync(blender, ["--background", "--factory-startup", "--python-expr", `import sys; print(${JSON.stringify(PYTHON_MARK)} + sys.executable)`], { encoding: "utf8", timeout: 120_000 });
  const line = (probe.stdout ?? "").split(/\r?\n/).find((text) => text.startsWith(PYTHON_MARK));
  if (line === undefined) throw new Error(`could not ask ${blender} for its Python: ${(probe.stderr ?? "").slice(-400)}`);
  return line.slice(PYTHON_MARK.length).trim();
}

export interface CadSetupDeps {
  python: () => string;
  run: (command: string, args: string[]) => number;
  log: (line: string) => void;
  target: string;
}

export function setupCad(deps: CadSetupDeps): number {
  const python = deps.python();
  deps.log(`Installing CadQuery into its own environment ${deps.target}, with Blender's Python ${python}; Blender's own Python is not changed.`);
  const status = deps.run(python, [CAD_SETUP_SCRIPT, deps.target]);
  if (status !== 0) deps.log(`The CAD environment setup failed with exit code ${status}.`);
  return status;
}

export function cadSetupMain(): void {
  try {
    process.exitCode = setupCad({
      python: () => blenderPython(resolveBlender().path),
      run: (command, args) => spawnSync(command, args, { stdio: "inherit" }).status ?? 1,
      log: (line) => console.log(line),
      target: cadEnvironmentDir(),
    });
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}

export const SEGMENT_ENV_VARIABLE = "BLENDWORKS_SEGMENT_ENV";
export const SEGMENT_SETUP_SCRIPT = fileURLToPath(new URL("../../bridge/blendworks_bridge/packs/segment/runner/segment_setup.py", import.meta.url));
export const SEGMENT_MODELS = fileURLToPath(new URL("../../bridge/blendworks_bridge/packs/segment/segment_models.json", import.meta.url));

export function segmentEnvironmentDir(env: NodeJS.ProcessEnv = process.env, platform: NodeJS.Platform = process.platform, home: string = homedir()): string {
  const requested = env[SEGMENT_ENV_VARIABLE]?.trim();
  if (requested) return resolve(requested);
  return join(dirname(cadEnvironmentDir({ ...env, [CAD_ENV_VARIABLE]: "" }, platform, home)), "segment-env");
}

export function setupSegment(deps: CadSetupDeps): number {
  const python = deps.python();
  deps.log(`Installing ONNX Runtime and the pinned segmentation models into their own environment ${deps.target}, with Blender's Python ${python}; Blender's own Python is not changed.`);
  const status = deps.run(python, [SEGMENT_SETUP_SCRIPT, deps.target, SEGMENT_MODELS]);
  if (status !== 0) deps.log(`The segmentation environment setup failed with exit code ${status}.`);
  return status;
}

export function segmentSetupMain(): void {
  try {
    process.exitCode = setupSegment({
      python: () => blenderPython(resolveBlender().path),
      run: (command, args) => spawnSync(command, args, { stdio: "inherit" }).status ?? 1,
      log: (line) => console.log(line),
      target: segmentEnvironmentDir(),
    });
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
