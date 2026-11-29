# Continuous integration

`.github/workflows/check.yml` runs the full check on every push to `main`, on every pull request and by hand (Actions, "check", Run workflow). It needs no secrets, so pull requests from forks run it too. The workflow only reads the repository (`permissions: contents: read`), every action is pinned by commit SHA, and it never uses `pull_request_target`.

## Jobs

| Job | What it runs |
| --- | --- |
| `unit` | `npm run check -- --unit`: rules, typecheck, the build and every vitest file that does not call `useBlenderSlot()`. |
| `shard` (10 in parallel) | `npm run check -- --shard i/10`: the builds (the add-on build needs Blender), then this shard's vitest files that need Blender and its bridge test files. `BLENDWORKS_JOBS` is the runner's core count. |
| `smoke` | `npm run smoke:scenes` against `scripts/smoke-references`. Its comparison images are uploaded as the `smoke-images` artifact when it fails. |
| `result` | Merges the measured durations of all shards (artifact `durations`), turns the job results into one pass or fail and prints the total wall time. |

Blender 5.2.3 comes from blender.org with the version, URL and sha256 of `BLENDER_LINUX` in `scripts/lib/judge-image.ts` (the judge image uses the same), is cached by version and runs headless on the CPU (`BLENDWORKS_DEVICE=cpu`). The native core is built with the Rust toolchain pinned in `RUST_VERSION` (the same as `native-cores.yml`); the toolchain and `native/target` are cached by the hash of `native/`.

The per-file limit (`BLENDWORKS_FILE_LIMIT_S`) is 1500 s on CI: four Blender files share a 4-core runner, so the heaviest bridge files take longer than on a quiet desktop.

Every job uploads `.cache/timings` (the timing log, the vitest report, the pass list and `durations.json`) as `logs-*`; a failing shard also uploads its failure files. The step output of each shard has the full log.

## One shard on your machine

```sh
npm run check -- --shard 3/10
npm run check -- --unit
```

`--shard i/N` runs only the files of shard `i` and none of the global steps (rules and typecheck belong to `unit`). It prints how many files it runs and the list of files skipped on CI. Without the option `npm run check` is unchanged. The `--shard` and `--unit` runs never refresh `scripts/durations.json`.

## How the files are split

All Blender vitest files and all bridge test files form one list. It is split by their recorded durations in `scripts/durations.json` with the longest-first rule: files go heaviest first, each to the lightest shard so far, ties by file name. The result is deterministic and the heaviest shard is at most 4/3 of the best possible one. A file with no entry counts as the median of the known files, so a new test file is always assigned. The split is the same on every runner because it reads only the committed file.

## Refreshing the durations

The CI timings are the ones that balance the shards. After a run on `main`:

```sh
gh run download <run id> -n durations -D ci-durations
npm run durations -- --from ci-durations
```

This merges the measured files into `scripts/durations.json` (and adds a placeholder for files with no measurement, drops deleted files). Commit the file by itself.

## Skipped on CI

`scripts/ci-skips.json` maps a test file to the reason it does not run on CI: tests that need a GPU, or that depend on the host. The reason is printed with the list of skipped files at the start of every CI job. Keep the list short; a file that merely is slow does not belong there.
