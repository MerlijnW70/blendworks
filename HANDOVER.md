# Handover: cloud CI

- Workflow `.github/workflows/check.yml`: jobs start, unit, shard (10), smoke, result. Docs in `docs/CI.md`.
- Split and options: `scripts/lib/shard.ts`, `scripts/lib/ci-check.ts` (`npm run check -- --shard i/N`, `--unit`), skips in `scripts/ci-skips.json` plus `skip_on_ci` markers in `bridge/tests/harness.py`.
- Blender install: `scripts/lib/ci-blender.ts` (mirror fallback, sha256 checked).
- Durations: `npm run durations -- --from <folder>` after downloading the `durations` artifact of a run.
- Main at 05eb01f fails `dead-code` (lithology_of) and `wall-clock-lint` (bridge/tests/cover_speed.py) by itself.
