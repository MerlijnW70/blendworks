import { chmodSync } from "node:fs";
import type { Server } from "node:net";
import { afterEach, describe, expect, it } from "vitest";
import { helloProof, readToken, tokenPath } from "../src/mcp/desktop-auth.js";
import { probeDesktop } from "../src/mcp/desktop.js";
import { type Started, startBlendworks } from "../src/mcp/start.js";
import { FakeBridge } from "./mcp-fake-bridge.js";
import { newToken, writeToken } from "./mcp-fake-desktop.js";
import { scratchDir } from "./mcp-helpers.js";

const servers: Server[] = [];
const started: Started[] = [];

afterEach(async () => {
  for (const one of started.splice(0)) await one.connection.close();
  for (const server of servers.splice(0)) await new Promise((resolve) => server.close(resolve));
});

const TOKEN = "ab".repeat(32);
const NONCE = "0123456789abcdef".repeat(2);

describe("the desktop hello", () => {
  it("computes the same proofs as the add-on", () => {
    expect(helloProof(TOKEN, "client", NONCE)).toBe("4e949e1a7b19e620e4606674ccd08bd86c55574e59bdd17870b784942160c775");
    expect(helloProof(TOKEN, "bridge", NONCE)).toBe("cc5577d9f4b4225ed949fa136aec7b6fb8a0602c69c3eb0abf879d68eacaa4bc");
  });

  it("proves the token without sending it", async () => {
    const desktop = new FakeBridge();
    const listening = await desktop.listen();
    servers.push(listening.server);
    const probe = await probeDesktop(listening.port, 1000, 2000, undefined, listening.tokenDir);
    expect(probe.found).toBe(true);
    if (probe.found) await probe.link.close();
    expect(listening.firstLines).toHaveLength(1);
    expect(listening.firstLines[0]).not.toContain(listening.token);
    expect(JSON.parse(listening.firstLines[0]!)).toMatchObject({ hello: "blendworks", version: 1 });
  });

  it("refuses a fake bridge that does not know the token, and sends it no command", async () => {
    const impostor = new FakeBridge();
    const listening = await impostor.listen("ignores-hello");
    servers.push(listening.server);
    const counter = { starts: 0 };
    const logs: string[] = [];
    const one = await startBlendworks({
      workspace: scratchDir(),
      port: listening.port,
      tokenDir: listening.tokenDir,
      allowPython: false,
      log: (line) => logs.push(line),
      startHeadless: async () => {
        counter.starts += 1;
        return new FakeBridge().link();
      },
    });
    started.push(one);
    expect(one.mode).toBe("headless");
    expect(counter.starts).toBe(1);
    expect(impostor.requests.map((request) => request.cmd)).toEqual([undefined]);
    expect(logs.join("\n")).toMatch(/did not answer the hello, so it is not the Blendworks add-on/);
  });

  it("refuses a bridge whose answer proves a different token", async () => {
    const impostor = new FakeBridge();
    const listening = await impostor.listen("wrong-proof");
    servers.push(listening.server);
    const probe = await probeDesktop(listening.port, 1000, 2000, undefined, listening.tokenDir);
    expect(probe.found).toBe(false);
    if (!probe.found) expect(probe.reason).toMatch(/could not prove the add-on's token/);
    expect(impostor.requests).toEqual([]);
  });

  it("is refused by the add-on when the token file holds another token", async () => {
    const desktop = new FakeBridge();
    const listening = await desktop.listen();
    servers.push(listening.server);
    writeToken(listening.tokenDir, listening.port, newToken());
    const probe = await probeDesktop(listening.port, 1000, 2000, undefined, listening.tokenDir);
    expect(probe.found).toBe(false);
    if (!probe.found) expect(probe.reason).toMatch(/closed the connection during the hello/);
    expect(desktop.requests).toEqual([]);
  });

  it("does not connect without a token file", async () => {
    const probe = await probeDesktop(1, 500, 1000, undefined, scratchDir());
    expect(probe.found).toBe(false);
    if (!probe.found) expect(probe.reason).toMatch(/no token file .*desktop-1\.token/);
  });

  it("rejects a token file holding no valid token", () => {
    const folder = scratchDir();
    writeToken(folder, 4321, "not-hex");
    expect(() => readToken(4321, folder)).toThrow(/holds no valid token/);
  });

  it.skipIf(process.platform === "win32")("rejects a token file other users can read", () => {
    const folder = scratchDir();
    writeToken(folder, 4322, newToken());
    chmodSync(tokenPath(4322, folder), 0o644);
    expect(() => readToken(4322, folder)).toThrow(/can be read by other users/);
  });
});
