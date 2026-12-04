# Blendworks

[![check](https://github.com/MerlijnW70/blendworks/actions/workflows/check.yml/badge.svg)](https://github.com/MerlijnW70/blendworks/actions/workflows/check.yml)

Blender tools for AI agents, as an MCP server. Your agent models, builds, textures, renders and exports 3D assets and scenes in Blender.

## Requirements

- Node 22.12 or newer
- [Blender 5.2 LTS](https://www.blender.org/download/lts/). Installed somewhere else than the default folder? Set `BLENDER` to the `blender` binary.
- [Claude Code](https://docs.claude.com/en/docs/claude-code), or any other MCP client
- Optional: [Rust](https://rustup.rs/) 1.63 or newer for the fast native kernels; without it a slower Python fallback is used

## Install

```sh
npm ci
npm run doctor
npm run install-claude
```

`doctor` checks Node, Blender and your GPU, and says how to fix anything missing. `install-claude` builds the server and adds it to Claude Code under your user. Restart Claude Code afterwards; `/mcp` shows the server.

Other MCP clients: run `npm run build`, then start `node dist/mcp/index.js` over stdio (`--help` lists the options).

## Use

Ask your agent, for example: "Here is a photo of a moka pot. Build it as real parts, check that it holds together, and export it as a game-ready glb."

- Every file is read from and written to `./workspace` (change it with `--workspace <dir>`).
- Blender runs headless in the background; no window opens.
- A GPU is used for rendering when one is found; otherwise the CPU.

## Optional extras

| Command | Adds |
|---|---|
| `npm run cad:setup` | CAD construction: products built from real parts (CadQuery) |
| `npm run segment:setup` | Cutting objects out of photographs, for measuring them |
| `npm run tools:gltfpack` | KTX2 textures in game-ready packages |

Each installs into its own environment; Blender itself is not changed.

## Troubleshooting

- Run `npm run doctor` first.
- Blender not found: set `BLENDER`, for example `BLENDER=/path/to/blender`.
- Server not listed in Claude Code: restart it; if it was added before, remove it with `claude mcp remove --scope user blendworks` and run `npm run install-claude` again.

License: [GPL-3.0](LICENSE).
