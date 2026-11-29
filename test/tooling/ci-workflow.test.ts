import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { BLENDER_LINUX } from "../../scripts/lib/judge-image.js";
import { BLENDER_MIRRORS, blenderBinary, ciBlenderMain, extractArguments, mirroredFetch } from "../../scripts/lib/ci-blender.js";
import { ciResultMain, verdict, wallTime } from "../../scripts/lib/ci-result.js";
import { DEFAULT_FILE_LIMIT_S } from "../../scripts/lib/file-limits.js";
import { collectDurations } from "../../scripts/lib/durations.js";
import { parseYaml, type Yaml } from "../../scripts/lib/mini-yaml.js";
import { scratch } from "./probes.js";

const REPO = resolve(import.meta.dirname, "../..");
const WORKFLOW = readFileSync(join(REPO, ".github", "workflows", "check.yml"), "utf8");

type Step = { env?: Record<string, string>; uses?: string; run?: string; if?: string; name?: string; with?: Record<string, string> };

function asObject(value: Yaml | undefined): Record<string, Yaml> {
  return value !== undefined && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function workflowOf(text: string): { on: Record<string, Yaml>; permissions: Record<string, Yaml>; env: Record<string, Yaml>; jobs: Record<string, Record<string, Yaml>> } {
  const root = asObject(parseYaml(text));
  const jobs = Object.fromEntries(Object.entries(asObject(root["jobs"])).map(([name, job]) => [name, asObject(job)]));
  return { on: asObject(root["on"]), permissions: asObject(root["permissions"]), env: asObject(root["env"]), jobs };
}

function stepsOf(job: Record<string, Yaml>): Step[] {
  return (Array.isArray(job["steps"]) ? job["steps"] : []).map((step) => step as unknown as Step);
}

function unpinned(text: string): string[] {
  const { jobs } = workflowOf(text);
  const found: string[] = [];
  for (const job of Object.values(jobs)) {
    for (const step of stepsOf(job)) {
      if (step.uses !== undefined && !/^[\w.-]+\/[\w.-]+(\/[\w./-]+)?@[0-9a-f]{40}$/.test(step.uses)) found.push(step.uses);
    }
  }
  return found;
}

const workflow = workflowOf(WORKFLOW);
const allSteps = Object.values(workflow.jobs).flatMap(stepsOf);

describe("the check workflow", () => {
  it("runs on pushes to main, on pull requests and by hand, and never on pull_request_target", () => {
    expect(Object.keys(workflow.on).sort()).toEqual(["pull_request", "push", "workflow_dispatch"]);
    expect(asObject(workflow.on["push"])["branches"]).toEqual(["main"]);
    expect(WORKFLOW).not.toMatch(/pull_request_target/);
  });

  it("pins every action by commit SHA", () => {
    expect(allSteps.filter((step) => step.uses !== undefined).length).toBeGreaterThan(8);
    expect(unpinned(WORKFLOW)).toEqual([]);
  });

  it("notices an action pinned by a tag or a branch", () => {
    expect(unpinned(WORKFLOW.replace(/actions\/checkout@[0-9a-f]{40}/, "actions/checkout@v4"))).toEqual(["actions/checkout@v4"]);
    expect(unpinned(WORKFLOW.replace(/actions\/cache@[0-9a-f]{40}/, "actions/cache@main"))).toEqual(["actions/cache@main"]);
  });

  it("only reads the repository, uses no secrets and writes nothing as another job", () => {
    expect(workflow.permissions).toEqual({ contents: "read" });
    for (const job of Object.values(workflow.jobs)) expect(job["permissions"]).toBeUndefined();
    expect(WORKFLOW).not.toMatch(/secrets\./);
  });

  it("has a fast job, between 8 and 12 shards, a smoke job and a result job", () => {
    expect(Object.keys(workflow.jobs)).toEqual(["start", "unit", "shard", "smoke", "result"]);
    const unit = stepsOf(workflow.jobs["unit"] as Record<string, Yaml>).map((step) => step.run ?? "");
    expect(unit).toContain("npm ci");
    expect(unit).toContain("npm run check -- --unit");
    const matrix = asObject(asObject(workflow.jobs["shard"]?.["strategy"])["matrix"])["shard"];
    const shards = JSON.parse(String(matrix)) as number[];
    expect(shards.length).toBeGreaterThanOrEqual(8);
    expect(shards.length).toBeLessThanOrEqual(12);
    expect(shards).toEqual(shards.map((_, at) => at + 1));
    const run = stepsOf(workflow.jobs["shard"] as Record<string, Yaml>).find((step) => step.run?.includes("--shard") === true)?.run ?? "";
    expect(run).toContain(`npm run check -- --shard \${{ matrix.shard }}/${shards.length}`);
    expect(run).toContain('BLENDWORKS_JOBS="$(nproc)"');
    const step = stepsOf(workflow.jobs["shard"] as Record<string, Yaml>).find((entry) => entry.run === run) as Step;
    expect(Number(step.env?.["BLENDWORKS_FILE_LIMIT_S"])).toBeGreaterThan(DEFAULT_FILE_LIMIT_S);
    expect(asObject(workflow.jobs["shard"]?.["strategy"])["fail-fast"]).toBe("false");
  });

  it("installs the pinned Blender with a checksum, cached by version, and runs on the CPU", () => {
    expect(workflow.env["BLENDER_VERSION"]).toBe(BLENDER_LINUX.version);
    expect(workflow.env["BLENDWORKS_DEVICE"]).toBe("cpu");
    expect(workflow.env["BLENDWORKS_CI"]).toBe("1");
    for (const name of ["shard", "smoke"]) {
      const steps = stepsOf(workflow.jobs[name] as Record<string, Yaml>);
      const cache = steps.find((step) => step.uses?.startsWith("actions/cache@") === true && step.with?.["path"] === "blender-install");
      expect(cache?.with?.["key"]).toContain("${{ env.BLENDER_VERSION }}");
      expect(steps.some((step) => step.run === "npm run ci:blender -- blender-install")).toBe(true);
    }
    expect(BLENDER_LINUX.sha256).toMatch(/^[0-9a-f]{64}$/);
    expect(BLENDER_LINUX.url).toContain(`blender-${BLENDER_LINUX.version}-linux-x64`);
  });

  it("builds the native core with the pinned toolchain of the release workflow, cached", () => {
    const release = workflowOf(readFileSync(join(REPO, ".github", "workflows", "native-cores.yml"), "utf8"));
    expect(workflow.env["RUST_VERSION"]).toBe(release.env["RUST_VERSION"]);
    for (const name of ["unit", "shard", "smoke"]) {
      const steps = stepsOf(workflow.jobs[name] as Record<string, Yaml>);
      expect(steps.some((step) => step.run?.includes('rustup toolchain install "$RUST_VERSION"') === true)).toBe(true);
      const cache = steps.find((step) => step.uses?.startsWith("actions/cache@") === true && step.with?.["path"]?.includes("native/target") === true);
      expect(cache?.with?.["key"]).toContain("${{ env.RUST_VERSION }}");
    }
  });

  it("runs the smoke scenes as their own job and uploads the comparison images when they fail", () => {
    const steps = stepsOf(workflow.jobs["smoke"] as Record<string, Yaml>);
    expect(steps.some((step) => step.run?.includes("npm run smoke:scenes") === true)).toBe(true);
    const uploads = steps.filter((step) => step.uses?.startsWith("actions/upload-artifact@") === true);
    expect(uploads.map((step) => step.if)).toEqual(["always()", "failure()"]);
    expect(uploads[0]?.with?.["path"]).toBe(".cache/timings");
    expect(uploads[1]?.with?.["path"]).toBe(".cache/smoke");
  });

  it("uploads the logs of every shard, and the files of a failing one", () => {
    const uploads = stepsOf(workflow.jobs["shard"] as Record<string, Yaml>).filter((step) => step.uses?.startsWith("actions/upload-artifact@") === true);
    expect(uploads.map((step) => step.if)).toEqual(["always()", "failure()"]);
    expect(uploads[0]?.with?.["path"]).toBe(".cache/timings");
  });

  it("collects every job into one verdict, even when one failed, and prints the wall time", () => {
    const result = workflow.jobs["result"] as Record<string, Yaml>;
    expect(result["needs"]).toBe("[start, unit, shard, smoke]");
    expect(result["if"]).toBe("always()");
    const last = stepsOf(result).at(-1);
    expect(last?.run).toContain("npm run ci:result -- verdict");
    expect(WORKFLOW).toContain("join(needs.*.result, ' ')");
    expect(last?.env?.["RUN_STARTED"]).toBe("${{ needs.start.outputs.time }}");
  });
});

describe("the result of a run", () => {
  const started = "2026-01-01T10:00:00Z";
  const later = Date.parse("2026-01-01T10:31:07Z");

  it("passes only when every job succeeded", () => {
    expect(verdict(["success", "success", "success"], started, later).passed).toBe(true);
    for (const results of [["success", "failure"], ["success", "cancelled"], ["skipped", "success"], []]) expect(verdict(results, started, later).passed).toBe(false);
  });

  it("prints the total wall time", () => {
    expect(wallTime(started, later)).toBe("31:07 (1867 s)");
    expect(verdict(["success"], started, later).lines.join("\n")).toContain("total wall time 31:07");
    expect(wallTime("nonsense")).toBe("unknown");
  });

  it("exits 1 for a failed job and 0 for a pass", () => {
    expect(ciResultMain(["verdict", "success success", started])).toBe(0);
    expect(ciResultMain(["verdict", "success failure", started])).toBe(1);
    expect(ciResultMain(["merge"])).toBe(2);
  });

  it("merges the durations of every shard", () => {
    const root = scratch("ci-durations");
    for (const [name, durations] of [["logs-shard-1", { "test/a.test.ts": 3 }], ["logs-shard-2", { "test/b.test.ts": 4 }]] as const) {
      mkdirSync(join(root, name), { recursive: true });
      writeFileSync(join(root, name, "durations.json"), JSON.stringify(durations));
    }
    expect(collectDurations(root)).toEqual({ "test/a.test.ts": 3, "test/b.test.ts": 4 });
    const out = join(root, "merged.json");
    expect(ciResultMain(["durations", root, out])).toBe(0);
    expect(JSON.parse(readFileSync(out, "utf8"))).toEqual({ "test/a.test.ts": 3, "test/b.test.ts": 4 });
  });
});

describe("the Blender install for CI", () => {
  it("refuses a workflow that pins another version than the kit requires", async () => {
    expect(await ciBlenderMain([scratch("ci-blender")], { BLENDER_VERSION: "4.0.0" })).toBe(1);
  });

  it("falls back to a mirror when blender.org refuses the runner, and fails when all refuse", async () => {
    const asked: string[] = [];
    const refuseFirst: typeof fetch = async (input) => {
      asked.push(String(input));
      return new Response("x", { status: asked.length === 1 ? 403 : 200 });
    };
    const response = await mirroredFetch(BLENDER_MIRRORS, refuseFirst)(BLENDER_LINUX.url);
    expect(response.status).toBe(200);
    expect(asked).toEqual([BLENDER_LINUX.url, BLENDER_LINUX.url.replace(BLENDER_MIRRORS[0] as string, BLENDER_MIRRORS[1] as string)]);
    const refuseAll: typeof fetch = async () => new Response("no", { status: 403 });
    expect((await mirroredFetch(BLENDER_MIRRORS, refuseAll)(BLENDER_LINUX.url)).ok).toBe(false);
  });

  it("unpacks into the folder the binary is expected in", () => {
    expect(blenderBinary("/opt/x").replace(/\\/g, "/")).toBe(`/opt/x/blender-${BLENDER_LINUX.version}-linux-x64/blender`);
    expect(extractArguments("a.tar.xz", "/opt/x")).toEqual(["-xJf", "a.tar.xz", "-C", "/opt/x", "--no-same-owner"]);
  });
});

describe("the documentation of the CI", () => {
  it("is linked from the readme badge, the contributing guide and the docs", () => {
    expect(readFileSync(join(REPO, "README.md"), "utf8")).toContain("actions/workflows/check.yml/badge.svg");
    const contributing = readFileSync(join(REPO, "CONTRIBUTING.md"), "utf8");
    expect(contributing).toContain("docs/CI.md");
    const doc = readFileSync(join(REPO, "docs", "CI.md"), "utf8");
    for (const text of ["--shard", "npm run durations -- --from", "scripts/ci-skips.json"]) expect(doc).toContain(text);
  });
});
