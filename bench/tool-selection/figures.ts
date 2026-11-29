import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import { buildInstructions, WORKSPACE_RESERVE } from "../../src/mcp/instructions.js";
import { CALL_TOOL, SEARCH_TOOL } from "../../src/mcp/routing/names.js";
import type { Intent } from "./intents.js";
import { estimateTokens, listingBytes } from "./metrics.js";

export interface Figure {
  label: string;
  value: string;
}

export interface Listings {
  all: Tool[];
  core: Tool[];
  intents: Intent[];
}

export function grouped(value: number): string {
  return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

function aboutThousands(value: number): string {
  return `about ${grouped(Math.round(value / 1000) * 1000)}`;
}

export function benchFigures({ all, core, intents }: Listings): Figure[] {
  const routers = new Set([SEARCH_TOOL, CALL_TOOL]);
  const tools = all.filter((tool) => !routers.has(tool.name));
  const coreTools = core.filter((tool) => !routers.has(tool.name));
  const instructions = buildInstructions(`/${"w".repeat(WORKSPACE_RESERVE - 1)}`);
  return [
    { label: "Tools (bridge commands and library tools)", value: grouped(tools.length) },
    { label: "Tools in the default core listing", value: grouped(coreTools.length) },
    { label: "Full listing, tokens", value: aboutThousands(estimateTokens(listingBytes(all))) },
    { label: "Default listing, tokens", value: aboutThousands(estimateTokens(listingBytes(core))) },
    { label: "Benchmark intents", value: grouped(intents.length) },
    { label: "Held-out intents", value: grouped(intents.filter((intent) => intent.split === "heldout").length) },
    { label: "Instructions with a 200-character workspace path, characters", value: grouped(instructions.text.length) },
    { label: "Tier 0 of the instructions, characters", value: grouped(instructions.tier0) },
    { label: "Tier 1 lines dropped for the budget", value: instructions.dropped.length === 0 ? "none" : instructions.dropped.join(", ") },
    { label: "Longest tool description, characters", value: grouped(Math.max(...all.map((tool) => (tool.description ?? "").length))) },
  ];
}

export function numbersTable(figures: Figure[]): string {
  return ["| Figure | Value |", "|---|---|", ...figures.map((figure) => `| ${figure.label} | ${figure.value} |`)].join("\n");
}
