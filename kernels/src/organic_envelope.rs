use crate::cad_distance::{closest_on_triangle, dot, sub, D3};
use crate::error::{KernelError, KernelResult};
use crate::organic_grid::{by_planes, Grid3};

const SEED_REACH: f64 = 2.0;
const SWEEP_ROUNDS: usize = 2;
const NONE: f32 = f32::NAN;

pub struct Surface<'a> {
    pub coords: &'a [f64],
    pub triangles: &'a [i32],
}

impl<'a> Surface<'a> {
    pub fn checked(coords: &'a [f64], triangles: &'a [i32]) -> KernelResult<Surface<'a>> {
        if coords.len() % 3 != 0 || triangles.len() % 3 != 0 || triangles.is_empty() {
            return Err(KernelError::invalid("the envelope needs whole xyz coordinates and at least one triangle"));
        }
        let vertices = (coords.len() / 3) as i64;
        if let Some(bad) = triangles.iter().find(|&&index| index < 0 || index as i64 >= vertices) {
            return Err(KernelError::invalid(format!("triangle vertex {} lies outside the {} vertices", bad, vertices)));
        }
        if !coords.iter().all(|value| value.is_finite()) {
            return Err(KernelError::invalid("the envelope coordinates must be finite"));
        }
        Ok(Surface { coords, triangles })
    }

    pub fn len(&self) -> usize {
        self.triangles.len() / 3
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    pub fn corner(&self, triangle: usize, corner: usize) -> D3 {
        let index = self.triangles[triangle * 3 + corner] as usize * 3;
        [self.coords[index], self.coords[index + 1], self.coords[index + 2]]
    }

    pub fn corners(&self, triangle: usize) -> [D3; 3] {
        [self.corner(triangle, 0), self.corner(triangle, 1), self.corner(triangle, 2)]
    }
}

