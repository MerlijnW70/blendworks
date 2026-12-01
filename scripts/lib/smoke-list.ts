export type SceneScript = { name: string; script: string };

export type Scene = SceneScript & { env?: Record<string, string> };

export const SCENES: Scene[] = [
  { name: "dawn-pond", script: "scenes/dawn_pond.py" },
  { name: "river-closeup", script: "scenes/river_closeup.py" },
  { name: "golden-hour-oak", script: "scenes/golden_hour_oak.py" },
  { name: "liquid-lake", script: "scenes/liquid_lake.py" },
  { name: "product-still-life", script: "scenes/product_still_life.py" },
  { name: "prop-families", script: "scenes/prop_families.py" },
  { name: "textile-room", script: "scenes/textile_room.py" },
  { name: "interior-room", script: "scenes/interior_room.py" },
  { name: "rainy-valley", script: "scenes/rainy_valley.py" },
  { name: "engine-studio", script: "scenes/engine_studio.py" },
];

export const SMOKE_ENTRIES = ["scripts/smoke-scenes.mjs", "scripts/lib/smoke-scene.py"];
