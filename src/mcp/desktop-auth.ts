import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import type { Socket } from "node:net";

export const GREETING = "blendworks";
export const HELLO_VERSION = 1;
export const TOKEN_DIR_VARIABLE = "BLENDWORKS_TOKEN_DIR";
const HELLO_MAX_BYTES = 4096;
const TOKEN_PATTERN = /^[0-9a-f]{64}$/;

export function tokenFolder(env: NodeJS.ProcessEnv = process.env): string {
  const chosen = env[TOKEN_DIR_VARIABLE]?.trim();
  return chosen ? resolve(chosen) : join(homedir(), ".blendworks");
}

export function tokenPath(port: number, folder: string = tokenFolder()): string {
  return join(folder, `desktop-${port}.token`);
}

export function helloProof(token: string, role: "client" | "bridge", nonce: string): string {
  return createHmac("sha256", Buffer.from(token, "ascii")).update(`${GREETING} ${role} ${nonce}`, "ascii").digest("hex");
}

function privateFile(path: string): void {
  if (process.platform === "win32") return;
  const stat = statSync(path);
  if (typeof process.getuid === "function" && stat.uid !== process.getuid()) {
    throw new Error(`the token file ${path} belongs to another user, so it is not trusted`);
  }
  if ((stat.mode & 0o077) !== 0) {
    throw new Error(`the token file ${path} can be read by other users (mode ${(stat.mode & 0o777).toString(8)}), so it is not trusted`);
  }
}

export function readToken(port: number, folder: string = tokenFolder()): string {
  const path = tokenPath(port, folder);
  let text: string;
  try {
    privateFile(path);
    text = readFileSync(path, "utf8");
  } catch (error) {
    const code = (error as NodeJS.ErrnoException).code;
    if (code === "ENOENT") throw new Error(`no token file ${path}: the add-on is not running on port ${port}`);
    throw error instanceof Error ? error : new Error(String(error));
  }
  let token: unknown;
  try {
    token = (JSON.parse(text) as { token?: unknown }).token;
  } catch {
    token = undefined;
  }
  if (typeof token !== "string" || !TOKEN_PATTERN.test(token)) throw new Error(`the token file ${path} holds no valid token`);
  return token;
}

function sameHex(a: string, b: string): boolean {
  const left = Buffer.from(a, "utf8");
  const right = Buffer.from(b, "utf8");
  return left.length === right.length && timingSafeEqual(left, right);
}

export function checkAnswer(line: string, token: string, nonce: string): string | undefined {
  let answer: unknown;
  try {
    answer = JSON.parse(line);
  } catch {
    return "its answer to the hello is not JSON";
  }
  const fields = typeof answer === "object" && answer !== null ? (answer as Record<string, unknown>) : {};
  if (fields["hello"] !== GREETING || fields["version"] !== HELLO_VERSION) return "it did not answer the hello";
  const proof = fields["proof"];
  if (typeof proof !== "string" || !sameHex(proof, helloProof(token, "bridge", nonce))) return "it could not prove the add-on's token";
  return undefined;
}

export function shakeHands(socket: Socket, token: string): Promise<void> {
  const nonce = randomBytes(16).toString("hex");
  return new Promise((resolveHello, reject) => {
    let buffered = Buffer.alloc(0);
    const finish = (problem: string | undefined, rest?: Buffer) => {
      socket.off("data", onData);
      socket.off("close", onClose);
      if (problem !== undefined) {
        socket.destroy();
        reject(new Error(problem));
        return;
      }
      socket.pause();
      if (rest !== undefined && rest.length > 0) socket.unshift(rest);
      resolveHello();
    };
    const onData = (chunk: Buffer) => {
      buffered = Buffer.concat([buffered, chunk]);
      const end = buffered.indexOf(0x0a);
      if (end < 0) {
        if (buffered.length > HELLO_MAX_BYTES) finish("its answer to the hello is too long");
        return;
      }
      const problem = checkAnswer(buffered.subarray(0, end).toString("utf8"), token, nonce);
      finish(problem === undefined ? undefined : `${problem}, so it is not the Blendworks add-on`, buffered.subarray(end + 1));
    };
    const onClose = () => finish("it closed the connection during the hello: the token file does not match this add-on (restart the bridge in Blender)");
    socket.on("data", onData);
    socket.once("close", onClose);
    socket.write(`${JSON.stringify({ hello: GREETING, version: HELLO_VERSION, nonce, proof: helloProof(token, "client", nonce) })}\n`);
  });
}
