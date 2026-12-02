use crate::error::{check, KernelResult};
use crate::grid::Grid;

pub struct IceLaw {
    pub stiffness: f64,
    pub equilibrium_line: f64,
    pub balance_gradient: f64,
    pub most_accumulation: f64,
    pub years: f64,
    pub courant: f64,
    pub most_step: f64,
    pub most_steps: usize,
}

fn corner_diffusivity(grid: &Grid, bed: &[f64], thickness: &[f64], stiffness: f64, row: usize, column: usize) -> f64 {
    let columns = grid.columns;
    let a = row * columns + column;
    let b = a + 1;
    let c = a + columns;
    let d = c + 1;
    let surface = |cell: usize| bed[cell] + thickness[cell];
    let slope_x = ((surface(b) - surface(a)) + (surface(d) - surface(c))) / (2.0 * grid.spacing_x);
    let slope_y = ((surface(c) - surface(a)) + (surface(d) - surface(b))) / (2.0 * grid.spacing_y);
    let mean = 0.25 * (thickness[a] + thickness[b] + thickness[c] + thickness[d]);
    let fifth = mean * mean * mean * mean * mean;
    stiffness * fifth * (slope_x * slope_x + slope_y * slope_y)
}

fn balance(law: &IceLaw, surface: f64) -> f64 {
    (law.balance_gradient * (surface - law.equilibrium_line)).min(law.most_accumulation)
}

struct Axis {
    stride: usize,
    lines: usize,
    length: usize,
    spacing: f64,
}

struct Faces<'a> {
    corners: &'a [f64],
    rows: usize,
    columns: usize,
}

impl Faces<'_> {
    fn corner(&self, row: isize, column: isize) -> f64 {
        let row = row.clamp(0, self.rows as isize - 2) as usize;
        let column = column.clamp(0, self.columns as isize - 2) as usize;
        self.corners[row * (self.columns - 1) + column]
    }

    fn after(&self, cell: usize, stride: usize) -> f64 {
        let (row, column) = ((cell / self.columns) as isize, (cell % self.columns) as isize);
        if stride == 1 {
            0.5 * (self.corner(row - 1, column) + self.corner(row, column))
        } else {
            0.5 * (self.corner(row, column - 1) + self.corner(row, column))
        }
    }
}

fn start_of(axis: &Axis, other: &Axis, line: usize) -> usize {
    line * other.stride
}

#[allow(clippy::too_many_arguments)]
fn sweep(axis: &Axis, other: &Axis, faces: &Faces, bed: &[f64], source: &[f64], outlet: &[f64], law: &IceLaw, dt: f64, target: &mut [f64]) {
    let n = axis.length;
    let mut lower = vec![0.0; n];
    let mut diagonal = vec![0.0; n];
    let mut upper = vec![0.0; n];
    let mut right = vec![0.0; n];
    for line in 0..axis.lines {
        let first = start_of(axis, other, line);
        for k in 0..n {
            let cell = first + k * axis.stride;
            if outlet[cell] > 0.0 {
                lower[k] = 0.0;
                upper[k] = 0.0;
                diagonal[k] = 1.0;
                right[k] = 0.0;
                continue;
            }
            let scale = dt / (axis.spacing * axis.spacing);
            let ahead = if k + 1 < n { faces.after(cell, axis.stride) * scale } else { 0.0 };
            let behind = if k > 0 { faces.after(cell - axis.stride, axis.stride) * scale } else { 0.0 };
            let mut known = source[cell];
            if k + 1 < n {
                known += ahead * (bed[cell + axis.stride] - bed[cell]);
            }
            if k > 0 {
                known -= behind * (bed[cell] - bed[cell - axis.stride]);
            }
            let across = dt / (other.spacing * other.spacing);
            let position = (cell / other.stride) % other.length.max(1);
            let here = bed[cell] + source[cell];
            if position + 1 < other.length {
                let up = faces.after(cell, other.stride) * across;
                known += up * ((bed[cell + other.stride] + source[cell + other.stride]) - here);
            }
            if position > 0 {
                let down = faces.after(cell - other.stride, other.stride) * across;
                known -= down * (here - (bed[cell - other.stride] + source[cell - other.stride]));
            }
            known += dt * balance(law, here);
            lower[k] = -behind;
            upper[k] = -ahead;
            diagonal[k] = 1.0 + ahead + behind;
            right[k] = known;
        }
        for k in 1..n {
            let factor = lower[k] / diagonal[k - 1];
            diagonal[k] -= factor * upper[k - 1];
            right[k] -= factor * right[k - 1];
        }
        let mut next = 0.0;
        for k in (0..n).rev() {
            let value = if k + 1 < n { (right[k] - upper[k] * next) / diagonal[k] } else { right[k] / diagonal[k] };
            next = value;
            let cell = first + k * axis.stride;
            target[cell] = if outlet[cell] > 0.0 { 0.0 } else { value.max(0.0) };
        }
    }
}

