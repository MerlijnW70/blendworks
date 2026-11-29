import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { BASELINE_PATH, BRIDGE_FOLDER, checkBoundaries, LAYERS_PATH, UPDATE_COMMAND, readBaseline, relativeImports, type Baseline } from "../../scripts/lib/boundaries.js";

const made: string[] = [];

const LAYERS = {
  layers: [
    { id: "core", kind: "core", blurb: "Kernel.", match: ["^py:(__init__|handler|util)$"] },
    { id: "modelling", kind: "foundation", blurb: "Shapes.", match: ["^py:(shapes|extra)$"] },
    { id: "terrain", kind: "domain", blurb: "Land.", match: ["^py:(terrain.*|ground)$"] },
    { id: "vegetation", kind: "domain", blurb: "Plants.", match: ["^py:tree.*$"] },
  ],
};

const FILES: Record<string, string> = {
  "handler.py": '"""Handler."""\n\nfrom .util import clamp\n',
  "util.py": '"""Util."""\n\n\ndef clamp(value):\n    return value\n',
  "shapes.py": '"""Shapes."""\n\nfrom .util import clamp\n',
  "terrain.py": '"""Terrain."""\n\nfrom .shapes import build\nfrom .util import clamp\n',
  "tree.py": '"""Tree."""\n\nfrom .terrain import ground\n',
  "commands/__init__.py": '"""Commands."""\n',
  "commands/trees.py": '"""Trees."""\n\nfrom ..util import clamp\nfrom . import trees_more\n',
  "commands/trees_more.py": '"""More trees."""\n',
};

function tree(files: Record<string, string> = FILES, baseline?: Baseline, layers: unknown = LAYERS): string {
  const root = mkdtempSync(join(tmpdir(), "blendworks-boundaries-"));
  made.push(root);
  const write = (path: string, text: string): void => {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  };
  for (const [path, text] of Object.entries(files)) write(`${BRIDGE_FOLDER}/${path}`, text);
  write(LAYERS_PATH, JSON.stringify(layers));
  if (baseline !== undefined) write(BASELINE_PATH, JSON.stringify(baseline));
  return root;
}

const TODAY: Baseline = { violations: [{ importer: "tree", imported: "terrain", rule: "domain-imports-domain" }], coreBudget: { modules: 3, lines: 12 } };

afterEach(() => {
  for (const root of made.splice(0)) rmSync(root, { recursive: true, force: true });
});

describe("relative imports are read without importing Blender", () => {
  it("reads plain, multi-line, aliased and indented imports and ignores docstrings", () => {
    const source = '"""\nfrom .hidden import nothing\n"""\nfrom .a import b\nfrom . import (\n    c,\n    d as e,\n)\nif x:\n    from ..f import g\nimport os\n';
    expect(relativeImports(source)).toEqual([
      { level: 1, module: "a", names: ["b"] },
      { level: 1, module: "", names: ["c", "d"] },
      { level: 2, module: "f", names: ["g"] },
    ]);
  });

  it("finds the imports of the real bridge, a command module and a bridge module alike", () => {
    const check = checkBoundaries();
    expect(check.result.violations.some((violation) => violation.importer.startsWith("commands/"))).toBe(true);
    expect(check.result.violations.some((violation) => !violation.importer.startsWith("commands/"))).toBe(true);
  });
});

