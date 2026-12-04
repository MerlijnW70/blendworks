import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { BASELINE_PATH, BRIDGE_FOLDER, bridgeModules, checkBoundaries, PACKS_FOLDER, readLayers, UPDATE_COMMAND, readBaseline, relativeImports, type Baseline } from "../../scripts/lib/boundaries.js";
import { repoRoot } from "../../scripts/lib/paths.js";

const made: string[] = [];

const MANIFEST = (id: string, layer: string, requires: string[] = [], reasons = ""): string =>
  `id = "${id}"\nversion = "1.0.0"\nlayer = "${layer}"\ncore = ">=1,<2"\nrequires = [${requires.map((name) => `"${name}"`).join(", ")}]\ncommands = []\n${reasons === "" ? "" : `\n[reasons]\n${reasons}`}`;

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

  it("finds the imports of the real bridge across packs, from a command module and a bridge module alike", () => {
    const across = bridgeModules().filter((module) => module.imports.some((target) => target.split("/")[1] !== module.id.split("/")[1] && target.startsWith("packs/")));
    expect(across.some((module) => module.id.includes("/commands/"))).toBe(true);
    expect(across.some((module) => !module.id.includes("/commands/"))).toBe(true);
  });
});

describe("the layers keep to their import rules", () => {
  it("passes on the real bridge with no violation and an empty committed baseline", () => {
    const check = checkBoundaries();
    expect(check.problems).toEqual([]);
    expect(check.stale).toEqual([]);
    expect(check.result.violations).toEqual([]);
    expect(readBaseline()?.violations).toEqual([]);
    expect(check.text).toMatch(/^violations: 0\n/);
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

  it("fails on a new forbidden import: the core into a pack, a foundation into a domain, a pack into a pack of its layer it does not require", () => {
    const core = checkBoundaries(tree({ ...FILES, "core/util.py": `${FILES["core/util.py"]}\nfrom ..packs.terrain.terrain import ground\n` }, TODAY));
    expect(core.problems).toContainEqual(expect.stringContaining("new violation: core/util -> packs/terrain/terrain (core-imports-domain)"));
    const foundation = checkBoundaries(tree({ ...FILES, "packs/modelling/shapes.py": `${FILES["packs/modelling/shapes.py"]}from ..terrain.terrain import ground\n` }, TODAY));
    expect(foundation.problems).toContainEqual(expect.stringContaining("new violation: packs/modelling/shapes -> packs/terrain/terrain (foundation-imports-domain)"));
    const domain = checkBoundaries(tree({ ...FILES, "packs/terrain/terrain.py": `${FILES["packs/terrain/terrain.py"]}from ..vegetation.tree import oak\n` }, TODAY));
    expect(domain.problems).toContainEqual(expect.stringContaining("new violation: packs/terrain/terrain -> packs/vegetation/tree (domain-imports-domain)"));
    const rig = '"""Rig."""\n\nfrom ..modelling.shapes import build\n';
    const foundations = checkBoundaries(tree({ ...FILES, "packs/render/pack.toml": MANIFEST("render", "foundation"), "packs/render/rig.py": rig }, TODAY));
    expect(foundations.problems).toContainEqual(expect.stringContaining("new violation: packs/render/rig -> packs/modelling/shapes (foundation-imports-foundation)"));
    const declared = checkBoundaries(tree({ ...FILES, "packs/render/pack.toml": MANIFEST("render", "foundation", ["modelling"]), "packs/render/rig.py": rig }, TODAY));
    expect(declared.problems).toEqual([]);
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

describe("domain packs declare the domain packs they import", () => {
  const EMPTY: Baseline = { violations: [], coreBudget: TODAY.coreBudget };
  const domains = (vegetation: string[], terrain: string[] = [], reasons = ""): Record<string, string> => ({
    ...FILES,
    "packs/vegetation/pack.toml": MANIFEST("vegetation", "domain", vegetation, reasons),
    "packs/terrain/pack.toml": MANIFEST("terrain", "domain", terrain),
  });
  const more = { "packs/sky/pack.toml": MANIFEST("sky", "domain"), "packs/rocks/pack.toml": MANIFEST("rocks", "domain") };
  const tooMany = (missing: string): string => `${PACKS_FOLDER}/vegetation/pack.toml: requires 3 domain packs, more than 2, without a reason for ${missing} under [reasons]`;

  it("passes a domain import the importer's manifest requires, and fails the same import undeclared", () => {
    const declared = checkBoundaries(tree(domains(["terrain"]), EMPTY));
    expect(declared.problems).toEqual([]);
    expect(declared.result.violations).toEqual([]);
    const undeclared = checkBoundaries(tree(domains([]), EMPTY));
    expect(undeclared.problems).toEqual(["new violation: packs/vegetation/tree -> packs/terrain/terrain (domain-imports-domain); remove the import, the baseline never grows"]);
  });

  it("fails on packs that require each other in a cycle, even with no import between them", () => {
    const check = checkBoundaries(tree(domains(["terrain"], ["vegetation"]), EMPTY));
    expect(check.problems).toEqual(["the packs require each other in a cycle: terrain -> vegetation -> terrain"]);
  });

  it("fails on a domain pack requiring more than two domain packs unless the manifest gives a reason for each", () => {
    expect(checkBoundaries(tree({ ...domains(["terrain", "sky", "rocks", "modelling"]), ...more }, EMPTY)).problems).toEqual([tooMany("terrain, sky, rocks")]);
    const partly = 'terrain = "trees stand on it"\nsky = "leaves read the sun"\n';
    expect(checkBoundaries(tree({ ...domains(["terrain", "sky", "rocks"], [], partly), ...more }, EMPTY)).problems).toEqual([tooMany("rocks")]);
    const reasoned = `${partly}rocks = "roots grip the stones"\n`;
    expect(checkBoundaries(tree({ ...domains(["terrain", "sky", "rocks"], [], reasoned), ...more }, EMPTY)).problems).toEqual([]);
  });

  it("fails on a required pack that does not exist and on a foundation pack requiring a domain pack", () => {
    const files = { ...FILES, "packs/modelling/pack.toml": MANIFEST("modelling", "foundation", ["terrain"]), "packs/vegetation/pack.toml": MANIFEST("vegetation", "domain", ["glaciers"]) };
    const check = checkBoundaries(tree(files, TODAY));
    expect(check.problems).toContain(`${PACKS_FOLDER}/modelling/pack.toml: requires the domain pack terrain; a foundation pack requires foundation packs only`);
    expect(check.problems).toContain(`${PACKS_FOLDER}/vegetation/pack.toml: requires glaciers, which is no pack`);
  });

  it("keeps the real domain edges to the declared few, each with its reason, and no pack requiring a cycle", () => {
    const layers = readLayers();
    const kinds = new Map(layers.map((layer) => [layer.id, layer.kind]));
    const edges = layers.flatMap((layer) => layer.requires.filter((other) => layer.kind === "domain" && kinds.get(other) === "domain").map((other) => [layer, other] as const));
    expect(edges.map(([layer, other]) => `${layer.id} -> ${other}`).sort()).toEqual(["cad -> products", "cad -> textiles", "cover -> terrain", "forest -> terrain", "forest -> trees", "liquids -> sky", "liquids -> terrain", "organic -> cad", "places -> sky", "sky -> terrain", "terrain -> rocks"]);
    for (const [layer, other] of edges) expect(layer.reasons[other], `${layer.id} -> ${other}`).toMatch(/^\S+( \S+){4,}/);
    expect(checkBoundaries().problems).toEqual([]);
  });

  it("gives every pack a bridge test file that imports it", () => {
    const folder = join(repoRoot, "bridge", "tests");
    const tests = readdirSync(folder).filter((name) => /^test_.*\.py$/.test(name)).map((name) => readFileSync(join(folder, name), "utf8"));
    const packs = readLayers().filter((layer) => layer.kind !== "core").map((layer) => layer.id);
    expect(packs).toEqual(expect.arrayContaining(["trees", "cover", "forest", "rocks", "terrain"]));
    expect(packs.filter((id) => !tests.some((text) => text.includes(`blendworks_bridge.packs.${id}`)))).toEqual([]);
  });
});
