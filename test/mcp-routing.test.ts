import { join } from "node:path";
import { ToolListChangedNotificationSchema } from "@modelcontextprotocol/sdk/types.js";
import { afterEach, describe, expect, it } from "vitest";
import { buildInstructions, serverInstructions, UPFRONT_TEXT_LIMIT } from "../src/mcp/instructions.js";
import { parseOptions } from "../src/mcp/options.js";
import { ALWAYS_LOAD_META, parseToolsets, resolveToolsets } from "../src/mcp/routing/disclosure.js";
import { detailFooter, formatArgs, stripGuardFields } from "../src/mcp/routing/format.js";
import { toolNameOf } from "../src/mcp/routing/names.js";
import { MAX_LIMIT, find, readFindArgs } from "../src/mcp/routing/router.js";
import { ToolSearch } from "../src/mcp/routing/search.js";
import { headlineGoals, WORKFLOWS } from "../src/mcp/routing/workflows.js";
import { call, type Harness, headlessHarness, scratchDir, texts } from "./mcp-helpers.js";

let harness: Harness | undefined;

afterEach(async () => {
  await harness?.close();
  harness = undefined;
});

async function names(current: Harness): Promise<string[]> {
  return (await current.client.listTools()).tools.map((tool) => tool.name).sort();
}

describe("--toolsets", () => {
  it("parses all, auto, core and core plus families, and refuses mixtures", () => {
    expect(parseToolsets("all")).toEqual({ kind: "all" });
    expect(parseToolsets("auto")).toEqual({ kind: "auto" });
    expect(parseToolsets("core")).toEqual({ kind: "core", families: [] });
    expect(parseToolsets("core,uv,materials")).toEqual({ kind: "core", families: ["uv", "materials"] });
    expect(parseToolsets("uv")).toEqual({ kind: "core", families: ["uv"] });
    expect(() => parseToolsets("all,uv")).toThrow(/stand alone/);
    expect(() => parseToolsets("UV!")).toThrow(/not a family or pack name/);
    expect(parseOptions([]).toolsets).toEqual({ kind: "auto" });
    expect(parseOptions(["--toolsets", "core,uv"]).toolsets).toEqual({ kind: "core", families: ["uv"] });
  });

  it("defaults to the full listing only for a client that searches deferred tools itself", () => {
    expect(resolveToolsets({ kind: "auto" }, "claude-code").kind).toBe("all");
    expect(resolveToolsets({ kind: "auto" }, "cursor-vscode").kind).toBe("core");
    expect(resolveToolsets({ kind: "auto" }, undefined).kind).toBe("core");
    expect(resolveToolsets({ kind: "core", families: [] }, "claude-code").kind).toBe("core");
  });

  it("lists the core set, the search tool and the call tool by default, and every tool with all", async () => {
    harness = await headlessHarness();
    expect(await names(harness)).toEqual(["blender_add_primitive", "blender_call", "blender_export", "blender_find_tools", "blender_render_preview", "blender_scene_info", "library_apply"]);
    await harness.close();
    harness = await headlessHarness({}, { toolsets: { kind: "all" } });
    const all = await harness.client.listTools();
    expect(all.tools.map((tool) => tool.name)).toEqual(expect.arrayContaining(["blender_slow", "blender_find_tools", "library_search"]));
    expect(all.tools.map((tool) => tool.name)).not.toContain("blender_call");
    expect(all.tools.find((tool) => tool.name === "blender_export")?._meta).toEqual({ [ALWAYS_LOAD_META]: true });
    expect(all.tools.find((tool) => tool.name === "blender_slow")?._meta).toBeUndefined();
  });

  it("refuses a family the bridge does not declare", async () => {
    await expect(headlessHarness({}, { toolsets: { kind: "core", families: ["no_such_family"] } })).rejects.toThrow(/unknown families no_such_family/);
  });
});

