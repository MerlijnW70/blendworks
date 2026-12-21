//! Ray hits on a mesh as `mathutils.bvhtree.BVHTree.ray_cast` returns them: the origin, the
//! direction (normalised in single precision as Blender's `normalize_v3` does) and the length in
//! single precision; per triangle Blender's leaf box test (the triangle's box grown by
//! `FLT_EPSILON`, Fyffe's slab test) and its watertight ray-triangle test
//! (`isect_ray_tri_watertight_v3`), operation for operation; the hit is the origin plus the
//! direction times the nearest distance. Blender keeps the smallest distance below the length, and
//! the point follows from the distance alone, so the result does not depend on the order in which
//! the triangles are visited. This kernel's own tree skips a node only when the ray misses its box
//! grown by a slack far above single-precision rounding, or enters it beyond the best distance.

use crate::error::{check, KernelResult};
pub(crate) use crate::ray_math::{Ray, ROUNDING};
use crate::team::rows_mut;
use crate::triangles::{mesh_of, Bvh, Node, V};

impl Ray {
    fn entry(&self, node: &Node, best: f32, relative: f64) -> Option<f64> {
        let reach = (0..3).fold(0.0f64, |a, axis| a.max(node.low[axis].abs()).max(node.high[axis].abs()).max(f64::from(self.origin[axis]).abs()));
        let slack = relative * (1.0 + reach);
        let (mut low, mut high) = (0.0f64, f64::from(best) * (1.0 + relative) + slack);
        for axis in 0..3 {
            let (o, d) = (f64::from(self.origin[axis]), f64::from(self.direction[axis]));
            let (lo, hi) = (node.low[axis] - slack, node.high[axis] + slack);
            if d == 0.0 {
                if o < lo || o > hi {
                    return None;
                }
                continue;
            }
            let (t1, t2) = ((lo - o) / d, (hi - o) / d);
            low = low.max(t1.min(t2));
            high = high.min(t1.max(t2));
            if low > high {
                return None;
            }
        }
        Some(low)
    }

    pub(crate) fn nearest_first(&self, mesh: &[[V; 3]], tree: &Bvh, length: f32, slack: f64) -> Option<(f32, u32)> {
        let mut best = length;
        let mut found = u32::MAX;
        let mut stack: Vec<(usize, f64)> = Vec::with_capacity(64);
        if let Some(entry) = self.entry(&tree.nodes[0], best, slack) {
            stack.push((0, entry));
        }
        while let Some((index, entry)) = stack.pop() {
            if entry > f64::from(best) * (1.0 + slack) + slack {
                continue;
            }
            let node = &tree.nodes[index];
            if !node.leaf {
                let near = self.entry(&tree.nodes[node.start], best, slack).map(|t| (node.start, t));
                let far = self.entry(&tree.nodes[node.end], best, slack).map(|t| (node.end, t));
                match (near, far) {
                    (Some(a), Some(b)) => {
                        let (first, second) = if a.1 <= b.1 { (a, b) } else { (b, a) };
                        stack.push(second);
                        stack.push(first);
                    }
                    (Some(a), None) | (None, Some(a)) => stack.push(a),
                    (None, None) => {}
                }
                continue;
            }
            for &triangle in &tree.order[node.start..node.end] {
                let corners = &mesh[triangle as usize];
                if !self.enters(corners, best) {
                    continue;
                }
                let dist = self.distance(corners);
                if dist >= 0.0 && (dist < best || (dist == best && triangle < found)) {
                    best = dist;
                    found = triangle;
                }
            }
        }
        if best < length {
            Some((best, found))
        } else {
            None
        }
    }

    /// Whether the ray, between 0 and `best` along it, may meet the node's box grown by `slack`.
    fn may_meet(&self, node: &Node, best: f32, slack: f64) -> bool {
        let (mut low, mut high) = (0.0f64, f64::from(best) + slack);
        for axis in 0..3 {
            let (o, d) = (f64::from(self.origin[axis]), f64::from(self.direction[axis]));
            let (lo, hi) = (node.low[axis] - slack, node.high[axis] + slack);
            if d == 0.0 {
                if o < lo || o > hi {
                    return false;
                }
                continue;
            }
            let (t1, t2) = ((lo - o) / d, (hi - o) / d);
            low = low.max(t1.min(t2));
            high = high.min(t1.max(t2));
            if low > high {
                return false;
            }
        }
        true
    }

    /// The hit point, or None when no triangle is met before `length`.
    fn cast(&self, mesh: &[[V; 3]], tree: &Bvh, length: f32, slack: f64) -> Option<V> {
        self.nearest(mesh, tree, length, slack).map(|(best, _)| {
            let (o, d) = (self.origin, self.direction);
            [o[0] + d[0] * best, o[1] + d[1] * best, o[2] + d[2] * best]
        })
    }

    pub(crate) fn nearest(&self, mesh: &[[V; 3]], tree: &Bvh, length: f32, slack: f64) -> Option<(f32, u32)> {
        let mut best = length;
        let mut found = u32::MAX;
        let mut stack = vec![0usize];
        while let Some(index) = stack.pop() {
            let node = &tree.nodes[index];
            if !self.may_meet(node, best, slack) {
                continue;
            }
            if !node.leaf {
                stack.push(node.end);
                stack.push(node.start);
                continue;
            }
            for &triangle in &tree.order[node.start..node.end] {
                let corners = &mesh[triangle as usize];
                if !self.enters(corners, best) {
                    continue;
                }
                let dist = self.distance(corners);
                if dist >= 0.0 && dist < best {
                    best = dist;
                    found = triangle;
                }
            }
        }
        if best < length {
            Some((best, found))
        } else {
            None
        }
    }
}

