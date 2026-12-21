use crate::cad_distance::{dot, sub, D3};
use crate::error::{KernelError, KernelResult};
use crate::organic_grid::{by_planes, falloff, smin, smoothstep, Grid3};
use crate::organic_shapes::{Shape, SHAPE_RECORD};

pub const OP_RECORD: usize = 12;
pub const REPORT_RECORD: usize = 6;
pub const LOCK_RECORD: usize = 7;
const BEHIND_STEPS: f64 = 2.0;
pub const LIMITS_RECORD: usize = 3;
pub const NEIGHBOUR_RECORD: usize = 2;
pub const ADD: f64 = 1.0;
pub const CUT: f64 = 2.0;
pub const DISPLACE: f64 = 3.0;
pub const SMOOTH: f64 = 4.0;
const SMOOTH_RATE: f64 = 0.5;
const MOST_SMOOTH_ROUNDS: f64 = 200.0;
const HELD: f64 = 0.5;

pub struct Limits {
    pub out: f64,
    pub inward: f64,
    pub transition: f64,
}

impl Limits {
    pub fn from_record(record: &[f64]) -> KernelResult<Limits> {
        if record.len() != LIMITS_RECORD || !record.iter().all(|value| value.is_finite() && *value >= 0.0) {
            return Err(KernelError::invalid("limits are max_out, max_in and the lock transition, each finite and not negative"));
        }
        Ok(Limits { out: record[0], inward: record[1], transition: record[2] })
    }
}

struct Op {
    mode: f64,
    blend: f64,
    shapes: Vec<Shape>,
    centre: D3,
    radius: f64,
    amount: f64,
    rounds: usize,
}

fn op_of(record: &[f64], shapes: &[f64]) -> KernelResult<Op> {
    if !record.iter().all(|value| value.is_finite()) || record[1] < 0.0 {
        return Err(KernelError::invalid("every operation number must be finite and the blend not negative"));
    }
    let (first, count) = (record[2], record[3]);
    let total = (shapes.len() / SHAPE_RECORD) as f64;
    if first < 0.0 || count < 0.0 || first.fract() != 0.0 || count.fract() != 0.0 || first + count > total {
        return Err(KernelError::invalid(format!("an operation names shapes {} to {}, outside the {} given", first, first + count, total)));
    }
    let mode = record[0];
    let shaped = mode == ADD || mode == CUT;
    if shaped && count < 1.0 {
        return Err(KernelError::invalid("an add or cut operation needs at least one shape"));
    }
    if !shaped && mode != DISPLACE && mode != SMOOTH {
        return Err(KernelError::invalid(format!("operation mode {} is not add (1), cut (2), displace (3) or smooth (4)", mode)));
    }
    if !shaped && record[7].partial_cmp(&0.0) != Some(std::cmp::Ordering::Greater) {
        return Err(KernelError::invalid("a displace or smooth operation needs a positive radius"));
    }
    if mode == SMOOTH && !(record[9] >= 1.0 && record[9] <= MOST_SMOOTH_ROUNDS) {
        return Err(KernelError::invalid(format!("a smooth operation runs 1 to {} rounds", MOST_SMOOTH_ROUNDS)));
    }
    let mut parsed = Vec::with_capacity(count as usize);
    for index in first as usize..(first + count) as usize {
        parsed.push(Shape::from_record(&shapes[index * SHAPE_RECORD..(index + 1) * SHAPE_RECORD])?);
    }
    Ok(Op { mode, blend: record[1], shapes: parsed, centre: [record[4], record[5], record[6]], radius: record[7], amount: record[8], rounds: record[9] as usize })
}

fn grown(bounds: (D3, D3), by: f64) -> (D3, D3) {
    let (low, high) = bounds;
    ([low[0] - by, low[1] - by, low[2] - by], [high[0] + by, high[1] + by, high[2] + by])
}

