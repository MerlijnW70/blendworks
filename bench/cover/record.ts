// Regenerates bridge/tests/fixtures/cover_record.json from a branch (default main): checks the branch out in a
// temporary worktree, runs this checkout's cover record test there with BLENDWORKS_RECORD_COVER=1 and copies the
// digest back. Run: npx tsx bench/cover/record.ts [--from main]
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, rmSync } from "node:fs";
import { join } from "node:path";
import { checkedBlender } from "../../scripts/lib/blender-check.js";
import { cacheRoot, ensureCacheRoot, repoRoot } from "../../scripts/lib/paths.js";
import { runBlender } from "../../scripts/lib/run.js";

const args = process.argv.slice(2);
const index = args.indexOf("--from");
const branch = index >= 0 && index + 1 < args.length ? (args[index + 1] as string) : "main";
const root = ensureCacheRoot(cacheRoot());
const tree = join(root, "cover-record");
const git = (...rest: string[]) => execFileSync("git", rest, { cwd: repoRoot, stdio: "pipe" }).toString();
rmSync(tree, { recursive: true, force: true });
git("worktree", "prune");
git("worktree", "add", "--detach", tree, branch);
try {
  const tests = join("bridge", "tests");
  mkdirSync(join(tree, tests, "fixtures"), { recursive: true });
  for (const file of ["test_cover_record.py", "cover_record_helpers.py"]) copyFileSync(join(repoRoot, tests, file), join(tree, tests, file));
  const blender = checkedBlender(root);
  const run = await runBlender(blender.path, ["--background", "--factory-startup", "--python-exit-code", "1", "--python", join(tree, tests, "test_cover_record.py")], { root, label: "cover-record", env: { ...process.env, BLENDWORKS_RECORD_COVER: "1" }, timeoutMs: 30 * 60 * 1000 });
  if (run.code !== 0) {
    console.error(run.stdout.slice(-4000), run.stderr.slice(-4000));
    process.exit(1);
  }
  copyFileSync(join(tree, tests, "fixtures", "cover_record.json"), join(repoRoot, tests, "fixtures", "cover_record.json"));
  console.log(`recorded the cover digest of ${branch} in ${join(tests, "fixtures", "cover_record.json")}`);
} finally {
  git("worktree", "remove", "--force", tree);
}
