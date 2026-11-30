import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { BASELINE_PATH, BRIDGE_FOLDER, bridgeModules, checkBoundaries, UPDATE_COMMAND, readBaseline, relativeImports, type Baseline } from "../../scripts/lib/boundaries.js";

const made: string[] = [];

const MANIFEST = (id: string, layer: string): string => `id = "${id}"\nversion = "1.0.0"\nlayer = "${layer}"\ncore = ">=1,<2"\nrequires = []\ncommands = []\n`;

const FILES: Record<string, string> = {
  "core/handler.py": '"""Handler."""\n\nfrom .util import clamp\n',
  "core/util.py": '"""Util."""\n\n\ndef clamp(value):\n    return value\n',
  "core/commands/__init__.py": '"""Commands."""\n',
  "packs/modelling/pack.toml": MANIFEST("modelling", "foundation"),
  "packs/modelling/shapes.py": '"""Shapes."""\n\nfrom ...core.util import clamp\n',
  "packs/terrain/pack.toml": MANIFEST("terrain", "domain"),
  "packs/terrain/terrain.py": '"""Terrain."""\n\nfrom ..modelling.shapes import build\nfrom ...core.util import clamp\n',
  "packs/vegetation/pack.toml": MANIFEST("vegetation", "domain"),
  "packs/vegetation/tree.py": '"""Tree."""\n\nfrom ..terrain.terrain import ground\n',
  "packs/vegetation/commands/trees.py": '"""Trees."""\n\nfrom ....core import util\nfrom . import trees_more\n',
  "packs/vegetation/commands/trees_more.py": '"""More trees."""\n',
};

function tree(files: Record<string, string> = FILES, baseline?: Baseline): string {
  const root = mkdtempSync(join(tmpdir(), "blendworks-boundaries-"));
  made.push(root);
  const write = (path: string, text: string): void => {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  };
  for (const [path, text] of Object.entries(files)) write(`${BRIDGE_FOLDER}/${path}`, text);
  if (baseline !== undefined) write(BASELINE_PATH, JSON.stringify(baseline));
  return root;
}

