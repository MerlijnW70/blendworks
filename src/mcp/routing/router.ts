import type { CallToolResult, Tool } from "@modelcontextprotocol/sdk/types.js";
import type { Route } from "./catalog.js";
import { exampleCall } from "./examples.js";
import { DETAIL_MODES, type DetailMode, detailFooter, toolBlock } from "./format.js";
import { CALL_TOOL, PYTHON_TOOL, SEARCH_TOOL, toolNameOf } from "./names.js";
import type { ToolSearch } from "./search.js";
import { GOAL_LIST, type Workflow } from "./workflows.js";

export type { DetailMode } from "./format.js";

export const DEFAULT_LIMIT = 5;
export const MAX_LIMIT = 10;
const BUILT_IN_LIMIT = 3;
const OUTSIDE_LIMIT = 2;
const SUGGEST_LIMIT = 3;
const MAX_TEXT = 300;
const MAX_NAME = 128;

export interface FindArgs {
  query?: string;
  goal?: string;
  names?: string[];
  families?: string[];
  limit: number;
  detail?: DetailMode;
}

export interface Found {
  result: CallToolResult;
  names: string[];
}

export function routerTools(families: string[]): Tool[] {
  return [
    {
      name: SEARCH_TOOL,
      description: `Find the Blender tools for a task when the one you need is not listed: query by intent ("round the edges", "cut text into a ring") returns matching tools (compact args for 2+, full schema for 1); names (["bevel"]) looks up exact tools with their schemas; goal ("engraved brass dial", "rock set") returns a workflow's tool sequence and notes, and goal "${GOAL_LIST}" names every workflow. Then call a tool by name, or through ${CALL_TOOL}.`,
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: {
          query: { type: "string", description: "What you want to do, in plain words.", minLength: 1, maxLength: MAX_TEXT },
          goal: { type: "string", description: `The asset or result you are building, for a whole workflow; "${GOAL_LIST}" names every workflow.`, minLength: 1, maxLength: MAX_TEXT },
          names: { type: "array", description: "Exact tool names to look up (with or without blender_ prefix).", items: { type: "string", minLength: 1, maxLength: MAX_NAME }, minItems: 1, maxItems: MAX_LIMIT },
          families: { type: "array", description: "Only search these tool families.", items: { type: "string", enum: families }, minItems: 1, maxItems: families.length },
          limit: { type: "integer", description: "Number of tools to return.", minimum: 1, maximum: MAX_LIMIT, default: DEFAULT_LIMIT },
          detail: { type: "string", enum: [...DETAIL_MODES], default: "auto", description: "Schema detail: auto (full for 1 tool, compact for 2+), compact, or full." },
        },
      },
      annotations: { title: "Find Blender tools", readOnlyHint: true, idempotentHint: true, destructiveHint: false, openWorldHint: false },
    },
    {
      name: CALL_TOOL,
      description: `Call a Blendworks tool that your client does not list, by name, with its arguments as an object. Find the tool and its schema with ${SEARCH_TOOL} first; arguments that do not match the schema are refused with the schema.`,
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["tool"],
        properties: {
          tool: { type: "string", description: "The tool's name, such as blender_bevel.", minLength: 1, maxLength: 128 },
          arguments: { type: "object", description: "The tool's arguments, as its schema describes them." },
        },
      },
      annotations: { title: "Call a Blendworks tool", readOnlyHint: false, destructiveHint: true, idempotentHint: false, openWorldHint: false },
    },
  ];
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() !== "" ? value.trim().slice(0, MAX_TEXT) : undefined;
}

function readNames(value: unknown): string[] | string | undefined {
  if (value === undefined) return undefined;
  if (!Array.isArray(value) || value.length < 1 || value.length > MAX_LIMIT) return `names must be a list of 1 to ${MAX_LIMIT} non-empty tool names`;
  const cleaned: string[] = [];
  for (const item of value) {
    if (typeof item !== "string") return `names must be a list of 1 to ${MAX_LIMIT} non-empty tool names`;
    const trimmed = item.trim();
    if (trimmed === "" || trimmed.length > MAX_NAME) return `names must be a list of 1 to ${MAX_LIMIT} non-empty tool names`;
    cleaned.push(trimmed);
  }
  return cleaned;
}

export function readFindArgs(args: Record<string, unknown>, known: Set<string>): FindArgs | string {
  const unknown = Object.keys(args).filter((key) => !["query", "goal", "names", "families", "limit", "detail"].includes(key));
  if (unknown.length > 0) return `unknown fields ${unknown.join(", ")}`;
  const query = text(args["query"]);
  const goal = text(args["goal"]);
  const names = readNames(args["names"]);
  if (typeof names === "string") return names;
  if (query === undefined && goal === undefined && names === undefined) return "give a query, a goal, or names";
  if (args["families"] !== undefined && (!Array.isArray(args["families"]) || args["families"].some((family) => typeof family !== "string"))) {
    return "families must be a list of family names";
  }
  const families = args["families"] as string[] | undefined;
  const strange = (families ?? []).filter((family) => !known.has(family));
  if (strange.length > 0) return `unknown families ${strange.join(", ")}; the families are ${[...known].sort().join(", ")}`;
  const rawLimit = args["limit"] ?? DEFAULT_LIMIT;
  if (typeof rawLimit !== "number" || !Number.isInteger(rawLimit) || rawLimit < 1 || rawLimit > MAX_LIMIT) return `limit must be a whole number from 1 to ${MAX_LIMIT}`;
  const rawDetail = args["detail"] ?? "auto";
  if (typeof rawDetail !== "string" || !(DETAIL_MODES as readonly string[]).includes(rawDetail)) {
    return `detail must be one of ${DETAIL_MODES.join(", ")}`;
  }
  return {
    ...(query === undefined ? {} : { query }),
    ...(goal === undefined ? {} : { goal }),
    ...(names === undefined ? {} : { names }),
    ...(families === undefined ? {} : { families }),
    limit: rawLimit,
    detail: rawDetail as DetailMode,
  };
}

