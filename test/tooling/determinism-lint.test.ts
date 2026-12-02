import { describe, expect, it } from "vitest";
import { repoSource } from "../../scripts/lib/dep-graph.js";
import { findingLine, lintFiles, lintText } from "../../scripts/lib/determinism-lint.js";

const PACK = "bridge/blendworks_bridge/packs/shape/shape.py";
const CORE = "bridge/blendworks_bridge/core/locks.py";
const KERNEL = "kernels/src/flow.rs";

const rules = (file: string, text: string): string[] => lintText(file, text).map((finding) => finding.rule);

describe("the determinism lint", () => {
  it("finds no known non-deterministic pattern in the core, the packs or the kernels", () => {
    const source = repoSource();
    expect(lintFiles(source.files, source.read).map(findingLine)).toEqual([]);
  });

  it("fails on unseeded random draws and accepts a generator seeded from the call", () => {
    expect(rules(PACK, "x = random.random()\ny = numpy.random.rand(3)\nz = numpy.random.default_rng()\n")).toEqual(["unseeded-random", "unseeded-random", "unseeded-random"]);
    expect(rules(PACK, "rng = numpy.random.default_rng(seed)\nx = rng.random()\nr = random.Random(seed)\n")).toEqual([]);
  });

  it("fails on iterating a set or summing over one, and accepts sorted sets and ordered keys", () => {
    expect(rules(PACK, "for face in {face for vert in moved for face in vert.link_faces}:\n    pass\n")).toEqual(["set-order"]);
    expect(rules(PACK, "total = sum(weights[name] for name in set(a) | set(b))\n")).toEqual(["set-order"]);
    expect(rules(PACK, "names = set(entry) | set(mean)\n")).toEqual(["set-order"]);
    expect(rules(PACK, "marks = sorted(set(grid) | set(offsets))\nfor face in dict.fromkeys(faces):\n    pass\n")).toEqual([]);
  });

  it("fails on the wall clock where results are made, not in host bookkeeping", () => {
    expect(rules(PACK, "stamp = time.time()\nwhen = datetime.datetime.now()\n")).toEqual(["wall-clock", "wall-clock"]);
    expect(rules(CORE, "since = int(time.time())\n")).toEqual([]);
    expect(rules(PACK, "started = time.perf_counter()\n")).toEqual([]);
  });

  it("fails on a parallel float reduction in a kernel and accepts a sequential one", () => {
    expect(rules(KERNEL, "let total: f64 = heights.par_iter().map(|h| h * 2.0).sum();\n")).toEqual(["parallel-float-reduction"]);
    expect(rules(KERNEL, "let total: f64 = heights.iter().map(|h| h * 2.0).sum();\n")).toEqual([]);
  });
});
