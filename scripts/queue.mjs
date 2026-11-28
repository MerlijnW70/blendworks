import { queueMain } from "./lib/queue-main.js";

process.exitCode = await queueMain(process.argv.slice(2));