fn raw_edge_value(a: [f64; 2], b: [f64; 2], p: [f64; 2]) -> f64 {
    (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
}

fn edge_value(a: [f64; 2], b: [f64; 2], p: [f64; 2]) -> f64 {
    if (a[0], a[1]) <= (b[0], b[1]) {
        raw_edge_value(a, b, p)
    } else {
        -raw_edge_value(b, a, p)
    }
}

fn owns_edge(a: [f64; 2], b: [f64; 2]) -> bool {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    dy > 0.0 || (dy == 0.0 && dx < 0.0)
}

fn inside_edge(value: f64, a: [f64; 2], b: [f64; 2]) -> bool {
    value > 0.0 || (value == 0.0 && owns_edge(a, b))
}

struct Crossing {
    column: usize,
    z: f64,
    turn: i32,
}

fn triangle_crossings(grid: &Grid3, corners: [D3; 3], out: &mut Vec<Crossing>) {
    let mut flat = [[corners[0][0], corners[0][1]], [corners[1][0], corners[1][1]], [corners[2][0], corners[2][1]]];
    let mut heights = [corners[0][2], corners[1][2], corners[2][2]];
    let area = edge_value(flat[0], flat[1], flat[2]);
    if area == 0.0 {
        return;
    }
    let turn = if area > 0.0 { -1 } else { 1 };
    if area < 0.0 {
        flat.swap(1, 2);
        heights.swap(1, 2);
    }
    let low = [flat[0][0].min(flat[1][0]).min(flat[2][0]), flat[0][1].min(flat[1][1]).min(flat[2][1]), 0.0];
    let high = [flat[0][0].max(flat[1][0]).max(flat[2][0]), flat[0][1].max(flat[1][1]).max(flat[2][1]), 0.0];
    let span = match grid.span([low[0], low[1], grid.origin[2]], [high[0], high[1], grid.origin[2]]) {
        Some(span) => span,
        None => return,
    };
    for y in span[1][0]..span[1][1] {
        for x in span[0][0]..span[0][1] {
            let point = grid.point(x, y, 0);
            let p = [point[0], point[1]];
            let w0 = edge_value(flat[1], flat[2], p);
            let w1 = edge_value(flat[2], flat[0], p);
            let w2 = edge_value(flat[0], flat[1], p);
            if inside_edge(w0, flat[1], flat[2]) && inside_edge(w1, flat[2], flat[0]) && inside_edge(w2, flat[0], flat[1]) {
                let total = w0 + w1 + w2;
                let z = (w0 * heights[0] + w1 * heights[1] + w2 * heights[2]) / total;
                out.push(Crossing { column: y * grid.size[0] + x, z, turn });
            }
        }
    }
}

pub fn inside_signs(grid: &Grid3, surface: &Surface) -> Vec<bool> {
    let mut crossings = Vec::new();
    for triangle in 0..surface.len() {
        triangle_crossings(grid, surface.corners(triangle), &mut crossings);
    }
    crossings.sort_by(|a, b| a.column.cmp(&b.column).then(a.z.partial_cmp(&b.z).unwrap_or(std::cmp::Ordering::Equal)).then(a.turn.cmp(&b.turn)));
    let plane = grid.plane();
    let mut inside = vec![false; grid.count()];
    let mut start = 0;
    while start < crossings.len() {
        let column = crossings[start].column;
        let mut end = start;
        while end < crossings.len() && crossings[end].column == column {
            end += 1;
        }
        let mut winding = 0;
        let mut next = start;
        for z in 0..grid.size[2] {
            let height = grid.origin[2] + z as f64 * grid.step;
            while next < end && crossings[next].z < height {
                winding += crossings[next].turn;
                next += 1;
            }
            inside[z * plane + column] = winding > 0;
        }
        start = end;
    }
    inside
}

fn store(grid: &Grid3, near: D3) -> [f32; 3] {
    [(near[0] - grid.origin[0]) as f32, (near[1] - grid.origin[1]) as f32, (near[2] - grid.origin[2]) as f32]
}

fn restored(grid: &Grid3, stored: [f32; 3]) -> D3 {
    [grid.origin[0] + stored[0] as f64, grid.origin[1] + stored[1] as f64, grid.origin[2] + stored[2] as f64]
}

fn squared(a: D3, b: D3) -> f64 {
    let gap = sub(a, b);
    dot(gap, gap)
}

fn seed_planes(grid: &Grid3, surface: &Surface, first_plane: usize, block: &mut [[f32; 3]]) {
    let plane = grid.plane();
    let planes = block.len() / plane;
    let reach = SEED_REACH * grid.step;
    let mut best = vec![f64::INFINITY; block.len()];
    for triangle in 0..surface.len() {
        let corners = surface.corners(triangle);
        let mut low = corners[0];
        let mut high = corners[0];
        for corner in &corners[1..] {
            for axis in 0..3 {
                low[axis] = low[axis].min(corner[axis]);
                high[axis] = high[axis].max(corner[axis]);
            }
        }
        let low = [low[0] - reach, low[1] - reach, low[2] - reach];
        let high = [high[0] + reach, high[1] + reach, high[2] + reach];
        let span = match grid.span(low, high) {
            Some(span) => span,
            None => continue,
        };
        let z0 = span[2][0].max(first_plane);
        let z1 = span[2][1].min(first_plane + planes);
        for z in z0..z1 {
            for y in span[1][0]..span[1][1] {
                for x in span[0][0]..span[0][1] {
                    let point = grid.point(x, y, z);
                    let near = closest_on_triangle(point, corners[0], corners[1], corners[2]);
                    let distance = squared(point, near);
                    let local = (z - first_plane) * plane + y * grid.size[0] + x;
                    if distance < best[local] {
                        best[local] = distance;
                        block[local] = store(grid, near);
                    }
                }
            }
        }
    }
}

fn offer(grid: &Grid3, nearest: &mut [[f32; 3]], from: usize, to: usize, point: D3) {
    let candidate = nearest[from];
    if candidate[0].is_nan() {
        return;
    }
    let current = nearest[to];
    if current[0].is_nan() || squared(point, restored(grid, candidate)) < squared(point, restored(grid, current)) {
        nearest[to] = candidate;
    }
}

fn sweep_axis(grid: &Grid3, nearest: &mut [[f32; 3]], axis: usize) {
    let stride = [1, grid.size[0], grid.plane()][axis];
    let size = grid.size;
    for z in 0..size[2] {
        for y in 0..size[1] {
            for x in 0..size[0] {
                let cell = [x, y, z];
                if cell[axis] == 0 {
                    continue;
                }
                let index = grid.index(x, y, z);
                offer(grid, nearest, index - stride, index, grid.point(x, y, z));
            }
        }
    }
    for z in (0..size[2]).rev() {
        for y in (0..size[1]).rev() {
            for x in (0..size[0]).rev() {
                let cell = [x, y, z];
                if cell[axis] + 1 == size[axis] {
                    continue;
                }
                let index = grid.index(x, y, z);
                offer(grid, nearest, index + stride, index, grid.point(x, y, z));
            }
        }
    }
}

pub fn envelope_field(grid: &Grid3, surface: &Surface, threads: usize, out: &mut [f64]) -> KernelResult<()> {
    grid.check("the envelope field", out)?;
    let mut nearest = vec![[NONE; 3]; grid.count()];
    by_planes(&mut nearest, grid.plane(), threads, |first, block| seed_planes(grid, surface, first, block));
    for _ in 0..SWEEP_ROUNDS {
        for axis in 0..3 {
            sweep_axis(grid, &mut nearest, axis);
        }
    }
    let inside = inside_signs(grid, surface);
    for z in 0..grid.size[2] {
        for y in 0..grid.size[1] {
            for x in 0..grid.size[0] {
                let index = grid.index(x, y, z);
                if nearest[index][0].is_nan() {
                    return Err(KernelError::invalid("the envelope reaches no voxel of the grid; the grid must contain the envelope"));
                }
                let distance = squared(grid.point(x, y, z), restored(grid, nearest[index])).sqrt();
                out[index] = if inside[index] { -distance } else { distance };
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_box_on_grid_columns_and_diagonals_is_inside_only_between_its_faces() {
        let coords = [1.0, 1.0, 1.0, 6.0, 1.0, 1.0, 6.0, 6.0, 1.0, 1.0, 6.0, 1.0, 1.0, 1.0, 3.0, 6.0, 1.0, 3.0, 6.0, 6.0, 3.0, 1.0, 6.0, 3.0];
        let triangles = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7];
        let grid = Grid3 { origin: [0.0, 0.0, 0.0], step: 1.0, size: [8, 8, 6] };
        let surface = Surface::checked(&coords, &triangles).expect("surface");
        assert!(!surface.is_empty());
        assert!(Surface { coords: &[], triangles: &[] }.is_empty());
        let inside = inside_signs(&grid, &surface);
        for z in 0..6 {
            for y in 0..8 {
                for x in 0..8 {
                    let within = (1..=6).contains(&x) && (1..=6).contains(&y) && (2..=3).contains(&z);
                    if inside[grid.index(x, y, z)] {
                        assert!(within, "voxel {} {} {} lies outside the box", x, y, z);
                    }
                }
            }
        }
        assert!(inside[grid.index(3, 3, 2)] && inside[grid.index(4, 3, 3)]);
    }
}
