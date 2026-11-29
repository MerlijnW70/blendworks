# Security

Blendworks lets an AI agent drive Blender. This page says what it trusts, what it refuses, and how to report a problem.

## Reporting a vulnerability

Please report security problems privately, not in a public issue: use GitHub's private vulnerability reporting on this repository (Security, then "Report a vulnerability"). Describe the problem, the version or commit, and the steps to reproduce it. Please keep the details private until a fix is released.

## The desktop channel

The desktop add-on serves the bridge on a TCP port on `127.0.0.1` (`BLENDWORKS_PORT`, default 9876). Any local program, and any web page through the browser, can reach that port, so the port alone proves nothing. Each side therefore proves a shared secret before a single request runs.

- **Token.** Every start of the add-on creates a new random 256-bit token and writes it, with the port and Blender's process id, to `desktop-<port>.token` in the token folder: `~/.blendworks` (on Windows `%USERPROFILE%\.blendworks`), or `BLENDWORKS_TOKEN_DIR` when set. The file is created with mode 0600 in a folder with mode 0700 on Linux and macOS; on Windows it inherits the user profile's permissions, which only the user, administrators and the system can read. The add-on binds the port first and writes the token after, so a second add-on that cannot bind never replaces the first one's token, and it removes the file when it stops.
- **Hello.** The MCP server reads the token and sends one line first: `{"hello":"blendworks","version":1,"nonce":<random hex>,"proof":HMAC-SHA256(token, "blendworks client <nonce>")}`. The add-on answers `{"hello":"blendworks","version":1,"proof":HMAC-SHA256(token, "blendworks bridge <nonce>")}`. The token itself never travels, and the add-on accepts each nonce once.
- **Refused at once.** A connection whose first line is not a valid hello is closed before anything runs: an HTTP request line, a line that is not JSON, a bridge request without a hello, a wrong proof, a replayed nonce, a line longer than 1 KB, or no line within 5 s. So a web page that POSTs a JSON command to the port runs nothing.
- **The bridge is authenticated too.** The server uses the desktop Blender only when the answer proves the same token; a program that took the port first cannot, so the server says so in its log and starts its own headless session instead of trusting that program's tool list or results. On Linux and macOS it also refuses a token file that another user owns or that others can read.

The headless session needs none of this: it talks over the stdin and stdout of the Blender process the server started.

## The workspace boundary

Every file a tool reads or writes is inside one workspace folder.

- **Paths.** A path is resolved, with symbolic links followed, and refused when it leaves the workspace, on both the Node and the Blender side.
- **Imports.** The files a `.gltf` or `.glb` refers to are decoded exactly as Blender's glTF importer decodes them (backslashes to slashes, full percent-decoding, normalisation) and checked before the import, so `%2E%2E%2F` cannot leave the workspace. The material libraries and textures of an `.obj` are checked the same way.
- **External files of loaded data.** After an import and after `load_blend`, every external path of the new data (images, linked libraries, sounds, movie clips, volumes, caches, fonts, text files, and paths inside objects, materials and scenes such as cache modifiers, script nodes and sequencer strips) that points outside the workspace is cut loose: an image becomes a blank generated image, a library and the data linked from it are removed, a text keeps its content without the path, other data blocks are removed, and nested paths are cleared. The result lists each one under `external_files`. Packed data stays. `load_blend` never runs the file's scripts or drivers.
- **`run_python`** runs arbitrary code and is off unless Blender is started with `--allow-python` (headless: the server's `--allow-python`).

## Workspace sessions

Each session holds its own folder under `<workspace>/.blendworks/sessions/<id>/` with an owner lock (`owner.json`: Blender's process id and the process that owns the session). A headless session's id comes from the MCP server, which passes it to every Blender it starts, so a Blender restarted after a crash recovers the same autosave; a desktop session's id is `d<pid>`. A second session on the same workspace gets its own folder and never touches the first one's autosave. A session whose Blender and owner have both exited is stale: the next session to start removes its folder. A session id still held by a live Blender is refused with a message that names that process.
