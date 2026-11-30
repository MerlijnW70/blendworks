import { buildNativeMain } from "./lib/kernels-build.js";

process.exitCode = buildNativeMain();
