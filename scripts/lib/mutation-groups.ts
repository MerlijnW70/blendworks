import { readFileSync } from "node:fs";
import { join } from "node:path";
import { discoverTests, FIXTURE_BUILD } from "./affected.js";
import { repoSource } from "./dep-graph.js";
import { mutate, type Mutant, target } from "./mutation.js";
import { type ModuleResult, restorePending, selectionFor, type Selector, type Study, type Suite, withMutants } from "./mutation-study.js";
import { findWitness, mutantNames, rankTests, type Witness } from "./mutation-witness.js";
import { cacheRoot } from "./paths.js";
import { npmStep, runStep } from "./pipeline.js";

export type FixtureCheck = (root: string) => Promise<boolean>;

export type GroupedOptions = { log?: (line: string) => void; cache?: string; select?: Selector; fixtures?: FixtureCheck };

type Entry = { id: string; mutant: Mutant; original: string; only: Set<string> | undefined; selected: Set<string>; everything: boolean };

export const buildFixtures: FixtureCheck = async () => (await runStep(npmStep("fixtures"))).passed;

export function planted(entries: { mutant: Mutant; original: string; only: Set<string> | undefined }[]): Mutant[] {
  const byFile = new Map<string, { original: string; only: Set<string> | undefined }>();
  for (const entry of entries) {
    const seen = byFile.get(entry.mutant.file);
    const only = seen === undefined ? entry.only : seen.only === undefined || entry.only === undefined ? undefined : new Set([...seen.only, ...entry.only]);
    byFile.set(entry.mutant.file, { original: entry.original, only });
  }
  return [...byFile].map(([file, { original, only }]) => mutate(file, original, only));
}

function key(entries: Entry[]): string {
  return entries.map((entry) => entry.id).join("|");
}

async function failingWith(root: string, entries: Entry[], suite: Suite, only: string[], cache: string): Promise<string[]> {
  const run = await withMutants(root, planted(entries), () => suite(root, only), cache);
  return run.failing.filter((file) => only.includes(file));
}

async function culprits(root: string, tests: string[], candidates: Entry[], suite: Suite, cache: string): Promise<Map<string, Entry[]>> {
  const out = new Map<string, Entry[]>();
  if (tests.length === 0) return out;
  if (candidates.length === 1) {
    for (const test of tests) out.set(test, candidates);
    return out;
  }
  const half = Math.ceil(candidates.length / 2);
  const parts = [candidates.slice(0, half), candidates.slice(half)];
  const failing: { part: Entry[]; tests: string[] }[] = [];
  for (const part of parts) failing.push({ part, tests: await failingWith(root, part, suite, tests, cache) });
  const neither = tests.filter((test) => failing.every((entry) => !entry.tests.includes(test)));
  const together = neither.length === 0 ? [] : await failingWith(root, candidates, suite, neither, cache);
  for (const test of together) out.set(test, candidates);
  for (const { part, tests: found } of failing) for (const [test, entries] of await culprits(root, found, part, suite, cache)) out.set(test, [...(out.get(test) ?? []), ...entries]);
  return out;
}

async function fixtureCulprits(root: string, entries: Entry[], check: FixtureCheck, cache: string): Promise<Entry[]> {
  if (await withMutants(root, planted(entries), () => check(root), cache)) return [];
  const found: Entry[] = [];
  for (const entry of entries) if (!(await withMutants(root, [entry.mutant], () => check(root), cache))) found.push(entry);
  return found;
}

