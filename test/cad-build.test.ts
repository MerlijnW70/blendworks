import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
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

const MARKER = "blendworks-cad.json";
const FIXTURES = join("test", "fixtures", "cad");
const INSTALLED = existsSync(join(cadEnvironmentDir(), MARKER));
const ON_CI = process.env["CI"] === "true";
const AVAILABLE = INSTALLED || ON_CI;

type Finding = { code: string; parts: string[] };
type Built = { parts: number; step: string; check: { plausible: boolean; findings: Finding[] }; isolation: { memory: string; network: string }; parts_made: { name: string }[] };
type MeasuredBuilt = Omit<Built, "parts_made"> & { parts_made: { name: string; volume_cm3: number }[]; assumptions?: { quantity: string; metres: number; reason: string }[]; assumptions_outside_range?: { quantities: string[] } };

function installOnCi(): void {
  if (INSTALLED) return;
  const status = setupCad({ python: () => blenderPython(blenderPath()), run: (command, args) => spawnSync(command, args, { stdio: "inherit" }).status ?? 1, log: () => undefined, target: cadEnvironmentDir() });
  if (status !== 0) throw new Error(`the CAD environment setup failed with exit code ${status}`);
}

describe.skipIf(!AVAILABLE)("building made objects from CadQuery code over MCP", workBudget(900_000), () => {
  const workspace = join(scratchDir(), "workspace");
  const outside = mkdtempSync(join(tmpdir(), "blendworks-outside-"));
  let client: Client;
  let stderr = "";

  async function build(args: Record<string, unknown>): Promise<CallToolResult> {
    return (await client.callTool({ name: "blender_cad_build", arguments: args }, undefined, { timeout: 600_000 })) as CallToolResult;
  }

  async function built(args: Record<string, unknown>): Promise<Built> {
    const result = await build(args);
    expect(result.isError, `${texts(result)}\n${stderr}`).toBeFalsy();
    return JSON.parse(texts(result)) as Built;
  }

  async function refused(source: string, extra: Record<string, unknown> = {}): Promise<string> {
    const result = await build({ name: "probe", source, ...extra });
    expect(result.isError, texts(result)).toBe(true);
    return texts(result);
  }

  beforeAll(withWorkBudget(900_000, async () => {
    installOnCi();
    mkdirSync(join(workspace, "fixtures"), { recursive: true });
    cpSync(FIXTURES, join(workspace, "fixtures"), { recursive: true });
    const env: Record<string, string> = {};
    for (const [key, value] of Object.entries(process.env)) if (value !== undefined) env[key] = value;
    env["BLENDWORKS_PORT"] = String(await unusedPort());
    env["BLENDER"] = blenderPath();
    const transport = new StdioClientTransport({ command: process.execPath, args: ["--import", "tsx", join("src", "mcp", "index.ts"), "--workspace", workspace, "--toolsets", "all"], env, stderr: "pipe" });
    transport.stderr?.on("data", (data: Buffer) => {
      stderr = (stderr + data.toString()).slice(-4000);
    });
    client = new Client({ name: "cad", version: "0.0.0" });
    await client.connect(transport);
  }));

  afterAll(async () => {
    await client?.close();
  });

  it("builds every fixture object into named parts with a STEP file and a plausible check", async () => {
    const names = readdirSync(FIXTURES).filter((file) => file.endsWith(".py")).map((file) => file.slice(0, -3));
    expect(names.length).toBe(11);
    for (const name of names) {
      const result = await built({ name, path: `fixtures/${name}.py` });
      expect(result.check.findings, name).toEqual([]);
      expect(result.check.plausible, name).toBe(true);
      expect(result.parts, name).toBeGreaterThan(10);
      expect(result.parts_made.every((part) => part.name.startsWith(`${name}_`)), name).toBe(true);
      expect(existsSync(join(workspace, result.step)), name).toBe(true);
      expect(result.isolation.memory, name).not.toBe("none");
    }
  });

  it("reports a visible overlap the code makes and replaces the build when it is fixed", async () => {
    const source = (sink: number) => [
      "import cadquery as cq",
      "def parts():",
      "    return {'base': cq.Workplane().box(0.4, 0.4, 0.02).translate((0, 0, 0.01)), 'post': cq.Workplane().box(0.05, 0.05, 0.5).translate((0, 0, " + String(0.27 - sink) + "))}",
      "def materials():",
      "    return {'base': 'steel', 'post': 'aluminium'}",
      "def connections():",
      "    return [{'a': 'base', 'b': 'post', 'kind': 'weld'}]",
    ].join("\n");
    const sunk = await built({ name: "stand", source: source(0.01) });
    expect(sunk.check.findings.map((finding) => finding.code)).toEqual(["overlap"]);
    const fixed = await built({ name: "stand", source: source(0.0) });
    expect(fixed.check.plausible).toBe(true);
    expect(fixed.parts_made.map((part) => part.name).sort()).toEqual(["stand_base", "stand_post"]);
  });

  it("builds from photo measurements as ready-made outlines, revolve profiles, loft sections and paths", async () => {
    const record = (file: string, kind: string, result: Record<string, unknown>) => {
      mkdirSync(join(workspace, "measure"), { recursive: true });
      writeFileSync(join(workspace, "measure", file), JSON.stringify({ format: "blendworks-measure-1", kind, result, views: [] }));
      return `measure/${file}`;
    };
    const square = [[-0.1, 0], [0.1, 0], [0.1, 0.4], [-0.1, 0.4]];
    const stations = [0, 0.05, 0.1, 0.15, 0.2].map((z) => [z, -0.05, 0.05]);
    const measurements = [
      { name: "panel", record: record("panel.json", "outline", { outline: square, stations: [[0, -0.1, 0.1], [0.4, -0.1, 0.1]] }) },
      { name: "post", record: record("post.json", "outline", { outline: square, stations, lathe: { profile: [[0, 0], [0.05, 0], [0.05, 0.2], [0, 0.2]] } }) },
      { name: "rail", record: record("rail.json", "bent", { sweep: { waypoints: [[0, 0, 0], [0.3, 0, 0], [0.3, 0, 0.3]], radius: 0.01 } }) },
    ];
    const source = [
      "import cadquery as cq",
      "def parts():",
      "    rail = measured.swept('rail', 0.01, smooth=False)",
      "    return {'panel': measured.extruded('panel', measured.assume('panel depth', 0.05, 0.04, 0.06, 'no side photograph')).translate((0, 0.5, 0)), 'half': measured.extruded('panel', 0.05, above=0.2).translate((0, 1.0, 0)),",
      "            'post': measured.revolved('post').translate((0.5, 0, 0)), 'loft': measured.lofted('post').translate((1.0, 0, 0)), 'rail': rail.translate((1.5, 0, 0))}",
      "def materials():",
      "    return {'panel': 'plywood', 'half': 'plywood', 'post': 'steel', 'loft': 'steel', 'rail': 'steel'}",
      "def connections():",
      "    return []",
    ].join("\n");
    const result = (await built({ name: "measured", source, measurements })) as MeasuredBuilt;
    const volume = Object.fromEntries(result.parts_made.map((part) => [part.name, part.volume_cm3]));
    expect(volume["measured_panel"]).toBeCloseTo(4000, -1);
    expect(result.assumptions).toEqual([{ quantity: "panel depth", metres: 0.05, range_m: [0.04, 0.06], reason: "no side photograph" }]);
    expect(result.assumptions_outside_range).toBeUndefined();
    const stray = (await built({ name: "stray", source: "import cadquery as cq\ndef parts():\n    return {'a': cq.Workplane().box(0.1, 0.1, measured.assume('height', 0.3, 0.1, 0.2, 'typical box height')).translate((0, 0, 0.15))}\ndef materials():\n    return {'a': 'steel'}\n" })) as MeasuredBuilt;
    expect(stray.assumptions_outside_range?.quantities).toEqual(["height"]);
    expect(volume["measured_half"]).toBeCloseTo(2000, -1);
    expect(volume["measured_post"]).toBeCloseTo(Math.PI * 25 * 20, -1);
    expect(Math.abs((volume["measured_loft"] ?? 0) - Math.PI * 25 * 20) / (Math.PI * 25 * 20)).toBeLessThan(0.02);
    expect(Math.abs((volume["measured_rail"] ?? 0) - Math.PI * 1 * 60) / (Math.PI * 60)).toBeLessThan(0.05);
    const missing = await refused("import cadquery as cq\ndef parts():\n    return {'a': measured.revolved('nothing')}\n", { measurements });
    expect(missing).toContain("cad_measurement");
    expect(missing).toContain("panel, post, rail");
    const wrongKind = await refused("import cadquery as cq\ndef parts():\n    return {'a': measured.revolved('rail')}\n", { measurements });
    expect(wrongKind).toContain("holds no lathe");
  });

  it("blocks the network inside the model code", async () => {
    const text = await refused("import socket\nimport cadquery as cq\nsocket.create_connection(('127.0.0.1', 9))\ndef parts():\n    return {}\n");
    expect(text).toContain("cad_network");
    expect(text).toContain("source line 3");
  });

  it("refuses to read or write files outside the workspace", async () => {
    writeFileSync(join(outside, "secret.txt"), "no");
    const reading = await refused(`open(${JSON.stringify(join(outside, "secret.txt"))}).read()\n`);
    expect(reading).toContain("cad_path");
    const writing = await refused(`open(${JSON.stringify(join(outside, "planted.txt"))}, 'w').write('x')\n`);
    expect(writing).toContain("cad_path");
    expect(existsSync(join(outside, "planted.txt"))).toBe(false);
    const exporting = await refused(`import cadquery as cq\ncq.exporters.export(cq.Workplane().box(1, 1, 1), ${JSON.stringify(join(outside, "box.step"))})\n`);
    expect(exporting).toContain("cad_path");
    expect(existsSync(join(outside, "box.step"))).toBe(false);
  });

  it("stops a model that runs past its time limit", async () => {
    const text = await refused("while True:\n    pass\n", { time_limit: 5 });
    expect(text).toContain("cad_timeout");
  });

  it("stops a model that takes more memory than it may", async () => {
    const text = await refused("blocks = [bytearray(64 * 1024 * 1024) for _ in range(64)]\n", { memory_mb: 512 });
    expect(text).toContain("cad_memory");
  });

  it("names the line of a syntax error, a failing operation and a broken contract, each with a hint", async () => {
    const syntax = await refused("import cadquery as cq\n\ndef parts(:\n    return {}\n");
    expect(syntax).toContain("cad_syntax");
    expect(syntax).toContain("source line 3");
    const failing = await refused("import cadquery as cq\ndef parts():\n    return {'a': cq.Workplane().box(1, 1, 1).faces('>Z').fillet(2.0)}\ndef materials():\n    return {'a': 'steel'}\n");
    expect(failing).toContain("cad_exception");
    expect(failing).toContain("source line 3");
    expect(failing).toMatch(/fillets are smaller/);
    const contract = await refused("import cadquery as cq\ndef parts():\n    return {'a': cq.Workplane().box(1, 1, 1)}\ndef materials():\n    return {'a': 'unobtainium'}\n");
    expect(contract).toContain("cad_contract");
    expect(contract).toContain("materials outside the list");
  });
});
