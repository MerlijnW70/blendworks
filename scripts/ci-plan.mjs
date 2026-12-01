import { ciPlanMain } from "./lib/ci-plan-main.js";

process.exitCode = ciPlanMain(process.argv.slice(2));
