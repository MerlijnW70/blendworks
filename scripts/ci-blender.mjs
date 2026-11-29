import { ciBlenderMain } from "./lib/ci-blender.js";

process.exitCode = await ciBlenderMain();
