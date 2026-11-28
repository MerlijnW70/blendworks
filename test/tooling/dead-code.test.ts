import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";

const REPO = resolve(import.meta.dirname, "../..");
const SCANNED = /^(bridge\/(blendworks_bridge|judge|package|tests)\/.*\.py|scripts\/.*\.(ts|mjs))$/;

function tracked(): string[] {
  return execFileSync("git", ["ls-files", "-z"], { cwd: REPO, encoding: "utf8" }).split("\0").filter((name) => name !== "" && existsSync(join(REPO, name)));
}

function wordCounts(files: string[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const name of files) {
    for (const word of readFileSync(join(REPO, name), "utf8").match(/\w+/g) ?? []) counts.set(word, (counts.get(word) ?? 0) + 1);
  }
  return counts;
}

function definedFunctions(file: string, text: string): string[] {
  if (file.endsWith(".py")) {
    const found: string[] = [];
    let decorated = false;
    for (const line of text.split("\n")) {
      if (/^\s*@/.test(line)) decorated = true;
      const name = /^\s*def (\w+)\(/.exec(line)?.[1];
      if (name === undefined) continue;
      if (!decorated && !name.startsWith("test_") && !name.startsWith("__")) found.push(name);
      decorated = false;
    }
    return found;
  }
  return [...text.matchAll(/^export (?:async )?function (\w+)/gm)].map((match) => match[1] ?? "");
}

function unreferenced(files: string[], read: (file: string) => string, counts: Map<string, number>): string[] {
  return files.filter((file) => SCANNED.test(file)).flatMap((file) => definedFunctions(file, read(file)).filter((name) => (counts.get(name) ?? 0) <= 1).map((name) => `${file}: ${name}`));
}

describe("the bridge and the scripts carry no function nothing calls", () => {
  it("finds every bridge and script function named somewhere besides its definition", () => {
    const files = tracked();
    const counts = wordCounts(files.filter((name) => /\.(py|ts|mjs|js|md|json)$/.test(name)));
    expect(unreferenced(files, (file) => readFileSync(join(REPO, file), "utf8"), counts)).toEqual([]);
  });

  it("flags a function defined and never called, but not a decorated command or a test", () => {
    const text = "@command(\n    \"x\",\n)\ndef x_command(ctx, args):\n    pass\n\n\ndef orphan():\n    pass\n\n\ndef test_it(bridge):\n    pass\n";
    const counts = new Map([["x_command", 1], ["orphan", 1], ["test_it", 1]]);
    expect(unreferenced(["bridge/blendworks_bridge/x.py"], () => text, counts)).toEqual(["bridge/blendworks_bridge/x.py: orphan"]);
    expect(unreferenced(["scripts/lib/y.ts"], () => "export function lonely(): void {}\n", new Map([["lonely", 1]]))).toEqual(["scripts/lib/y.ts: lonely"]);
  });
});
