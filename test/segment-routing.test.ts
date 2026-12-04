import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { productSearch } from "../bench/tool-selection/modes.js";
import { type BenchServer, startBenchServer } from "../bench/tool-selection/server.js";
import { startHeadlessSession } from "../src/mcp/headless.js";
import { WORKFLOWS } from "../src/mcp/routing/workflows.js";
import { texts } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const ASKS = ["cut out this photo", "mask the object in this photograph", "segment this photo", "isolate the object from the background of the photo", "cut the kettle out of the picture",
  "mask of the guitar in my photo"];
let server: BenchServer;

describe("agents find the photo segmentation", workBudget(240_000), () => {
  beforeAll(withWorkBudget(120_000, async () => {
    server = await startBenchServer((headless) => startHeadlessSession(headless));
  }));

  afterAll(async () => {
    await server?.close();
  });

  it("ranks blender_segment first for cut out, mask or segment this photo", () => {
    const search = productSearch(server.commands);
    for (const query of ASKS) expect(search.search(query)[0]?.name, query).toBe("blender_segment");
  });

  it("starts both measure-from-photo workflows with segmenting and serves them for a goal", async () => {
    for (const id of ["from-photo", "object-from-photo"]) {
      const flow = WORKFLOWS.find((entry) => entry.id === id);
      expect(flow?.steps[0], id).toBe("blender_segment");
      expect(flow?.note, id).toMatch(/blender_segment[\s\S]*quality\.flags[\s\S]*blender_measure_part/);
    }
    const workflow = WORKFLOWS.find((entry) => entry.id === "object-from-photo");
    const client = await server.connect("segment-goal", { toolsets: { kind: "core", families: [] } });
    try {
      const served = texts(await client.call("blender_find_tools", { goal: "make it like this photo" }));
      expect(served).toContain(`Workflow "${workflow?.goal}"`);
      expect(served).toContain("blender_segment");
      const found = texts(await client.call("blender_find_tools", { query: "cut the object out of this photograph" }));
      expect(found).toContain("blender_segment");
    } finally {
      await client.close();
    }
  });
});
