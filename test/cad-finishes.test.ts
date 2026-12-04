import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import type { CallToolResult } from "@modelcontextprotocol/sdk/types.js";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { blenderPython, cadEnvironmentDir, setupCad } from "../src/mcp/install.js";
import { scratchDir, texts, unusedPort } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const INSTALLED = existsSync(join(cadEnvironmentDir(), "blendworks-cad.json"));
const AVAILABLE = INSTALLED || process.env["CI"] === "true";

type Check = { plausible: boolean; findings: unknown[]; contacts: number };
type Built = { check: Check; finishes?: { parts: Record<string, { part: string; kind: string; intent: string }>; next: string } };
type Finished = { check: { envelopes: Check; finished: Check }; mesh: { closed: boolean; shells: number }; intent: string };

const PARTS = [
  "import cadquery as cq",
  "def parts():",
  "    return {'leg': cq.Workplane().box(0.04, 0.04, 0.3).translate((0, 0, 0.15)), 'top': cq.Workplane().box(0.2, 0.2, 0.02).translate((0, 0, 0.31))}",
  "def materials():",
  "    return {'leg': 'wood', 'top': 'wood'}",
  "def connections():",
  "    return [{'a': 'leg', 'b': 'top', 'kind': 'glue'}]",
];

function model(finishes?: string): string {
  return [...PARTS, ...(finishes === undefined ? [] : ["def finishes():", `    return ${finishes}`])].join("\n");
}

function installOnCi(): void {
  if (INSTALLED) return;
  const status = setupCad({ python: () => blenderPython(blenderPath()), run: (command, args) => spawnSync(command, args, { stdio: "inherit" }).status ?? 1, log: () => undefined, target: cadEnvironmentDir() });
  if (status !== 0) throw new Error(`the CAD environment setup failed with exit code ${status}`);
}

describe.skipIf(!AVAILABLE)("marking CAD parts for organic finishing", workBudget(900_000), () => {
  const workspace = join(scratchDir(), "workspace");
  let client: Client;
  let stderr = "";

  async function call(name: string, args: Record<string, unknown>): Promise<CallToolResult> {
    return (await client.callTool({ name, arguments: args }, undefined, { timeout: 600_000 })) as CallToolResult;
  }

  async function ok<T>(name: string, args: Record<string, unknown>): Promise<T> {
    const result = await call(name, args);
    expect(result.isError, `${texts(result)}\n${stderr}`).toBeFalsy();
    return JSON.parse(texts(result)) as T;
  }

  beforeAll(withWorkBudget(900_000, async () => {
    installOnCi();
    mkdirSync(workspace, { recursive: true });
    const env: Record<string, string> = {};
    for (const [key, value] of Object.entries(process.env)) if (value !== undefined) env[key] = value;
    env["BLENDWORKS_PORT"] = String(await unusedPort());
    env["BLENDER"] = blenderPath();
    const transport = new StdioClientTransport({ command: process.execPath, args: ["--import", "tsx", join("src", "mcp", "index.ts"), "--workspace", workspace, "--toolsets", "all"], env, stderr: "pipe" });
    transport.stderr?.on("data", (data: Buffer) => {
      stderr = (stderr + data.toString()).slice(-4000);
    });
    client = new Client({ name: "cad-finishes", version: "0.0.0" });
    await client.connect(transport);
  }));

  afterAll(async () => {
    await client?.close();
  });

  it("builds without finishes() exactly as before and lists no finishes", async () => {
    const built = await ok<Built>("blender_cad_build", { name: "plain", source: model() });
    expect(built.check.plausible).toBe(true);
    expect(built.finishes).toBeUndefined();
  });

  it("refuses finishes() naming an unknown part or giving another kind, with the reason", async () => {
    const unknown = await call("blender_cad_build", { name: "strange", source: model("{'paw': {'kind': 'organic', 'intent': 'lion paw'}}") });
    expect(unknown.isError).toBe(true);
    expect(texts(unknown)).toMatch(/cad_contract[\s\S]*finishes\(\) names 'paw', which parts\(\) does not make/);
    const kind = await call("blender_cad_build", { name: "strange", source: model("{'leg': {'kind': 'carved', 'intent': 'lion paw'}}") });
    expect(kind.isError).toBe(true);
    expect(texts(kind)).toMatch(/cad_contract[\s\S]*kind': one of organic/);
  });

  it("records a valid mark on the part, lists it, and the finished part keeps the build plausible", async () => {
    const built = await ok<Built>("blender_cad_build", { name: "table", source: model("{'leg': {'kind': 'organic', 'intent': 'lion paw foot'}}") });
    expect(built.finishes?.parts).toEqual({ table_leg: { part: "leg", kind: "organic", intent: "lion paw foot" } });
    expect(built.finishes?.next).toContain("organic_finish");
    const ops = [{ kind: "bulge", at: [0.0, -0.02, 0.02], radius: 0.03, amount: 0.006 }, { kind: "spike", at: [0.0, -0.02, 0.01], direction: [0, -1, -0.2], length: 0.015, base_radius: 0.006, bend: 40, bend_toward: [0, 0, -1] }];
    const finished = await ok<Finished>("blender_organic_finish", { name: "table_leg", operations: ops, resolution: 96, triangles: 8000 });
    expect(finished.intent).toBe("lion paw foot");
    expect(finished.mesh.closed && finished.mesh.shells === 1).toBe(true);
    expect(finished.check.envelopes.plausible).toBe(true);
    expect(finished.check.finished.plausible).toBe(true);
    expect(finished.check.finished.contacts).toBe(finished.check.envelopes.contacts);
  });
});
