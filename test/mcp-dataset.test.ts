import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import type { CallToolResult } from "@modelcontextprotocol/sdk/types.js";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { scratchDir, texts, unusedPort } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const SESSION = join("bridge", "session.py");

type Listed = { name: string; inputSchema: { properties?: Record<string, { type?: string }>; required?: string[] } };
type Annotation = { image_id: number; category_id: number; bbox: number[]; area: number; segmentation: { size: number[]; counts: string } };
type Coco = { images: { id: number; file_name: string }[]; annotations: Annotation[]; categories: { id: number; name: string }[] };
type Manifest = { frames: { files: Record<string, string>; camera: { K: number[][] } }[]; objects: { name: string; class: string }[]; scene_fingerprint: string };

describe("the dataset tool in the listing", () => {
  it("takes its output folder as a workspace path the server checks", () => {
    const listing = JSON.parse(readFileSync("test/fixtures/tool-listing.json", "utf8")) as Listed[];
    const tool = listing.find((entry) => entry.name === "blender_dataset_render");
    expect(tool?.inputSchema.required).toEqual(["path"]);
    expect(tool?.inputSchema.properties?.["path"]?.type).toBe("string");
  });
});

describe.skipIf(!existsSync(SESSION))("rendering a labelled dataset over MCP", workBudget(300_000), () => {
  const workspace = join(scratchDir(), "workspace");
  let client: Client;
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
    client = new Client({ name: "dataset", version: "0.0.0" });
    await client.connect(transport);
  }));

  afterAll(async () => {
    await client?.close();
  });

  async function call(name: string, args: Record<string, unknown>): Promise<string> {
    const result = (await client.callTool({ name, arguments: args }, undefined, { timeout: 240_000 })) as CallToolResult;
    expect(result.isError, `${texts(result)}\n${stderr}`).toBeFalsy();
    return texts(result);
  }

  it("labels two boxes on a floor with masks, boxes, cameras and COCO files an agent can read back", async () => {
    await call("blender_add_primitive", { type: "cube", name: "Crate", size: 0.6, location: [0, 0, 0.3] });
    await call("blender_add_primitive", { type: "cube", name: "Box", size: 0.4, location: [0.8, 0.3, 0.2] });
    await call("blender_add_primitive", { type: "plane", name: "Floor", size: 6 });
    const result = JSON.parse(await call("blender_dataset_render", {
      path: "sets/boxes", objects: ["Crate", "Box"], frames: 2, width: 64, height: 48, samples: 2, device: "cpu", seed: 7,
    })) as { frames: number; objects: number; object_classes: string[]; manifest: string; coco: { objects: string; parts: string } };
    expect(result.frames).toBe(2);
    expect(result.objects).toBe(2);
    expect(result.object_classes.sort()).toEqual(["box", "crate"]);
    const manifest = JSON.parse(readFileSync(join(workspace, result.manifest), "utf8")) as Manifest;
    expect(manifest.frames).toHaveLength(2);
    for (const frame of manifest.frames) {
      for (const file of Object.values(frame.files)) expect(existsSync(join(workspace, file)), file).toBe(true);
      expect(frame.camera.K[2]).toEqual([0, 0, 1]);
    }
    const coco = JSON.parse(readFileSync(join(workspace, result.coco.objects), "utf8")) as Coco;
    expect(coco.images).toHaveLength(2);
    expect(coco.annotations.length).toBeGreaterThanOrEqual(2);
    for (const annotation of coco.annotations) {
      expect(annotation.segmentation.size).toEqual([48, 64]);
      expect(annotation.area).toBeGreaterThan(0);
      expect(annotation.bbox[2]! * annotation.bbox[3]!).toBeGreaterThanOrEqual(annotation.area);
    }
  });

  it("refuses a folder outside the workspace before Blender sees it", async () => {
    const result = (await client.callTool({ name: "blender_dataset_render", arguments: { path: "../outside", frames: 1 } })) as CallToolResult;
    expect(result.isError).toBe(true);
    expect(texts(result)).toMatch(/workspace/);
  });
});