describe("a tool found through blender_find_tools", () => {
  it("comes with its schema and an example, joins the listing, and the client hears tools/list_changed", async () => {
    harness = await headlessHarness();
    let changed = 0;
    harness.client.setNotificationHandler(ToolListChangedNotificationSchema, () => {
      changed += 1;
    });
    expect(await names(harness)).not.toContain("blender_slow");
    const found = texts(await call(harness.client, "blender_find_tools", { query: "wait before replying", limit: 1 }));
    expect(found).toContain("1. blender_slow");
    expect(found).toContain('Example: blender_slow {}');
    expect(found).toContain('"ms":{"type":"integer"');
    await expect.poll(() => changed).toBe(1);
    expect(await names(harness)).toContain("blender_slow");
  });

  it("is callable through blender_call, which checks the arguments against the real schema before Blender sees them", async () => {
    harness = await headlessHarness();
    const refused = await call(harness.client, "blender_call", { tool: "blender_slow", arguments: { ms: -5 } });
    expect(refused.isError).toBe(true);
    expect(texts(refused)).toMatch(/^bad_args: blender_slow refused these arguments: ms: .*>=0/);
    expect(texts(refused)).toContain('Its schema: {"type":"object"');
    expect(texts(refused)).not.toContain('"timeout_seconds"');
    expect(texts(refused)).not.toContain('"dry"');
    expect(texts(refused)).not.toContain('"expect"');
    const unknownField = await call(harness.client, "blender_call", { tool: "slow", arguments: { seconds: 1 } });
    expect(texts(unknownField)).toMatch(/seconds/);
    expect(texts(unknownField)).not.toContain("did you mean");
    const typoField = await call(harness.client, "blender_call", { tool: "blender_export", arguments: { json_path: "out.glb" } });
    expect(typoField.isError).toBe(true);
    expect(texts(typoField)).toContain("(did you mean path?)");
    expect(texts(typoField)).not.toContain('"timeout_seconds"');
    expect(harness.bridge.requests.map((request) => request.cmd)).not.toContain("slow");
    const done = await call(harness.client, "blender_call", { tool: "slow", arguments: { ms: 1 } });
    expect(done.isError).toBeFalsy();
    expect(harness.bridge.requests.at(-1)).toMatchObject({ cmd: "slow", args: { ms: 1 } });
  });

  it("is callable directly by name in a client that refreshes its list, with the same schema check while unlisted", async () => {
    harness = await headlessHarness();
    const refused = await call(harness.client, "blender_slow", { ms: "soon" });
    expect(texts(refused)).toMatch(/^bad_args: blender_slow refused these arguments: ms:/);
    expect(harness.bridge.requests.map((request) => request.cmd)).not.toContain("slow");
    expect((await call(harness.client, "blender_slow", { ms: 2 })).isError).toBeFalsy();
    expect(await names(harness)).toContain("blender_slow");
  });

  it("refuses an unknown tool with suggestions, and calling the router tools through blender_call", async () => {
    expect(toolNameOf("blender_library_search")).toBe("library_search");
    expect(toolNameOf("bevel")).toBe("blender_bevel");
    harness = await headlessHarness();
    expect(texts(await call(harness.client, "blender_call", { tool: "blender_exprt", arguments: {} }))).toMatch(/Unknown tool blender_exprt/);
    expect(texts(await call(harness.client, "blender_call", { tool: "blender_find_tools", arguments: { query: "x" } }))).toMatch(/directly/);
    expect(texts(await call(harness.client, "blender_find_tools", {}))).toMatch(/give a query, a goal, or names/);
    expect(texts(await call(harness.client, "blender_find_tools", { query: "x", families: ["nope"] }))).toMatch(/unknown families nope/);
  });
});

