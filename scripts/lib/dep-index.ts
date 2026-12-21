import { posix } from "node:path";

export const PYTHON_ROOTS = ["bridge", "bridge/judge", "bridge/package", "bridge/tests"];

const SCRIPT_IMPORTS = [/\bimport\s+(?:type\s+)?[^"'`;]*?from\s*["']([^"']+)["']/g, /\bexport\s+[^"'`;]*?from\s*["']([^"']+)["']/g, /\bimport\s*\(\s*["']([^"']+)["']\s*\)/g, /\bimport\s+["']([^"']+)["']/g, /\bvi\.mock\(\s*["']([^"']+)["']/g, /\brequire\(\s*["']([^"']+)["']\s*\)/g];

export class Index {
  readonly fileSet: Set<string>;
  readonly byName = new Map<string, string[]>();
  readonly dirs = new Map<string, string[]>();
  fallbackRoots: string[] = [];

  constructor(readonly files: string[]) {
    this.fileSet = new Set(files);
    for (const file of files) {
      const name = posix.basename(file);
      this.byName.set(name, [...(this.byName.get(name) ?? []), file]);
      const parts = file.split("/");
      for (let depth = 1; depth < parts.length; depth += 1) {
        const dir = parts.slice(0, depth).join("/");
        this.dirs.set(dir, [...(this.dirs.get(dir) ?? []), file]);
      }
    }
  }

  inside(dir: string, recursive: boolean): string[] {
    if (this.fileSet.has(`${dir}/__init__.py`)) return [];
    const all = this.dirs.get(dir) ?? [];
    return recursive ? all : all.filter((file) => posix.dirname(file) === dir);
  }

  path(path: string, recursive: boolean): string[] {
    const clean = posix.normalize(path).replace(/\/$/, "");
    if (clean.startsWith("..") || clean === ".") return [];
    if (this.fileSet.has(clean)) return [clean];
    return this.inside(clean, recursive);
  }

  suffix(segments: string[], recursive: boolean): string[] {
    const parts = segments.flatMap((segment) => segment.split("/")).filter((part) => part !== "" && part !== "." && part !== "..");
    if (parts.length === 0) return [];
    const distAt = parts.indexOf("dist");
    if (distAt >= 0 && distAt < parts.length - 1) return this.fromDist(parts.slice(distAt + 1));
    const tail = parts.join("/");
    const out = new Set<string>();
    for (const file of this.files) if (file === tail || file.endsWith(`/${tail}`)) out.add(file);
    for (const dir of this.dirs.keys()) if (dir === tail || dir.endsWith(`/${tail}`)) for (const file of this.inside(dir, recursive)) out.add(file);
    return [...out];
  }

  fromDist(parts: string[]): string[] {
    const stem = parts.join("/").replace(/\.(js|d\.ts)$/, "");
    const source = `src/${stem}.ts`;
    if (this.fileSet.has(source)) return [source];
    return this.dirs.get(`src/${stem}`) ?? [];
  }
}

export function resolveScriptImport(from: string, specifier: string, index: Index): string[] {
  if (!specifier.startsWith(".")) return [];
  const base = posix.normalize(posix.join(posix.dirname(from), specifier));
  const candidates = [base, base.replace(/\.js$/, ".ts"), base.replace(/\.mjs$/, ".mts"), `${base}.ts`, `${base}/index.ts`, base.replace(/\.js$/, ".tsx")];
  const found = candidates.find((candidate) => index.fileSet.has(candidate));
  return found === undefined ? [] : [found];
}

export function scriptImports(file: string, text: string, index: Index): string[] {
  const out: string[] = [];
  for (const pattern of SCRIPT_IMPORTS) for (const match of text.matchAll(pattern)) out.push(...resolveScriptImport(file, match[1] ?? "", index));
  return out;
}

export function pythonModule(name: string, roots: string[], index: Index): string | undefined {
  const path = name.split(".").join("/");
  for (const root of roots) {
    for (const candidate of [`${root}/${path}.py`, `${root}/${path}/__init__.py`]) if (index.fileSet.has(posix.normalize(candidate))) return posix.normalize(candidate);
  }
  return undefined;
}

export function pythonResolver(files: Iterable<string>): (from: string, dots: number, name: string) => string | undefined {
  const fileSet = new Set(files);
  return (from, dots, name) => {
    const here = posix.dirname(from);
    const roots = dots > 0 ? [posix.normalize(posix.join(here, ...Array.from({ length: dots - 1 }, () => "..")))] : [here, ...PYTHON_ROOTS];
    const path = name === "" ? "__init__" : name.split(".").join("/");
    for (const root of roots) {
      for (const candidate of [`${root}/${path}.py`, `${root}/${path}/__init__.py`]) {
        const clean = posix.normalize(candidate);
        if (fileSet.has(clean)) return clean;
      }
    }
    return undefined;
  };
}
