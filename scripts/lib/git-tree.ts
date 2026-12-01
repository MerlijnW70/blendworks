import { execFileSync } from "node:child_process";
import { TEXT, type Source } from "./dep-graph.js";
import { repoRoot } from "./paths.js";

export function treeFiles(root: string, commit: string): Map<string, string> {
  const listed = execFileSync("git", ["ls-tree", "-r", "-z", commit], { cwd: root, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  const out = new Map<string, string>();
  for (const entry of listed.split("\0")) {
    const match = /^\d+ blob ([0-9a-f]+)\t(.+)$/s.exec(entry);
    if (match !== null) out.set(match[2] as string, match[1] as string);
  }
  return out;
}

export function readBlobs(root: string, ids: string[]): Map<string, string> {
  const out = new Map<string, string>();
  if (ids.length === 0) return out;
  const data = execFileSync("git", ["cat-file", "--batch"], { cwd: root, input: `${ids.join("\n")}\n`, maxBuffer: 1024 * 1024 * 1024 });
  let at = 0;
  while (at < data.length) {
    const end = data.indexOf(10, at);
    const header = data.subarray(at, end).toString("utf8").split(" ");
    const size = Number(header[2]);
    out.set(header[0] as string, data.subarray(end + 1, end + 1 + size).toString("utf8"));
    at = end + 1 + size + 1;
  }
  return out;
}

export function treeSource(commit: string, root: string = repoRoot): Source {
  const files = treeFiles(root, commit);
  const texts = [...files].filter(([file]) => TEXT.test(file));
  const blobs = readBlobs(root, [...new Set(texts.map(([, id]) => id))]);
  const read = new Map(texts.map(([file, id]) => [file, blobs.get(id)]));
  return { files: [...files.keys()].sort(), read: (file) => read.get(file) };
}
