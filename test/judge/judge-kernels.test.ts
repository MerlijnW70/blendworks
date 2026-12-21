import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { judgeKernel, kernelLibraryName, kernelPlatformKey, KERNEL_LIBRARY_VARIABLE } from "../../src/judge/judge-kernels.js";

function sha256(content: string): string {
  return createHash("sha256").update(content).digest("hex");
}

function makeFixture(platformKey = "linux-x64", file = "libblendworks_kernels.so", content = "native-binary") {
  const folder = mkdtempSync(join(tmpdir(), "judge-kernels-"));
  const distRoot = join(folder, "dist");
  const platformDir = join(distRoot, platformKey);
  mkdirSync(platformDir, { recursive: true });
  const bundledPath = join(platformDir, file);
  writeFileSync(bundledPath, content);
  const digest = sha256(content);
  writeFileSync(join(distRoot, "manifest.json"), JSON.stringify({ files: { [platformKey]: { file, sha256: digest } } }));
  const releasePath = join(folder, "release", file);
  return { folder, distRoot, bundledPath, releasePath, digest };
}

describe("the kernel library the judge's measure pass loads", () => {
  it("names the platform's shared library", () => {
    expect(kernelLibraryName("win32")).toBe("blendworks_kernels.dll");
    expect(kernelLibraryName("darwin")).toBe("libblendworks_kernels.dylib");
    expect(kernelLibraryName("linux")).toBe("libblendworks_kernels.so");
  });

  it("maps supported platform and arch pairs and rejects others", () => {
    expect(kernelPlatformKey("win32", "x64")).toBe("win32-x64");
    expect(kernelPlatformKey("linux", "x64")).toBe("linux-x64");
    expect(kernelPlatformKey("darwin", "arm64")).toBe("darwin-arm64");
    expect(kernelPlatformKey("darwin", "x64")).toBe("darwin-x64");
    expect(kernelPlatformKey("win32", "arm64")).toBeNull();
    expect(kernelPlatformKey("linux", "arm64")).toBeNull();
    expect(kernelPlatformKey("freebsd", "x64")).toBeNull();
  });

  it("takes an explicit env library with highest priority and does not fall back when missing", () => {
    const { folder, distRoot, releasePath } = makeFixture();
    mkdirSync(join(folder, "release"), { recursive: true });
    writeFileSync(releasePath, "dev-build");
    const envLib = join(folder, "env-kernel.so");
    writeFileSync(envLib, "env-build");
    const opts = { releasePath, distRoot, platform: "linux" as const, arch: "x64" };
    expect(judgeKernel({ [KERNEL_LIBRARY_VARIABLE]: `  ${envLib}  ` }, opts)).toBe(envLib);
    expect(judgeKernel({ [KERNEL_LIBRARY_VARIABLE]: join(folder, "missing") }, opts)).toBeNull();
  });

  it("treats whitespace-only env as unset and prefers developer release over bundled dist", () => {
    const { folder, distRoot, bundledPath, releasePath } = makeFixture();
    const opts = { releasePath, distRoot, platform: "linux" as const, arch: "x64" };
    expect(judgeKernel({ [KERNEL_LIBRARY_VARIABLE]: "   " }, opts)).toBe(bundledPath);
    mkdirSync(join(folder, "release"), { recursive: true });
    writeFileSync(releasePath, "dev-build");
    expect(judgeKernel({ [KERNEL_LIBRARY_VARIABLE]: "   " }, opts)).toBe(releasePath);
  });

  it("loads a bundled library when its sha256 matches case-insensitively", () => {
    const { distRoot, bundledPath, releasePath, digest } = makeFixture("darwin-arm64", "libblendworks_kernels.dylib", "macos-arm64");
    writeFileSync(
      join(distRoot, "manifest.json"),
      JSON.stringify({ files: { "darwin-arm64": { file: "libblendworks_kernels.dylib", sha256: digest.toUpperCase() } } }),
    );
    expect(judgeKernel({}, { releasePath, distRoot, platform: "darwin", arch: "arm64" })).toBe(bundledPath);
  });

  it("refuses bundled libraries on sha256 mismatch, missing binary, or path traversal", () => {
    const { distRoot, releasePath } = makeFixture("win32-x64", "blendworks_kernels.dll", "win-bin");
    const opts = { releasePath, distRoot, platform: "win32" as const, arch: "x64" };
    writeFileSync(
      join(distRoot, "manifest.json"),
      JSON.stringify({ files: { "win32-x64": { file: "blendworks_kernels.dll", sha256: "0".repeat(64) } } }),
    );
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(
      join(distRoot, "manifest.json"),
      JSON.stringify({ files: { "win32-x64": { file: "missing.dll", sha256: sha256("x") } } }),
    );
    expect(judgeKernel({}, opts)).toBeNull();

    const outside = join(distRoot, "outside.dll");
    writeFileSync(outside, "escaped");
    writeFileSync(
      join(distRoot, "manifest.json"),
      JSON.stringify({ files: { "win32-x64": { file: "../outside.dll", sha256: sha256("escaped") } } }),
    );
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(
      join(distRoot, "manifest.json"),
      JSON.stringify({ files: { "win32-x64": { file: outside, sha256: sha256("escaped") } } }),
    );
    expect(judgeKernel({}, opts)).toBeNull();
  });

  it("returns null for missing or malformed manifests, invalid entries, or unsupported platforms", () => {
    const { folder, distRoot, releasePath } = makeFixture();
    const opts = { releasePath, distRoot, platform: "linux" as const, arch: "x64" };
    expect(judgeKernel({}, { releasePath, distRoot, platform: "win32", arch: "arm64" })).toBeNull();
    expect(judgeKernel({}, { releasePath, distRoot: join(folder, "no-dist"), platform: "linux", arch: "x64" })).toBeNull();

    writeFileSync(join(distRoot, "manifest.json"), "{bad-json");
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(join(distRoot, "manifest.json"), "null");
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(join(distRoot, "manifest.json"), JSON.stringify({ other: {} }));
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(join(distRoot, "manifest.json"), JSON.stringify({ files: {} }));
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(join(distRoot, "manifest.json"), JSON.stringify({ files: { "linux-x64": { file: 123, sha256: "abc" } } }));
    expect(judgeKernel({}, opts)).toBeNull();

    writeFileSync(join(distRoot, "manifest.json"), JSON.stringify({ files: { "linux-x64": { file: "libblendworks_kernels.so", sha256: 123 } } }));
    expect(judgeKernel({}, opts)).toBeNull();
  });
});
