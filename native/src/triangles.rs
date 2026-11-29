//! Distance from points to the nearest triangle of a mesh, as `mathutils.bvhtree.BVHTree.find_nearest`
//! returns it: the coordinates in single precision, the closest point on each triangle by Ericson's
//! region test exactly as Blender's `closest_on_tri_to_point_v3` computes it, the squared distance
//! in single precision and its single-precision square root. The smallest squared distance does
//! not depend on how the triangles are searched, so this kernel's own bounding volume hierarchy
//! finds the same value as Blender's tree. It skips a node only when its box lies farther than the
//! best distance found, with a margin far above single-precision rounding.

use crate::error::{check, KernelResult};
use crate::team::rows_mut;

const MARGIN: f64 = 1e-4;
/// Absolute slack per metre of coordinate, far above the single-precision rounding of a distance.
const ROUNDING: f64 = 1e-5;

pub(crate) type V = [f32; 3];

fn sub(a: V, b: V) -> V {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

fn dot(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn madd(a: V, b: V, f: f32) -> V {
    [a[0] + b[0] * f, a[1] + b[1] * f, a[2] + b[2] * f]
}

/// Blender's `closest_on_tri_to_point_v3`, operation for operation.
pub fn closest_on_triangle(p: V, v1: V, v2: V, v3: V) -> V {
    let ab = sub(v2, v1);
    let ac = sub(v3, v1);
    let ap = sub(p, v1);
    let d1 = dot(ab, ap);
    let d2 = dot(ac, ap);
    if d1 <= 0.0 && d2 <= 0.0 {
        return v1;
    }
    let bp = sub(p, v2);
    let d3 = dot(ab, bp);
    let d4 = dot(ac, bp);
    if d3 >= 0.0 && d4 <= d3 {
        return v2;
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 {
        let ab_squared = d1 - d3;
        return if ab_squared == 0.0 { v1 } else { madd(v1, ab, d1 / ab_squared) };
    }
    let cp = sub(p, v3);
    let d5 = dot(ab, cp);
    let d6 = dot(ac, cp);
    if d6 >= 0.0 && d5 <= d6 {
        return v3;
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 {
        let ac_squared = d2 - d6;
        return if ac_squared == 0.0 { v1 } else { madd(v1, ac, d2 / ac_squared) };
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0.0 && (d4 - d3) >= 0.0 && (d5 - d6) >= 0.0 {
        let bc_squared = (d4 - d3) + (d5 - d6);
        if bc_squared == 0.0 {
            return v2;
        }
        let w = (d4 - d3) / bc_squared;
        let r = sub(v3, v2);
        let r = [r[0] * w, r[1] * w, r[2] * w];
        return [r[0] + v2[0], r[1] + v2[1], r[2] + v2[2]];
    }
    let denom = 1.0 / (va + vb + vc);
    let v = vb * denom;
    let w = vc * denom;
    let ac = [ac[0] * w, ac[1] * w, ac[2] * w];
    let r = madd(v1, ab, v);
    [r[0] + ac[0], r[1] + ac[1], r[2] + ac[2]]
}

const LEAF: usize = 4;

pub(crate) struct Node {
    pub(crate) low: [f64; 3],
    pub(crate) high: [f64; 3],
    /// Leaves hold triangles start..end of `order`; inner nodes hold their children's indices.
    pub(crate) start: usize,
    pub(crate) end: usize,
    pub(crate) leaf: bool,
}

/// A bounding volume hierarchy over the triangles, split at the median of the longest axis.
pub(crate) struct Bvh {
    pub(crate) nodes: Vec<Node>,
    pub(crate) order: Vec<u32>,
}

fn bounds(triangles: &[[V; 3]], items: &[u32]) -> ([f64; 3], [f64; 3]) {
    let mut low = [f64::INFINITY; 3];
    let mut high = [f64::NEG_INFINITY; 3];
    for &index in items {
        for corner in &triangles[index as usize] {
            for axis in 0..3 {
                low[axis] = low[axis].min(f64::from(corner[axis]));
                high[axis] = high[axis].max(f64::from(corner[axis]));
            }
        }
    }
    (low, high)
}

impl Bvh {
    /// Writes the tree into flat buffers: per node its box (6 values), its children or triangle span
    /// and whether it is a leaf (3 values), and the triangle order; returns the node count.
    fn store(&self, bounds: &mut [f64], links: &mut [i32], order: &mut [i32]) -> KernelResult<usize> {
        check(bounds.len() >= 6 * self.nodes.len() && links.len() >= 3 * self.nodes.len(), || format!("room for {} nodes, the tree has {}", (bounds.len() / 6).min(links.len() / 3), self.nodes.len()))?;
        check(order.len() == self.order.len(), || format!("{} order slots for {} triangles", order.len(), self.order.len()))?;
        for (index, node) in self.nodes.iter().enumerate() {
            bounds[6 * index..6 * index + 3].copy_from_slice(&node.low);
            bounds[6 * index + 3..6 * index + 6].copy_from_slice(&node.high);
            links[3 * index] = node.start as i32;
            links[3 * index + 1] = node.end as i32;
            links[3 * index + 2] = i32::from(node.leaf);
        }
        for (slot, &triangle) in order.iter_mut().zip(self.order.iter()) {
            *slot = triangle as i32;
        }
        Ok(self.nodes.len())
    }

    pub(crate) fn load(bounds: &[f64], links: &[i32], order: &[i32], count: usize, triangles: usize) -> KernelResult<Bvh> {
        check(count >= 1 && bounds.len() >= 6 * count && links.len() >= 3 * count, || format!("{} nodes do not fit {} bounds and {} links", count, bounds.len(), links.len()))?;
        check(order.len() == triangles && order.iter().all(|&index| index >= 0 && (index as usize) < triangles), || "the triangle order does not match the triangles".to_string())?;
        let mut nodes = Vec::with_capacity(count);
        for index in 0..count {
            let (start, end, leaf) = (links[3 * index], links[3 * index + 1], links[3 * index + 2] != 0);
            let limit = if leaf { triangles } else { count - 1 };
            let inside = start >= 0 && end >= 0 && (start as usize) <= limit && (end as usize) <= limit;
            let ordered = if leaf { start <= end } else { start as usize > index && end as usize > index };
            check(inside && ordered, || format!("node {} links outside the tree or back up it", index))?;
            let low = [bounds[6 * index], bounds[6 * index + 1], bounds[6 * index + 2]];
            let high = [bounds[6 * index + 3], bounds[6 * index + 4], bounds[6 * index + 5]];
            nodes.push(Node { low, high, start: start as usize, end: end as usize, leaf });
        }
        Ok(Bvh { nodes, order: order.iter().map(|&index| index as u32).collect() })
    }

    pub(crate) fn new(triangles: &[[V; 3]]) -> Bvh {
        let mut order: Vec<u32> = (0..triangles.len() as u32).collect();
        let centres: Vec<[f64; 3]> = triangles.iter().map(|t| [0, 1, 2].map(|axis| (f64::from(t[0][axis]) + f64::from(t[1][axis]) + f64::from(t[2][axis])) / 3.0)).collect();
        let mut nodes = Vec::with_capacity(2 * triangles.len() / LEAF + 1);
        let mut pending = vec![(0usize, triangles.len(), usize::MAX, false)];
        while let Some((start, end, parent, second)) = pending.pop() {
            let (low, high) = bounds(triangles, &order[start..end]);
            let index = nodes.len();
            if parent != usize::MAX {
                let owner: &mut Node = &mut nodes[parent];
                if second {
                    owner.end = index;
                } else {
                    owner.start = index;
                }
            }
            if end - start <= LEAF {
                nodes.push(Node { low, high, start, end, leaf: true });
                continue;
            }
            let axis = (0..3).max_by(|&a, &b| (high[a] - low[a]).total_cmp(&(high[b] - low[b]))).unwrap_or(0);
            let middle = start + (end - start) / 2;
            order[start..end].select_nth_unstable_by(middle - start, |&a, &b| centres[a as usize][axis].total_cmp(&centres[b as usize][axis]).then(a.cmp(&b)));
            nodes.push(Node { low, high, start: 0, end: 0, leaf: false });
            pending.push((middle, end, index, true));
            pending.push((start, middle, index, false));
        }
        Bvh { nodes, order }
    }

    fn box_distance(node: &Node, point: [f64; 3]) -> f64 {
        let mut total = 0.0;
        for axis in 0..3 {
            let outside = (node.low[axis] - point[axis]).max(point[axis] - node.high[axis]).max(0.0);
            total += outside * outside;
        }
        total.sqrt()
    }

    fn nearest(&self, triangles: &[[V; 3]], point: V) -> f32 {
        let wide = point.map(f64::from);
        let slack = ROUNDING * (1.0 + wide.iter().fold(0.0f64, |a, &b| a.max(b.abs())));
        let mut best = f32::INFINITY;
        let mut stack = vec![0usize];
        while let Some(index) = stack.pop() {
            let node = &self.nodes[index];
            if Bvh::box_distance(node, wide) > f64::from(best).sqrt() * (1.0 + MARGIN) + slack {
                continue;
            }
            if node.leaf {
                for &triangle in &self.order[node.start..node.end] {
                    let [v1, v2, v3] = triangles[triangle as usize];
                    let gap = sub(point, closest_on_triangle(point, v1, v2, v3));
                    let found = dot(gap, gap);
                    if found < best {
                        best = found;
                    }
                }
                continue;
            }
            let (first, second) = (node.start, node.end);
            if Bvh::box_distance(&self.nodes[first], wide) <= Bvh::box_distance(&self.nodes[second], wide) {
                stack.push(second);
                stack.push(first);
            } else {
                stack.push(first);
                stack.push(second);
            }
        }
        best.sqrt()
    }
}

pub(crate) fn mesh_of(coords: &[f64], triangles: &[i32]) -> KernelResult<Vec<[V; 3]>> {
    check(coords.len() % 3 == 0 && triangles.len() % 3 == 0 && !triangles.is_empty(), || format!("{} coordinates and {} triangle indices; give whole vertices and at least one triangle", coords.len(), triangles.len()))?;
    let vertices = coords.len() / 3;
    check(triangles.iter().all(|&index| index >= 0 && (index as usize) < vertices), || format!("a triangle index is outside the {} vertices", vertices))?;
    check(triangles.len() / 3 < u32::MAX as usize, || "too many triangles".to_string())?;
    let vertex = |index: i32| -> V {
        let at = 3 * index as usize;
        [coords[at] as f32, coords[at + 1] as f32, coords[at + 2] as f32]
    };
    Ok(triangles.chunks_exact(3).map(|tri| [vertex(tri[0]), vertex(tri[1]), vertex(tri[2])]).collect())
}

/// Most nodes the tree of `triangles` triangles can have, the room `triangle_tree` needs.
pub fn tree_capacity(triangles: usize) -> usize {
    2 * triangles.max(1)
}

/// Builds the tree of a mesh into flat buffers (see `Bvh::store`) and returns its node count, so
/// that one tree serves many `tree_distances` calls.
pub fn triangle_tree(coords: &[f64], triangles: &[i32], bounds: &mut [f64], links: &mut [i32], order: &mut [i32]) -> KernelResult<usize> {
    let mesh = mesh_of(coords, triangles)?;
    Bvh::new(&mesh).store(bounds, links, order)
}

fn distances_with(mesh: &[[V; 3]], tree: &Bvh, points: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    check(points.len() % 3 == 0 && out.len() == points.len() / 3, || format!("{} outputs for {} point values", out.len(), points.len()))?;
    rows_mut(out, 1, threads, |first, block| {
        for (offset, value) in block.iter_mut().enumerate() {
            let at = 3 * (first + offset);
            *value = f64::from(tree.nearest(mesh, [points[at] as f32, points[at + 1] as f32, points[at + 2] as f32]));
        }
    });
    Ok(())
}

/// Per point, the distance to the nearest triangle as `BVHTree.find_nearest` gives it, searching
/// the tree `triangle_tree` stored for the same mesh.
#[allow(clippy::too_many_arguments)]
pub fn tree_distances(coords: &[f64], triangles: &[i32], bounds: &[f64], links: &[i32], order: &[i32], count: usize, points: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    let mesh = mesh_of(coords, triangles)?;
    let tree = Bvh::load(bounds, links, order, count, mesh.len())?;
    distances_with(&mesh, &tree, points, threads, out)
}

/// Per point, the distance to the nearest triangle as `BVHTree.find_nearest` gives it; `coords`
/// are the mesh's vertices (x, y, z) and `triangles` three vertex indices each.
pub fn triangle_distances(coords: &[f64], triangles: &[i32], points: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    let mesh = mesh_of(coords, triangles)?;
    let tree = Bvh::new(&mesh);
    distances_with(&mesh, &tree, points, threads, out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_grid_finds_the_brute_force_nearest() {
        let mut state = 99u64;
        let mut next = || {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((state >> 11) as f64 / (1u64 << 53) as f64) * 10.0 - 5.0
        };
        let coords: Vec<f64> = (0..900).map(|_| next()).collect();
        let triangles: Vec<i32> = (0..300).map(|index| index as i32).collect();
        let points: Vec<f64> = (0..3000).map(|_| next() * 2.0).collect();
        let mut out = vec![0.0; 1000];
        triangle_distances(&coords, &triangles, &points, 3, &mut out).unwrap();
        for (index, value) in out.iter().enumerate() {
            let p = [points[3 * index] as f32, points[3 * index + 1] as f32, points[3 * index + 2] as f32];
            let best = triangles
                .chunks_exact(3)
                .map(|tri| {
                    let v = |i: i32| [coords[3 * i as usize] as f32, coords[3 * i as usize + 1] as f32, coords[3 * i as usize + 2] as f32];
                    let gap = sub(p, closest_on_triangle(p, v(tri[0]), v(tri[1]), v(tri[2])));
                    dot(gap, gap)
                })
                .fold(f32::INFINITY, f32::min);
            assert_eq!(*value, f64::from(best.sqrt()));
        }
    }
}
