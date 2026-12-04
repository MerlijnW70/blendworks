import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { productSearch } from "../bench/tool-selection/modes.js";
import { type BenchServer, startBenchServer } from "../bench/tool-selection/server.js";
import { startHeadlessSession } from "../src/mcp/headless.js";
import { WORKFLOWS } from "../src/mcp/routing/workflows.js";
import { texts } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const SCORING = ["how close is my model to the photo", "compare the model with the photograph", "score the build against the reference photo"];
const GOALS = ["make this object like the photo", "build this kettle from a photograph", "model the toaster in this picture as CAD parts"];
let server: BenchServer;

describe("agents find the path from a photograph to a scored CAD build", workBudget(240_000), () => {
  beforeAll(withWorkBudget(120_000, async () => {
    server = await startBenchServer((headless) => startHeadlessSession(headless));
  }));

  afterAll(async () => {
    await server?.close();
  });

  it("ranks blender_photo_fidelity first for scoring a model against its photograph", () => {
    const search = productSearch(server.commands);
    for (const query of SCORING) expect(search.search(query)[0]?.name, query).toBe("blender_photo_fidelity");
  });

  it("serves measure, build, score and adjust as the workflow for an object from a photograph", async () => {
    const workflow = WORKFLOWS.find((entry) => entry.id === "object-from-photo");
    expect(workflow?.steps.slice(0, 4)).toEqual(["blender_segment", "blender_measure_part", "blender_cad_build", "blender_photo_fidelity"]);
    expect(workflow?.note).toMatch(/measurements[\s\S]*measured[\s\S]*build again, score again/);
    const client = await server.connect("measure-cad-goal", { toolsets: { kind: "core", families: [] } });
    try {
      for (const goal of GOALS) expect(texts(await client.call("blender_find_tools", { goal })), goal).toContain(`Workflow "${workflow?.goal}"`);
    } finally {
      await client.close();
    }
  });

  it("states the measured profiles in cad_build and the outline kind in measure_part", async () => {
    const client = await server.connect("measure-cad-schema", { toolsets: { kind: "all" } });
    try {
      const tools = (await client.listing()).tools;
      const build = JSON.stringify(tools.find((entry) => entry.name === "blender_cad_build")?.inputSchema);
      for (const word of ["measurements", "extruded(name", "revolved(name", "lofted(name", "swept(name", "assume("]) expect(build, word).toContain(word);
      const measure = JSON.stringify(tools.find((entry) => entry.name === "blender_measure_part")?.inputSchema);
      for (const word of ["outline", "side", "vertical_edges", "point", "mask", "record"]) expect(measure, word).toContain(word);
    } finally {
      await client.close();
    }
  });
});
