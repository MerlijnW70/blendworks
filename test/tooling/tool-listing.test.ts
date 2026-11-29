import { describe, expect, it } from "vitest";
import { declaredCommands, differences, readSnapshot, serialise, sourceProblems, UPDATE_COMMAND, type ListedTool } from "../../scripts/lib/tool-listing.js";

const SNAPSHOT = readSnapshot();

function changed(edit: (tool: ListedTool) => ListedTool): ListedTool[] {
  return SNAPSHOT.map((tool, index) => (index === 3 ? edit(tool) : tool));
}

describe("the committed tool listing", () => {
  it("is sorted, keeps one entry per tool and is stored exactly as the update command writes it", () => {
    expect(SNAPSHOT.length).toBeGreaterThan(100);
    expect(SNAPSHOT.map((tool) => tool.name)).toEqual(SNAPSHOT.map((tool) => tool.name).sort((a, b) => a.localeCompare(b)));
    for (const tool of SNAPSHOT) expect(Object.keys(tool).sort(), tool.name).toEqual(["description", "inputSchema", "name"]);
    expect(serialise(SNAPSHOT)).toBe(serialise(JSON.parse(serialise(SNAPSHOT)) as ListedTool[]));
  });

  it("lists every command the bridge declares, with its declared description, and no other blender tool", () => {
    const problems = sourceProblems(SNAPSHOT, declaredCommands());
    expect(problems, `the commands in the bridge and the tool listing differ; run ${UPDATE_COMMAND} to accept`).toEqual([]);
  });

  it("finds no difference between the listing and itself", () => {
    expect(differences(SNAPSHOT, SNAPSHOT)).toEqual([]);
  });

  it("fails on a changed description, a changed schema, an added tool and a removed tool", () => {
    const name = SNAPSHOT[3]?.name ?? "";
    expect(differences(SNAPSHOT, changed((tool) => ({ ...tool, description: `${tool.description} Changed.` })))).toEqual([`${name}: the description changed`]);
    expect(differences(SNAPSHOT, changed((tool) => ({ ...tool, inputSchema: { type: "object" } })))).toEqual([`${name}: the input schema changed`]);
    expect(differences(SNAPSHOT, [...SNAPSHOT, { name: "blender_new", description: "New.", inputSchema: {} }])).toEqual(["blender_new: listed now, not in the snapshot"]);
    expect(differences(SNAPSHOT, SNAPSHOT.slice(1))).toEqual([`${SNAPSHOT[0]?.name}: in the snapshot, no longer listed`]);
  });

  it("notices a command whose declared description or existence no longer matches the snapshot", () => {
    const declared = declaredCommands();
    const first = declared.find((command) => !command.internal && command.description !== undefined);
    expect(first).toBeDefined();
    const edited = declared.map((command) => (command === first ? { ...command, description: "Another sentence." } : command));
    expect(sourceProblems(SNAPSHOT, edited)).toEqual([`${first?.name}: the declared description is not the snapshot's`]);
    expect(sourceProblems(SNAPSHOT, [...declared, { name: "brand_new", description: "New.", internal: false }])).toEqual(["brand_new: declared, not in the snapshot"]);
  });
});