describe("blender_find_tools detail modes and exact lookup", () => {
  it("uses auto detail: full stripped schema for 1 tool, compact args for 2+ tools", async () => {
    harness = await headlessHarness();
    const single = texts(await call(harness.client, "blender_find_tools", { query: "wait before replying", limit: 1 }));
    expect(single).toContain("   Schema: ");
    expect(single).toContain('"ms":{"type":"integer"');
    expect(single).not.toContain('"timeout_seconds"');
    expect(single).not.toContain('"dry"');
    expect(single).not.toContain('"expect"');
    expect(single).toContain(detailFooter("full"));
    const multi = texts(await call(harness.client, "blender_find_tools", { query: "render preview or export", limit: 3 }));
    expect(multi).toContain("   Args: ");
    expect(multi).not.toContain("   Schema: ");
    expect(multi).not.toContain("timeout_seconds");
    expect(multi).not.toContain("dry (");
    expect(multi).not.toContain("expect (");
    expect(multi).toContain(detailFooter("compact"));
  });

  it("honors explicit detail compact and full regardless of result count", async () => {
    harness = await headlessHarness();
    const compactOne = texts(await call(harness.client, "blender_find_tools", { query: "wait before replying", limit: 1, detail: "compact" }));
    expect(compactOne).toContain("   Args: ms (integer)");
    expect(compactOne).not.toContain("   Schema: ");
    expect(compactOne).toContain('names: ["<tool>"]');
    expect(compactOne).toContain('detail: "full"');
    const fullMany = texts(await call(harness.client, "blender_find_tools", { query: "render preview or export", limit: 2, detail: "full" }));
    expect(fullMany.match(/   Schema: /g)?.length).toBe(2);
    expect(fullMany).not.toContain("   Args: ");
    expect(fullMany).not.toContain('"timeout_seconds"');
    expect(fullMany).toContain(detailFooter("full"));
  });

  it("looks up exact tools by prefixed or bare name, deduplicates, activates them, and reports unknown names with suggestions", async () => {
    harness = await headlessHarness();
    expect(await names(harness)).not.toContain("blender_slow");
    const deduped = texts(await call(harness.client, "blender_find_tools", { names: ["slow", "blender_slow"] }));
    expect(deduped.match(/blender_slow \(unsorted\):/g)?.length).toBe(1);
    expect(deduped).toContain("1. blender_slow");
    expect(deduped).toContain("   Schema: ");
    expect(deduped).toContain('"ms":{"type":"integer"');
    expect(deduped).not.toContain('"timeout_seconds"');
    expect(await names(harness)).toContain("blender_slow");

    const two = texts(await call(harness.client, "blender_find_tools", { names: ["slow", "blender_export"] }));
    expect(two).toContain("1. blender_slow");
    expect(two).toContain("2. blender_export");
    expect(two).toContain("   Args: ");
    expect(two).not.toContain("   Schema: ");

    const unknownWithHint = texts(await call(harness.client, "blender_find_tools", { names: ["exprt"] }));
    expect(unknownWithHint).toContain("Unknown tool blender_exprt");
    const unknownPlain = texts(await call(harness.client, "blender_find_tools", { names: ["no_such_tool"] }));
    expect(unknownPlain).toContain("Unknown tool blender_no_such_tool");
    expect(unknownPlain).not.toContain(detailFooter("compact"));
    expect(unknownPlain).not.toContain(detailFooter("full"));
    const unknownSuggested = texts(await call(harness.client, "blender_find_tools", { names: ["render_prevew"] }));
    expect(unknownSuggested).toMatch(/Unknown tool blender_render_prevew\. Similar: .*blender_render_preview/);
    const emptySearch = find(new ToolSearch([]), { names: ["no_such_tool"], limit: 5 });
    expect(texts(emptySearch.result)).toContain("Unknown tool blender_no_such_tool.");
    expect(texts(emptySearch.result)).not.toContain("Similar:");
  });

  it("formats compact args and strips guard fields for every schema shape including guard-only tools", () => {
    const guardOnly = {
      type: "object",
      additionalProperties: false,
      properties: {
        timeout_seconds: { type: "number" },
        dry: { type: "boolean" },
        expect: { type: "string" },
      },
    };
    expect(formatArgs(guardOnly)).toBe("(none)");
    expect(stripGuardFields(guardOnly)).toEqual({ type: "object", additionalProperties: false, properties: {} });
    expect(formatArgs({ type: "object" })).toBe("(none)");
    expect(stripGuardFields({ type: "object" })).toEqual({ type: "object" });

    const rich = {
      type: "object",
      additionalProperties: false,
      required: ["mode", "points"],
      properties: {
        mode: { type: "string", enum: ["a", "b", "c", "d"] },
        many: { type: "string", enum: ["one", "two", "three", "four", "five"] },
        points: { type: "array", items: { type: "number" } },
        untyped_arr: { type: "array" },
        raw: {},
        weird: null,
        timeout_seconds: { type: "number" },
        dry: { type: "boolean" },
        expect: { type: "string" },
      },
    };
    expect(formatArgs(rich)).toBe("mode* (a|b|c|d), many (one|two|three|four|...), points* (number[]), untyped_arr (array), raw (any), weird (any)");
    const stripped = stripGuardFields(rich);
    expect(Object.keys(stripped["properties"] as Record<string, unknown>)).toEqual(["mode", "many", "points", "untyped_arr", "raw", "weird"]);
    expect(stripped["required"]).toEqual(["mode", "points"]);
    expect(stripped["additionalProperties"]).toBe(false);
  });

  it("validates names, detail, families, and empty args in readFindArgs and over MCP", async () => {
    const known = new Set(["mesh", "uv"]);
    expect(readFindArgs({}, known)).toBe("give a query, a goal, or names");
    expect(readFindArgs({ names: [] }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ names: [""] }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ names: ["   "] }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ names: [123] }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ names: "slow" }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ names: Array.from({ length: MAX_LIMIT + 1 }, (_, i) => `t${i}`) }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ names: ["x".repeat(129)] }, known)).toMatch(/names must be a list/);
    expect(readFindArgs({ query: "x", detail: "verbose" }, known)).toMatch(/detail must be one of/);
    expect(readFindArgs({ query: "x", detail: 1 }, known)).toMatch(/detail must be one of/);
    expect(readFindArgs({ query: "x", families: "mesh" }, known)).toMatch(/families must be a list/);
    expect(readFindArgs({ query: "x", families: [1] }, known)).toMatch(/families must be a list/);
    expect(readFindArgs({ names: [" slow "], detail: "compact" }, known)).toEqual({ names: ["slow"], limit: 5, detail: "compact" });
    expect(readFindArgs({ names: Array.from({ length: MAX_LIMIT }, (_, i) => `t${i}`) }, known)).toEqual({
      names: Array.from({ length: MAX_LIMIT }, (_, i) => `t${i}`),
      limit: 5,
      detail: "auto",
    });

    harness = await headlessHarness();
    expect((await call(harness.client, "blender_find_tools", { names: [] })).isError).toBe(true);
    expect((await call(harness.client, "blender_find_tools", { names: [""] })).isError).toBe(true);
    expect((await call(harness.client, "blender_find_tools", { query: "wait", detail: "verbose" })).isError).toBe(true);
  });
});

