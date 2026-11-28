import { accessSync, constants, mkdirSync, writeFileSync, existsSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
export const CACHE_VARIABLE = "BLENDWORKS_CACHE";
export const CACHE_MARKER = ".blendworks-cache";

export function cacheRoot(env: NodeJS.ProcessEnv = process.env): string {
  const requested = env[CACHE_VARIABLE];
  return requested === undefined || requested === "" ? join(repoRoot, ".cache") : resolve(requested);
}

export function ensureCacheRoot(root: string = cacheRoot()): string {
  mkdirSync(root, { recursive: true });
  const marker = join(root, CACHE_MARKER);
  if (!existsSync(marker)) writeFileSync(marker, "Blendworks cache; npm run clean removes this folder.\n");
  return root;
}

export const SLOTS_VARIABLE = "BLENDWORKS_SLOTS_DIR";

export function machineSlotsDirectory(env: NodeJS.ProcessEnv = process.env, platform: NodeJS.Platform = process.platform, home: string = homedir()): string {
  const requested = env[SLOTS_VARIABLE];
  if (requested !== undefined && requested.trim() !== "") return resolve(requested);
  if (platform === "win32") {
    const local = env.LOCALAPPDATA;
    return local !== undefined && local !== "" ? join(local, "blendworks", "slots") : join(home, "AppData", "Local", "blendworks", "slots");
  }
  if (platform === "darwin") return join(home, "Library", "Caches", "blendworks", "slots");
  const cache = env.XDG_CACHE_HOME;
  return cache !== undefined && cache.startsWith("/") ? join(cache, "blendworks", "slots") : join(home, ".cache", "blendworks", "slots");
}

export function fallbackSlotsDirectory(): string {
  return join(tmpdir(), "blendworks", "slots");
}

function writableFolder(path: string): string {
  mkdirSync(path, { recursive: true });
  accessSync(path, constants.W_OK);
  return path;
}

export function ensureMachineSlotsDirectory(env: NodeJS.ProcessEnv = process.env): string {
  const primary = machineSlotsDirectory(env);
  try {
    return writableFolder(primary);
  } catch (error) {
    const requested = env[SLOTS_VARIABLE];
    if (requested !== undefined && requested.trim() !== "") throw error;
    return writableFolder(fallbackSlotsDirectory());
  }
}
