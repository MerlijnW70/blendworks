import { createServer } from "node:net";
import { join } from "node:path";
import type { AddressInfo, Server } from "node:net";
import { afterEach, describe, expect, it } from "vitest";
import { DEFAULT_PORT, desktopPort } from "../src/mcp/desktop.js";
import { type HeadlessOptions, type Started, startBlendworks } from "../src/mcp/start.js";
import { FakeBridge } from "./mcp-fake-bridge.js";
import { newToken, writeToken } from "./mcp-fake-desktop.js";
import { call, connectClient, scratchDir, texts, unusedPort } from "./mcp-helpers.js";

const servers: Server[] = [];
const started: Started[] = [];

afterEach(async () => {
  for (const one of started.splice(0)) await one.connection.close();
  for (const server of servers.splice(0)) await new Promise((resolve) => server.close(resolve));
});

function headlessStub(bridge: FakeBridge, counter: { starts: number; sessions?: (string | undefined)[] }) {
  return async (options: HeadlessOptions) => {
    counter.starts += 1;
    counter.sessions?.push(options.session);
    return bridge.link();
  };
}

describe("BLENDWORKS_PORT", () => {
  it("defaults to 9876", () => {
    expect(DEFAULT_PORT).toBe(9876);
    expect(desktopPort({})).toBe(9876);
    expect(desktopPort({ BLENDWORKS_PORT: "" })).toBe(9876);
  });

  it("is read from the environment and checked", () => {
    expect(desktopPort({ BLENDWORKS_PORT: "12345" })).toBe(12345);
    expect(() => desktopPort({ BLENDWORKS_PORT: "70000" })).toThrow(/BLENDWORKS_PORT/);
    expect(() => desktopPort({ BLENDWORKS_PORT: "abc" })).toThrow(/BLENDWORKS_PORT/);
  });
});

describe("choosing the bridge", () => {
  it("uses a desktop add-on that answers describe within 1 s", async () => {
    const desktop = new FakeBridge();
    const { port, server, tokenDir } = await desktop.listen();
    servers.push(server);
    const counter = { starts: 0 };
    const one = await startBlendworks({ workspace: scratchDir(), port, tokenDir, allowPython: false, startHeadless: headlessStub(new FakeBridge(), counter) });
    started.push(one);
    expect(one.mode).toBe("desktop");
    expect(counter.starts).toBe(0);
    const client = await connectClient(one);
    const result = await call(client, "blender_add_primitive", { type: "cube" });
    expect(JSON.parse(texts(result))).toEqual({ object: "cube.0" });
    expect(desktop.requests.map((request) => request.cmd)).toEqual(["describe", "add_primitive"]);
    await client.close();
  });

  it("starts its own headless session when nothing listens, with its own workspace session id", async () => {
    const counter = { starts: 0, sessions: [] as (string | undefined)[] };
    const one = await startBlendworks({ workspace: scratchDir(), port: await unusedPort(), allowPython: false, startHeadless: headlessStub(new FakeBridge(), counter) });
    started.push(one);
    const other = { starts: 0, sessions: [] as (string | undefined)[] };
    started.push(await startBlendworks({ workspace: scratchDir(), port: await unusedPort(), allowPython: false, startHeadless: headlessStub(new FakeBridge(), other) }));
    expect(one.mode).toBe("headless");
    expect(counter.starts).toBe(1);
    expect(counter.sessions[0]).toMatch(/^[0-9a-f-]{36}$/);
    expect(other.sessions[0]).not.toBe(counter.sessions[0]);
  });

  it("starts its own headless session when the port does not answer the hello within 1 s", async () => {
    const silent = createServer((socket) => socket.resume());
    await new Promise<void>((resolve) => silent.listen(0, "127.0.0.1", resolve));
    servers.push(silent);
    const tokenDir = join(scratchDir(), "tokens");
    writeToken(tokenDir, (silent.address() as AddressInfo).port, newToken());
    const counter = { starts: 0 };
    const before = performance.now();
    const one = await startBlendworks({
      workspace: scratchDir(),
      tokenDir,
      port: (silent.address() as AddressInfo).port,
      allowPython: false,
      startHeadless: headlessStub(new FakeBridge(), counter),
    });
    started.push(one);
    const waited = performance.now() - before;
    expect(one.mode).toBe("headless");
    expect(counter.starts).toBe(1);
    expect(waited).toBeGreaterThanOrEqual(950);
  });

  it("starts its own headless session when the add-on answers too late", async () => {
    const slowDesktop = new FakeBridge({ delayMs: 1500 });
    const { port, server, tokenDir } = await slowDesktop.listen();
    servers.push(server);
    const counter = { starts: 0 };
    const one = await startBlendworks({ workspace: scratchDir(), port, tokenDir, allowPython: false, desktopSlowAnswerMs: 1200, startHeadless: headlessStub(new FakeBridge(), counter) });
    started.push(one);
    expect(one.mode).toBe("headless");
  });
});
