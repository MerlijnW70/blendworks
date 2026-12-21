//! Horizontal distance from points to the nearest of a set of sample points, as Blender's
//! `mathutils.kdtree.KDTree.find` returns it for points inserted and queried at z = 0: the
//! coordinates rounded to single precision, the squared distance summed in single precision
//! ((dx dx + dy dy) + dz dz with dz = 0) and its single-precision square root. The minimum of the
//! squared distances does not depend on the search, so this kernel's own 2-d tree finds the same
//! value as Blender's. The search skips a node only when its box lies farther than the best
//! distance found, with a margin far above single-precision rounding.

use crate::error::{check, KernelResult};
use crate::team::rows_mut;

const MARGIN: f64 = 1e-4;
/// Absolute slack per metre of coordinate, far above the single-precision rounding of a distance.
const ROUNDING: f64 = 1e-5;

const LEAF: usize = 8;

/// A 2-d tree of the samples: each node bounds its samples and splits them at the median of its
/// longer side.
struct Tree {
    low: Vec<[f64; 2]>,
    high: Vec<[f64; 2]>,
    /// Leaves hold samples start..end of `items`; inner nodes hold their two children.
    start: Vec<usize>,
    end: Vec<usize>,
    leaf: Vec<bool>,
    items: Vec<[f32; 2]>,
}

impl Tree {
    fn new(samples: &[[f32; 2]]) -> Tree {
        let mut items = samples.to_vec();
        let mut tree = Tree { low: Vec::new(), high: Vec::new(), start: Vec::new(), end: Vec::new(), leaf: Vec::new(), items: Vec::new() };
        let mut pending = vec![(0usize, items.len(), usize::MAX, false)];
        while let Some((start, end, parent, second)) = pending.pop() {
            let mut low = [f64::INFINITY; 2];
            let mut high = [f64::NEG_INFINITY; 2];
            for item in &items[start..end] {
                for axis in 0..2 {
                    low[axis] = low[axis].min(f64::from(item[axis]));
                    high[axis] = high[axis].max(f64::from(item[axis]));
                }
            }
            let index = tree.low.len();
            if parent != usize::MAX {
                if second {
                    tree.end[parent] = index;
                } else {
                    tree.start[parent] = index;
                }
            }
            tree.low.push(low);
            tree.high.push(high);
            if end - start <= LEAF {
                tree.start.push(start);
                tree.end.push(end);
                tree.leaf.push(true);
                continue;
            }
            let axis = usize::from(high[1] - low[1] > high[0] - low[0]);
            let middle = start + (end - start) / 2;
            items[start..end].select_nth_unstable_by(middle - start, |a, b| a[axis].total_cmp(&b[axis]));
            tree.start.push(0);
            tree.end.push(0);
            tree.leaf.push(false);
            pending.push((middle, end, index, true));
            pending.push((start, middle, index, false));
        }
        tree.items = items;
        tree
    }

    fn box_distance(&self, node: usize, point: [f64; 2]) -> f64 {
        let mut total = 0.0;
        for (axis, &coord) in point.iter().enumerate() {
            let outside = (self.low[node][axis] - coord).max(coord - self.high[node][axis]).max(0.0);
            total += outside * outside;
        }
        total.sqrt()
    }

    fn squared(point: [f32; 2], sample: [f32; 2]) -> f32 {
        let (dx, dy, dz) = (point[0] - sample[0], point[1] - sample[1], 0.0f32);
        (dx * dx + dy * dy) + dz * dz
    }

    fn nearest(&self, point: [f32; 2], stack: &mut Vec<usize>) -> f32 {
        let wide = [f64::from(point[0]), f64::from(point[1])];
        let slack = ROUNDING * (1.0 + wide[0].abs().max(wide[1].abs()));
        let mut best = f32::INFINITY;
        stack.clear();
        stack.push(0);
        while let Some(node) = stack.pop() {
            if self.box_distance(node, wide) > f64::from(best).sqrt() * (1.0 + MARGIN) + slack {
                continue;
            }
            if self.leaf[node] {
                for sample in &self.items[self.start[node]..self.end[node]] {
                    let found = Tree::squared(point, *sample);
                    if found < best {
                        best = found;
                    }
                }
                continue;
            }
            let (first, second) = (self.start[node], self.end[node]);
            if self.box_distance(first, wide) <= self.box_distance(second, wide) {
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

/// Per point (x, y), the distance to the nearest sample (x, y) as `KDTree.find` gives it.
pub fn nearest_distances(samples: &[f64], points: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    check(samples.len() % 2 == 0 && !samples.is_empty(), || format!("samples hold {} values; give at least one (x, y)", samples.len()))?;
    check(points.len() % 2 == 0 && out.len() == points.len() / 2, || format!("{} outputs for {} point values", out.len(), points.len()))?;
    let items: Vec<[f32; 2]> = samples.chunks_exact(2).map(|pair| [pair[0] as f32, pair[1] as f32]).collect();
    let tree = Tree::new(&items);
    rows_mut(out, 1, threads, |first, block| {
        let mut stack = Vec::with_capacity(64);
        for (offset, value) in block.iter_mut().enumerate() {
            let at = 2 * (first + offset);
            *value = f64::from(tree.nearest([points[at] as f32, points[at + 1] as f32], &mut stack));
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_tree_finds_the_brute_force_nearest() {
        let mut state = 12345u64;
        let mut next = || {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((state >> 11) as f64 / (1u64 << 53) as f64) * 100.0 - 50.0
        };
        let samples: Vec<f64> = (0..600).map(|_| next() * 0.3).collect();
        let points: Vec<f64> = (0..4000).map(|_| next() * 2.0).collect();
        let mut out = vec![0.0; 2000];
        nearest_distances(&samples, &points, 3, &mut out).unwrap();
        for (index, value) in out.iter().enumerate() {
            let point = [points[2 * index] as f32, points[2 * index + 1] as f32];
            let best = samples.chunks_exact(2).map(|pair| Tree::squared(point, [pair[0] as f32, pair[1] as f32])).fold(f32::INFINITY, f32::min);
            assert_eq!(*value, f64::from(best.sqrt()));
        }
    }
}
