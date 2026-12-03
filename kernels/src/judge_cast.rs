pub use crate::judge_tree::CastTree;

pub type P = [f32; 3];

const AXIS_FLOOR: f32 = f32::EPSILON;

pub struct Hit {
    pub triangle: usize,
    pub distance: f32,
    pub point: P,
}

pub struct Ray {
    origin: P,
    direction: P,
    axis: [f32; 3],
    kx: usize,
    ky: usize,
    kz: usize,
    shear: [f32; 3],
}

pub fn single(value: f64) -> f32 {
    value as f32
}

pub fn point_of(values: [f64; 3]) -> P {
    [single(values[0]), single(values[1]), single(values[2])]
}

fn normalized(vector: P) -> P {
    let length = vector[0] * vector[0] + vector[1] * vector[1] + vector[2] * vector[2];
    if length > 1.0e-35 {
        let scale = 1.0 / length.sqrt();
        [vector[0] * scale, vector[1] * scale, vector[2] * scale]
    } else {
        [0.0, 0.0, 0.0]
    }
}

fn dominant(vector: P) -> usize {
    let (x, y, z) = (vector[0].abs(), vector[1].abs(), vector[2].abs());
    if x > y {
        if x > z {
            0
        } else {
            2
        }
    } else if y > z {
        1
    } else {
        2
    }
}

impl Ray {
    pub fn new(origin: P, direction: P) -> Ray {
        let direction = normalized(direction);
        let mut axis = direction;
        for value in axis.iter_mut() {
            if value.abs() < AXIS_FLOOR {
                *value = 0.0;
            }
        }
        let kz = dominant(direction);
        let mut kx = if kz != 2 { kz + 1 } else { 0 };
        let mut ky = if kx != 2 { kx + 1 } else { 0 };
        if direction[kz] < 0.0 {
            std::mem::swap(&mut kx, &mut ky);
        }
        let inverse = 1.0 / direction[kz];
        let shear = [direction[kx] * inverse, direction[ky] * inverse, inverse];
        Ray { origin, direction, axis, kx, ky, kz, shear }
    }

    pub fn entry(&self, bounds: &[f32; 6], upper: f32) -> f32 {
        let mut low = 0.0f32;
        let mut upper = upper;
        for i in 0..3 {
            let along = self.axis[i];
            if along == 0.0 {
                if self.origin[i] < bounds[2 * i] || self.origin[i] > bounds[2 * i + 1] {
                    return f32::MAX;
                }
                continue;
            }
            let near = (bounds[2 * i] - self.origin[i]) / along;
            let far = (bounds[2 * i + 1] - self.origin[i]) / along;
            if along > 0.0 {
                if near > low {
                    low = near;
                }
                if far < upper {
                    upper = far;
                }
            } else {
                if far > low {
                    low = far;
                }
                if near < upper {
                    upper = near;
                }
            }
            if low > upper {
                return f32::MAX;
            }
        }
        low
    }

    pub fn crossing(&self, corners: &[P; 3]) -> f32 {
        let relative = |corner: &P| [corner[0] - self.origin[0], corner[1] - self.origin[1], corner[2] - self.origin[2]];
        let (a, b, c) = (relative(&corners[0]), relative(&corners[1]), relative(&corners[2]));
        let (kx, ky, kz) = (self.kx, self.ky, self.kz);
        let [sx, sy, sz] = self.shear;
        let ax = a[kx] - sx * a[kz];
        let ay = a[ky] - sy * a[kz];
        let bx = b[kx] - sx * b[kz];
        let by = b[ky] - sy * b[kz];
        let cx = c[kx] - sx * c[kz];
        let cy = c[ky] - sy * c[kz];
        let u = cx * by - cy * bx;
        let v = ax * cy - ay * cx;
        let w = bx * ay - by * ax;
        if (u < 0.0 || v < 0.0 || w < 0.0) && (u > 0.0 || v > 0.0 || w > 0.0) {
            return f32::MAX;
        }
        let determinant = u + v + w;
        if determinant == 0.0 || !determinant.is_finite() {
            return f32::MAX;
        }
        let t = (u * a[kz] + v * b[kz] + w * c[kz]) * sz;
        let signed = f32::from_bits(t.to_bits() ^ (determinant.to_bits() & 0x8000_0000));
        if signed < 0.0 {
            return f32::MAX;
        }
        t * (1.0 / determinant)
    }

