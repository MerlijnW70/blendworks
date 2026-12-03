import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const KERNEL_LIBRARY_VARIABLE = "BLENDWORKS_KERNELS_LIB";

export function kernelLibraryName(platform: NodeJS.Platform = process.platform): string {
  if (platform === "win32") return "blendworks_kernels.dll";
  if (platform === "darwin") return "libblendworks_kernels.dylib";
  return "libblendworks_kernels.so";
}

export function judgeKernel(environment: NodeJS.ProcessEnv = process.env): string | null {
  const given = environment[KERNEL_LIBRARY_VARIABLE]?.trim();
  const path = given !== undefined && given !== "" ? given : fileURLToPath(new URL(`../../kernels/target/release/${kernelLibraryName()}`, import.meta.url));
  return existsSync(path) ? path : null;
}
