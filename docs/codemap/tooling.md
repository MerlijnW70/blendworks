# Code map: Scripts, bench and tests

scripts/, bench/ and the layout of test/ and bridge/tests/. Part of [the code map index](../CODEMAP.md).

One line per module: its docstring, its first public names (`fn`, `+` means more), the commands it registers (`cmd`) and its tests (`test`). Bridge tests are `bridge/tests/test_<name>.py`; vitest ones are `test/<name>.test.ts`. A module with no `test` is covered only by the core tests (smoke, describe, crate, scene).

### bench/autosave/ (1)

- `crash.ts`: Benchmark of autosave recovery after a crash of the headless session.

### bench/cover/ (2)

- `record.ts`: Regenerates the recorded ground cover set from a branch in a temporary worktree.
- `run.ts`: Times the showcase scenes with a profile of every ground_cover and meadow_fields call.

### bench/terrain-kernels/ (2)

- `run.ts`: Entry point of `npm run bench:terrain`: times the terrain kernels at 1 and 4 threads in Blender and can record the speed table.
- `table.ts`: Reads the terrain benchmark results and writes the speed table into docs/terrain-core.md between its markers.

### bench/tool-selection/ (12)

- `baseline-router.ts`: Baseline ranker the router is compared against.
- `claude.ts`: Asks a Claude model to pick tools, with usage and settings, for the tool-selection benchmark.
- `core-data.ts`: Derives the core tool set scores from the benchmark sources.
- `core.ts`: Reads and checks the generated core tool file against the benchmark.
- `docs-numbers.ts`: Writes the benchmark numbers into the design document between its markers.
- `e2e.ts`: End to end tool-selection samples through the search and call tools.
- `intents.ts`: Loads the intents (what an agent asks for) used to score routing.
- `metrics.ts`: Routing metrics: rates, rankers and tokens per byte.
- `modes.ts`: The routing modes compared: product routing, search, ranker and legacy listing.
- `run.ts`: Entry point of `npm run bench:tools`: lists the tools and scores routing.
- `server.ts`: Starts an MCP server and client for the benchmark.
- `usage.ts`: Loads recorded real tool usage for the benchmark.

### bench/trees/ (1)

- `compare.mjs`: Compares tree benchmark results.

### scripts/ (25)

- `boundaries.mjs`: CLI that checks the bridge import boundaries against the committed baseline; --update shrinks the baseline.
- `bridge-tests.mjs`: CLI of `npm run test:bridge`: runs bridge test files inside Blender.
- `build-native.mjs`: CLI of `npm run build:native`: builds the native terrain core with cargo.
- `calibrate-natural.ts`: CLI that calibrates the natural asset limits from scans and procedural recipes.
- `check-affected.mjs`: Entry point of npm run check:affected and check:fast.
- `check-container.mjs`: CLI of the container check: runs a patch through the judge image.
- `check-stress.mjs`: CLI of `npm run check:stress`: the full check under load.
- `check-watch.mjs`: Entry point of npm run check:watch: the full check on each new main commit, in the background.
- `check.mjs`: CLI of `npm run check`: the full gate.
- `ci-blender.mjs`: CLI of `npm run ci:blender`: installs the pinned Linux Blender for CI.
- `ci-result.mjs`: CLI of `npm run ci:result`: merges shard durations and gives the CI verdict.
- `clean.mjs`: CLI of `npm run clean`: empties the cache folder.
- `codemap.mjs`: CLI that writes docs/CODEMAP.md, or with --check fails when it is stale.
- `doctor.mjs`: CLI of `npm run doctor`: reports Node, Blender, GPU, sandbox and cache.
- `durations.mjs`: CLI of `npm run durations`: saves file times to scripts/durations.json.
- `fixtures.mjs`: CLI that generates the judge fixtures.
- `judge-equivalence.mjs`: CLI that compares judge runs for equivalence.
- `judge-image.mjs`: CLI that builds the Blendworks judge image.
- `mutation-study.mjs`: Entry point of npm run study:mutation, the proof that check:affected selects every test a change can break.
- `native-dist.mjs`: CLI of `npm run native:stage`, `native:manifest` and `native:verify`: stages and checks the prebuilt native cores.
- `queue.mjs`: npm run queue: the machine-wide Blender and GPU queue.
- `rules.mjs`: The rules check: file size, comments and other repository rules.
- `smoke-scenes.mjs`: Entry point of npm run smoke:scenes, with --shard i/N and --refresh-durations <folder>.
- `tool-snapshot.mjs`: CLI that compares the MCP tool listing with its committed snapshot; --update rewrites the snapshot.
- `tools.mjs`: CLI that lists the MCP tools.

