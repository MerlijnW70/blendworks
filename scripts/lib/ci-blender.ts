import { spawnSync } from "node:child_process";
import { appendFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";
import { BLENDER_LINUX, ensureBlenderTarball } from "./judge-image.js";

export const BLENDER_FOLDER = `blender-${BLENDER_LINUX.version}-linux-x64`;

export const OFFICIAL_RELEASES = "https://download.blender.org/release/";

export const BLENDER_MIRRORS = [OFFICIAL_RELEASES, "https://mirror.clarkson.edu/blender/release/", "https://ftp.nluug.nl/pub/graphics/blender/release/"];

export function mirroredFetch(mirrors: string[] = BLENDER_MIRRORS, fetcher: typeof fetch = fetch): typeof fetch {
  return async (input, init) => {
    const url = String(input);
    const failures: string[] = [];
    for (const mirror of mirrors) {
      const target = url.startsWith(OFFICIAL_RELEASES) ? `${mirror}${url.slice(OFFICIAL_RELEASES.length)}` : url;
      try {
        const response = await fetcher(target, { ...init, headers: { "user-agent": "curl/8.5.0" } });
        if (response.ok) return response;
        failures.push(`${target}: HTTP ${response.status}`);
      } catch (error) {
        failures.push(`${target}: ${(error as Error).message}`);
      }
    }
    return new Response(failures.join("\n"), { status: 502 });
  };
}

export function blenderBinary(root: string): string {
  return join(root, BLENDER_FOLDER, "blender");
}

export function extractArguments(tarball: string, root: string): string[] {
  return ["-xJf", tarball, "-C", root, "--no-same-owner"];
}

export async function installBlender(root: string, fetcher: typeof fetch = mirroredFetch()): Promise<string> {
  const binary = blenderBinary(root);
  if (existsSync(binary)) return binary;
  const tarball = await ensureBlenderTarball(join(root, "download"), fetcher);
  const extracted = spawnSync("tar", extractArguments(tarball, root), { stdio: "inherit" });
  if (extracted.status !== 0 || !existsSync(binary)) throw new Error(`could not unpack ${tarball} into ${root}`);
  return binary;
}

export async function ciBlenderMain(argv: string[] = process.argv.slice(2), env: NodeJS.ProcessEnv = process.env): Promise<number> {
  const expected = env["BLENDER_VERSION"];
  if (expected !== undefined && expected !== BLENDER_LINUX.version) {
    console.error(`the workflow pins Blender ${expected} but the kit requires ${BLENDER_LINUX.version}`);
    return 1;
  }
  const root = resolve(argv[0] ?? "blender-install");
  const binary = await installBlender(root);
  const version = spawnSync(binary, ["--background", "--factory-startup", "--version"], { encoding: "utf8" });
  if (version.status !== 0) {
    console.error(`Blender at ${binary} does not start: ${version.stderr}`);
    return 1;
  }
  console.log(version.stdout.split(/\r?\n/)[0]);
  const file = env["GITHUB_ENV"];
  if (file !== undefined && file !== "") appendFileSync(file, `BLENDER=${binary}\n`);
  return 0;
}
