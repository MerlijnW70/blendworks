import type { Route } from "./catalog.js";
import { exampleCall } from "./examples.js";
import { SEARCH_TOOL } from "./names.js";
import { DRY_FIELD, EXPECT_FIELD, TIMEOUT_FIELD } from "../tools.js";

export type DetailMode = "auto" | "compact" | "full";
export const DETAIL_MODES: readonly DetailMode[] = ["auto", "compact", "full"];

const GUARD_FIELDS = new Set<string>([TIMEOUT_FIELD, DRY_FIELD, EXPECT_FIELD]);
const MAX_ENUM_SHOWN = 4;

type Schema = Record<string, unknown>;

function isRecord(value: unknown): value is Schema {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function formatParamType(schema: unknown): string {
  if (!isRecord(schema)) return "any";
  const rawEnum = schema["enum"];
  if (Array.isArray(rawEnum) && rawEnum.length > 0 && rawEnum.every((item): item is string => typeof item === "string")) {
    return rawEnum.length <= MAX_ENUM_SHOWN ? rawEnum.join("|") : `${rawEnum.slice(0, MAX_ENUM_SHOWN).join("|")}|...`;
  }
  const kind = schema["type"];
  if (kind === "array") {
    const itemType = isRecord(schema["items"]) && typeof schema["items"]["type"] === "string" ? schema["items"]["type"] : undefined;
    return itemType === undefined ? "array" : `${itemType}[]`;
  }
  if (typeof kind === "string") return kind;
  return "any";
}

export function stripGuardFields(schema: Schema): Schema {
  if (!isRecord(schema["properties"])) return { ...schema };
  const properties: Schema = {};
  for (const [key, value] of Object.entries(schema["properties"])) {
    if (!GUARD_FIELDS.has(key)) properties[key] = value;
  }
  return { ...schema, properties };
}

export function formatArgs(schema: Schema): string {
  if (!isRecord(schema["properties"])) return "(none)";
  const required = new Set(Array.isArray(schema["required"]) ? schema["required"].filter((entry): entry is string => typeof entry === "string") : []);
  const parts: string[] = [];
  for (const [field, propSchema] of Object.entries(schema["properties"])) {
    if (GUARD_FIELDS.has(field)) continue;
    parts.push(`${field}${required.has(field) ? "*" : ""} (${formatParamType(propSchema)})`);
  }
  return parts.length === 0 ? "(none)" : parts.join(", ");
}

export function toolBlock(index: number, route: Route, mode: "compact" | "full"): string {
  const schema = route.tool.inputSchema as Schema;
  const third = mode === "compact" ? `   Args: ${formatArgs(schema)}` : `   Schema: ${JSON.stringify(stripGuardFields(schema))}`;
  return [
    `${index}. ${route.name} (${route.family}): ${route.tool.description ?? ""}`,
    `   Example: ${exampleCall(route.name, schema)}`,
    third,
  ].join("\n");
}

export function detailFooter(mode: "compact" | "full"): string {
  if (mode === "compact") return `For a tool's full schema, call ${SEARCH_TOOL} with names: ["<tool>"] or detail: "full".`;
  return `All tools also accept optional ${TIMEOUT_FIELD} (number), ${DRY_FIELD} (boolean), and ${EXPECT_FIELD} (string).`;
}
