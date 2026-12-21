use crate::error::{check, KernelResult};
use crate::grid::Grid;

pub struct DuneLaw<'a> {
    pub hops: &'a [i32],
    pub shares: &'a [f64],
    pub slab: f64,
    pub shadow_tangent: f64,
    pub repose_tangent: f64,
    pub settle_sand: f64,
    pub settle_bare: f64,
    pub held_cover: f64,
    pub picks: usize,
    pub seed: u64,
    pub reach: usize,
    pub most_hops: usize,
}

pub struct Random {
    state: u64,
}

impl Random {
    pub fn new(seed: u64) -> Random {
        Random { state: seed }
    }

    pub fn next_u64(&mut self) -> u64 {
        self.state = self.state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut value = self.state;
        value = (value ^ (value >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        value = (value ^ (value >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        value ^ (value >> 31)
    }

    pub fn uniform(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 * (1.0 / 9_007_199_254_740_992.0)
    }
}

struct Field<'a> {
    rows: i64,
    columns: i64,
    spacing: f64,
    ground: &'a [f64],
}

impl Field<'_> {
    fn shifted(&self, cell: usize, dr: i64, dc: i64) -> usize {
        let row = ((cell as i64 / self.columns) + dr).rem_euclid(self.rows);
        let column = ((cell as i64 % self.columns) + dc).rem_euclid(self.columns);
        (row * self.columns + column) as usize
    }

    fn surface(&self, sand: &[f64], cell: usize) -> f64 {
        self.ground[cell] + sand[cell]
    }

    fn shadowed(&self, sand: &[f64], cell: usize, hop: (i64, i64), law: &DuneLaw) -> bool {
        let here = self.surface(sand, cell);
        let length = ((hop.0 * hop.0 + hop.1 * hop.1) as f64).sqrt();
        if length == 0.0 {
            return false;
        }
        let unit = (hop.0 as f64 / length, hop.1 as f64 / length);
        for reach in 1..=law.reach {
            let dc = (unit.0 * reach as f64).round() as i64;
            let dr = (unit.1 * reach as f64).round() as i64;
            let distance = ((dc * dc + dr * dr) as f64).sqrt() * self.spacing;
            let upwind = self.shifted(cell, -dr, -dc);
            if self.surface(sand, upwind) - law.shadow_tangent * distance > here + 0.5 * law.slab {
                return true;
            }
        }
        false
    }

    fn settle(&self, sand: &mut [f64], start: usize, tangent: f64, slab: f64, stack: &mut Vec<usize>) {
        stack.clear();
        stack.push(start);
        let diagonal = std::f64::consts::SQRT_2 * self.spacing;
        let mut budget = 10_000usize;
        while let Some(cell) = stack.pop() {
            if budget == 0 {
                break;
            }
            budget -= 1;
            let mut best = 0.0;
            let mut target = cell;
            for (dr, dc) in [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)] {
                let other = self.shifted(cell, dr, dc);
                let distance = if dr != 0 && dc != 0 { diagonal } else { self.spacing };
                let excess = (self.surface(sand, cell) - self.surface(sand, other)) - tangent * distance;
                if excess > best {
                    best = excess;
                    target = other;
                }
            }
            if target == cell || sand[cell] < slab {
                continue;
            }
            sand[cell] -= slab;
            sand[target] += slab;
            stack.push(target);
            for (dr, dc) in [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)] {
                stack.push(self.shifted(cell, dr, dc));
            }
            stack.push(cell);
        }
    }
}

fn wind_of(law: &DuneLaw, draw: f64) -> (i64, i64) {
    let mut total = 0.0;
    for (index, share) in law.shares.iter().enumerate() {
        total += share;
        if draw < total || index + 1 == law.shares.len() {
            return (law.hops[2 * index] as i64, law.hops[2 * index + 1] as i64);
        }
    }
    (0, 0)
}

pub fn dune_field(grid: &Grid, ground: &[f64], sand: &mut [f64], plants: &[f64], law: &DuneLaw) -> KernelResult<usize> {
    grid.expect_len("ground", ground.len(), 1)?;
    grid.expect_len("sand", sand.len(), 1)?;
    grid.expect_len("plants", plants.len(), 1)?;
    check(!law.shares.is_empty() && law.hops.len() == 2 * law.shares.len(), || "every wind needs a hop and a share".to_string())?;
    check(law.slab > 0.0 && law.slab.is_finite(), || format!("the slab must be above 0 m, got {}", law.slab))?;
    check(law.slab <= law.repose_tangent * grid.spacing_x, || "a slab must be thinner than the rise of the repose slope over one cell, or avalanches would swing back".to_string())?;
    let field = Field { rows: grid.rows as i64, columns: grid.columns as i64, spacing: grid.spacing_x, ground };
    let mut random = Random::new(law.seed);
    let mut stack = Vec::new();
    let count = grid.count() as u64;
    let mut moved = 0usize;
    for _ in 0..law.picks {
        let hop = wind_of(law, random.uniform());
        let cell = (random.next_u64() % count) as usize;
        if sand[cell] < law.slab || plants[cell] >= law.held_cover || field.shadowed(sand, cell, hop, law) {
            continue;
        }
        sand[cell] -= law.slab;
        field.settle(sand, cell, law.repose_tangent, law.slab, &mut stack);
        let mut at = cell;
        for _ in 0..law.most_hops {
            at = field.shifted(at, hop.1, hop.0);
            let chance = if sand[at] > 0.0 { law.settle_sand } else { law.settle_bare };
            let chance = chance + (1.0 - chance) * plants[at];
            let draw = random.uniform();
            if field.shadowed(sand, at, hop, law) || draw < chance {
                break;
            }
        }
        sand[at] += law.slab;
        field.settle(sand, at, law.repose_tangent, law.slab, &mut stack);
        moved += 1;
    }
    Ok(moved)
}