### scripts/lib/ (63)

- `affected-check.ts`: Arguments, phases and printed selection of check:affected.
- `affected.ts`: Selects the tests a change can affect: shared infrastructure, the bridge's load and call reach, the core set.
- `blender-check.ts`: Checks the Blender binary and its version.
- `boundaries.ts`: Reads bridge imports, assigns layers from docs/boundary-layers.json and finds boundary violations and core size.
- `bridge-runner.ts`: Runs bridge test files in Blender: listing, selection and results.
- `bridge-shared.ts`: Batching of bridge test files into shared Blender processes.
- `checks.ts`: The phases of the full and fast checks.
- `ci-blender.ts`: Downloads, checks and unpacks the pinned Linux Blender on a CI runner.
- `ci-check.ts`: The `--shard` and `--unit` options of `npm run check` and their phases.
- `ci-result.ts`: Turns the job results of a CI run into one verdict with its wall time.
- `clean.ts`: Implementation of the cache clean.
- `codemap.ts`: Generator of docs/CODEMAP.md and the checks that keep it in sync.
- `container-check.ts`: Runs a patch through the judge image's check in a container.
- `dep-graph.ts`: Dependency graph of the repository: imports, named paths, bridge commands by name and fixture sets.
- `doctor.ts`: Implementation of the doctor: findings on Node, Blender and devices.
- `durations.ts`: Records and reads test file durations to schedule the heaviest first.
- `entry-cache.ts`: Cache of complete entries keyed by hashed inputs.
- `equivalence.ts`: Cases and verdict comparison for judge equivalence.
- `file-limits.ts`: Per-file time limits and heartbeat defaults of the check.
- `fixture-deps.ts`: Checks that fixture scripts declare every project file they import.
- `fixtures.ts`: Generates and caches the judge fixtures.
- `gpu-slots.ts`: The GPU slot pool from Node: BLENDWORKS_GPU_JOBS and acquireGpuSlot.
- `heartbeat.ts`: Heartbeats that show a slot holder is alive.
- `judge-image.ts`: Builds the judge Docker image from a commit.
- `locks.ts`: File locks with owners, liveness and wait observers.
- `memory-meter.ts`: Samples the peak memory of processes on Linux and Windows.
- `memory.ts`: The memory gate: recorded peaks, budget and when a file may start.
- `mini-yaml.ts`: Parses the block-YAML subset the CI workflow uses, so tests can read it without a dependency.
- `mutation-study-main.ts`: Command line of the mutation study.
- `mutation-study.ts`: Runs the mutation study: mutants, the whole suite, and each failing test against the selection.
- `mutation.ts`: Breaks every function of a module once, with a guard that raises after the module has loaded.
- `native-build.ts`: Builds the native terrain core offline and decides between failing and the Python fallback.
- `native-dist.ts`: Platform table, manifest and sha256 checks, staging and release-mode checks of the prebuilt native cores.
- `natural-calibration-doc.ts`: Writes the natural calibration document.
- `natural-calibration-run.ts`: Measures calibration assets with the judge.
- `natural-calibration.ts`: Constants and scans of the natural calibration.
- `natural-sources.ts`: Downloads scans and builds procedural recipes for calibration.
- `natural-textures.ts`: Measures texture repetition for calibration.
- `pass-list.ts`: Reads the list of passed tests from the vitest and bridge stages.
- `paths.ts`: The repository root and cache folder paths.
- `pipeline.ts`: Runs the check's steps side by side with hooks and the first failure stopping the rest.
- `progress.ts`: Progress announcements and overdue files of a running check.
- `python-shape.ts`: Python module shape: function bodies, module-level code, and the functions that run while modules load.
- `queue-main.ts`: npm run queue: list holders with memory and waiting requests, or log samples.
- `queue-report.ts`: Queue listing and the once-a-minute report of a long wait.
- `run.ts`: Runs Blender or another process under a slot.
- `sandbox.ts`: The docker run arguments and limits of the sealed judge container.
- `shard.ts`: Splits the Blender test files over CI shards by recorded duration, minus the CI skip list.
- `slot-cover.ts`: BLENDWORKS_SLOT_HELD for child processes while a machine slot is held.
- `slot-holders.ts`: Slot pools and their live holders, read from the lock files.
- `slot-queue.ts`: Queue tickets: join, leave, mark held and count the requests ahead.
- `slot-wait.ts`: Backoff and change watching while waiting for a slot.
- `slots.ts`: The machine-wide Blender and GPU slots: a lock-based pool with the memory gate.
- `smoke-scenes.ts`: Smoke run of the showcase scenes: builds and renders each at the smoke profile, judges its statistics against the stored references, --update.
- `smoke-shards.ts`: Splits the smoke scenes into shards by their measured times, records scene times and refreshes scripts/smoke-durations.json.
- `smoke-stats.ts`: Image statistics of the smoke run: sanity checks, the tolerances and the comparison with a reference.
- `stress.ts`: Options and load scripts of the stress check.
- `test-names.ts`: Naming conventions between bridge modules, examples and their tests, for the code map.
- `timings.ts`: Timing records of files, processes and waits.
- `tool-listing.ts`: Lists the MCP tools, compares them with the snapshot and with the commands declared in the bridge.
- `tools.ts`: Entry of the tools listing used by `npm run bench:tools`.
- `wall-clock-lint.ts`: Finds wall-clock bounds in tests.
- `watch.ts`: Background watcher of a branch: its own clone, the full check per commit, result files and status lines.

