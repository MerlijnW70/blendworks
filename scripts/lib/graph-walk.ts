import type { Edge, Graph } from "./dep-graph.js";
import type { HookLink } from "./hook-edges.js";

export type Reach = Map<string, { via: string; kind: Edge }>;

export const ANY_MODULE = "*";

export type Symbolic = { files: Map<string, string>; fires: (node: string, link: HookLink) => boolean };

export function dependents(graph: Graph, target: string, withHub: boolean, stop: (file: string) => boolean = () => false, symbolic?: Symbolic): Reach {
  const reverse = new Map<string, Array<[string, Edge]>>();
  const add = (map: Map<string, Map<string, Edge>>): void => {
    for (const [from, out] of map) for (const [to, kind] of out) reverse.set(to, [...(reverse.get(to) ?? []), [from, kind]]);
  };
  add(graph.edges);
  if (withHub) add(graph.hub);
  const seen: Reach = new Map();
  const queue = [target];
  const reachBy = (from: string, current: string, kind: Edge): void => {
    if (from === target || seen.has(from)) return;
    seen.set(from, { via: current, kind });
    if (!stop(from)) queue.push(from);
  };
  const fire = (node: string, changed: boolean): void => {
    for (const link of graph.hooks.get(node) ?? []) {
      const fires = link.uses.has(ANY_MODULE) || (changed && (symbolic === undefined ? true : symbolic.fires(node, link)));
      if (fires) reachBy(link.caller, node, "hook");
    }
  };
  for (const [file, via] of symbolic?.files ?? []) if (file !== target) reachBy(file, via, "symbol");
  fire(target, true);
  for (const file of symbolic?.files.keys() ?? []) fire(file, true);
  while (queue.length > 0) {
    const current = queue.shift() as string;
    const precise = symbolic?.files.has(current) === true;
    for (const [from, kind] of reverse.get(current) ?? []) {
      if (precise && kind === "import" && from.endsWith(".py")) continue;
      fire(from, false);
      reachBy(from, current, kind);
    }
  }
  return seen;
}

export function dependencies(graph: Graph, start: string, withHub: boolean): Set<string> {
  const callers = new Map<string, string[]>();
  for (const [target, links] of graph.hooks) for (const link of links) callers.set(link.caller, [...(callers.get(link.caller) ?? []), target]);
  const seen = new Set<string>([start]);
  const queue = [start];
  while (queue.length > 0) {
    const current = queue.shift() as string;
    const next = [...(graph.edges.get(current)?.keys() ?? []), ...(withHub ? (graph.hub.get(current)?.keys() ?? []) : []), ...(callers.get(current) ?? [])];
    for (const file of next) {
      if (seen.has(file)) continue;
      seen.add(file);
      queue.push(file);
    }
  }
  return seen;
}
