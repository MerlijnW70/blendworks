//! Thermal slides: slope-limited mass transfer (Musgrave, Kolb & Mace 1989; Olsen 2004) with a
//! critical angle per cell. Material on a cell stands at most at its own critical tangent:
//! towards each valid neighbour the excess is e = ((h - h_n) - tan(c) x distance) x w, where the
//! pair weight w is the smaller of the two cells' weights (1 without weights), so a weight of 0
//! holds a cell still and a weight between 0 and 1 slows it. A cell with positive excesses moves
//! rate x max(e) / 2 of material, shared among those neighbours in proportion to their excess,
//! so a single step never reverses a slope. Every iteration first computes the moving fraction
//! f = rate x max(e) / (2 x sum(e)) of every cell from the same heights (Jacobi), then each cell
//! gathers h' = h - sum_n f e_n + sum_n f_n e_(n to cell), in neighbour order. Outlets keep their
//! heights, so what slides onto them leaves the grid; no-data cells take no part. Mass is
//! conserved otherwise. With a margin, the slides stop after the first iteration whose largest
//! excess is at most the margin: the slopes have settled at the critical angle.
//!
//! The sweep order computes the same physics with another order of floating-point operations:
//! neighbours sides first (east, south, west, north, then south-east, south-west, north-east,
//! north-west), the fraction as (rate x 0.5 x max(e)) / sum(e), and each cell giving and taking
//! direction by direction, h' = ((h - f e_1) + f_1 e_1) - f e_2 + ... The erode command runs in
//! this order: its droplets and slides alternate, so a difference of one rounding step would
//! send droplets along other paths, and the order keeps its results reproducible to the bit.

use crate::error::{check, KernelResult};
use crate::grid::{Grid, INTERIOR, OPPOSITE};
use crate::team::{all_of, copy_into, rows_mut, rows_mut2};

/// Slots of `grid::NEIGHBOURS` in the sweep order.
const SWEEP: [usize; 8] = [0, 2, 4, 6, 1, 3, 7, 5];

/// Which cells take part, when the slides end and in which order they add up.
#[derive(Clone, Copy, Default)]
pub struct Settle<'a> {
    /// Weight of each cell in [0, 1]; the pair weight is the smaller of two neighbours' weights.
    pub weight: Option<&'a [f64]>,
    /// Stop after the first iteration whose largest excess is at most this many metres.
    pub margin: Option<f64>,
    /// Run in the sweep order with this length of a diagonal step in metres.
    pub sweep: Option<f64>,
}

struct Pass<'a> {
    grid: &'a Grid,
    source: &'a [f64],
    tangent: &'a [f64],
    weight: Option<&'a [f64]>,
    distances: [f64; 8],
    sweep: bool,
}

impl Pass<'_> {
    fn each(&self, cell: usize, mut visit: impl FnMut(usize, usize)) {
        if self.sweep {
            for slot in SWEEP {
                if let Some(other) = self.grid.neighbour(cell, slot) {
                    visit(slot, other);
                }
            }
        } else {
            self.grid.for_neighbours(cell, visit);
        }
    }

    fn excess(&self, from: usize, to: usize, slot: usize) -> f64 {
        let pair = match self.weight {
            Some(found) => found[from].min(found[to]),
            None => 1.0,
        };
        ((self.source[from] - self.source[to]) - self.tangent[from] * self.distances[slot]) * pair
    }

    fn fraction(&self, cell: usize, rate: f64) -> (f64, f64) {
        let mut total = 0.0;
        let mut largest = 0.0;
        self.each(cell, |slot, other| {
            if self.source[other].is_finite() {
                let found = self.excess(cell, other, slot);
                if found > 0.0 {
                    total += found;
                    if found > largest {
                        largest = found;
                    }
                }
            }
        });
        if total <= 0.0 {
            (0.0, largest)
        } else if self.sweep {
            (rate * 0.5 * largest / total, largest)
        } else {
            (rate * largest / (2.0 * total), largest)
        }
    }

    fn moved(&self, from: usize, to: Option<usize>, slot: usize, fraction: &[f64]) -> f64 {
        match to {
            Some(to) if self.source[from].is_finite() && self.source[to].is_finite() => {
                let found = self.excess(from, to, slot);
                if found > 0.0 {
                    fraction[from] * found
                } else {
                    0.0
                }
            }
            _ => 0.0,
        }
    }

    fn gather(&self, cell: usize, fraction: &[f64]) -> f64 {
        let here = self.source[cell];
        if self.sweep {
            let mut value = here;
            for slot in SWEEP {
                let gone = self.moved(cell, self.grid.neighbour(cell, slot), slot, fraction);
                let taken = self.grid.neighbour(cell, OPPOSITE[slot]).map_or(0.0, |donor| self.moved(donor, Some(cell), slot, fraction));
                value = value - gone + taken;
            }
            return value;
        }
        let mut sent = 0.0;
        let mut received = 0.0;
        self.grid.for_neighbours(cell, |slot, other| {
            if !self.source[other].is_finite() {
                return;
            }
            let outgoing = self.excess(cell, other, slot);
            if outgoing > 0.0 {
                sent += fraction[cell] * outgoing;
            }
            let incoming = self.excess(other, cell, OPPOSITE[slot]);
            if incoming > 0.0 {
                received += fraction[other] * incoming;
            }
        });
        here - sent + received
    }
}

