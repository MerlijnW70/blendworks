import { posix } from "node:path";
import type { Source } from "./dep-graph.js";

export type Crate = { libraries: string[]; files: string[] };

export function nativeCrates(source: Source): { list: Crate[]; files: Set<string> } {
  const list: Crate[] = [];
  for (const manifest of source.files.filter((file) => posix.basename(file) === "Cargo.toml")) {
    const text = source.read(manifest) ?? "";
    const lib = /\[lib\][^[]*?\bname\s*=\s*"([^"]+)"/.exec(text)?.[1] ?? /\[package\][^[]*?\bname\s*=\s*"([^"]+)"/.exec(text)?.[1];
    if (lib === undefined) continue;
    const name = lib.replace(/-/g, "_");
    const dir = posix.dirname(manifest);
    list.push({ libraries: [`${name}.dll`, `lib${name}.so`, `lib${name}.dylib`], files: source.files.filter((file) => dir === "." || file.startsWith(`${dir}/`)) });
  }
  return { list, files: new Set(list.flatMap((crate) => crate.files)) };
}
