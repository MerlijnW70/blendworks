import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

export const KERNEL_LIBRARY_VARIABLE = "BLENDWORKS_KERNELS_LIB";

const SUPPORTED_PLATFORMS = new Set(["win32-x64", "linux-x64", "darwin-arm64", "darwin-x64"]);

export interface JudgeKernelOptions {
  releasePath?: string;
  distRoot?: string;
  platform?: NodeJS.Platform;
  arch?: string;
}

export function kernelLibraryName(platform: NodeJS.Platform = process.platform): string {
  if (platform === "win32") return "blendworks_kernels.dll";
  if (platform === "darwin") return "libblendworks_kernels.dylib";
  return "libblendworks_kernels.so";
}

export function kernelPlatformKey(platform: NodeJS.Platform = process.platform, arch: string = process.arch): string | null {
  const key = `${platform}-${arch}`;
  return SUPPORTED_PLATFORMS.has(key) ? key : null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function bundledKernel(distRoot: string, platformKey: string): string | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(readFileSync(join(distRoot, "manifest.json"), "utf8"));
  } catch {
    return null;
  }
  if (!isRecord(parsed) || !isRecord(parsed.files)) return null;
  const entry = parsed.files[platformKey];
  if (!isRecord(entry) || typeof entry.file !== "string" || typeof entry.sha256 !== "string") return null;
  const platformDir = resolve(distRoot, platformKey);
  const candidate = resolve(platformDir, entry.file);
  if (!candidate.startsWith(`${platformDir}${sep}`)) return null;
  let data: Buffer;
  try {
    data = readFileSync(candidate);
  } catch {
    return null;
  }
  const digest = createHash("sha256").update(data).digest("hex");
  return digest === entry.sha256.toLowerCase() ? candidate : null;
}

export function judgeKernel(environment: NodeJS.ProcessEnv = process.env, options: JudgeKernelOptions = {}): string | null {
  const given = environment[KERNEL_LIBRARY_VARIABLE]?.trim();
  if (given !== undefined && given !== "") return existsSync(given) ? given : null;
  const platform = options.platform ?? process.platform;
  const releasePath = options.releasePath ?? fileURLToPath(new URL(`../../kernels/target/release/${kernelLibraryName(platform)}`, import.meta.url));
  if (existsSync(releasePath)) return releasePath;
  const platformKey = kernelPlatformKey(platform, options.arch ?? process.arch);
  if (platformKey === null) return null;
  const distRoot = options.distRoot ?? fileURLToPath(new URL("../../kernels/dist", import.meta.url));
  return bundledKernel(distRoot, platformKey);
}