### Tests

- `test/` (vitest, 111 files without Blender): cpu-quota judge/container-entry judge/device judge/diff judge/infrastructure judge/integrity-rules judge/judge-image judge/kernel-cache judge/motion-rules judge/natural-measures judge/natural-repetition judge/natural-rules judge/natural-sets-measures judge/natural-sets-rules judge/natural-templates-sets judge/natural-templates judge/onepass judge/reference judge/rules judge/sandbox-args judge/silhouette judge/spec judge/texture-rules judge/untrusted judge/visual-anthropic judge/visual-claude-code judge/visual-eval judge/visual-math judge/visual-stage library-client library-download library-live library-mcp library-refusals library-search library-tolerant mcp-connection mcp-desktop-auth mcp-desktop mcp-ground-cover mcp-install mcp-liquids mcp-long-calls mcp-photography mcp-recovery-message mcp-robust mcp-routing-tiers mcp-routing mcp-stdio mcp-tools mcp-weather mcp-workspace package/equivalence package/gltfpack package/ktx2-native package/ktx2 package/memory package/native-install package/native-run package/native-select package/rules package/texture-check package/zip smoke-platforms smoke-scenes smoke-stats tooling/blender-path tooling/boundaries tooling/bridge-runner tooling/check-stream tooling/check-watch tooling/ci-workflow tooling/concurrency tooling/container-check tooling/dead-code tooling/doctor tooling/durations tooling/entry-cache tooling/entry-use tooling/equivalence-tolerance tooling/fair-queue tooling/fixture-binaries tooling/fixture-deps tooling/fixture-key tooling/host-queue tooling/judge-budgets tooling/lock-heartbeat tooling/lock-sharing tooling/machine-slots tooling/memory-gate tooling/native-core tooling/native-dist tooling/native-repro tooling/natural-calibration tooling/nested-slots tooling/neutral-names tooling/neutral-wording tooling/overlap tooling/phases tooling/process-slots tooling/scheduling tooling/session-threads tooling/shard tooling/size-rule tooling/slot-busy tooling/smoke-shards tooling/tool-listing tooling/wall-clock-lint tooling/watch-smoke tooling/work-clock tree-realism-docs

