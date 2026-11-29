import { execFileSync } from "node:child_process";

export const ALLOWED_MARKDOWN = ["README.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE.md"];

export function docProblems(paths) {
  const problems = [];
  for (const path of paths) {
    if (path === "docs" || path.startsWith("docs/")) problems.push(`${path}: a docs folder is not allowed; the code, tests and data are the truth`);
    else if (path.endsWith(".md") && !ALLOWED_MARKDOWN.includes(path)) problems.push(`${path}: markdown is allowed only as ${ALLOWED_MARKDOWN.join(", ")}`);
  }
  return problems;
}

export function projectPaths(cwd) {
  const listed = execFileSync("git", ["ls-files", "-z", "--cached", "--others", "--exclude-standard"], { cwd, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  return listed.split(String.fromCharCode(0)).filter((name) => name !== "");
}