pub fn shallow_ice(grid: &Grid, bed: &[f64], start: &[f64], outlet: &[f64], law: &IceLaw, thickness: &mut [f64], flux: &mut [f64]) -> KernelResult<usize> {
    let count = grid.count();
    grid.expect_len("bed", bed.len(), 1)?;
    grid.expect_len("start", start.len(), 1)?;
    grid.expect_len("outlet", outlet.len(), 1)?;
    grid.expect_len("thickness", thickness.len(), 1)?;
    grid.expect_len("flux", flux.len(), 1)?;
    check(law.stiffness.is_finite() && law.stiffness > 0.0, || format!("the ice stiffness must be above 0, got {}", law.stiffness))?;
    check(law.years.is_finite() && law.years >= 0.0, || format!("years must be at least 0, got {}", law.years))?;
    check(law.courant > 0.0 && law.courant <= 0.25, || format!("the courant number must be in (0, 0.25], got {}", law.courant))?;
    check(law.most_step.is_finite() && law.most_step > 0.0, || format!("the longest step must be above 0 years, got {}", law.most_step))?;
    check(grid.rows >= 2 && grid.columns >= 2, || "the ice grid needs at least 2 x 2 cells".to_string())?;
    let rows = grid.rows;
    let columns = grid.columns;
    thickness.copy_from_slice(start);
    let mut corners = vec![0.0; (rows - 1) * (columns - 1)];
    let mut half = vec![0.0; count];
    let mut elapsed = 0.0;
    let mut steps = 0;
    let smallest = grid.spacing_x.min(grid.spacing_y);
    let along_x = Axis { stride: 1, lines: rows, length: columns, spacing: grid.spacing_x };
    let along_y = Axis { stride: columns, lines: columns, length: rows, spacing: grid.spacing_y };
    while elapsed < law.years && steps < law.most_steps {
        let mut largest: f64 = 0.0;
        for row in 0..rows - 1 {
            for column in 0..columns - 1 {
                let value = corner_diffusivity(grid, bed, thickness, law.stiffness, row, column);
                corners[row * (columns - 1) + column] = value;
                largest = largest.max(value);
            }
        }
        let stable = if largest > 0.0 { law.courant * smallest * smallest / largest } else { law.most_step };
        let dt = stable.min(law.most_step).min(law.years - elapsed);
        let faces = Faces { corners: &corners, rows, columns };
        sweep(&along_x, &along_y, &faces, bed, thickness, outlet, law, 0.5 * dt, &mut half);
        sweep(&along_y, &along_x, &faces, bed, &half, outlet, law, 0.5 * dt, thickness);
        elapsed += dt;
        steps += 1;
    }
    for row in 0..rows {
        for column in 0..columns {
            let cell = row * columns + column;
            let mut gradient_x = 0.0;
            let mut gradient_y = 0.0;
            let mut weight = 0.0;
            for (r, c) in [(row as isize - 1, column as isize - 1), (row as isize - 1, column as isize), (row as isize, column as isize - 1), (row as isize, column as isize)] {
                if r < 0 || c < 0 || r as usize >= rows - 1 || c as usize >= columns - 1 {
                    continue;
                }
                let (r, c) = (r as usize, c as usize);
                let a = r * columns + c;
                let surface = |cell: usize| bed[cell] + thickness[cell];
                let slope_x = ((surface(a + 1) - surface(a)) + (surface(a + columns + 1) - surface(a + columns))) / (2.0 * grid.spacing_x);
                let slope_y = ((surface(a + columns) - surface(a)) + (surface(a + columns + 1) - surface(a + 1))) / (2.0 * grid.spacing_y);
                let value = corners[r * (columns - 1) + c];
                gradient_x += value * slope_x;
                gradient_y += value * slope_y;
                weight += 1.0;
            }
            flux[cell] = if weight > 0.0 { (gradient_x * gradient_x + gradient_y * gradient_y).sqrt() / weight } else { 0.0 };
        }
    }
    Ok(steps)
}