- `test/` (vitest, 86 files that start Blender through `useBlenderSlot()`): autosave-crash blender characters-example eroded-terrain-example export-options horizon-views-example host-queue-blender judge/broken judge/characters judge/closeups judge/container judge/delivery judge/equivalence judge/external-references judge/fixtures judge/floating judge/hardening judge/infrastructure-stages judge/integrity judge/isolation judge/kernel-seal judge/motion judge/natural-sets judge/natural judge/old-specs judge/one-process judge/path-policy judge/preview judge/render-profile judge/require-isolation judge/rocks judge/sandbox-mounts judge/sandbox judge/shared-access judge/silhouettes judge/stage-crash judge/stage-isolation judge/textures judge/tree-bark judge/tree-species judge/validator judge/verdict judge/vertex-colours judge/visibility-sampling judge/visual-judge judge/visual-live library-blender library-textures liquid-scenes-example lsystem-example mcp-bridge-extras mcp-e2e mcp-engraving mcp-modeling-kit mcp-polish-2 mcp-recovery mcp-routing-bench mcp-textures meadow-cover-example noise-terrain-example package/package phyllotaxis-example prop-families rocks-example scatter-example session-ready session shells-example thread-independence tool-listing-live tooling/affected tooling/codemap tooling/guard tooling/mutation-study tooling/natural-calibration-offline tooling/shared-blender tree-batch-speed tree-example tree-mesh-example tree-shape-example tree-skeleton-extras tree-species-example uv/uv-pack weather-scene-example world-scale-example world-scale-mcp

- `bridge/tests/test_<name>.py` (216 files, run inside Blender): abrade addon air_and_light animation atmosphere autosave autosave_bench autosave_recovery autosave_session bake bake_failures bake_sizes bank_form blend_paths boolean_cutters brass brass_ageing camera_photography camera_setup checkpoints chip ci_skips clean_mesh cloth cloth_contact cloth_drape cloth_items cloud_bases cloud_horizon cloud_look clouds compose_camera constraints cover_budget cover_contact cover_elements cover_kernels cover_masks cover_record cover_review cover_seam cover_speed crate daylight default_shading describe distant_forest distant_land early_counts edge_order engrave engrave_cutters engrave_many engrave_overlap engraved_union erode erosion_thermal example_plans export_hierarchy fabric_material files floating_origin fluvial_fields fluvial_network fluvial_physics fluvial_speed fluvial_terrain fracture geometry grass_light grid_steps ground_cover ground_export ground_relief heightfield hierarchy honey_classes horizon_seam host_lock_sharing host_slots images instances interior_finishes interior_wear joinery journal landscape_air lathe lights liquid_bodies liquid_fill liquid_optics liquid_scene liquid_state lods loft lsystem_grammar lsystem_turtle marble marble_finish material_nodes materials meadow_cover meadow_fields meadow_ground mesh_data mesh_edit modifier_kit modifiers native_dist natural_materials noise_displace noise_math objects open_water outline_solids package_math packed_digest pbr phyllotaxis plan_checks portable_math preview procedural product_export product_optics product_reflectance product_wear prop_checks prop_containers prop_export prop_furniture prop_materials prop_tools prop_variants remesh_blob render render_final render_views render_views_copies render_views_large render_views_match render_views_surfaces rig_export rigging riparian_ground rock_exposure rock_form rock_integration rock_material rock_relief rock_shape rock_surfaces rollback roller_chain room run_python scales scatter scatter_clearance scatter_options scene scene_info scratch_direction selection_kit shell shell_surface shell_wall shore_stones skinning sky smoke spill_rim stairs sun_patch surroundings sweep sweep_analytic sweep_closed terrain_kernels terrain_loader terrain_physics terrain_safety terrain_speed terrain_threads textured_prop tree_batch tree_colonization tree_crown tree_crown_exports tree_crown_gaps tree_crown_species tree_crowns tree_foliage tree_form tree_habit tree_leaf_shapes tree_leaves tree_levels tree_mesh tree_shape tree_skeleton tree_species tree_strands uv_coverage uv_texel valley_mist wear weather woodland woodland_field woodland_plan woodland_shrubs world_hdri world_scale world_switch

- `bridge/tests/` helpers, not tests: autosave_helpers.py cloth_helpers.py cover_helpers.py cover_record_helpers.py cover_speed.py crown_helpers.py drainage.py engrave_checks.py erode_helpers.py final_helpers.py fingerprint.py fluvial_speed.py harness.py kit_helpers.py land_helpers.py limits_doc.py liquid_helpers.py lsystem_helpers.py marble_stats.py meadow_helpers.py natural_stats.py noise_helpers.py product_helpers.py prop_helpers.py record_plans.py rig_helpers.py rock_helpers.py rock_render_helpers.py scatter_helpers.py seam_helpers.py shared.py shell_helpers.py sky_helpers.py terrain_helpers.py terrain_speed.py texture_helpers.py texture_stats.py tree_crown_helpers.py tree_helpers.py tree_mesh_helpers.py tree_shape_helpers.py view_helpers.py