    fn first_in_order(&self, tree: &CastTree, a: usize, b: usize) -> bool {
        let (mut a, mut b) = (a, b);
        while tree.nodes[a].depth > tree.nodes[b].depth {
            a = tree.nodes[a].parent;
        }
        while tree.nodes[b].depth > tree.nodes[a].depth {
            b = tree.nodes[b].parent;
        }
        if a == b {
            return true;
        }
        while tree.nodes[a].parent != tree.nodes[b].parent {
            a = tree.nodes[a].parent;
            b = tree.nodes[b].parent;
        }
        let parent = &tree.nodes[tree.nodes[a].parent];
        let (first, second) = (tree.nodes[a].slot, tree.nodes[b].slot);
        if self.axis[parent.main_axis] > 0.0 {
            first < second
        } else {
            first > second
        }
    }

    fn search(&self, tree: &CastTree, limit: f32) -> Option<(usize, f32)> {
        let search = &tree.search;
        let mut best = limit;
        let mut ties: Vec<usize> = Vec::new();
        let mut stack: Vec<(usize, f32)> = Vec::with_capacity(64);
        if search.nodes.is_empty() {
            return None;
        }
        stack.push((0, self.entry(&search.nodes[0].bounds, best)));
        while let Some((index, entry)) = stack.pop() {
            if entry > best || entry == f32::MAX {
                continue;
            }
            let node = &search.nodes[index];
            if node.count == 0 {
                let left = (node.left, self.entry(&search.nodes[node.left].bounds, best));
                let right = (node.right, self.entry(&search.nodes[node.right].bounds, best));
                if left.1 <= right.1 {
                    stack.push(right);
                    stack.push(left);
                } else {
                    stack.push(left);
                    stack.push(right);
                }
                continue;
            }
            for &leaf in &search.order[node.first..node.first + node.count] {
                let low = self.entry(&tree.nodes[leaf].bounds, best);
                if low > best || low == f32::MAX {
                    continue;
                }
                let distance = self.crossing(&tree.corners[leaf]);
                if distance >= 0.0 && distance < best {
                    best = distance;
                    ties.clear();
                    ties.push(leaf);
                } else if distance == best && !ties.is_empty() {
                    ties.push(leaf);
                }
            }
        }
        let mut chosen = *ties.first()?;
        for &other in &ties[1..] {
            if self.first_in_order(tree, other, chosen) {
                chosen = other;
            }
        }
        Some((chosen, best))
    }

    pub fn nearest(&self, tree: &CastTree, limit: f32) -> Option<Hit> {
        let (triangle, best) = self.search(tree, limit)?;
        Some(Hit {
            triangle,
            distance: best,
            point: [
                self.origin[0] + self.direction[0] * best,
                self.origin[1] + self.direction[1] * best,
                self.origin[2] + self.direction[2] * best,
            ],
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_nearest_of_two_stacked_triangles_is_hit_and_a_miss_finds_nothing() {
        let vertices = vec![-1.0, -1.0, 1.0, 1.0, -1.0, 1.0, 0.0, 1.0, 1.0, -1.0, -1.0, 2.0, 1.0, -1.0, 2.0, 0.0, 1.0, 2.0];
        let tree = CastTree::new(&vertices, &[3, 4, 5, 0, 1, 2]).unwrap();
        let hit = Ray::new([0.0, 0.0, 0.0], [0.0, 0.0, 3.0]).nearest(&tree, f32::MAX).unwrap();
        assert_eq!(hit.triangle, 1);
        assert_eq!(hit.distance, 1.0);
        assert_eq!(hit.point, [0.0, 0.0, 1.0]);
        assert!(Ray::new([5.0, 5.0, 0.0], [0.0, 0.0, 1.0]).nearest(&tree, f32::MAX).is_none());
        assert!(Ray::new([0.0, 0.0, 0.0], [0.0, 0.0, 1.0]).nearest(&tree, 0.5).is_none());
    }
}