export async function groupedStudy(root: string, modules: string[], suite: Suite, options: GroupedOptions = {}): Promise<Study> {
  const log = options.log ?? ((line: string) => console.log(line));
  const cache = options.cache ?? cacheRoot();
  const select = options.select ?? selectionFor;
  const recovered = restorePending(root, cache);
  if (recovered.length > 0) log(`restored ${recovered.join(", ")} from an earlier run that stopped while they were mutated`);
  const skipped: string[] = [];
  const entries: Entry[] = [];
  for (const module of modules) {
    const { file, only } = target(module);
    const original = readFileSync(join(root, file), "utf8");
    const mutant = mutate(file, original, only);
    if (mutant.functions === 0) skipped.push(module);
    else entries.push({ id: module, mutant, original, only, ...(await withMutants(root, [mutant], async () => select(root, file, original, mutant.lines), cache)) });
  }
  const tests = discoverTests(repoSource(root));
  const suiteWide = (entry: Entry): boolean => entry.everything || [...tests.vitest, ...tests.bridge].every((test) => entry.selected.has(test));
  const whole = entries.filter(suiteWide);
  const active = entries.filter((entry) => !suiteWide(entry));
  const grouped = active.length === 0 ? { failing: [], files: 0, fixtureBuildFailed: false, seconds: 0 } : await withMutants(root, planted(active), () => suite(root), cache);
  if (active.length > 0) log(`group of ${active.length}: ${grouped.failing.length} of ${grouped.files} test files fail with all of them broken (${grouped.seconds.toFixed(0)} s)`);
  const suspects = new Map<string, Set<string>>();
  const batches = new Map<string, { candidates: Entry[]; tests: string[] }>();
  const red = grouped.failing.length === 0 ? [] : (await suite(root, grouped.failing)).failing;
  if (red.length > 0) log(`${red.length} of the failing test files fail without any mutant too, so they are not counted: ${red.join(", ")}`);
  for (const test of grouped.failing.filter((file) => !red.includes(file))) {
    const candidates = active.filter((entry) => !entry.selected.has(test));
    if (candidates.length === 0) continue;
    const batch = batches.get(key(candidates)) ?? { candidates, tests: [] };
    batch.tests.push(test);
    batches.set(key(candidates), batch);
  }
  for (const { candidates, tests } of batches.values()) {
    const still = await failingWith(root, candidates, suite, tests, cache);
    log(`${tests.length} failing test files rerun with the ${candidates.length} mutants that do not select them: ${still.length} still fail`);
    for (const [test, entries] of await culprits(root, still, candidates, suite, cache)) for (const entry of entries) suspects.set(entry.id, (suspects.get(entry.id) ?? new Set()).add(test));
  }
  const fixtureCandidates = active.filter((entry) => !entry.selected.has(FIXTURE_BUILD));
  if (options.fixtures !== undefined && fixtureCandidates.length > 0) {
    const broken = await fixtureCulprits(root, fixtureCandidates, options.fixtures, cache);
    log(`judge fixture build with the ${fixtureCandidates.length} mutants that do not select it: ${broken.length === 0 ? "passes" : `fails for ${broken.map((entry) => entry.id).join(", ")}`}`);
    for (const entry of broken) suspects.set(entry.id, (suspects.get(entry.id) ?? new Set()).add(FIXTURE_BUILD));
  }
  const witnesses = new Map<string, Witness>();
  const everyTest = [...tests.vitest, ...tests.bridge];
  for (const entry of whole) {
    const witness = await findWitness(root, entry.mutant, rankTests(everyTest, mutantNames(entry.mutant, entry.original, entry.only), (file) => repoSource(root).read(file)), suite, cache);
    witnesses.set(entry.id, witness);
    log(`whole ${entry.id}: the selection is the full suite; broken alone, ${witness.failing.length > 0 ? `${witness.failing.join(", ")} fail` : "no test fails"} (${witness.runs} runs)`);
  }
  const unmutated = [...new Set([...suspects.values()].flatMap((tests) => [...tests]).filter((test) => test !== FIXTURE_BUILD))];
  const baseline = [...new Set([...red, ...(unmutated.length === 0 ? [] : (await suite(root, unmutated)).failing), ...[...witnesses.values()].flatMap((witness) => witness.unmutated)])];
  if (baseline.length > 0) log(`fail without any mutant too, so not counted: ${baseline.join(", ")}`);
  const results: ModuleResult[] = entries.map((entry) => {
    const missed = [...(suspects.get(entry.id) ?? [])].filter((test) => !baseline.includes(test)).sort();
    const own = grouped.failing.filter((test) => entry.selected.has(test));
    const result = { module: entry.id, functions: entry.mutant.functions, failing: suiteWide(entry) ? (witnesses.get(entry.id)?.failing ?? []) : own, selected: entry.selected.size, everything: suiteWide(entry), missed, seconds: grouped.seconds };
    log(`${missed.length > 0 ? "MISS" : "ok  "} ${result.module}: ${result.functions} functions broken, ${result.everything ? `everything selected, ${result.failing.length > 0 ? "caught" : "SURVIVES"}` : `${result.selected} selected, ${own.length} failing test files of the group inside them`}${missed.length > 0 ? `; fails outside the selection: ${missed.join(", ")}` : ""}`);
    return result;
  });
  return { baseline, results, skipped };
}
