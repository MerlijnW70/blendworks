import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { deflateSync } from "node:zlib";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import type { CallToolResult, Tool } from "@modelcontextprotocol/sdk/types.js";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { scratchDir, texts, unusedPort } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const SESSION = join("bridge", "session.py");
const PATH_FIELD = /^(path|.+_path)$/;
const WIDTH = 300;
const HEIGHT = 360;
const RADIUS = 10;
const LOOP: [number, number][] = [[60, 340], [60, 180], ...Array.from({ length: 31 }, (_, k): [number, number] => [150 - 90 * Math.cos((Math.PI * k) / 30), 180 - 90 * Math.sin((Math.PI * k) / 30)]), [240, 180], [240, 340]];

type Schema = { type?: string; properties?: Record<string, Schema>; items?: Schema; description?: string };

function crcTable(): number[] {
  return Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
}

const CRC = crcTable();

function chunk(kind: string, data: Buffer): Buffer {
  const body = Buffer.concat([Buffer.from(kind, "ascii"), data]);
  let crc = 0xffffffff;
  for (const byte of body) crc = CRC[(crc ^ byte) & 0xff]! ^ (crc >>> 8);
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length);
  const tail = Buffer.alloc(4);
  tail.writeUInt32BE((crc ^ 0xffffffff) >>> 0);
  return Buffer.concat([length, body, tail]);
}

function distanceToLoop(x: number, y: number): number {
  let best = Infinity;
  for (let k = 0; k + 1 < LOOP.length; k++) {
    const [ax, ay] = LOOP[k]!;
    const [bx, by] = LOOP[k + 1]!;
    const dx = bx - ax;
    const dy = by - ay;
    const t = dx === 0 && dy === 0 ? 0 : Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)));
    best = Math.min(best, Math.hypot(x - ax - t * dx, y - ay - t * dy));
  }
  return best;
}

type Colour = [number, number, number];

const WOOD: Colour = [107, 66, 31];
const PAPER: Colour = [219, 216, 209];
const RUNG: Colour = [196, 192, 182];

