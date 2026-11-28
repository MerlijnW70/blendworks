import { describe, expect, it } from "vitest";
import { BOX, DIGESTED, JOB_DEFAULTS, sandboxDockerArgs } from "../../scripts/lib/sandbox.js";

const IMAGE = `blendworks-judge@sha256:${"ab".repeat(32)}`;

function valueAfter(args: string[], flag: string): string | undefined {
  const at = args.indexOf(flag);
  return at === -1 ? undefined : args[at + 1];
}

describe("the judge container's docker arguments", () => {
  it("refuses an image that is not named by its digest", () => {
    for (const image of ["blendworks-judge:latest", "blendworks-judge", `blendworks-judge@sha256:${"ab".repeat(31)}`]) {
      expect(() => sandboxDockerArgs({ image, run: JOB_DEFAULTS.asset.run, work: "/w", spec: "/s", artifact: "/judge/work/a", artifactSha256: "0".repeat(64), ...BOX })).toThrow(/digest/);
    }
    expect(IMAGE).toMatch(DIGESTED);
  });

  it("gives the container only the artifact and spec copies, read-only, a sized /tmp", () => {
    const args = sandboxDockerArgs({ image: IMAGE, run: "blendworks-judge asset", work: "/tmp/copy/work", spec: "/tmp/copy/spec", artifact: "/judge/work/crate.glb", artifactSha256: "0".repeat(64), ...BOX });
    const mounts = args.flatMap((arg, index) => (args[index - 1] === "--mount" ? [arg] : []));
    expect(mounts).toEqual(["type=bind,source=/tmp/copy/work,target=/judge/work,readonly", "type=bind,source=/tmp/copy/spec,target=/judge/spec,readonly"]);
    expect(args.join(" ")).not.toContain("keys");
    expect(args).not.toContain("-v");
    expect(args).not.toContain("--volume");
    expect(args).not.toContain("--gpus");
    for (const [flag, value] of [["--network", "none"], ["--user", "65534:65534"], ["--cap-drop", "ALL"], ["--security-opt", "no-new-privileges"], ["--memory", "8g"], ["--memory-swap", "8g"], ["--cpus", "4"], ["--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=6g"], ["--ipc", "private"], ["--cgroupns", "private"], ["--log-driver", "none"], ["--entrypoint", "/bin/sh"]]) {
      expect(valueAfter(args, flag!), flag).toBe(value);
    }
    expect(args).toContain("--read-only");
    expect(args.filter((arg, index) => args[index - 1] === "--ulimit")).toEqual(["nofile=1024:1024", "core=0"]);
    expect(args.slice(-3)).toEqual([IMAGE, "-c", "blendworks-judge asset"]);
  });
});