describe("the layers keep to their import rules", () => {
  it("passes on the real bridge with the committed baseline, and reports totals per rule and per pack pair", () => {
    const check = checkBoundaries();
    console.log(check.text);
    expect(check.problems).toEqual([]);
    expect(check.stale).toEqual([]);
    expect(check.text).toMatch(/per rule:\n {2}\S+: \d+/);
    expect(check.text).toMatch(/per pack pair:\n {2}\S+ -> \S+: \d+/);
    const baseline = readBaseline();
    const total = [...check.result.rules.values()].reduce((sum, count) => sum + count, 0);
    expect(total).toBe(baseline?.violations.length);
    expect([...check.result.pairs.values()].reduce((sum, count) => sum + count, 0)).toBe(total);
  });

  it("gives every real module exactly one layer", () => {
    expect(checkBoundaries().problems.filter((problem) => /matches (no|several)/.test(problem))).toEqual([]);
  });

  it("accepts a tree that matches its baseline and names the one known violation", () => {
    const check = checkBoundaries(tree(FILES, TODAY));
    expect(check.problems).toEqual([]);
    expect(check.stale).toEqual([]);
    expect(check.result.rules.get("domain-imports-domain")).toBe(1);
    expect(check.result.pairs.get("vegetation -> terrain")).toBe(1);
  });

  it("fails on a new forbidden import: the core into a pack, a foundation into a domain, a domain into a domain", () => {
    const core = checkBoundaries(tree({ ...FILES, "util.py": `${FILES["util.py"]}\nfrom .terrain import ground\n` }, TODAY));
    expect(core.problems).toContainEqual(expect.stringContaining("new violation: util -> terrain (core-imports-domain)"));
    const foundation = checkBoundaries(tree({ ...FILES, "shapes.py": `${FILES["shapes.py"]}from .terrain import ground\n` }, TODAY));
    expect(foundation.problems).toContainEqual(expect.stringContaining("new violation: shapes -> terrain (foundation-imports-domain)"));
    const domain = checkBoundaries(tree({ ...FILES, "terrain.py": `${FILES["terrain.py"]}from .tree import oak\n` }, TODAY));
    expect(domain.problems).toContainEqual(expect.stringContaining("new violation: terrain -> tree (domain-imports-domain)"));
    const sideways = checkBoundaries(tree({ ...FILES, "shapes.py": `${FILES["shapes.py"]}from .extra import more\n`, "extra.py": '"""Extra."""\n' }, TODAY));
    expect(sideways.problems).toEqual([]);
  });

  it("fails on a forbidden import from a command module, by its path in the commands folder", () => {
    const check = checkBoundaries(tree({ ...FILES, "commands/handler.py": '"""Handler."""\n\nfrom ..terrain import ground\n' }, TODAY));
    expect(check.problems).toContainEqual(expect.stringContaining("new violation: commands/handler -> terrain (core-imports-domain)"));
  });

  it("fails when a baseline entry no longer occurs, so the baseline only shrinks", () => {
    const fixed = { ...FILES, "tree.py": '"""Tree."""\n' };
    const check = checkBoundaries(tree(fixed, TODAY));
    expect(check.problems).toEqual([]);
    expect(check.stale).toEqual([`in the baseline but no longer occurs: tree -> terrain (domain-imports-domain); run ${UPDATE_COMMAND} so the baseline shrinks`]);
  });

  it("fails on a module that matches no layer or several", () => {
    const none = checkBoundaries(tree({ ...FILES, "stray.py": '"""Stray."""\n' }, TODAY));
    expect(none.problems.some((problem) => problem.endsWith("stray.py: matches no layer rule in scripts/boundary-layers.json"))).toBe(true);
    const twice = { layers: [...LAYERS.layers, { id: "again", kind: "domain", blurb: "Again.", match: ["^py:util$"] }] };
    const several = checkBoundaries(tree(FILES, TODAY, twice));
    expect(several.problems.some((problem) => problem.includes("util.py: matches several layers (core, again)"))).toBe(true);
  });
});

describe("the core stays within its size budget", () => {
  it("passes at the budget and fails on more lines or another module in the core", () => {
    expect(checkBoundaries(tree(FILES, TODAY)).problems).toEqual([]);
    const lines = checkBoundaries(tree({ ...FILES, "handler.py": `${FILES["handler.py"]}x = 1\n` }, TODAY));
    expect(lines.problems).toEqual(["the core has 13 lines, over its budget of 12; move code out of the core, the budget never grows"]);
    const core = { layers: [{ ...LAYERS.layers[0], match: ["^py:(__init__|handler|util|extra_core)$"] }, ...LAYERS.layers.slice(1)] };
    const modules = checkBoundaries(tree({ ...FILES, "extra_core.py": '"""Core."""\n' }, { ...TODAY, coreBudget: { modules: 3, lines: 100 } }, core));
    expect(modules.problems).toEqual(["the core has 4 modules, over its budget of 3; move code out of the core, the budget never grows"]);
  });

  it("holds the real core within the committed budget", () => {
    const baseline = readBaseline();
    const check = checkBoundaries();
    expect(check.size.modules).toBeLessThanOrEqual(baseline?.coreBudget.modules ?? 0);
    expect(check.size.lines).toBeLessThanOrEqual(baseline?.coreBudget.lines ?? 0);
  });
});