describe("search filters and nesting", () => {
  it("still shows a better match from outside the families the agent guessed", async () => {
    harness = await headlessHarness();
    const found = texts(await call(harness.client, "blender_find_tools", { query: "wait before replying", families: ["library"], limit: 2 }));
    expect(found).toMatch(/Better matches outside library:\n1\. blender_slow /);
    const inside = texts(await call(harness.client, "blender_find_tools", { query: "wait before replying", families: ["unsorted"], limit: 2 }));
    expect(inside).not.toContain("Better matches outside");
  });

  it("unwraps a blender_call nested in blender_call", async () => {
    harness = await headlessHarness();
    const nested = await call(harness.client, "blender_call", { tool: "blender_call", arguments: { tool: "slow", arguments: { ms: 1 } } });
    expect(nested.isError).toBeFalsy();
    expect(harness.bridge.requests.at(-1)).toMatchObject({ cmd: "slow", args: { ms: 1 } });
  });
});

describe("run_python in search results", () => {
  it("ranks below the built-in tools that match, and comes with more of them when shown", async () => {
    harness = await headlessHarness({ allowPython: true });
    const ranked = texts(await call(harness.client, "blender_find_tools", { query: "run python code to wait before replying or render a preview", limit: 3 }));
    expect(ranked).toMatch(/^Tools for .*\n1\. blender_slow /m);
    expect(ranked).toMatch(/\n3\. blender_run_python /);
    expect(ranked).toContain("blender_run_python is the last resort. Built-in tools that may do this without code:");
    const plain = texts(await call(harness.client, "blender_find_tools", { query: "wait before replying", limit: 1 }));
    expect(plain).not.toContain("last resort");
  });
});

