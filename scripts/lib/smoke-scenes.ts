import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { blenderPath } from "../../src/blender.js";
import { cacheRoot, repoRoot } from "./paths.js";
import { runBlender } from "./run.js";
import { derivedDispatch } from "./affected-groups.js";
import { SCENES, type Scene } from "./smoke-list.js";
import { isTelemetryFile, stageTable, type Telemetry } from "./smoke-telemetry.js";
import { compareScene, describeChange, sanity, TOLERANCES, type Comparison, type ImageStats, type Tolerances } from "./smoke-stats.js";

export { SCENES, type Scene } from "./smoke-list.js";

export type SmokeOptions = {
  scenes: Scene[];
  references: string;
  out: string;
  update: boolean;
  tolerances: Tolerances;
  timeoutMs: number;
  env: NodeJS.ProcessEnv;
  root: string;
  print: (line: string) => void;
  dispatch?: (script: string, commands: string[]) => string[];
};

export type SceneRun = { buildSeconds: number; renderSeconds: number; images: Record<string, ImageStats>; commands?: string[]; telemetry?: Telemetry | undefined };

export type SceneResult = {
  scene: string;
  passed: boolean;
  buildSeconds: number;
  renderSeconds: number;
  failures: string[];
  changes: string[];
  wrote: boolean;
  images: Record<string, { mean: number; comparison?: Comparison }>;
  telemetry?: Telemetry | undefined;
};

export function defaultOptions(): SmokeOptions {
  return { scenes: SCENES, references: join(repoRoot, "scripts", "smoke-references"), out: join(cacheRoot(), "smoke"), update: false, tolerances: TOLERANCES, timeoutMs: 25 * 60_000, env: process.env, root: repoRoot, print: (line) => console.log(line), dispatch: derivedDispatch(repoRoot) };
}

export function readReference(directory: string, scene: string): Record<string, ImageStats> | undefined {
  const path = join(directory, `${scene}.json`);
  return existsSync(path) ? (JSON.parse(readFileSync(path, "utf8")) as { images: Record<string, ImageStats> }).images : undefined;
}

export function referenceText(scene: string, images: Record<string, ImageStats>): string {
  const text = JSON.stringify({ scene, profile: "smoke", images }, null, 1);
  return `${text.replace(/\[\s+([-\d.,\s]+?)\s+\]/g, (_, numbers: string) => `[${numbers.replace(/\s+/g, " ")}]`)}\n`;
}

function prune(folder: string): void {
  for (const name of readdirSync(folder)) if (!name.endsWith(".png") && name !== "smoke.json" && !isTelemetryFile(name)) rmSync(join(folder, name), { recursive: true, force: true });
}

export async function runScene(scene: Scene, options: SmokeOptions): Promise<{ run?: SceneRun; failure?: string }> {
  const folder = join(options.out, scene.name);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  const script = join(options.root, "scripts", "lib", "smoke-scene.py");
  const args = ["--background", "--factory-startup", "--python-exit-code", "1", "--python", script, "--", resolve(options.root, scene.script), folder, "smoke"];
  const result = await runBlender(options.env.BLENDER ?? blenderPath(), args, { cwd: options.root, env: { ...options.env, ...scene.env }, timeoutMs: options.timeoutMs });
  const resultFile = join(folder, "smoke.json");
  if (result.timedOut) return { failure: `${scene.name}: timed out after ${Math.round(options.timeoutMs / 1000)} s` };
  if (result.code !== 0 || !existsSync(resultFile)) {
    const lines = `${result.stdout}\n${result.stderr}`.split(/\r?\n/).filter((line) => line.trim() !== "");
    const error = [...lines].reverse().find((line) => /Error|error:|Traceback/.test(line) && !line.startsWith("Error: script failed")) ?? lines.at(-1) ?? "";
    return { failure: `${scene.name}: crashed (exit ${result.code}): ${error.trim()}` };
  }
  const found = JSON.parse(readFileSync(resultFile, "utf8")) as { build_seconds: number; render_seconds: number; images: Record<string, ImageStats>; commands?: string[]; telemetry?: Telemetry | undefined };
  prune(folder);
  return { run: { buildSeconds: found.build_seconds, renderSeconds: found.render_seconds, images: found.images, commands: found.commands ?? [], telemetry: found.telemetry } };
}