fn slack_of(mesh: &[[V; 3]], points: &[f64]) -> f64 {
    let corners = mesh.iter().flatten().flatten().fold(0.0f64, |a, &b| a.max(f64::from(b).abs()));
    let given = points.iter().fold(0.0f64, |a, &b| a.max(b.abs()));
    ROUNDING * (1.0 + corners.max(given))
}

fn single(values: &[f64], at: usize) -> V {
    [values[3 * at] as f32, values[3 * at + 1] as f32, values[3 * at + 2] as f32]
}

/// The mesh and the tree `triangle_tree` stored for it.
pub struct Stored<'a> {
    pub coords: &'a [f64],
    pub triangles: &'a [i32],
    pub bounds: &'a [f64],
    pub links: &'a [i32],
    pub order: &'a [i32],
    pub nodes: usize,
}

impl Stored<'_> {
    fn loaded(&self) -> KernelResult<(Vec<[V; 3]>, Bvh)> {
        let mesh = mesh_of(self.coords, self.triangles)?;
        let tree = Bvh::load(self.bounds, self.links, self.order, self.nodes, mesh.len())?;
        Ok((mesh, tree))
    }
}

/// Per ray, the hit point `BVHTree.ray_cast(origin, direction, length)` returns, NaN where it misses;
/// an empty `lengths` casts every ray without a limit, as `ray_cast(origin, direction)` does.
pub fn tree_rays(stored: &Stored, origins: &[f64], directions: &[f64], lengths: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    let (mesh, tree) = stored.loaded()?;
    let count = origins.len() / 3;
    check(origins.len() % 3 == 0 && directions.len() == origins.len() && out.len() == origins.len(), || format!("{} origins, {} direction values and {} outputs", origins.len(), directions.len(), out.len()))?;
    check(lengths.is_empty() || lengths.len() == count, || format!("{} lengths for {} rays", lengths.len(), count))?;
    let slack = slack_of(&mesh, origins);
    rows_mut(out, 3, threads, |first, block| {
        for (offset, slot) in block.chunks_exact_mut(3).enumerate() {
            let at = first + offset;
            let ray = Ray::new(single(origins, at), single(directions, at));
            let length = if lengths.is_empty() { f32::MAX } else { lengths[at] as f32 };
            let hit = ray.cast(&mesh, &tree, length, slack).map(|p| p.map(f64::from)).unwrap_or([f64::NAN; 3]);
            slot.copy_from_slice(&hit);
        }
    });
    Ok(())
}

/// Per point, how many surfaces a ray from it along `walk[0..3]` crosses, at most `limit`: after each
/// hit the next ray starts `walk[3]` past it along the direction, in single precision as
/// `hit + direction * step` of mathutils vectors gives it.
pub fn tree_crossings(stored: &Stored, points: &[f64], walk: &[f64], limit: usize, threads: usize, out: &mut [i32]) -> KernelResult<()> {
    let (mesh, tree) = stored.loaded()?;
    check(points.len() % 3 == 0 && out.len() == points.len() / 3, || format!("{} outputs for {} point values", out.len(), points.len()))?;
    check(walk.len() == 4, || format!("the walk holds a direction and a step, 4 values, got {}", walk.len()))?;
    let direction = single(walk, 0);
    let step = walk[3] as f32;
    let offset = [direction[0] * step, direction[1] * step, direction[2] * step];
    let slack = slack_of(&mesh, points) + ROUNDING * limit as f64 * f64::from(step.abs());
    rows_mut(out, 1, threads, |first, block| {
        for (index, slot) in block.iter_mut().enumerate() {
            let mut origin = single(points, first + index);
            let mut crossings = 0i32;
            for _ in 0..limit {
                match Ray::new(origin, direction).cast(&mesh, &tree, f32::MAX, slack) {
                    None => break,
                    Some(hit) => {
                        crossings += 1;
                        origin = [hit[0] + offset[0], hit[1] + offset[1], hit[2] + offset[2]];
                    }
                }
            }
            *slot = crossings;
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_tree_finds_the_brute_force_hit() {
        let mut state = 7u64;
        let mut next = || {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((state >> 11) as f64 / (1u64 << 53) as f64) * 10.0 - 5.0
        };
        let coords: Vec<f64> = (0..1800).map(|_| next()).collect();
        let triangles: Vec<i32> = (0..600).map(|index| index as i32).collect();
        let mesh = mesh_of(&coords, &triangles).unwrap();
        let tree = Bvh::new(&mesh);
        let origins: Vec<f64> = (0..6000).map(|_| next() * 1.5).collect();
        let directions: Vec<f64> = (0..6000).map(|_| next()).collect();
        let slack = slack_of(&mesh, &origins);
        let mut hits = 0;
        for at in 0..2000 {
            let ray = Ray::new(single(&origins, at), single(&directions, at));
            let mut best = 6.0f32;
            for corners in &mesh {
                if ray.enters(corners, best) {
                    let dist = ray.distance(corners);
                    if dist >= 0.0 && dist < best {
                        best = dist;
                    }
                }
            }
            let found = ray.cast(&mesh, &tree, 6.0, slack);
            assert_eq!(ray.nearest_first(&mesh, &tree, 6.0, 1e-6).map(|hit| hit.0), ray.nearest(&mesh, &tree, 6.0, slack).map(|hit| hit.0), "ray {}", at);
            assert_eq!(found.is_some(), best < 6.0, "ray {}", at);
            if let Some(point) = found {
                hits += 1;
                let (o, d) = (ray.origin, ray.direction);
                assert_eq!(point, [o[0] + d[0] * best, o[1] + d[1] * best, o[2] + d[2] * best], "ray {}", at);
            }
        }
        assert!(hits > 200 && hits < 2000, "{} hits", hits);
    }
}
