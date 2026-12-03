import { describe, expect, it } from "vitest";
import { WoodScans, wantedScans } from "../src/mcp/library/wood-scans.js";

const bridge = { commands: new Map(), request: async () => ({}) } as never;

function counting(delayMs: number | null) {
  const calls: string[] = [];
  const library = {
    call: async (_name: string, args: unknown) => {
      calls.push(String((args as Record<string, unknown>)["id"]));
      if (delayMs === null) return new Promise<never>(() => undefined);
      await new Promise((resolve) => setTimeout(resolve, delayMs));
      return { content: [] };
    },
  };
  return { calls, library: library as never };
}

describe("wood scans fetched on demand", () => {
  it("asks for the species scan and the bark scans of a stock part, and every scan for a finish", () => {
    expect(wantedScans("wood_stock", { species: "walnut" })).toEqual(["walnut_veneer_02", "bark_brown_02", "pine_bark"]);
    expect(wantedScans("wood_stock", { species: "elm" })).toEqual(["bark_brown_02", "pine_bark"]);
    expect(wantedScans("wood_stock", { species: "oak" })).toEqual(["oak_veneer_01", "plywood", "bark_brown_02", "pine_bark"]);
    expect(wantedScans("wood_finish", {}).length).toBe(9);
    expect(wantedScans("material_procedural", { brass: {} })).toEqual([]);
  });

  it("fetches each scan once and caches the attempt", async () => {
    const { calls, library } = counting(1);
    const scans = new WoodScans(library);
    await scans.ensure("wood_stock", { species: "oak" }, bridge);
    await scans.ensure("wood_finish", {}, bridge);
    await scans.ensure("wood_recipe", {}, bridge);
    await scans.ensure("add_light", {}, bridge);
    expect(calls.length).toBe(new Set(calls).size);
    expect(calls.length).toBe(9);
  });

  it("stops waiting for a fetch that hangs once its wait is over and lets the call go on", async () => {
    const { calls, library } = counting(null);
    let released = false;
    const giveUp = async () => { released = true; };
    await new WoodScans(library, giveUp).ensure("wood_stock", { species: "ash" }, bridge);
    expect(released).toBe(true);
    expect(calls).toEqual(["ash_veneer", "bark_brown_02", "pine_bark"]);
  });
});