const TODAY: Baseline = { violations: [{ importer: "packs/vegetation/tree", imported: "packs/terrain/terrain", rule: "domain-imports-domain" }], coreBudget: { modules: 3, lines: 12 } };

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
    expect(check.result.violations.some((violation) => violation.importer.includes("/commands/"))).toBe(true);
    expect(check.result.violations.some((violation) => !violation.importer.includes("/commands/"))).toBe(true);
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

  it("gives every real module the layer of its folder, core/ or packs/<id>/, and every pack a manifest with its layer", () => {
    expect(checkBoundaries().problems.filter((problem) => /sits outside|pack\.toml/.test(problem))).toEqual([]);
    const modules = bridgeModules();
    expect(modules.every((module) => module.layer !== undefined)).toBe(true);
    expect(new Set(modules.map((module) => module.layer)).size).toBeGreaterThan(2);
  });

  it("accepts a tree that matches its baseline and names the one known violation", () => {
    const check = checkBoundaries(tree(FILES, TODAY));
    expect(check.problems).toEqual([]);
    expect(check.stale).toEqual([]);
    expect(check.result.rules.get("domain-imports-domain")).toBe(1);
    expect(check.result.pairs.get("vegetation -> terrain")).toBe(1);
  });

  it("fails on a new forbidden import: the core into a pack, a foundation into a domain, a domain into a domain", () => {
    const core = checkBoundaries(tree({ ...FILES, "core/util.py": `${FILES["core/util.py"]}\nfrom ..packs.terrain.terrain import ground\n` }, TODAY));
    expect(core.problems).toContainEqual(expect.stringContaining("new violation: core/util -> packs/terrain/terrain (core-imports-domain)"));
    const foundation = checkBoundaries(tree({ ...FILES, "packs/modelling/shapes.py": `${FILES["packs/modelling/shapes.py"]}from ..terrain.terrain import ground\n` }, TODAY));
    expect(foundation.problems).toContainEqual(expect.stringContaining("new violation: packs/modelling/shapes -> packs/terrain/terrain (foundation-imports-domain)"));
    const domain = checkBoundaries(tree({ ...FILES, "packs/terrain/terrain.py": `${FILES["packs/terrain/terrain.py"]}from ..vegetation.tree import oak\n` }, TODAY));
    expect(domain.problems).toContainEqual(expect.stringContaining("new violation: packs/terrain/terrain -> packs/vegetation/tree (domain-imports-domain)"));
    const sideways = checkBoundaries(tree({ ...FILES, "packs/modelling/shapes.py": `${FILES["packs/modelling/shapes.py"]}from .extra import more\n`, "packs/modelling/extra.py": '"""Extra."""\n' }, TODAY));
    expect(sideways.problems).toEqual([]);
  });

  it("fails on a forbidden import from a command module, by its path in the commands folder", () => {
    const check = checkBoundaries(tree({ ...FILES, "core/commands/handler.py": '"""Handler."""\n\nfrom ...packs.terrain import terrain\n' }, TODAY));
    expect(check.problems).toContainEqual(expect.stringContaining("new violation: core/commands/handler -> packs/terrain/terrain (core-imports-domain)"));
  });

  it("fails on any import of a pack by the core, even one the baseline lists", () => {
    const files = { ...FILES, "core/util.py": `${FILES["core/util.py"]}\nfrom ..packs.terrain.terrain import ground\n` };
    const listed: Baseline = { coreBudget: { modules: 3, lines: 14 }, violations: [...TODAY.violations, { importer: "core/util", imported: "packs/terrain/terrain", rule: "core-imports-domain" }] };
    const check = checkBoundaries(tree(files, listed));
    expect(check.problems).toEqual(["the core imports a pack: core/util -> packs/terrain/terrain; the core never imports a pack, a pack adds to a core hook instead"]);
  });

  it("finds no import of a pack anywhere in the real core", () => {
    expect(checkBoundaries().result.violations.filter((violation) => violation.importer.startsWith("core/"))).toEqual([]);
  });

  it("fails when a baseline entry no longer occurs, so the baseline only shrinks", () => {
    const fixed = { ...FILES, "packs/vegetation/tree.py": '"""Tree."""\n' };
    const check = checkBoundaries(tree(fixed, TODAY));
    expect(check.problems).toEqual([]);
    expect(check.stale).toEqual([`in the baseline but no longer occurs: packs/vegetation/tree -> packs/terrain/terrain (domain-imports-domain); run ${UPDATE_COMMAND} so the baseline shrinks`]);
  });

  it("fails on a module outside core/ and packs/<id>/, and on a pack without a manifest or with an unknown layer", () => {
    const outside = checkBoundaries(tree({ ...FILES, "stray.py": '"""Stray."""\n', "packs/loose.py": '"""Loose."""\n' }, TODAY));
    expect(outside.problems).toContain(`${BRIDGE_FOLDER}/stray.py: sits outside core/ and packs/<id>/; every bridge module lives in the folder of its layer`);
    expect(outside.problems).toContain(`${BRIDGE_FOLDER}/packs/loose.py: sits outside core/ and packs/<id>/; every bridge module lives in the folder of its layer`);
    const bare = checkBoundaries(tree({ ...FILES, "packs/sky/sky.py": '"""Sky."""\n', "packs/rocks/pack.toml": MANIFEST("rocks", "kernel") }, TODAY));
    expect(bare.problems).toContain(`${BRIDGE_FOLDER}/packs/sky/pack.toml: missing, or its layer is not foundation or domain`);
    expect(bare.problems).toContain(`${BRIDGE_FOLDER}/packs/rocks/pack.toml: missing, or its layer is not foundation or domain`);
  });
});

describe("the core stays within its size budget", () => {
  it("passes at the budget and fails on more lines or another module in the core", () => {
    expect(checkBoundaries(tree(FILES, TODAY)).problems).toEqual([]);
    const lines = checkBoundaries(tree({ ...FILES, "core/handler.py": `${FILES["core/handler.py"]}x = 1\n` }, TODAY));
    expect(lines.problems).toEqual(["the core has 13 lines, over its budget of 12; move code out of the core, the budget never grows"]);
    const modules = checkBoundaries(tree({ ...FILES, "core/extra_core.py": '"""Core."""\n' }, { ...TODAY, coreBudget: { modules: 3, lines: 100 } }));
    expect(modules.problems).toEqual(["the core has 4 modules, over its budget of 3; move code out of the core, the budget never grows"]);
  });

  it("holds the real core within the committed budget", () => {
    const baseline = readBaseline();
    const check = checkBoundaries();
    expect(check.size.modules).toBeLessThanOrEqual(baseline?.coreBudget.modules ?? 0);
    expect(check.size.lines).toBeLessThanOrEqual(baseline?.coreBudget.lines ?? 0);
  });
});
