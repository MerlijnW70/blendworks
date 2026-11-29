//! Ground cover kernels: the distance of points to the nearest view centre, the gap between the
//! view and each triangle's bounding sphere, and the gap of points to obstacle bounding boxes.
//! Each computes every value with the same operations in the same order as the numpy code it
//! replaces (`cover_reference.py`): a squared length sums x, y and z from left to right, a
//! triangle centre is ((a + b) + c) / 3, and minima and maxima propagate NaN like numpy's, so
//! the results are equal to the bit at every thread count.

use crate::error::{check, KernelResult};
use crate::team::{rows_mut, rows_mut2};

fn minimum(a: f64, b: f64) -> f64 {
    if a.is_nan() || b.is_nan() {
        f64::NAN
    } else if b < a {
        b
    } else {
        a
    }
}

fn maximum(a: f64, b: f64) -> f64 {
    if a.is_nan() || b.is_nan() {
        f64::NAN
    } else if b > a {
        b
    } else {
        a
    }
}

fn length(x: f64, y: f64, z: f64) -> f64 {
    ((x * x + y * y) + z * z).sqrt()
}

fn nearest(point: [f64; 3], origins: &[f64]) -> f64 {
    let mut best = f64::NAN;
    for (index, origin) in origins.chunks_exact(3).enumerate() {
        let found = length(point[0] - origin[0], point[1] - origin[1], point[2] - origin[2]);
        best = if index == 0 { found } else { minimum(best, found) };
    }
    best
}

fn checked_points(points: &[f64], out: usize, origins: &[f64]) -> KernelResult<()> {
    check(points.len() % 3 == 0, || format!("points hold {} values, not a multiple of 3", points.len()))?;
    check(out == points.len() / 3, || format!("{} outputs for {} points", out, points.len() / 3))?;
    check(!origins.is_empty() && origins.len() % 3 == 0, || format!("origins hold {} values; give at least one point of 3", origins.len()))
}

/// The distance of every point to the nearest origin.
pub fn view_distances(points: &[f64], origins: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    checked_points(points, out.len(), origins)?;
    rows_mut(out, 1, threads, |first, block| {
        for (offset, value) in block.iter_mut().enumerate() {
            let at = 3 * (first + offset);
            *value = nearest([points[at], points[at + 1], points[at + 2]], origins);
        }
    });
    Ok(())
}

/// Per triangle, the distance from the nearest origin to its centre less the largest distance
/// from the centre to a corner: the gap between the view and the triangle's bounding sphere.
pub fn triangle_gaps(corners: &[f64], origins: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    check(corners.len() % 9 == 0, || format!("corners hold {} values, not a multiple of 9", corners.len()))?;
    check(out.len() == corners.len() / 9, || format!("{} outputs for {} triangles", out.len(), corners.len() / 9))?;
    check(!origins.is_empty() && origins.len() % 3 == 0, || format!("origins hold {} values; give at least one point of 3", origins.len()))?;
    rows_mut(out, 1, threads, |first, block| {
        for (offset, value) in block.iter_mut().enumerate() {
            let at = 9 * (first + offset);
            let corner = |k: usize, axis: usize| corners[at + 3 * k + axis];
            let centre = [0, 1, 2].map(|axis| ((corner(0, axis) + corner(1, axis)) + corner(2, axis)) / 3.0);
            let mut span = f64::NAN;
            for k in 0..3 {
                let found = length(corner(k, 0) - centre[0], corner(k, 1) - centre[1], corner(k, 2) - centre[2]);
                span = if k == 0 { found } else { maximum(span, found) };
            }
            *value = nearest(centre, origins) - span;
        }
    });
    Ok(())
}

/// Per point, the distance to the nearest of the boxes [low, high] (0 inside one) and whether
/// it lies in one.
pub fn box_gaps(points: &[f64], lows: &[f64], highs: &[f64], threads: usize, gaps: &mut [f64], enclosed: &mut [i32]) -> KernelResult<()> {
    check(points.len() % 3 == 0, || format!("points hold {} values, not a multiple of 3", points.len()))?;
    check(gaps.len() == points.len() / 3 && enclosed.len() == gaps.len(), || format!("{} gaps and {} flags for {} points", gaps.len(), enclosed.len(), points.len() / 3))?;
    check(lows.len() == highs.len() && lows.len() % 3 == 0, || format!("{} lows and {} highs; give whole boxes", lows.len(), highs.len()))?;
    rows_mut2(gaps, 1, enclosed, 1, threads, |first, block, flags| {
        for (offset, (value, flag)) in block.iter_mut().zip(flags.iter_mut()).enumerate() {
            let at = 3 * (first + offset);
            let mut gap = f64::INFINITY;
            let mut inside = false;
            for (low, high) in lows.chunks_exact(3).zip(highs.chunks_exact(3)) {
                let outside = [0, 1, 2].map(|axis| maximum(maximum(low[axis] - points[at + axis], points[at + axis] - high[axis]), 0.0));
                let found = length(outside[0], outside[1], outside[2]);
                gap = minimum(gap, found);
                inside |= found == 0.0;
            }
            *value = gap;
            *flag = i32::from(inside);
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn distances_take_the_nearest_origin() {
        let mut out = [0.0; 2];
        view_distances(&[0.0, 0.0, 0.0, 10.0, 0.0, 0.0], &[3.0, 4.0, 0.0, 10.0, 0.0, 1.0], 2, &mut out).unwrap();
        assert_eq!(out, [5.0, 1.0]);
    }

    #[test]
    fn a_point_inside_a_box_has_no_gap() {
        let (mut gaps, mut enclosed) = ([0.0; 2], [0; 2]);
        box_gaps(&[0.5, 0.5, 0.5, 3.0, 0.5, 0.5], &[0.0; 3], &[1.0; 3], 1, &mut gaps, &mut enclosed).unwrap();
        assert_eq!(gaps, [0.0, 2.0]);
        assert_eq!(enclosed, [1, 0]);
    }
}