fn op_bounds(op: &Op, step: f64) -> (D3, D3) {
    if op.shapes.is_empty() {
        let reach = op.radius + step;
        return ([op.centre[0] - reach, op.centre[1] - reach, op.centre[2] - reach], [op.centre[0] + reach, op.centre[1] + reach, op.centre[2] + reach]);
    }
    let mut low = [f64::INFINITY; 3];
    let mut high = [f64::NEG_INFINITY; 3];
    for shape in &op.shapes {
        let (a, b) = shape.bounds();
        for axis in 0..3 {
            low[axis] = low[axis].min(a[axis]);
            high[axis] = high[axis].max(b[axis]);
        }
    }
    grown((low, high), op.blend + 2.0 * step)
}

fn lock_weight(point: D3, lock: &[f64], transition: f64, step: f64) -> f64 {
    let gap = sub(point, [lock[0], lock[1], lock[2]]);
    let lateral = dot(gap, gap).sqrt() - lock[3];
    let around = if transition > 0.0 { smoothstep(lateral / transition) } else if lateral <= 0.0 { 0.0 } else { 1.0 };
    let normal = [lock[4], lock[5], lock[6]];
    if dot(normal, normal) == 0.0 {
        return around;
    }
    let behind = -dot(gap, normal) - BEHIND_STEPS * step;
    around.max(smoothstep(behind / (BEHIND_STEPS * step)))
}

pub fn lock_weights(grid: &Grid3, locks: &[f64], transition: f64, threads: usize) -> KernelResult<Vec<f64>> {
    if locks.len() % LOCK_RECORD != 0 || !locks.iter().all(|value| value.is_finite()) {
        return Err(KernelError::invalid("locks are finite x, y, z, radius and outward normal records"));
    }
    let mut weights = vec![1.0f64; grid.count()];
    let plane = grid.plane();
    by_planes(&mut weights, plane, threads, |first, block| {
        let planes = block.len() / plane;
        for lock in locks.chunks(LOCK_RECORD) {
            let centre = [lock[0], lock[1], lock[2]];
            let (low, high) = grown((centre, centre), lock[3] + transition);
            let span = match grid.span(low, high) {
                Some(span) => span,
                None => continue,
            };
            for z in span[2][0].max(first)..span[2][1].min(first + planes) {
                for y in span[1][0]..span[1][1] {
                    for x in span[0][0]..span[0][1] {
                        let weight = lock_weight(grid.point(x, y, z), lock, transition, grid.step);
                        let local = (z - first) * plane + y * grid.size[0] + x;
                        block[local] = block[local].min(weight);
                    }
                }
            }
        }
    });
    Ok(weights)
}

fn splatted(grid: &Grid3, op: &Op, span: &[[usize; 2]; 3], threads: usize) -> Vec<f64> {
    let size = [span[0][1] - span[0][0], span[1][1] - span[1][0], span[2][1] - span[2][0]];
    let plane = size[0] * size[1];
    let mut scratch = vec![f64::INFINITY; plane * size[2]];
    by_planes(&mut scratch, plane, threads, |first, block| {
        let planes = block.len() / plane;
        for shape in &op.shapes {
            let (low, high) = grown(shape.bounds(), op.blend + 2.0 * grid.step);
            let reach = match grid.span(low, high) {
                Some(reach) => reach,
                None => continue,
            };
            let z0 = reach[2][0].max(span[2][0] + first);
            let z1 = reach[2][1].min(span[2][0] + first + planes);
            for z in z0..z1 {
                for y in reach[1][0].max(span[1][0])..reach[1][1].min(span[1][1]) {
                    for x in reach[0][0].max(span[0][0])..reach[0][1].min(span[0][1]) {
                        let local = ((z - span[2][0] - first) * size[1] + (y - span[1][0])) * size[0] + (x - span[0][0]);
                        let distance = shape.distance(grid.point(x, y, z));
                        if distance < block[local] {
                            block[local] = distance;
                        }
                    }
                }
            }
        }
    });
    scratch
}

