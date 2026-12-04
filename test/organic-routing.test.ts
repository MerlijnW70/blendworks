import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { productSearch } from "../bench/tool-selection/modes.js";
import { type BenchServer, startBenchServer } from "../bench/tool-selection/server.js";
import { startHeadlessSession } from "../src/mcp/headless.js";
import { WORKFLOWS } from "../src/mcp/routing/workflows.js";
import { texts } from "./mcp-helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { withWorkBudget, workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const ASKS = ["sculpt organic detail on a CAD part", "organic detail on the handle", "make the dragon head with horns and teeth", "add horns to the head", "add claws to the feet",
  "raised filigree on the band", "turn the envelope into a lion's paw", "add eye sockets and nostrils", "sculpt a gargoyle face on the block"];
let server: BenchServer;

describe("agents find the organic finish for marked CAD parts", workBudget(240_000), () => {
  beforeAll(withWorkBudget(120_000, async () => {
    server = await startBenchServer((headless) => startHeadlessSession(headless));
  }));

  afterAll(async () => {
    await server?.close();
  });

  it("ranks blender_organic_finish first for sculpt, organic detail, a dragon head, horns, claws and filigree", () => {
    const search = productSearch(server.commands);
    for (const query of ASKS) expect(search.search(query)[0]?.name, query).toBe("blender_organic_finish");
  });

  it("puts the finish after the build in the CAD and photo workflows, with envelopes first and the check before finishing", async () => {
    for (const id of ["cad-object", "object-from-photo"]) {
      const flow = WORKFLOWS.find((entry) => entry.id === id);
      const steps = flow?.steps ?? [];
      expect(steps.indexOf("blender_organic_finish"), id).toBeGreaterThan(steps.indexOf("blender_cad_build"));
      expect(flow?.note, id).toMatch(/envelope[\s\S]*finishes\(\)[\s\S]*blender_organic_finish/);
    }
    const cad = WORKFLOWS.find((entry) => entry.id === "cad-object")?.steps ?? [];
    expect(cad.indexOf("blender_organic_finish")).toBe(cad.indexOf("blender_cad_build") + 1);
    expect(WORKFLOWS.find((entry) => entry.id === "cad-object")?.note).toMatch(/check\.plausible true on the envelopes, and only then finish/);
    const client = await server.connect("organic-goal", { toolsets: { kind: "core", families: [] } });
    try {
      const found = texts(await client.call("blender_find_tools", { query: "add horns and teeth to the dragon head part" }));
      expect(found).toContain("blender_organic_finish");
    } finally {
      await client.close();
    }
  });
});
