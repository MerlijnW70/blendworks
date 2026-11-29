export type ImageStats = {
  size: [number, number];
  mean_luminance: number;
  std_luminance: number;
  histogram: number[];
  grid: [number, number, number][];
  non_finite: number;
};

export type Tolerances = { cellColour: number; cellLuminance: number; histogram: number; meanLuminance: number };

export const TOLERANCES: Tolerances = { cellColour: 0.06, cellLuminance: 0.05, histogram: 0.05, meanLuminance: 0.01 };

export const CELLS = 64;
export const NEAR_BLACK = 0.02;
export const NEAR_WHITE = 0.98;
export const UNIFORM_SPREAD = 0.01;

export type Comparison = { cellColour: number; cellLuminance: number; histogram: number; meanLuminance: number; cellsOff: number; failures: string[] };

const LUMA = [0.2126, 0.7152, 0.0722] as const;

export function luminance(cell: readonly number[]): number {
  return LUMA[0] * (cell[0] as number) + LUMA[1] * (cell[1] as number) + LUMA[2] * (cell[2] as number);
}

export function sanity(name: string, stats: ImageStats): string[] {
  const found: string[] = [];
  if (stats.non_finite > 0) found.push(`${name}: ${stats.non_finite} NaN or Inf pixels`);
  if (stats.mean_luminance < NEAR_BLACK) found.push(`${name}: near-black image (mean luminance ${stats.mean_luminance})`);
  if (stats.mean_luminance > NEAR_WHITE) found.push(`${name}: near-white image (mean luminance ${stats.mean_luminance})`);
  if (stats.std_luminance < UNIFORM_SPREAD) found.push(`${name}: a single colour (luminance spread ${stats.std_luminance})`);
  return found;
}

export function compareImage(name: string, reference: ImageStats, current: ImageStats, tolerances: Tolerances = TOLERANCES): Comparison {
  const failures: string[] = [];
  if (reference.size[0] !== current.size[0] || reference.size[1] !== current.size[1]) {
    failures.push(`${name}: size ${current.size.join("x")}, reference ${reference.size.join("x")}`);
    return { cellColour: 0, cellLuminance: 0, histogram: 0, meanLuminance: 0, cellsOff: 0, failures };
  }
  let cellColour = 0;
  let cellLuminance = 0;
  let cellsOff = 0;
  reference.grid.forEach((cell, index) => {
    const now = current.grid[index] as [number, number, number];
    const colour = Math.max(...cell.map((value, channel) => Math.abs(value - (now[channel] as number))));
    const light = Math.abs(luminance(cell) - luminance(now));
    cellColour = Math.max(cellColour, colour);
    cellLuminance = Math.max(cellLuminance, light);
    if (colour > tolerances.cellColour || light > tolerances.cellLuminance) cellsOff += 1;
  });
  const histogram = 0.5 * reference.histogram.reduce((sum, value, bin) => sum + Math.abs(value - (current.histogram[bin] as number)), 0);
  const meanLuminance = Math.abs(reference.mean_luminance - current.mean_luminance);
  if (cellColour > tolerances.cellColour) failures.push(`${name}: a grid cell changed colour by ${cellColour.toFixed(4)} (tolerance ${tolerances.cellColour})`);
  if (cellLuminance > tolerances.cellLuminance) failures.push(`${name}: a grid cell changed luminance by ${cellLuminance.toFixed(4)} (tolerance ${tolerances.cellLuminance})`);
  if (histogram > tolerances.histogram) failures.push(`${name}: luminance histogram distance ${histogram.toFixed(4)} (tolerance ${tolerances.histogram})`);
  if (meanLuminance > tolerances.meanLuminance) failures.push(`${name}: mean luminance changed by ${meanLuminance.toFixed(4)} (tolerance ${tolerances.meanLuminance})`);
  return { cellColour, cellLuminance, histogram, meanLuminance, cellsOff, failures };
}

export function compareScene(reference: Record<string, ImageStats>, current: Record<string, ImageStats>, tolerances: Tolerances = TOLERANCES): { failures: string[]; images: Record<string, Comparison> } {
  const failures: string[] = [];
  const images: Record<string, Comparison> = {};
  for (const name of Object.keys(reference)) {
    const now = current[name];
    if (now === undefined) failures.push(`${name}: not rendered, the reference has it`);
    else {
      images[name] = compareImage(name, reference[name] as ImageStats, now, tolerances);
      failures.push(...images[name].failures);
    }
  }
  for (const name of Object.keys(current)) if (reference[name] === undefined) failures.push(`${name}: rendered but not in the reference`);
  return { failures, images };
}

export function describeChange(comparison: Comparison): string {
  return `max cell colour ${comparison.cellColour.toFixed(4)}, max cell luminance ${comparison.cellLuminance.toFixed(4)}, histogram ${comparison.histogram.toFixed(4)}, mean luminance ${comparison.meanLuminance.toFixed(4)}, ${comparison.cellsOff} of ${CELLS} cells beyond tolerance`;
}
