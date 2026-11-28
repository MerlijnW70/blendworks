import { appendFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";
import { acquireSlot } from "../../scripts/lib/slots.js";

const [checkout = "", label = "probe", hold = "300", log = ""] = process.argv.slice(2);

const now = (): number => Number(process.hrtime.bigint() / 1000000n);
const slot = await acquireSlot({ checkout, label, pollMs: 10, file: `${label}.test.ts`, needMb: 1 });
appendFileSync(log, `start ${label} ${now()} ${slot.directory}\n`);
await sleep(Number(hold));
appendFileSync(log, `end ${label} ${now()}\n`);
slot.release();
