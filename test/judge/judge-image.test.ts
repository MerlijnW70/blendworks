import { mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { BLENDER_LINUX, buildArguments, contextFiles, DOCKERFILE, digestFrom, ensureBlenderTarball, ImageError, stampContext } from "../../scripts/lib/judge-image.js";
import { freshDir } from "./helpers.js";

describe("the judge image build", () => {
  it("pins the base image by digest, checks Blender's published sha256, and runs CPU-only as a non-root user", () => {
    const dockerfile = readFileSync(DOCKERFILE, "utf8");
    expect(dockerfile).toMatch(/^ARG NODE_IMAGE=node:[^@\s]+@sha256:[0-9a-f]{64}$/m);
    expect(dockerfile).toContain(`ARG BLENDER_SHA256=${BLENDER_LINUX.sha256}`);
    expect(dockerfile).toContain('echo "${BLENDER_SHA256}  /tmp/blender.tar.xz" | sha256sum -c -');
    expect(dockerfile).toMatch(/^USER 65534:65534$/m);
    expect(dockerfile).not.toMatch(/^VOLUME/m);
    expect(dockerfile).toContain("BLENDWORKS_SCRATCH=/tmp/blendworks");
    expect(dockerfile).toContain("BLENDWORKS_DEVICE=cpu");
    expect(dockerfile).toContain("npm ci");
    expect(dockerfile).not.toMatch(/npm install\b/);
    expect(dockerfile).not.toMatch(/--gpus|nvidia/i);
  });

  it("builds without provenance, with the commit's time for every file, and reads the digest docker reports", () => {
    const args = buildArguments({ context: "ctx", blenderFolder: "blender", sha: "a".repeat(40), epoch: "1793168917", tag: "blendworks-judge:aaaaaaaaaaaa", metadata: "meta.json", noCache: true, extraCa: "ca.pem" });
    expect(args).toEqual(expect.arrayContaining(["--provenance=false", "--sbom=false", "--no-cache", "SOURCE_DATE_EPOCH=1793168917", "blender-download=blender", "type=image,name=blendworks-judge:aaaaaaaaaaaa,rewrite-timestamp=true", "id=extra-ca,src=ca.pem"]));
    const folder = freshDir("judge-image");
    writeFileSync(join(folder, "meta.json"), JSON.stringify({ "containerimage.digest": `sha256:${"cd".repeat(32)}` }));
    expect(digestFrom(join(folder, "meta.json"))).toBe(`sha256:${"cd".repeat(32)}`);
    writeFileSync(join(folder, "bad.json"), JSON.stringify({ "containerimage.digest": "latest" }));
    expect(() => digestFrom(join(folder, "bad.json"))).toThrow(ImageError);
  });

  it("refuses a Blender download whose sha256 is not the one blender.org publishes", async () => {
    const folder = freshDir("judge-image", "blender");
    const forged = (async () => new Response("not blender")) as unknown as typeof fetch;
    await expect(ensureBlenderTarball(folder, forged)).rejects.toThrow(/sha256/);
    expect(() => readFileSync(join(folder, BLENDER_LINUX.file))).toThrow();
  });

  it("stamps every file of the build context with the commit's time, so the checkout's own file times never reach the image", () => {
    const context = freshDir("judge-image", "context");
    mkdirSync(join(context, "entry", "judge"), { recursive: true });
    writeFileSync(join(context, "blendworks-judge"), "#!/bin/sh\n");
    writeFileSync(join(context, "entry", "judge", "entry.js"), "export {};\n");
    stampContext(context, 1793168917);
    for (const file of contextFiles(context)) expect(statSync(join(context, file)).mtimeMs, file).toBe(1793168917000);
    expect(statSync(join(context, "entry")).mtimeMs).toBe(1793168917000);
  });
});