function photo(width: number, height: number, colourAt: (x: number, y: number) => Colour): Buffer {
  const rows: Buffer[] = [];
  for (let y = 0; y < height; y++) {
    const row = Buffer.alloc(1 + width * 3);
    for (let x = 0; x < width; x++) row.set(colourAt(x + 0.5, y + 0.5), 1 + x * 3);
    rows.push(row);
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header.set([8, 2, 0, 0, 0], 8);
  const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  return Buffer.concat([signature, chunk("IHDR", header), chunk("IDAT", deflateSync(Buffer.concat(rows))), chunk("IEND", Buffer.alloc(0))]);
}

function loopPhoto(): Buffer {
  return photo(WIDTH, HEIGHT, (x, y) => (distanceToLoop(x, y) <= RADIUS ? WOOD : PAPER));
}

const POST_TOP = 20;
const POST_FOOT = 340;
const POST_X = 150;

function postRadius(y: number): number {
  const share = (POST_FOOT - y) / (POST_FOOT - POST_TOP);
  return 14 + 4 * share + 3 * Math.exp(-(((share - 0.5) / 0.04) ** 2));
}

function rungsPhoto(): Buffer {
  return photo(WIDTH, HEIGHT, (x, y) => {
    if (y >= 120 && y < 130 && x >= POST_X + 6) return RUNG;
    if (y >= 232 && y < 242 && x >= 90) return RUNG;
    return y >= POST_TOP && y <= POST_FOOT && Math.abs(x - POST_X) <= postRadius(y) ? WOOD : PAPER;
  });
}

describe("the measuring tool's fields the server treats as file paths", () => {
  it("are strings, so point lists never pass through the workspace path check", () => {
    const listing = JSON.parse(readFileSync("test/fixtures/tool-listing.json", "utf8")) as { name: string; inputSchema: Schema }[];
    const tool = listing.find((entry) => entry.name === "blender_measure_part");
    const fields = Object.entries(tool?.inputSchema.properties ?? {});
    expect(fields.length).toBeGreaterThan(5);
    expect(fields.filter(([name, field]) => PATH_FIELD.test(name) && field.type !== "string").map(([name]) => name)).toEqual([]);
  });
});

describe.skipIf(!existsSync(SESSION))("measuring a part from a photograph over MCP", workBudget(300_000), () => {
  const workspace = join(scratchDir(), "workspace");
  let client: Client;
  let tools: Tool[] = [];
  let stderr = "";

  beforeAll(withWorkBudget(120_000, async () => {
    const env: Record<string, string> = {};
    for (const [key, value] of Object.entries(process.env)) if (value !== undefined) env[key] = value;
    env["BLENDWORKS_PORT"] = String(await unusedPort());
    env["BLENDER"] = blenderPath();
    const transport = new StdioClientTransport({
      command: process.execPath,
      args: ["--import", "tsx", join("src", "mcp", "index.ts"), "--workspace", workspace, "--toolsets", "all"],
      env,
      stderr: "pipe",
    });
    transport.stderr?.on("data", (data: Buffer) => {
      stderr = (stderr + data.toString()).slice(-4000);
    });
    client = new Client({ name: "measure", version: "0.0.0" });
    await client.connect(transport);
    tools = (await client.listTools()).tools;
    mkdirSync(join(workspace, "photos"), { recursive: true });
    writeFileSync(join(workspace, "photos", "loop.png"), loopPhoto());
    writeFileSync(join(workspace, "photos", "rungs.png"), rungsPhoto());
  }));

  afterAll(async () => {
    await client?.close();
  });

  it("describes every point field in pixels, never metres", () => {
    const schema = tools.find((tool) => tool.name === "blender_measure_part")?.inputSchema as Schema;
    for (const name of ["crop", "axis", "guide"]) {
      const text = `${schema.properties?.[name]?.description ?? ""} ${schema.properties?.[name]?.items?.description ?? ""}`;
      expect(text, name).toMatch(/pixel/);
      expect(text, name).not.toMatch(/metre/);
    }
  });

  it("measures a bent loop from the guide points an agent sends through the tool schema", async () => {
    const result = (await client.callTool({
      name: "blender_measure_part",
      arguments: {
        image: "photos/loop.png", kind: "bent", crop: [40, 70, 260, 352], guide: [[60, 340], [60, 180], [150, 90], [240, 180], [240, 340]],
        known: { dimension: "length", metres: 0.6027, source: "synthetic loop: 160 + 160 + 90 pi pixels at a millimetre each" },
      },
    }, undefined, { timeout: 240_000 })) as CallToolResult;
    expect(result.isError, `${texts(result)}\n${stderr}`).toBeFalsy();
    const measured = JSON.parse(texts(result)) as { section_diameter_m: number; wood_bend: { form: number[][] }; overlay: string };
    expect(Math.abs(measured.section_diameter_m - 0.02)).toBeLessThan(0.0025);
    expect(measured.wood_bend.form.length).toBeGreaterThan(10);
    expect(existsSync(join(workspace, measured.overlay))).toBe(true);
  });

  it("fills the rows where crossing rungs break the post's edges and counts them against a clean verdict", async () => {
    const result = (await client.callTool({
      name: "blender_measure_part",
      arguments: {
        image: "photos/rungs.png", kind: "turned", crop: [110, 10, 190, 350], axis: [[POST_X, POST_FOOT - 2], [POST_X, POST_TOP + 2]], ends: ["clean", "clean"],
        known: { dimension: "length", metres: 0.316, source: "synthetic post: 316 pixels at a millimetre each" },
      },
    }, undefined, { timeout: 240_000 })) as CallToolResult;
    expect(result.isError, `${texts(result)}
${stderr}`).toBeFalsy();
    const measured = JSON.parse(texts(result)) as { verdict: string; crossings: number[][]; diameters_m: number[][]; confidence: { crossed_share: number }; largest_diameter_to_length: number; length_m: number; largest_diameter_m: number };
    expect(measured.verdict).not.toBe("clean");
    expect(measured.confidence.crossed_share).toBeGreaterThan(0.02);
    expect(measured.crossings.length).toBeGreaterThanOrEqual(2);
    const worst = Math.max(...measured.diameters_m.map(([share, diameter]) => Math.abs(diameter! / 2 / 0.001 - postRadius(POST_FOOT - 2 - share! * 316))));
    expect(worst).toBeLessThan(2.5);
    expect(measured.largest_diameter_to_length).toBeCloseTo(measured.largest_diameter_m / measured.length_m, 3);
  });

  it("names the fix when a bent part comes without guide points", async () => {
    const result = (await client.callTool({
      name: "blender_measure_part",
      arguments: { image: "photos/loop.png", kind: "bent", crop: [40, 70, 260, 352], known: { dimension: "diameter", metres: 0.03, source: "synthetic loop" } },
    }, undefined, { timeout: 240_000 })) as CallToolResult;
    expect(result.isError).toBe(true);
    expect(texts(result)).toContain("guide");
  });
});
