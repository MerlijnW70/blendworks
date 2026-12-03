import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { productSearch } from "../bench/tool-selection/modes.js";
import { type BenchServer, startBenchServer } from "../bench/tool-selection/server.js";
import { startHeadlessSession } from "../src/mcp/headless.js";
import { WORKFLOWS } from "../src/mcp/routing/workflows.js";
import { texts } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const OBJECTS = ["make a bicycle", "make a toaster", "make a stepladder", "make an electric kettle", "make a camping lantern", "build a pram", "model a vacuum cleaner",
  "make a product with screws and hinges", "make a mailbox"];
let server: BenchServer;

describe("agents find the CAD path for made objects", workBudget(240_000), () => {
  beforeAll(withWorkBudget(120_000, async () => {
    server = await startBenchServer((headless) => startHeadlessSession(headless));
  }));

  afterAll(async () => {
    await server?.close();
  });

  it("ranks blender_cad_build first for make a <product or object>", () => {
    const search = productSearch(server.commands);
    for (const query of OBJECTS) expect(search.search(query)[0]?.name, query).toBe("blender_cad_build");
  });

  it("states the code contract and the check in the tool's schema", async () => {
    const client = await server.connect("cad-routing", { toolsets: { kind: "all" } });
    try {
      const tool = (await client.listing()).tools.find((entry) => entry.name === "blender_cad_build");
      const schema = JSON.stringify(tool?.inputSchema);
      for (const word of ["parts()", "materials()", "connections()", "press_fit", "fabric", "metres"]) expect(schema, word).toContain(word);
      expect(tool?.description).toMatch(/plausibility check/);
    } finally {
      await client.close();
    }
  });

  it("serves the workflow write code, build, read the check, fix for a goal", async () => {
    const workflow = WORKFLOWS.find((entry) => entry.id === "cad-object");
    expect(workflow?.steps[0]).toBe("blender_cad_build");
    expect(workflow?.note).toMatch(/check\.findings[\s\S]*fix the code and build again/);
    const client = await server.connect("cad-goal", { toolsets: { kind: "core", families: [] } });
    try {
      const served = texts(await client.call("blender_find_tools", { goal: "make a bicycle" }));
      expect(served).toContain(`Workflow "${workflow?.goal}"`);
      const found = texts(await client.call("blender_find_tools", { query: "make a wheelbarrow" }));
      expect(found.indexOf("blender_cad_build")).toBeGreaterThanOrEqual(0);
    } finally {
      await client.close();
    }
  });
});
