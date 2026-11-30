//! Least walking time over a grid (Dijkstra), for the worn paths of a meadow: from a start cell to
//! every cell through the 8 neighbours, each step taking Tobler's hiking time, steps steeper than
//! a limit closed, water cells closed and trodden cells walked faster. It mirrors
//! `meadow_paths.dijkstra` step for step: the same neighbour order, a heap ordered by (time, row,
//! column) as Python's tuples are, the same strict improvement test and the same arithmetic, so
//! times and predecessors are equal to the bit.

use std::cmp::{Ordering, Reverse};
use std::collections::BinaryHeap;

use crate::error::{check, KernelResult};

/// Row and column offsets of the 8 neighbours, in `meadow_grid.NEIGHBOURS` order.
pub const NEIGHBOURS: [(i64, i64); 8] = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)];

/// Tobler's hiking function and the limits of a walk.
#[derive(Clone, Copy)]
pub struct Walk {
    pub cell: f64,
    pub steepest: f64,
    pub trail_discount: f64,
    pub speed: f64,
    pub rate: f64,
    pub offset: f64,
}

impl Walk {
    fn step(&self, rise: f64, run: f64) -> f64 {
        if rise.abs() / run > self.steepest {
            return f64::INFINITY;
        }
        let speed = self.speed * (-self.rate * (rise / run + self.offset).abs()).exp();
        run / 1000.0 / speed
    }
}

#[derive(PartialEq)]
struct Entry(f64, i64, i64);

impl Eq for Entry {}

impl PartialOrd for Entry {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

impl Ord for Entry {
    fn cmp(&self, other: &Self) -> Ordering {
        self.0.total_cmp(&other.0).then(self.1.cmp(&other.1)).then(self.2.cmp(&other.2))
    }
}

/// The paths of one search: `times` per cell and `previous` (row, column) per cell, -1 where no
/// path reaches.
pub struct Reached<'a> {
    pub times: &'a mut [f64],
    pub previous: &'a mut [i32],
}

#[allow(clippy::too_many_arguments)]
pub fn walk_times(rows: usize, columns: usize, heights: &[f64], water: &[i32], trodden: &[i32], start: (usize, usize), walk: Walk, out: Reached) -> KernelResult<()> {
    let cells = rows * columns;
    check(heights.len() == cells && water.len() == cells, || format!("{} heights and {} water flags for {} cells", heights.len(), water.len(), cells))?;
    check(trodden.is_empty() || trodden.len() == cells, || format!("{} trodden flags for {} cells", trodden.len(), cells))?;
    check(out.times.len() == cells && out.previous.len() == 2 * cells, || format!("{} times and {} predecessors for {} cells", out.times.len(), out.previous.len(), cells))?;
    check(start.0 < rows && start.1 < columns, || format!("start ({}, {}) is outside the {} x {} grid", start.0, start.1, rows, columns))?;
    check(walk.cell > 0.0, || format!("the cell size must be positive, got {}", walk.cell))?;
    out.times.iter_mut().for_each(|value| *value = f64::INFINITY);
    out.previous.iter_mut().for_each(|value| *value = -1);
    let diagonal = 2.0f64.sqrt();
    out.times[start.0 * columns + start.1] = 0.0;
    let mut queue = BinaryHeap::new();
    queue.push(Reverse(Entry(0.0, start.0 as i64, start.1 as i64)));
    while let Some(Reverse(Entry(time, row, column))) = queue.pop() {
        let here = row as usize * columns + column as usize;
        if time > out.times[here] {
            continue;
        }
        for (dr, dc) in NEIGHBOURS {
            let (r, c) = (row + dr, column + dc);
            if r < 0 || c < 0 || r >= rows as i64 || c >= columns as i64 {
                continue;
            }
            let there = r as usize * columns + c as usize;
            if water[there] != 0 {
                continue;
            }
            let run = walk.cell * if dr != 0 && dc != 0 { diagonal } else { 1.0 };
            let mut step = walk.step(heights[there] - heights[here], run);
            if !trodden.is_empty() && trodden[there] != 0 {
                step *= walk.trail_discount;
            }
            let total = time + step;
            if total < out.times[there] {
                out.times[there] = total;
                out.previous[2 * there] = row as i32;
                out.previous[2 * there + 1] = column as i32;
                queue.push(Reverse(Entry(total, r, c)));
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    const FLAT: Walk = Walk { cell: 10.0, steepest: 1.0, trail_discount: 0.5, speed: 6.0, rate: 3.5, offset: 0.05 };

    #[test]
    fn a_flat_grid_is_walked_at_the_flat_speed() {
        let (mut times, mut previous) = (vec![0.0; 9], vec![0; 18]);
        walk_times(3, 3, &[0.0; 9], &[0; 9], &[], (0, 0), FLAT, Reached { times: &mut times, previous: &mut previous }).unwrap();
        let speed = 6.0 * (-3.5f64 * 0.05).exp();
        assert_eq!(times[1], 10.0 / 1000.0 / speed);
        assert_eq!(times[4], 10.0 * 2.0f64.sqrt() / 1000.0 / speed);
        assert_eq!(&previous[8..10], &[0, 0]);
    }

    #[test]
    fn water_closes_a_cell() {
        let (mut times, mut previous) = (vec![0.0; 3], vec![0; 6]);
        walk_times(1, 3, &[0.0; 3], &[0, 1, 0], &[], (0, 0), FLAT, Reached { times: &mut times, previous: &mut previous }).unwrap();
        assert!(times[2].is_infinite() && previous[4] == -1);
    }
}
