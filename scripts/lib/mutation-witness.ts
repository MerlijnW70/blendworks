import { posix } from "node:path";
import type { Mutant } from "./mutation.js";
import { withMutants, type Suite } from "./mutation-study.js";
import { pythonShape } from "./python-shape.js";

export const FIRST_CHUNK = 4;

export type Witness = { failing: string[]; unmutated: string[]; runs: number };

export function mutantNames(mutant: Mutant, original: string, only?: Set<string>): string[] {
  const stem = posix.basename(mutant.file).replace(/\.\w+$/, "");
  const broken = mutant.file.endsWith(".py") ? pythonShape(original).functions.filter((fn) => only === undefined || only.has(fn.name)) : [];
  const functions = broken.map((fn) => fn.name.split(".").pop() ?? fn.name);
  return [...new Set([stem, ...functions])].filter((name) => name !== "__init__");
}

function score(text: string, names: string[]): number {
  return names.filter((name) => new RegExp(`\\b${name.replace(/[$]/g, "\\$")}\\b`).test(text)).length;
}

export function rankTests(tests: string[], names: string[], read: (file: string) => string | undefined): string[] {
  const scored = tests.map((test) => ({ test, score: score(read(test) ?? "", names) }));
  return scored.sort((a, b) => b.score - a.score || a.test.localeCompare(b.test)).map((entry) => entry.test);
}

export function chunks(ranked: string[], first: number = FIRST_CHUNK): string[][] {
  const out: string[][] = [];
  let size = first;
  for (let at = 0; at < ranked.length; at += size, size *= 2) out.push(ranked.slice(at, at + size));
  return out;
}

export async function findWitness(root: string, mutant: Mutant, ranked: string[], suite: Suite, cache: string): Promise<Witness> {
  const unmutated: string[] = [];
  let runs = 0;
  for (const chunk of chunks(ranked)) {
    runs += 1;
    const run = await withMutants(root, [mutant], () => suite(root, chunk), cache);
    const failing = run.failing.filter((test) => chunk.includes(test));
    if (failing.length === 0) continue;
    runs += 1;
    const red = (await suite(root, failing)).failing;
    unmutated.push(...red);
    const caught = failing.filter((test) => !red.includes(test));
    if (caught.length > 0) return { failing: caught, unmutated, runs };
  }
  return { failing: [], unmutated, runs };
}