fn smoothed(grid: &Grid3, op: &Op, span: &[[usize; 2]; 3], field: &mut [f64]) {
    let mut next = field.to_vec();
    for _ in 0..op.rounds {
        for z in span[2][0].max(1)..span[2][1].min(grid.size[2] - 1) {
            for y in span[1][0].max(1)..span[1][1].min(grid.size[1] - 1) {
                for x in span[0][0].max(1)..span[0][1].min(grid.size[0] - 1) {
                    let gap = sub(grid.point(x, y, z), op.centre);
                    let weight = falloff(dot(gap, gap).sqrt(), op.radius);
                    if weight <= 0.0 {
                        continue;
                    }
                    let index = grid.index(x, y, z);
                    let around = field[index - 1] + field[index + 1] + field[index - grid.size[0]] + field[index + grid.size[0]] + field[index - grid.plane()] + field[index + grid.plane()];
                    next[index] = field[index] + weight * SMOOTH_RATE * (around / 6.0 - field[index]);
                }
            }
        }
        for z in span[2][0]..span[2][1] {
            for y in span[1][0]..span[1][1] {
                let start = grid.index(span[0][0], y, z);
                let end = grid.index(span[0][1] - 1, y, z) + 1;
                field[start..end].copy_from_slice(&next[start..end]);
            }
        }
    }
}

pub struct Room<'a> {
    pub room: &'a [f64],
    pub nearest: &'a [f64],
    pub neighbours: usize,
}

impl<'a> Room<'a> {
    fn check(&self, grid: &Grid3) -> KernelResult<()> {
        if self.room.is_empty() && self.nearest.is_empty() && self.neighbours == 0 {
            return Ok(());
        }
        grid.check("the neighbour room", self.room)?;
        grid.check("the nearest neighbour", self.nearest)?;
        if !self.room.iter().all(|value| value.is_finite()) || !self.nearest.iter().all(|value| *value >= 0.0 && value.fract() == 0.0 && (*value as usize) < self.neighbours) {
            return Err(KernelError::invalid(format!("the room must be finite and every nearest neighbour a whole number below {}", self.neighbours)));
        }
        Ok(())
    }

    fn at(&self, index: usize) -> Option<(f64, usize)> {
        if self.room.is_empty() {
            None
        } else {
            Some((self.room[index], self.nearest[index] as usize))
        }
    }
}

struct Tally {
    row: Vec<f64>,
}

impl Tally {
    fn new(neighbours: usize) -> Tally {
        Tally { row: vec![0.0; REPORT_RECORD + NEIGHBOUR_RECORD * neighbours] }
    }

    fn note(&mut self, before: f64, after: f64, envelope: f64, weight: f64, room: Option<(f64, usize)>) {
        if before == after {
            return;
        }
        self.row[5] += 1.0;
        let was_inside = before < 0.0;
        let now_inside = after < 0.0;
        if was_inside == now_inside {
            return;
        }
        if now_inside {
            self.row[0] += 1.0;
            self.row[3] = self.row[3].max(envelope);
            if let Some((room, neighbour)) = room {
                if room < 0.0 && envelope >= 0.0 && weight >= HELD {
                    let at = REPORT_RECORD + NEIGHBOUR_RECORD * neighbour;
                    self.row[at] += 1.0;
                    self.row[at + 1] = self.row[at + 1].max(-room);
                }
            }
        } else {
            self.row[1] += 1.0;
            self.row[4] = self.row[4].max(-envelope);
        }
        if weight < HELD {
            self.row[2] += 1.0;
        }
    }
}

fn changed(op: &Op, before: f64, shape: f64, point: D3) -> f64 {
    if op.mode == ADD {
        smin(before, shape, op.blend)
    } else if op.mode == CUT {
        -smin(-before, shape, op.blend)
    } else {
        let gap = sub(point, op.centre);
        before - op.amount * falloff(dot(gap, gap).sqrt(), op.radius)
    }
}

