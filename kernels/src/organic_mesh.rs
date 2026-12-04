use std::collections::HashMap;

use crate::cad_distance::{add, cross, dot, scale, sub, D3};
use crate::error::{KernelError, KernelResult};
use crate::organic_grid::Grid3;

const EDGE_SLACK: f64 = 0.001;
const TETRAHEDRA: [[usize; 4]; 6] = [[0, 1, 3, 7], [0, 1, 5, 7], [0, 2, 3, 7], [0, 2, 6, 7], [0, 4, 5, 7], [0, 4, 6, 7]];

pub struct Mesh {
    pub vertices: Vec<D3>,
    pub triangles: Vec<[u32; 3]>,
}

struct Corner {
    grid_vertex: usize,
    point: D3,
    value: f64,
}

struct Builder<'a> {
    grid: &'a Grid3,
    field: &'a [f64],
    ids: HashMap<u64, u32>,
    mesh: Mesh,
}

fn offset(bits: usize) -> [usize; 3] {
    [bits & 1, (bits >> 1) & 1, (bits >> 2) & 1]
}

fn midpoint(a: &Corner, b: &Corner) -> D3 {
    scale(add(a.point, b.point), 0.5)
}

impl<'a> Builder<'a> {
    fn corner(&self, cube: [usize; 3], bits: usize) -> Corner {
        let step = offset(bits);
        let (x, y, z) = (cube[0] + step[0], cube[1] + step[1], cube[2] + step[2]);
        let index = self.grid.index(x, y, z);
        Corner { grid_vertex: index, point: self.grid.point(x, y, z), value: self.field[index] }
    }

    fn vertex(&mut self, low: &Corner, high: &Corner, direction: usize) -> u32 {
        let key = low.grid_vertex as u64 * 8 + direction as u64;
        if let Some(found) = self.ids.get(&key) {
            return *found;
        }
        let along = (low.value / (low.value - high.value)).max(EDGE_SLACK).min(1.0 - EDGE_SLACK);
        let id = self.mesh.vertices.len() as u32;
        self.mesh.vertices.push(add(low.point, scale(sub(high.point, low.point), along)));
        self.ids.insert(key, id);
        id
    }

    fn edge(&mut self, corners: &[Corner; 4], bits: &[usize; 4], i: usize, j: usize) -> u32 {
        let (low, high) = if bits[i] < bits[j] { (i, j) } else { (j, i) };
        self.vertex(&corners[low], &corners[high], bits[high] - bits[low])
    }

    fn triangle(&mut self, ids: [u32; 3], points: [D3; 3], outward: D3) {
        let normal = cross(sub(points[1], points[0]), sub(points[2], points[0]));
        if dot(normal, outward) >= 0.0 {
            self.mesh.triangles.push(ids);
        } else {
            self.mesh.triangles.push([ids[0], ids[2], ids[1]]);
        }
    }

    fn tetrahedron(&mut self, cube: [usize; 3], bits: [usize; 4]) {
        let corners = [self.corner(cube, bits[0]), self.corner(cube, bits[1]), self.corner(cube, bits[2]), self.corner(cube, bits[3])];
        let inside: Vec<usize> = (0..4).filter(|&k| corners[k].value < 0.0).collect();
        let outside: Vec<usize> = (0..4).filter(|&k| corners[k].value >= 0.0).collect();
        match inside.len() {
            1 | 3 => {
                let (lone, others, sign) = if inside.len() == 1 { (inside[0], outside, 1.0) } else { (outside[0], inside, -1.0) };
                let centre = scale(add(add(corners[others[0]].point, corners[others[1]].point), corners[others[2]].point), 1.0 / 3.0);
                let outward = scale(sub(centre, corners[lone].point), sign);
                let ids = [0, 1, 2].map(|k| self.edge(&corners, &bits, lone, others[k]));
                let points = [0, 1, 2].map(|k| midpoint(&corners[lone], &corners[others[k]]));
                self.triangle(ids, points, outward);
            }
            2 => {
                let ring = [(inside[0], outside[0]), (inside[0], outside[1]), (inside[1], outside[1]), (inside[1], outside[0])];
                let ids = ring.map(|(i, o)| self.edge(&corners, &bits, i, o));
                let points = ring.map(|(i, o)| midpoint(&corners[i], &corners[o]));
                let outward = sub(add(corners[outside[0]].point, corners[outside[1]].point), add(corners[inside[0]].point, corners[inside[1]].point));
                self.triangle([ids[0], ids[1], ids[2]], [points[0], points[1], points[2]], outward);
                self.triangle([ids[0], ids[2], ids[3]], [points[0], points[2], points[3]], outward);
            }
            _ => {}
        }
    }

    fn cube(&mut self, cube: [usize; 3]) {
        let mut below = 0;
        for bits in 0..8 {
            let step = offset(bits);
            if self.field[self.grid.index(cube[0] + step[0], cube[1] + step[1], cube[2] + step[2])] < 0.0 {
                below += 1;
            }
        }
        if below == 0 || below == 8 {
            return;
        }
        for tetrahedron in TETRAHEDRA {
            self.tetrahedron(cube, tetrahedron);
        }
    }
}

pub fn iso_mesh(grid: &Grid3, field: &[f64]) -> KernelResult<Mesh> {
    grid.check("the field", field)?;
    if !field.iter().all(|value| value.is_finite()) {
        return Err(KernelError::invalid("the field must be finite everywhere"));
    }
    let mut builder = Builder { grid, field, ids: HashMap::new(), mesh: Mesh { vertices: Vec::new(), triangles: Vec::new() } };
    for z in 0..grid.size[2] - 1 {
        for y in 0..grid.size[1] - 1 {
            for x in 0..grid.size[0] - 1 {
                builder.cube([x, y, z]);
            }
        }
    }
    Ok(builder.mesh)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sphere(size: usize, radius: f64) -> (Grid3, Vec<f64>) {
        let grid = Grid3 { origin: [-1.0, -1.0, -1.0], step: 2.0 / (size - 1) as f64, size: [size, size, size] };
        let mut field = vec![0.0; grid.count()];
        for z in 0..size {
            for y in 0..size {
                for x in 0..size {
                    let p = grid.point(x, y, z);
                    field[grid.index(x, y, z)] = dot(p, p).sqrt() - radius;
                }
            }
        }
        (grid, field)
    }

    fn directed_edges(mesh: &Mesh) -> HashMap<(u32, u32), usize> {
        let mut uses = HashMap::new();
        for triangle in &mesh.triangles {
            for k in 0..3 {
                *uses.entry((triangle[k], triangle[(k + 1) % 3])).or_insert(0) += 1;
            }
        }
        uses
    }

    #[test]
    fn a_sphere_meshes_closed_and_consistently_oriented_with_its_volume() {
        let (grid, field) = sphere(33, 0.7);
        let mesh = iso_mesh(&grid, &field).expect("mesh");
        let uses = directed_edges(&mesh);
        for (&(a, b), &count) in &uses {
            assert_eq!(count, 1, "edge {} {} runs the same way twice", a, b);
            assert_eq!(uses.get(&(b, a)), Some(&1), "edge {} {} has no opposite", a, b);
        }
        let volume: f64 = mesh.triangles.iter().map(|t| dot(mesh.vertices[t[0] as usize], cross(mesh.vertices[t[1] as usize], mesh.vertices[t[2] as usize])) / 6.0).sum();
        let expected = 4.0 / 3.0 * std::f64::consts::PI * 0.7f64.powi(3);
        assert!((volume - expected).abs() / expected < 0.02, "volume {} against {}", volume, expected);
    }
}
