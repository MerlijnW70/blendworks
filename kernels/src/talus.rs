use crate::error::{check, KernelResult};
use crate::grid::{Grid, INTERIOR};
use crate::team::{all_of, copy_into, rows_mut, rows_mut2};

pub struct Repose {
    pub tangent: f64,
    pub share: f64,
    pub tolerance: f64,
    pub iterations: usize,
}

fn descent(grid: &Grid, surface: &[f64], cell: usize, distances: &[f64; 8]) -> Option<(usize, usize)> {
    let mut best = 0.0;
    let mut found = None;
    grid.for_neighbours(cell, |slot, other| {
        if surface[other].is_finite() {
            let gradient = (surface[cell] - surface[other]) / distances[slot];
            if gradient > best {
                best = gradient;
                found = Some((other, slot));
            }
        }
    });
    found
}

pub fn avalanche(grid: &Grid, bedrock: &[f64], debris: &[f64], kept: &[f64], repose: &Repose, threads: usize, out: &mut [f64]) -> KernelResult<usize> {
    grid.expect_len("bedrock", bedrock.len(), 1)?;
    grid.expect_len("debris", debris.len(), 1)?;
    grid.expect_len("kept", kept.len(), 1)?;
    grid.expect_len("out", out.len(), 1)?;
    check(repose.tangent.is_finite() && repose.tangent >= 0.0, || format!("the repose tangent must be finite and at least 0, got {}", repose.tangent))?;
    check(repose.share > 0.0 && repose.share <= 1.0, || format!("the moved share must be in (0, 1], got {}", repose.share))?;
    check(repose.tolerance.is_finite() && repose.tolerance >= 0.0, || format!("the tolerance must be finite and at least 0, got {}", repose.tolerance))?;
    check(all_of(grid.count(), threads, |cell| debris[cell].is_finite() && debris[cell] >= 0.0), || "every debris depth must be finite and at least 0".to_string())?;
    let status = grid.status(bedrock, threads);
    let distances = grid.distances();
    let columns = grid.columns;
    copy_into(debris, out, threads);
    let mut surface = vec![0.0; grid.count()];
    let mut moved = vec![0.0; grid.count()];
    let mut target = vec![usize::MAX; grid.count()];
    let mut next = vec![0.0; grid.count()];
    for done in 1..=repose.iterations {
        {
            let current: &[f64] = out;
            rows_mut(&mut surface, columns, threads, |first, block| {
                for (offset, value) in block.iter_mut().enumerate() {
                    let cell = first * columns + offset;
                    *value = bedrock[cell] + current[cell];
                }
            });
        }
        {
            let current: &[f64] = out;
            let surface: &[f64] = &surface;
            rows_mut2(&mut moved, columns, &mut target, columns, threads, |first, gone, towards| {
                for offset in 0..gone.len() {
                    let cell = first * columns + offset;
                    gone[offset] = 0.0;
                    towards[offset] = usize::MAX;
                    if status[cell] != INTERIOR {
                        continue;
                    }
                    if let Some((other, slot)) = descent(grid, surface, cell, &distances) {
                        let excess = (surface[cell] - surface[other]) - repose.tangent * distances[slot];
                        if excess > 0.0 {
                            gone[offset] = current[cell].min(excess * repose.share);
                            towards[offset] = other;
                        }
                    }
                }
            });
        }
        if moved.iter().fold(0.0f64, |high, &value| high.max(value)) <= repose.tolerance {
            return Ok(done);
        }
        {
            let current: &[f64] = out;
            let moved: &[f64] = &moved;
            let target: &[usize] = &target;
            rows_mut(&mut next, columns, threads, |first, block| {
                for (offset, value) in block.iter_mut().enumerate() {
                    let cell = first * columns + offset;
                    let mut total = current[cell] - moved[cell];
                    grid.for_neighbours(cell, |_, other| {
                        if target[other] == cell {
                            total += moved[other];
                        }
                    });
                    *value = total * kept[cell];
                }
            });
        }
        copy_into(&next, out, threads);
    }
    Ok(repose.iterations)
}

pub struct Runout {
    pub gravity: f64,
    pub impact_kept: f64,
    pub most_steps: usize,
}

fn step_length(columns: usize, spacing_x: f64, spacing_y: f64, from: usize, to: usize) -> f64 {
    let dx = ((to % columns) as f64 - (from % columns) as f64) * spacing_x;
    let dy = ((to / columns) as f64 - (from / columns) as f64) * spacing_y;
    (dx * dx + dy * dy).sqrt()
}

fn ahead_of(grid: &Grid, cell: usize, dr: isize, dc: isize) -> Option<usize> {
    let row = (cell / grid.columns) as isize + dr;
    let column = (cell % grid.columns) as isize + dc;
    if row < 0 || column < 0 || row >= grid.rows as isize || column >= grid.columns as isize {
        None
    } else {
        Some(row as usize * grid.columns + column as usize)
    }
}

#[allow(clippy::too_many_arguments)]
pub fn run_blocks(grid: &Grid, surface: &[f64], target: &[i32], steep: &[f64], starts: &[i32], friction: &[f64], runout: &Runout, stops: &mut [i32], travelled: &mut [f64]) -> KernelResult<()> {
    grid.expect_len("surface", surface.len(), 1)?;
    grid.expect_len("target", target.len(), 1)?;
    grid.expect_len("steep", steep.len(), 1)?;
    check(starts.len() == friction.len() && starts.len() == stops.len() && starts.len() == travelled.len(), || "every block needs a start, a friction, a stop and a run".to_string())?;
    let count = grid.count() as i32;
    check(starts.iter().all(|&start| (0..count).contains(&start)) && target.iter().all(|&next| (0..count).contains(&next)), || "starts and targets must be cells of the grid".to_string())?;
    let columns = grid.columns;
    for block in 0..starts.len() {
        let start = starts[block] as usize;
        let mut cell = start;
        let mut run = 0.0;
        for _ in 0..runout.most_steps {
            let next = target[cell] as usize;
            if steep[cell] <= 0.0 || next == cell {
                break;
            }
            run += step_length(columns, grid.spacing_x, grid.spacing_y, cell, next);
            cell = next;
        }
        let mut energy = 2.0 * runout.gravity * (surface[start] - surface[cell]) * runout.impact_kept;
        let mut heading: Option<(isize, isize)> = None;
        for _ in 0..runout.most_steps {
            let mut next = target[cell] as usize;
            if next == cell {
                match heading.and_then(|(dr, dc)| ahead_of(grid, cell, dr, dc)) {
                    Some(found) => next = found,
                    None => break,
                }
            }
            heading = Some(((next / columns) as isize - (cell / columns) as isize, (next % columns) as isize - (cell % columns) as isize));
            let reach = step_length(columns, grid.spacing_x, grid.spacing_y, cell, next);
            energy += 2.0 * runout.gravity * ((surface[cell] - surface[next]) - friction[block] * reach);
            if energy <= 0.0 {
                break;
            }
            cell = next;
            run += reach;
        }
        stops[block] = cell as i32;
        travelled[block] = run;
    }
    Ok(())
}