export function judge(scene: string, run: SceneRun, reference: Record<string, ImageStats> | undefined, options: SmokeOptions): SceneResult {
  const failures: string[] = [];
  const names = Object.keys(run.images);
  if (names.length === 0) failures.push(`${scene}: wrote no image`);
  for (const name of names) failures.push(...sanity(name, run.images[name] as ImageStats));
  const result: SceneResult = { scene, passed: false, buildSeconds: run.buildSeconds, renderSeconds: run.renderSeconds, failures, changes: [], wrote: false, images: {}, telemetry: run.telemetry };
  for (const name of names) result.images[name] = { mean: (run.images[name] as ImageStats).mean_luminance };
  if (reference === undefined) {
    failures.push(`${scene}: no reference statistics; run with --update`);
    return result;
  }
  const compared = compareScene(reference, run.images, options.tolerances);
  for (const [name, comparison] of Object.entries(compared.images)) (result.images[name] as { mean: number; comparison?: Comparison }).comparison = comparison;
  if (compared.failures.length > 0) {
    result.changes = compared.failures;
    failures.push(...compared.failures);
  }
  return result;
}

export function formatResult(result: SceneResult): string {
  const head = `${result.passed ? "pass" : "FAIL"} ${result.scene} build ${result.buildSeconds} s render ${result.renderSeconds} s`;
  const means = Object.entries(result.images).map(([name, image]) => `${name} ${image.mean}`).join(", ");
  const drift = Object.values(result.images).flatMap((image) => (image.comparison === undefined ? [] : [image.comparison]));
  const worst = (pick: (comparison: Comparison) => number): string => Math.max(0, ...drift.map(pick)).toFixed(4);
  const against = drift.length === 0 ? "" : `; against the reference: cell colour ${worst((c) => c.cellColour)}, cell luminance ${worst((c) => c.cellLuminance)}, histogram ${worst((c) => c.histogram)}, mean ${worst((c) => c.meanLuminance)}`;
  return `${head} mean luminance: ${means}${against}`;
}

export async function smoke(options: SmokeOptions): Promise<SceneResult[]> {
  mkdirSync(options.out, { recursive: true });
  mkdirSync(options.references, { recursive: true });
  const results: SceneResult[] = [];
  for (const scene of options.scenes) {
    const { run, failure } = await runScene(scene, options);
    let result: SceneResult;
    if (run === undefined) result = { scene: scene.name, passed: false, buildSeconds: 0, renderSeconds: 0, failures: [failure as string], changes: [], wrote: false, images: {} };
    else {
      const reference = readReference(options.references, scene.name);
      result = judge(scene.name, run, reference, options);
      result.failures.push(...(options.dispatch?.(scene.script, run.commands ?? []) ?? []));
      const broken = result.failures.filter((line) => !result.changes.includes(line) && !line.includes("no reference statistics"));
      if (options.update && broken.length === 0 && (reference === undefined || result.changes.length > 0)) {
        writeFileSync(join(options.references, `${scene.name}.json`), referenceText(scene.name, run.images));
        result.wrote = true;
        result.failures = [];
      }
    }
    result.passed = result.failures.length === 0;
    results.push(result);
    options.print(formatResult(result));
    if (result.telemetry !== undefined) for (const line of stageTable(result.telemetry)) options.print(`  ${line}`);
    for (const line of result.failures) options.print(`  ${line}`);
    if (result.wrote) for (const [name, image] of Object.entries(result.images)) options.print(`  updated ${scene.name}/${name}: ${image.comparison === undefined ? "new reference" : describeChange(image.comparison)}`);
    else if (options.update && result.passed) options.print(`  unchanged ${scene.name}`);
  }
  const summary = { passed: results.every((result) => result.passed), scenes: results };
  writeFileSync(join(options.out, "smoke.json"), `${JSON.stringify(summary, null, 1)}\n`);
  return results;
}

export function summaryLine(results: SceneResult[]): string {
  const failed = results.filter((result) => !result.passed).map((result) => result.scene);
  const seconds = Math.round(results.reduce((sum, result) => sum + result.buildSeconds + result.renderSeconds, 0));
  return failed.length === 0 ? `smoke pass ${results.length} scenes ${seconds} s` : `smoke FAIL ${failed.join(", ")}`;
}

export function copyRenders(out: string, to: string): void {
  mkdirSync(to, { recursive: true });
  for (const scene of readdirSync(out, { withFileTypes: true })) {
    if (!scene.isDirectory()) continue;
    for (const name of readdirSync(join(out, scene.name))) if (name.endsWith(".png")) copyFileSync(join(out, scene.name, name), join(to, `${scene.name}-${name}`));
  }
}
