# Configuration

Environment variables read by Blendworks.

| Variable | Meaning | Default |
|---|---|---|
| `BLENDER` | The Blender 5.2 binary | Standard install folders, then `PATH` |
| `BLENDWORKS_DEVICE` | Render and bake device: `auto`, `gpu` or `cpu` | `auto` |
| `BLENDWORKS_JOBS` | Most Blender processes at once on this machine, across checkouts, tests, bridge tests, builds and scripts | `2` |
| `BLENDWORKS_GPU_JOBS` | Most Cycles GPU renders and bakes at once on this machine | one per GPU |
| `BLENDWORKS_SLOTS_DIR` | The machine-wide folder of Blender and GPU slots | `%LOCALAPPDATA%/blendworks/slots`, `~/Library/Caches/blendworks/slots`, or `$XDG_CACHE_HOME` (else `~/.cache`) `/blendworks/slots` |
| `BLENDWORKS_PORT` | Port where the MCP server looks for the desktop add-on | `9876` |
| `BLENDWORKS_TOKEN_DIR` | Folder of the desktop add-on's token files, read by the MCP server and written by the add-on (`SECURITY.md`) | `~/.blendworks` |
| `BLENDWORKS_SESSION`, `BLENDWORKS_SESSION_OWNER` | Workspace session id and owner process of a headless Blender; the MCP server sets both | `p<parent pid>`, the parent process |
| `BLENDWORKS_LIVE` | `1` runs the Poly Haven tests against the real API | off |
| `BLENDWORKS_GLTFPACK` | A gltfpack 1.3 binary built with BasisU, for KTX2 textures in `package`; `npm run tools:gltfpack` installs the official, hash-checked one in the cache folder instead | the installed binary, then the npm build (no KTX2) |
| `BLENDWORKS_LIBRARY_MAX_MB` | Largest library download, in MB | `300` |
| `BLENDWORKS_CACHE` | Folder for generated fixtures, locks and downloaded tools; `npm run clean` empties it | `.cache` |
| `BLENDWORKS_VLM_PROVIDER` | Visual judge provider: `anthropic-api`, or `claude-code` (the Claude Code CLI on your own subscription, only for your own machine) | `anthropic-api` when API credentials resolve, else `claude-code` |
| `BLENDWORKS_VISUAL_MODEL` | Visual judge model when the spec names none | `claude-opus-5-5` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` | Credentials for `anthropic-api`; an `ant auth login` profile works too | none |
| `BLENDWORKS_CLAUDE` | The `claude` CLI for `claude-code` | `claude` on `PATH` |
| `BLENDWORKS_LIVE_VLM` | `1` runs the visual judge tests against the real model, through the provider above | off |
| `BLENDWORKS_PROOF_DIR` | The proof assets for those tests | `artifacts/proof` |

## Platforms

| | Windows | WSL and Linux |
|---|---|---|
| MCP server, judge, add-on | Supported | Supported |
| Judge sandbox | Job object: memory and time caps, no network isolation | `unshare -rn` cuts the network, `prlimit` caps memory |
| Skipped tests | The network-isolation test; the link tests when Windows forbids links | The Poly Haven live tests, unless `BLENDWORKS_LIVE=1` |

macOS is untested. Judge untrusted assets in WSL or Linux.