fn check_settle(grid: &Grid, settle: &Settle, threads: usize) -> KernelResult<()> {
    if let Some(weight) = settle.weight {
        grid.expect_len("weight", weight.len(), 1)?;
        check(all_of(grid.count(), threads, |cell| (0.0..=1.0).contains(&weight[cell])), || "every weight must be in [0, 1]".to_string())?;
    }
    if let Some(margin) = settle.margin {
        check(margin.is_finite() && margin >= 0.0, || format!("the settling margin must be finite and at least 0, got {}", margin))?;
    }
    if let Some(diagonal) = settle.sweep {
        check(diagonal.is_finite() && diagonal > 0.0, || format!("the diagonal step must be finite and above 0, got {}", diagonal))?;
    }
    Ok(())
}

pub fn slide(grid: &Grid, heights: &[f64], tangent: &[f64], rate: f64, iterations: usize, threads: usize, out: &mut [f64]) -> KernelResult<()> {
    settle(grid, heights, tangent, rate, iterations, Settle::default(), threads, out).map(|_| ())
}

/// Runs at most `iterations` slides into `out` and returns how many ran and whether the margin
/// stopped them.
#[allow(clippy::too_many_arguments)]
pub fn settle(grid: &Grid, heights: &[f64], tangent: &[f64], rate: f64, iterations: usize, settle: Settle, threads: usize, out: &mut [f64]) -> KernelResult<(usize, bool)> {
    grid.expect_len("heights", heights.len(), 1)?;
    grid.expect_len("critical tangent", tangent.len(), 1)?;
    grid.expect_len("out", out.len(), 1)?;
    check(rate.is_finite() && rate > 0.0 && rate <= 1.0, || format!("the slide rate must be in (0, 1], got {}", rate))?;
    check(iterations <= 1_000_000, || format!("at most 1000000 iterations, got {}", iterations))?;
    check(all_of(grid.count(), threads, |cell| !heights[cell].is_finite() || (tangent[cell].is_finite() && tangent[cell] >= 0.0)), || "the critical tangent must be finite and at least 0 on every valid cell".to_string())?;
    check_settle(grid, &settle, threads)?;
    if iterations == 0 {
        copy_into(heights, out, threads);
        return Ok((0, false));
    }
    let status = grid.status(heights, threads);
    let mut distances = grid.distances();
    if let Some(diagonal) = settle.sweep {
        for slot in [1, 3, 5, 7] {
            distances[slot] = diagonal;
        }
    }
    let columns = grid.columns;
    let mut scratch = vec![0.0; grid.count()];
    let mut fraction = vec![0.0; grid.count()];
    let mut peak = vec![0.0; grid.count()];
    for iteration in 0..iterations {
        let into_out = match settle.margin {
            Some(_) => iteration % 2 == 1,
            None => (iterations - iteration) % 2 == 1,
        };
        let (source, next): (&[f64], &mut [f64]) = if into_out { (&scratch[..], &mut *out) } else { (&*out, &mut scratch[..]) };
        let pass = Pass { grid, source: if iteration == 0 { heights } else { source }, tangent, weight: settle.weight, distances, sweep: settle.sweep.is_some() };
        rows_mut2(&mut fraction, columns, &mut peak, columns, threads, |first, block, peaks| {
            for (offset, value) in block.iter_mut().enumerate() {
                let cell = first * columns + offset;
                let (moving, largest) = if status[cell] == INTERIOR { pass.fraction(cell, rate) } else { (0.0, 0.0) };
                *value = moving;
                peaks[offset] = largest;
            }
        });
        let fraction: &[f64] = &fraction;
        rows_mut(next, columns, threads, |first, block| {
            for (offset, value) in block.iter_mut().enumerate() {
                let cell = first * columns + offset;
                *value = if status[cell] == INTERIOR { pass.gather(cell, fraction) } else { pass.source[cell] };
            }
        });
        if let Some(margin) = settle.margin {
            if peak.iter().fold(0.0f64, |high, &value| high.max(value)) <= margin {
                if !into_out {
                    copy_into(&scratch, out, threads);
                }
                return Ok((iteration + 1, true));
            }
        }
    }
    if settle.margin.is_some() && iterations % 2 == 1 {
        copy_into(&scratch, out, threads);
    }
    Ok((iterations, false))
}
