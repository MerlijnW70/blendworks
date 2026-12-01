import { replayMain } from "./lib/affected-replay-main.js";

process.exitCode = replayMain(process.argv.slice(2));
