import { randomBytes } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { createServer, type Server, type Socket } from "node:net";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { GREETING, HELLO_VERSION, helloProof, tokenPath } from "../src/mcp/desktop-auth.js";
import type { FakeBridge } from "./mcp-fake-bridge.js";
import { scratchDir } from "./mcp-helpers.js";

export type Greeting = "honest" | "ignores-hello" | "wrong-proof";

export interface FakeDesktop {
  port: number;
  server: Server;
  tokenDir: string;
  token: string;
  firstLines: string[];
}

export function newToken(): string {
  return randomBytes(32).toString("hex");
}

export function writeToken(folder: string, port: number, token: string, mode = 0o600): string {
  mkdirSync(folder, { recursive: true });
  const path = tokenPath(port, folder);
  writeFileSync(path, JSON.stringify({ port, pid: process.pid, token }), { mode });
  return path;
}

function answerHello(socket: Socket, line: string, token: string, greeting: Greeting): boolean {
  let hello: Record<string, unknown>;
  try {
    hello = JSON.parse(line) as Record<string, unknown>;
  } catch {
    return false;
  }
  const nonce = String(hello["nonce"]);
  if (greeting === "honest" && hello["proof"] !== helloProof(token, "client", nonce)) return false;
  const proofToken = greeting === "honest" ? token : newToken();
  socket.write(`${JSON.stringify({ hello: GREETING, version: HELLO_VERSION, proof: helloProof(proofToken, "bridge", nonce) })}\n`);
  return true;
}

export async function listenDesktop(bridge: FakeBridge, greeting: Greeting = "honest", tokenDir = join(scratchDir(), "tokens")): Promise<FakeDesktop> {
  const token = newToken();
  const firstLines: string[] = [];
  const server = createServer((socket) => {
    if (greeting === "ignores-hello") {
      bridge.serve(socket, socket, () => socket.destroy());
      return;
    }
    let buffered = "";
    const onData = (chunk: Buffer) => {
      buffered += chunk.toString("utf8");
      const end = buffered.indexOf("\n");
      if (end < 0) return;
      socket.off("data", onData);
      socket.pause();
      firstLines.push(buffered.slice(0, end));
      if (!answerHello(socket, buffered.slice(0, end), token, greeting)) {
        socket.destroy();
        return;
      }
      const rest = buffered.slice(end + 1);
      if (rest.length > 0) socket.unshift(Buffer.from(rest, "utf8"));
      bridge.serve(socket, socket, () => socket.destroy());
    };
    socket.on("data", onData);
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = (server.address() as AddressInfo).port;
  writeToken(tokenDir, port, token);
  return { port, server, tokenDir, token, firstLines };
}