function workflowBlock(workflow: Workflow, routes: Map<string, Route>): string {
  const steps = workflow.steps.map((name, index) => {
    const route = routes.get(name);
    if (route === undefined) return `${index + 1}. ${name}: not offered by this Blender`;
    return `${index + 1}. ${name}: ${route.summary} Example: ${exampleCall(name, route.tool.inputSchema as Record<string, unknown>)}`;
  });
  return [`Workflow "${workflow.goal}": ${workflow.steps.join(" > ")}.`, workflow.note, ...steps].join("\n");
}

export function isGoalList(goal: string | undefined): boolean {
  return goal !== undefined && goal.trim().toLowerCase() === GOAL_LIST;
}

export function goalList(workflows: Workflow[]): string {
  const lines = workflows.map((workflow) => `- ${workflow.goal}: ${workflow.examples.join("; ")}.`);
  return ["Every workflow goal, with examples. Pass one as goal to get its tool sequence and notes:", ...lines].join("\n");
}

function resolveRequested(requested: string[], routes: Map<string, Route>): { found: Route[]; unknown: string[] } {
  const seen = new Set<string>();
  const found: Route[] = [];
  const unknown: string[] = [];
  for (const entry of requested) {
    const name = toolNameOf(entry);
    if (seen.has(name)) continue;
    seen.add(name);
    const route = routes.get(name);
    if (route === undefined) unknown.push(name);
    else found.push(route);
  }
  return { found, unknown };
}

export function find(search: ToolSearch, args: FindArgs): Found {
  const routes = new Map(search.routes.map((route) => [route.name, route]));
  const sections: string[] = [];
  const names: string[] = [];
  let workflowMatched = false;
  if (isGoalList(args.goal)) sections.push(goalList(search.workflows));
  else if (args.goal !== undefined) {
    const matched = search.goal(args.goal);
    if (matched === undefined) sections.push(`No workflow matches the goal "${args.goal}".`);
    else {
      workflowMatched = true;
      sections.push(workflowBlock(matched.workflow, routes));
      names.push(...matched.workflow.steps.filter((name) => routes.has(name)));
    }
  }
  const exact = args.names === undefined ? { found: [] as Route[], unknown: [] as string[] } : resolveRequested(args.names, routes);
  const query = args.query ?? (args.goal !== undefined && !isGoalList(args.goal) && !workflowMatched ? args.goal : undefined);
  const matches = query === undefined ? [] : search.search(query, { limit: args.limit, ...(args.families === undefined ? {} : { families: args.families }) });
  const outside = query !== undefined && args.families !== undefined
    ? search.search(query).filter((match) => !new Set(args.families).has(routes.get(match.name)!.family) && match.score >= (matches.at(-1)?.score ?? 0)).slice(0, OUTSIDE_LIMIT)
    : [];
  const builtIn = query !== undefined && matches.some((match) => match.name === PYTHON_TOOL)
    ? search.search(query).filter((match) => match.name !== PYTHON_TOOL && !new Set(matches.map((item) => item.name)).has(match.name)).slice(0, BUILT_IN_LIMIT)
    : [];
  const shownCount = exact.found.length + matches.length + outside.length + builtIn.length;
  const requestedDetail = args.detail ?? "auto";
  const mode: "compact" | "full" = requestedDetail === "auto" ? (shownCount === 1 ? "full" : "compact") : requestedDetail;
  if (exact.found.length > 0) {
    sections.push(exact.found.map((route, index) => toolBlock(index + 1, route, mode)).join("\n"));
    names.push(...exact.found.map((route) => route.name));
  }
  if (exact.unknown.length > 0) {
    const lines = exact.unknown.map((name) => {
      const suggestions = search.search(name, { limit: SUGGEST_LIMIT }).map((match) => match.name);
      return suggestions.length > 0 ? `Unknown tool ${name}. Similar: ${suggestions.join(", ")}.` : `Unknown tool ${name}.`;
    });
    sections.push(lines.join("\n"));
  }
  if (query !== undefined) {
    if (matches.length === 0) sections.push(`No tool matches "${query}". Try other words, or a goal.`);
    else {
      sections.push(`Tools for "${query}", best first:\n${matches.map((match, index) => toolBlock(index + 1, routes.get(match.name)!, mode)).join("\n")}`);
      names.push(...matches.map((match) => match.name));
    }
    if (outside.length > 0) {
      sections.push(`Better matches outside ${args.families!.join(", ")}:\n${outside.map((match, index) => toolBlock(index + 1, routes.get(match.name)!, mode)).join("\n")}`);
      names.push(...outside.map((match) => match.name));
    }
    if (builtIn.length > 0) {
      sections.push(`${PYTHON_TOOL} is the last resort. Built-in tools that may do this without code:\n${builtIn.map((match, index) => toolBlock(index + 1, routes.get(match.name)!, mode)).join("\n")}`);
      names.push(...builtIn.map((match) => match.name));
    }
  }
  if (shownCount > 0) sections.push(detailFooter(mode));
  sections.push(`Call a tool by its name if your client lists it, or through ${CALL_TOOL} {"tool": "<name>", "arguments": {...}}.`);
  return { result: { content: [{ type: "text", text: sections.join("\n\n") }] }, names: [...new Set(names)] };
}
