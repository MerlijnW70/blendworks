import { describe, expect, it } from "vitest";
import { differences, liveListing, readSnapshot, UPDATE_COMMAND } from "../scripts/lib/tool-listing.js";
import { useBlenderSlot } from "./setup/slot.js";

useBlenderSlot();

describe("the tools the MCP server lists", () => {
  it("are the committed snapshot: names, descriptions and input schemas", async () => {
    const found = differences(readSnapshot(), await liveListing());
    expect(found, `the tool listing changed; if that is intended, run ${UPDATE_COMMAND} to accept`).toEqual([]);
  });
});