describe("workflow goals", () => {
  it("are served whole by blender_find_tools, listed with goal list, and only the headline goals are in the instructions", async () => {
    harness = await headlessHarness();
    const instructions = harness.client.getInstructions() ?? "";
    for (const goal of headlineGoals()) expect(instructions).toContain(goal);
    const listed = texts(await call(harness.client, "blender_find_tools", { goal: "list" }));
    for (const workflow of WORKFLOWS) expect(listed, workflow.id).toContain(`- ${workflow.goal}: `);
    for (const workflow of WORKFLOWS) {
      const served = texts(await call(harness.client, "blender_find_tools", { goal: workflow.goal }));
      expect(served, workflow.id).toContain(`Workflow "${workflow.goal}": ${workflow.steps.join(" > ")}.\n${workflow.note}`);
    }
    const dial = texts(await call(harness.client, "blender_find_tools", { goal: "engraved brass dial" }));
    expect(dial).toContain('Workflow "Engraved brass dial"');
    const rocks = texts(await call(harness.client, "blender_find_tools", { goal: "rock set" }));
    expect(rocks).toContain('Workflow "Rock set"');
  });

  it("send furniture goals that share words with plants and animals to the woodworking workflow", async () => {
    harness = await headlessHarness();
    const furniture = WORKFLOWS.find((workflow) => workflow.id === "wooden-furniture")!;
    const goals = ["rustic three-legged milking stool with splayed legs", "oak trestle bench with wedged through-tenons", "rush-seat footstool", "pine farmhouse kitchen table with turned legs"];
    for (const goal of goals) {
      const served = texts(await call(harness.client, "blender_find_tools", { goal }));
      expect(served, goal).toContain(`Workflow "${furniture.goal}"`);
    }
  });
});

describe("server instructions", () => {
  it("fit Claude Code's 4,096-character cut with a 200-character workspace path, critical rules first", async () => {
    const folder = scratchDir();
    const workspace = join(folder, "w".repeat(Math.max(1, 200 - folder.length - 1)));
    harness = await headlessHarness({}, { workspace });
    const sent = harness.client.getInstructions() ?? "";
    expect(sent).toBe(serverInstructions(harness.started.workspace.root));
    expect(harness.started.workspace.root.length).toBeGreaterThanOrEqual(200);
    expect(sent.length).toBeLessThanOrEqual(UPFRONT_TEXT_LIMIT);
    const lines = sent.split("\n");
    expect(lines[1]).toContain(harness.started.workspace.root);
    expect(lines[2]).toContain("metres");
    expect(lines[3]).toContain("blender_find_tools");
    expect(lines.at(-1)).toContain("blender_find_tools");
    expect(buildInstructions(harness.started.workspace.root).dropped).toEqual(buildInstructions("/w").dropped);
  });
});

describe("exact-name search boost", () => {
  const mkRoute = (name: string, family: string, summary: string, intents: string[]) => ({
    name,
    family,
    summary,
    intents,
    nearest: [],
    command: name.replace(/^blender_/, ""),
    tool: { name, description: summary, inputSchema: { type: "object" as const, properties: {} } },
  });

  it("promotes exact full, bare, and space-separated tool names ahead of other matches without duplicating", () => {
    const search = new ToolSearch([
      mkRoute("blender_engrave", "mesh", "Engrave text or use engrave_scale for dial tick marks and engrave_scale rings", ["engrave_scale dial ticks", "engrave scale markings", "engrave_scale"]),
      mkRoute("blender_engrave_scale", "mesh", "Place radial graduation ticks", ["tick marks around a bezel"]),
      mkRoute("blender_material_pbr", "materials", "Build a PBR material", ["make a glossy material"]),
      mkRoute("blender_run_python", "python", "Run Python code", ["execute blender python script"]),
    ]);
    for (const q of ["blender_engrave_scale", "engrave_scale", "  Engrave Scale  ", "BLENDER_ENGRAVE_SCALE"]) {
      const hits = search.search(q);
      expect(hits[0]?.name, q).toBe("blender_engrave_scale");
      expect(hits.filter((hit) => hit.name === "blender_engrave_scale"), q).toHaveLength(1);
      if (hits.length > 1) expect(hits[0]!.score, q).toBeGreaterThanOrEqual(hits[1]!.score);
    }
    expect(search.search("engrave_scale", { limit: 1 }).map((hit) => hit.name)).toEqual(["blender_engrave_scale"]);
    expect(search.search("engrave_scale", { families: ["mesh"] })[0]?.name).toBe("blender_engrave_scale");
    expect(search.search("engrave_scale", { families: ["materials"] }).map((hit) => hit.name)).not.toContain("blender_engrave_scale");
    expect(search.search("blender_engrave_scale", { families: ["materials"] }).map((hit) => hit.name)).not.toContain("blender_engrave_scale");
    expect(search.search("blender_run_python")[0]?.name).toBe("blender_run_python");
    expect(search.search("run_python")[0]?.name).toBe("blender_run_python");
    expect(search.search("run python script to engrave dial ticks and make a glossy material")[0]?.name).not.toBe("blender_run_python");
  });
});
