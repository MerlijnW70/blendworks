import { describe, expect, it } from "vitest";
import { lodRenderSettings, PACKAGE_RENDER_BUDGET } from "../../src/package/blender-stages.js";
import { JUDGE_RENDER, renderProfile, TEST_RENDER, TEST_RENDER_VARIABLE } from "../../src/judge/render-profile.js";

describe("the LOD-against-LOD0 renders of a package", () => {
  it("keep 512 px crops and 16 samples outside the test suite", () => {
    expect(lodRenderSettings(renderProfile({}))).toEqual({ maxCrop: 512, samples: 16 });
    expect(lodRenderSettings(JUDGE_RENDER)).toEqual({ maxCrop: PACKAGE_RENDER_BUDGET.maxCrop, samples: PACKAGE_RENDER_BUDGET.samples });
    expect(PACKAGE_RENDER_BUDGET).toEqual({ maxSamplePixels: 256 * 1024 * 1024, maxCrop: 512, samples: 16 });
  });

  it("follow the test render profile under the test suite, as the judge's views do", () => {
    expect(lodRenderSettings(renderProfile({ [TEST_RENDER_VARIABLE]: "test" }))).toEqual({ maxCrop: 256, samples: 4 });
  });
});