fn apply(grid: &Grid3, op: &Op, envelope: &[f64], weights: &[f64], room: &Room, field: &mut [f64], threads: usize) -> Vec<f64> {
    let mut tally = Tally::new(room.neighbours);
    let (low, high) = op_bounds(op, grid.step);
    let span = match grid.span(low, high) {
        Some(span) => span,
        None => return tally.row,
    };
    if op.mode == SMOOTH {
        let before: Vec<f64> = field.to_vec();
        smoothed(grid, op, &span, field);
        for index in 0..field.len() {
            tally.note(before[index], field[index], envelope[index], weights[index], room.at(index));
        }
        return tally.row;
    }
    let scratch = if op.shapes.is_empty() { Vec::new() } else { splatted(grid, op, &span, threads) };
    let size = [span[0][1] - span[0][0], span[1][1] - span[1][0]];
    for z in span[2][0]..span[2][1] {
        for y in span[1][0]..span[1][1] {
            for x in span[0][0]..span[0][1] {
                let index = grid.index(x, y, z);
                let shape = if scratch.is_empty() { 0.0 } else { scratch[((z - span[2][0]) * size[1] + (y - span[1][0])) * size[0] + (x - span[0][0])] };
                let after = changed(op, field[index], shape, grid.point(x, y, z));
                tally.note(field[index], after, envelope[index], weights[index], room.at(index));
                field[index] = after;
            }
        }
    }
    tally.row
}

fn on_boundary(grid: &Grid3, x: usize, y: usize, z: usize) -> bool {
    x == 0 || y == 0 || z == 0 || x + 1 == grid.size[0] || y + 1 == grid.size[1] || z + 1 == grid.size[2]
}

fn settle(grid: &Grid3, envelope: &[f64], weights: &[f64], limits: &Limits, room: &Room, field: &mut [f64]) {
    for z in 0..grid.size[2] {
        for y in 0..grid.size[1] {
            for x in 0..grid.size[0] {
                let index = grid.index(x, y, z);
                let base = envelope[index];
                let mut value = base + weights[index] * (field[index] - base);
                value = value.max(base - limits.out).min(base + limits.inward);
                if let Some((room, _)) = room.at(index) {
                    value = value.max(base.min(-room));
                }
                if on_boundary(grid, x, y, z) {
                    value = value.max(grid.step);
                }
                field[index] = value;
            }
        }
    }
}

pub struct Work<'a> {
    pub ops: &'a [f64],
    pub shapes: &'a [f64],
    pub locks: &'a [f64],
    pub limits: Limits,
    pub room: Room<'a>,
}

pub fn finish_field(grid: &Grid3, envelope: &[f64], work: &Work, threads: usize, field: &mut [f64], report: &mut [f64]) -> KernelResult<()> {
    grid.check("the envelope field", envelope)?;
    grid.check("the finished field", field)?;
    if work.ops.len() % OP_RECORD != 0 || work.shapes.len() % SHAPE_RECORD != 0 {
        return Err(KernelError::invalid(format!("operations are records of {} numbers and shapes of {}", OP_RECORD, SHAPE_RECORD)));
    }
    let count = work.ops.len() / OP_RECORD;
    let width = REPORT_RECORD + NEIGHBOUR_RECORD * work.room.neighbours;
    if report.len() != count * width {
        return Err(KernelError::invalid(format!("the report holds {} numbers, not {} for {} operations and {} neighbours", report.len(), count * width, count, work.room.neighbours)));
    }
    work.room.check(grid)?;
    let ops = work.ops.chunks(OP_RECORD).map(|record| op_of(record, work.shapes)).collect::<KernelResult<Vec<Op>>>()?;
    let weights = lock_weights(grid, work.locks, work.limits.transition, threads)?;
    field.copy_from_slice(envelope);
    for (index, op) in ops.iter().enumerate() {
        let row = apply(grid, op, envelope, &weights, &work.room, field, threads);
        report[index * width..(index + 1) * width].copy_from_slice(&row);
    }
    settle(grid, envelope, &weights, &work.limits, &work.room, field);
    Ok(())
}
