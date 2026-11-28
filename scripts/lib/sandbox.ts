import { posix } from "node:path";

export const SANDBOX_ROOT = "/judge";
export const SANDBOX_PIDS = 256;
export const SANDBOX_NOFILE = 1024;
export const SANDBOX_USER = "65534:65534";
export const DIGESTED = /^[a-z0-9][a-z0-9._/:-]*@sha256:[0-9a-f]{64}$/;
export const RETRY_EXIT = 75;

export type JobKind = "asset" | "code";

export type Box = { memory: string; cpus: string; tmp: string };

export const BOX: Box = { memory: "8g", cpus: "4", tmp: "6g" };

export const JOB_DEFAULTS: Record<JobKind, { run: string; timeout: number }> = {
  asset: { run: "blendworks-judge asset", timeout: 3600 },
  code: { run: "blendworks-judge patch", timeout: 3600 },
};

function digested(image: string): string {
  if (!DIGESTED.test(image)) throw new Error(`the image must be named by its digest as <name>@sha256:<64 hex>, not ${image}`);
  return image;
}

export type DryRun = { image: string; run: string; work: string; spec: string; artifact: string; artifactSha256: string; memory: string; cpus: string; tmp: string; name?: string; check?: string };

export function sandboxDockerArgs(dry: DryRun): string[] {
  const mounts: [string, string][] = [
    [dry.work, "work"],
    [dry.spec, "spec"],
    ...(dry.check === undefined ? [] : [[dry.check, "check"] as [string, string]]),
  ];
  return [
    "run",
    ...(dry.name === undefined ? [] : ["--name", dry.name]),
    "--network",
    "none",
    "--read-only",
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--ipc",
    "private",
    "--cgroupns",
    "private",
    "--log-driver",
    "none",
    "--user",
    SANDBOX_USER,
    "--pids-limit",
    String(SANDBOX_PIDS),
    "--memory",
    dry.memory,
    "--memory-swap",
    dry.memory,
    "--cpus",
    dry.cpus,
    "--ulimit",
    `nofile=${SANDBOX_NOFILE}:${SANDBOX_NOFILE}`,
    "--ulimit",
    "core=0",
    "--tmpfs",
    `/tmp:rw,exec,nosuid,nodev,size=${dry.tmp}`,
    ...mounts.flatMap(([source, target]) => ["--mount", `type=bind,source=${source},target=${posix.join(SANDBOX_ROOT, target)},readonly`]),
    "--workdir",
    SANDBOX_ROOT,
    "--env",
    "HOME=/tmp",
    "--env",
    `SPEC_PATH=${posix.join(SANDBOX_ROOT, "spec", "SPEC.md")}`,
    "--env",
    `ARTIFACT_PATH=${dry.artifact}`,
    "--env",
    `ARTIFACT_SHA256=${dry.artifactSha256}`,
    "--entrypoint",
    "/bin/sh",
    digested(dry.image),
    "-c",
    dry.run,
  ];
}
