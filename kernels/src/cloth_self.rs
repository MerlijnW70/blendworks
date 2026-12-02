const SPAN: i64 = 1 << 20;
const STIFFNESS: f64 = 0.5;
const CLOSEST: f64 = 1e-9;

pub struct SelfContact<'a> {
    pub rest: &'a [f64],
    pub radius: f64,
    pub gap: f64,
}

fn offsets() -> Vec<[i64; 3]> {
    let mut found = vec![[0, 0, 0]];
    for dx in -1..=1 {
        for dy in -1..=1 {
            for dz in -1..=1 {
                if [dx, dy, dz] > [0, 0, 0] {
                    found.push([dx, dy, dz]);
                }
            }
        }
    }
    found
}

fn cell_key(cell: [i64; 3]) -> i64 {
    let shifted = [cell[0].wrapping_add(SPAN / 2), cell[1].wrapping_add(SPAN / 2), cell[2].wrapping_add(SPAN / 2)];
    shifted[0].wrapping_mul(SPAN).wrapping_add(shifted[1]).wrapping_mul(SPAN).wrapping_add(shifted[2])
}

fn distance(values: &[f64], first: usize, second: usize, size: usize) -> f64 {
    let mut total = 0.0;
    for axis in 0..size {
        let difference = values[size * first + axis] - values[size * second + axis];
        total += difference * difference;
    }
    total.sqrt()
}

impl<'a> SelfContact<'a> {
    fn candidates(&self, points: &[f64], count: usize) -> Vec<(usize, usize)> {
        let cells: Vec<[i64; 3]> = (0..count).map(|vertex| [0, 1, 2].map(|axis| (points[3 * vertex + axis] / self.radius).floor() as i64)).collect();
        let keys: Vec<i64> = cells.iter().map(|cell| cell_key(*cell)).collect();
        let mut order: Vec<usize> = (0..count).collect();
        order.sort_by_key(|&vertex| keys[vertex]);
        let ordered: Vec<i64> = order.iter().map(|&vertex| keys[vertex]).collect();
        let mut pairs = Vec::new();
        for offset in offsets() {
            let own = offset == [0, 0, 0];
            for (row, cell) in cells.iter().enumerate() {
                let wanted = cell_key([cell[0].wrapping_add(offset[0]), cell[1].wrapping_add(offset[1]), cell[2].wrapping_add(offset[2])]);
                let low = ordered.partition_point(|key| *key < wanted);
                let high = ordered.partition_point(|key| *key <= wanted);
                for &other in &order[low..high] {
                    if !own || other > row {
                        pairs.push((row, other));
                    }
                }
            }
        }
        pairs
    }

    pub fn resolve(&self, points: &mut [f64], inverse_mass: &[f64]) -> Option<usize> {
        let count = inverse_mass.len();
        let candidates = self.candidates(points, count);
        if candidates.is_empty() {
            return None;
        }
        let mut pushes = Vec::new();
        for (first, second) in candidates {
            if distance(self.rest, first, second, 2) <= self.gap {
                continue;
            }
            let delta = [0, 1, 2].map(|axis| points[3 * second + axis] - points[3 * first + axis]);
            let reach = ((delta[0] * delta[0] + delta[1] * delta[1]) + delta[2] * delta[2]).sqrt();
            if reach < self.radius && reach > CLOSEST {
                let total = (inverse_mass[first] + inverse_mass[second]).max(1e-30);
                let share = STIFFNESS * (self.radius - reach) / total;
                pushes.push((first, second, delta.map(|value| share * value / reach)));
            }
        }
        if pushes.is_empty() {
            return Some(0);
        }
        let mut moves = vec![0.0; 3 * count];
        let mut shares = vec![0usize; count];
        for (first, _, push) in &pushes {
            for axis in 0..3 {
                moves[3 * first + axis] += -push[axis] * inverse_mass[*first];
            }
            shares[*first] += 1;
        }
        for (_, second, push) in &pushes {
            for axis in 0..3 {
                moves[3 * second + axis] += push[axis] * inverse_mass[*second];
            }
            shares[*second] += 1;
        }
        for (index, value) in points.iter_mut().enumerate() {
            *value += moves[index] / shares[index / 3].max(1) as f64;
        }
        Some(pushes.len())
    }
}
