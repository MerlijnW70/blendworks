import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type { BridgeAccess } from "./apply.js";
import type { Library } from "./index.js";

interface ScanEntry {
  id: string;
}

interface Registry {
  resolution: string;
  species: Record<string, ScanEntry>;
  bark: Record<string, ScanEntry>;
  radial: Record<string, ScanEntry>;
}

const REGISTRY_PATH = fileURLToPath(new URL("../../../bridge/blendworks_bridge/packs/materials/timber_scans.json", import.meta.url));
const MAPS = ["Diffuse", "Rough", "Displacement"];
const FETCH_WAIT_MS = 60_000;
export const SCAN_COMMANDS: ReadonlySet<string> = new Set(["wood_stock", "wood_finish", "wood_recipe", "prop_family", "material_procedural"]);

function waitFor(milliseconds: number): () => Promise<void> {
  return () => new Promise<void>((resolve) => { setTimeout(resolve, milliseconds).unref(); });
}

function registry(): Registry {
  return JSON.parse(readFileSync(REGISTRY_PATH, "utf8")) as Registry;
}

export function wantedScans(command: string, args: Record<string, unknown>): string[] {
  const known = registry();
  const bark = Object.values(known.bark).map((entry) => entry.id);
  if (command === "wood_stock") {
    const species = typeof args["species"] === "string" ? args["species"] : "oak";
    const own = [known.species[species], known.radial[species]].filter((entry): entry is ScanEntry => entry !== undefined).map((entry) => entry.id);
    return [...new Set([...own, ...bark])];
  }
  if (command === "material_procedural") {
    const timber = args["timber"];
    if (typeof timber !== "object" || timber === null) return [];
    const species = String((timber as Record<string, unknown>)["species"] ?? "oak");
    return [known.species[species], known.radial[species]].filter((entry): entry is ScanEntry => entry !== undefined).map((entry) => entry.id);
  }
  return [...new Set([...Object.values(known.species), ...Object.values(known.radial)].map((entry) => entry.id).concat(bark))];
}

export class WoodScans {
  private readonly tried = new Map<string, Promise<void>>();

  constructor(private readonly library: Pick<Library, "call">, private readonly giveUp: () => Promise<void> = waitFor(FETCH_WAIT_MS)) {}

  async ensure(command: string, args: Record<string, unknown>, bridge: BridgeAccess, signal?: AbortSignal): Promise<void> {
    if (!SCAN_COMMANDS.has(command)) return;
    const resolution = registry().resolution;
    const fetched = Promise.all(wantedScans(command, args).map((id) => this.fetchOnce(id, resolution, bridge, signal)));
    await Promise.race([fetched, this.giveUp()]);
  }

  private fetchOnce(id: string, resolution: string, bridge: BridgeAccess, signal?: AbortSignal): Promise<void> {
    let pending = this.tried.get(id);
    if (pending === undefined) {
      pending = this.library.call("library_download", { id, resolution, maps: MAPS }, bridge, signal).then(() => undefined, () => undefined);
      this.tried.set(id, pending);
    }
    return pending;
  }
}
