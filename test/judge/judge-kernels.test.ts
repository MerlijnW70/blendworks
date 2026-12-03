import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { judgeKernel, kernelLibraryName, KERNEL_LIBRARY_VARIABLE } from "../../src/judge/judge-kernels.js";

describe("the kernel library the judge's measure pass loads", () => {
  it("names the platform's shared library", () => {
    expect(kernelLibraryName("win32")).toBe("blendworks_kernels.dll");
    expect(kernelLibraryName("darwin")).toBe("libblendworks_kernels.dylib");
    expect(kernelLibraryName("linux")).toBe("libblendworks_kernels.so");
  });

  it("takes a library given in the environment and nothing when that file is missing", () => {
    const folder = mkdtempSync(join(tmpdir(), "judge-kernels-"));
    const library = join(folder, kernelLibraryName());
    writeFileSync(library, "");
    expect(judgeKernel({ [KERNEL_LIBRARY_VARIABLE]: library })).toBe(library);
    expect(judgeKernel({ [KERNEL_LIBRARY_VARIABLE]: join(folder, "missing") })).toBeNull();
  });
});
