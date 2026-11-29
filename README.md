# Blendworks

[![check](https://github.com/MerlijnW70/blendworks/actions/workflows/check.yml/badge.svg)](https://github.com/MerlijnW70/blendworks/actions/workflows/check.yml)

Blender tools for AI agents. An agent describes a place or an object, and Blendworks builds it in Blender and renders it: terrain carved by rivers, grown trees, meadows, rocks, water, sky and light, and props such as engraved brass instruments. Scenes are generated from code and measured physical data.

It comes as an MCP server (`src/mcp`), a Blender add-on (`bridge/`) and an asset checker (`src/judge`) that runs locally and verifies a model against a simple JSON spec: format, triangle budget, scale, UVs and textures, with a report and preview renders.

## Quickstart

You need [Node](https://nodejs.org/) 22.12 or newer and [Blender 5.2 LTS](https://www.blender.org/download/lts/).

```sh
npm ci
npm run doctor           # checks Node, Blender and the GPU
npm run install-claude   # adds the MCP server to Claude Code
```

Set `BLENDER` to the Blender binary if it isn't in a standard install folder. Then ask your agent, for example:

> Build a small pond at dawn with birches on the far bank, and render it.

## More

- Design: [docs/DESIGN.md](docs/DESIGN.md)
- Examples: [docs/examples](docs/examples/README.md)
- Configuration: [docs/CONFIGURATION.md](docs/CONFIGURATION.md)
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md)

## License

[GPL-3.0](LICENSE).
