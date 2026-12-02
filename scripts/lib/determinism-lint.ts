import { posix } from "node:path";

export type Rule = { id: string; why: string; pattern: RegExp; applies: (file: string) => boolean };

export type Finding = { file: string; line: number; rule: string; why: string };

const BRIDGE_CODE = /^bridge\/blendworks_bridge\/(core|packs)\/.*\.py$/;
const RESULT_CODE = /^bridge\/blendworks_bridge\/(packs\/.*|core\/commands\/.*)\.py$/;
const KERNEL_CODE = /^kernels\/src\/.*\.rs$/;

export const RULES: Rule[] = [
  {
    id: "unseeded-random",
    why: "draws from a generator nobody seeded, so two runs differ; take a seeded generator from the call's seed",
    pattern: /\brandom\.(?:random|uniform|choice|choices|randint|randrange|shuffle|gauss|sample)\(|\b(?:np|numpy)\.random\.(?:rand|randn|random|randint|choice|shuffle|uniform|normal|permutation)\(|\bdefault_rng\(\s*\)|\brandom\.Random\(\s*\)|\bRandomState\(\s*\)/g,
    applies: (file) => BRIDGE_CODE.test(file),
  },
  {
    id: "set-order",
    why: "iterates a set, whose order follows hashes and memory addresses, so the order of the work or of a float sum changes between runs; iterate a list or dict.fromkeys",
    pattern: /\bfor\s+[\w, ()]+\s+in\s+(?:set\(|frozenset\(|\{[^{}:\n]*\bfor\b[^{}:\n]*\})|\b(?:list|tuple|sum|enumerate)\(\s*(?:set|frozenset)\(|(?<!sorted\(\(?)\bset\([^()\n]*\)\s*\|\s*set\(/g,
    applies: (file) => BRIDGE_CODE.test(file),
  },
  {
    id: "wall-clock",
    why: "reads the wall clock where results are made, so a result depends on when it ran",
    pattern: /\btime\.time\(\)|\bdatetime\.(?:datetime\.)?now\(|\bdate\.today\(/g,
    applies: (file) => RESULT_CODE.test(file),
  },
  {
    id: "parallel-float-reduction",
    why: "reduces floats across threads in the order the threads finish, so the last bits change between runs; reduce per fixed chunk and combine in chunk order",
    pattern: /\.(?:par_iter|par_iter_mut|into_par_iter|par_chunks)\([^;]*?\.(?:sum|reduce|fold)\b/g,
    applies: (file) => KERNEL_CODE.test(file),
  },
];

export function lintText(file: string, text: string, rules: Rule[] = RULES): Finding[] {
  const findings: Finding[] = [];
  for (const rule of rules) {
    if (!rule.applies(file)) continue;
    for (const match of text.matchAll(rule.pattern)) findings.push({ file, line: text.slice(0, match.index ?? 0).split("\n").length, rule: rule.id, why: rule.why });
  }
  return findings.sort((a, b) => a.line - b.line || a.rule.localeCompare(b.rule));
}

export function lintFiles(files: string[], read: (file: string) => string | undefined): Finding[] {
  return files.filter((file) => posix.extname(file) === ".py" || posix.extname(file) === ".rs").flatMap((file) => lintText(file, read(file) ?? ""));
}

export function findingLine(finding: Finding): string {
  return `${finding.file}:${finding.line}: ${finding.rule}: ${finding.why}`;
}
