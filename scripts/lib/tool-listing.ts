import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { startBenchServer } from "../../bench/tool-selection/server.js";
import { type StartHeadless } from "../../src/mcp/start.js";
import { repoRoot } from "./paths.js";

export const SNAPSHOT_PATH = "test/fixtures/tool-listing.json";
export const UPDATE_COMMAND = "npx tsx scripts/tool-snapshot.mjs --update";

export type ListedTool = { name: string; description: string; inputSchema: unknown };

export function readSnapshot(root: string = repoRoot): ListedTool[] {
  return JSON.parse(readFileSync(join(root, SNAPSHOT_PATH), "utf8")) as ListedTool[];
}

export function serialise(tools: ListedTool[]): string {
  return `${JSON.stringify(tools, null, 1)}\n`;
}

export async function liveListing(startHeadless: StartHeadless): Promise<ListedTool[]> {
  const server = await startBenchServer(startHeadless);
  try {
    const client = await server.connect("tool-listing", { toolsets: { kind: "all" } });
    try {
      const { tools } = await client.listing();
      return tools.map((tool) => ({ name: tool.name, description: tool.description ?? "", inputSchema: tool.inputSchema })).sort((a, b) => a.name.localeCompare(b.name));
    } finally {
      await client.close();
    }
  } finally {
    await server.close();
  }
}

export function differences(snapshot: ListedTool[], listed: ListedTool[]): string[] {
  const before = new Map(snapshot.map((tool) => [tool.name, tool] as const));
  const after = new Map(listed.map((tool) => [tool.name, tool] as const));
  const found: string[] = [];
  for (const name of after.keys()) if (!before.has(name)) found.push(`${name}: listed now, not in the snapshot`);
  for (const [name, tool] of before) {
    const now = after.get(name);
    if (now === undefined) found.push(`${name}: in the snapshot, no longer listed`);
    else if (now.description !== tool.description) found.push(`${name}: the description changed`);
    else if (JSON.stringify(now.inputSchema) !== JSON.stringify(tool.inputSchema)) found.push(`${name}: the input schema changed`);
  }
  return found;
}

export type Declared = { name: string; description: string | undefined; internal: boolean };

const DECORATOR = /^@command\(\s*"([a-z0-9_]+)",\s*("(?:[^"\\\n]|\\.)*")?([\s\S]*?)\n(?:async )?def /gm;

export function declaredCommands(root: string = repoRoot): Declared[] {
  const folder = join(root, "bridge", "blendworks_bridge");
  const files = [folder, join(folder, "commands")].flatMap((directory) => readdirSync(directory).filter((name) => name.endsWith(".py")).map((name) => join(directory, name)));
  return files.flatMap((file) =>
    [...readFileSync(file, "utf8").replace(/\r\n/g, "\n").matchAll(DECORATOR)].map((match) => ({
      name: match[1] ?? "",
      description: match[2] === undefined ? undefined : (JSON.parse(match[2]) as string),
      internal: /\binternal=True\b/.test(match[3] ?? ""),
    })),
  );
}

export function sourceProblems(snapshot: ListedTool[], declared: Declared[]): string[] {
  const listed = new Map(snapshot.map((tool) => [tool.name, tool] as const));
  const problems: string[] = [];
  for (const command of declared) {
    const tool = listed.get(`blender_${command.name}`);
    if (command.internal) {
      if (tool !== undefined) problems.push(`${command.name}: internal, yet in the snapshot`);
    } else if (tool === undefined) problems.push(`${command.name}: declared, not in the snapshot`);
    else if (command.description !== undefined && !tool.description.includes(command.description)) problems.push(`${command.name}: the declared description is not the snapshot's`);
  }
  const names = new Set(declared.map((command) => `blender_${command.name}`));
  for (const tool of snapshot) if (tool.name.startsWith("blender_") && !names.has(tool.name) && !EXTRA_TOOLS.includes(tool.name)) problems.push(`${tool.name}: in the snapshot, declared by no command`);
  return problems;
}

export const EXTRA_TOOLS = ["blender_find_tools"];
