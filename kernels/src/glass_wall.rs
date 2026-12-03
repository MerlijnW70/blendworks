use std::f64::consts::PI;

pub const POLE_BLEND: f64 = 0.15;

pub fn largest(values: &[f64]) -> f64 {
    values.iter().copied().fold(f64::NEG_INFINITY, f64::max)
}

pub fn padded(r: &[f64], z: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let n = r.len();
    let (first_r, first_z) = if r[0] <= 1e-9 { (-r[1], z[1]) } else { (2.0 * r[0] - r[1], 2.0 * z[0] - z[1]) };
    let (last_r, last_z) = (2.0 * r[n - 1] - r[n - 2], 2.0 * z[n - 1] - z[n - 2]);
    let mut pr = Vec::with_capacity(n + 2);
    let mut pz = Vec::with_capacity(n + 2);
    pr.push(first_r);
    pz.push(first_z);
    pr.extend_from_slice(r);
    pz.extend_from_slice(z);
    pr.push(last_r);
    pz.push(last_z);
    (pr, pz)
}

pub fn normals(r: &[f64], z: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let (pr, pz) = padded(r, z);
    let mut nr = Vec::with_capacity(r.len());
    let mut nz = Vec::with_capacity(r.len());
    for i in 0..r.len() {
        let dr = (pr[i + 2] - pr[i]) / 2.0;
        let dz = (pz[i + 2] - pz[i]) / 2.0;
        let length = dr.hypot(dz).max(1e-12);
        nr.push(dz / length);
        nz.push(-dr / length);
    }
    (nr, nz)
}

pub fn segment_lengths(r: &[f64], z: &[f64]) -> Vec<f64> {
    (1..r.len()).map(|i| (r[i] - r[i - 1]).hypot(z[i] - z[i - 1])).collect()
}

fn wrapped_turn(turn: f64) -> f64 {
    if turn.abs() < PI {
        return turn;
    }
    let folded = (turn + PI).rem_euclid(2.0 * PI) - PI;
    if folded == -PI && turn > 0.0 {
        PI
    } else {
        folded
    }
}

pub fn curvatures(r: &[f64], z: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let (pr, pz) = padded(r, z);
    let steps: Vec<f64> = (1..pr.len()).map(|i| (pr[i] - pr[i - 1]).hypot(pz[i] - pz[i - 1])).collect();
    let heading: Vec<f64> = (1..pr.len()).map(|i| (pz[i] - pz[i - 1]).atan2(pr[i] - pr[i - 1])).collect();
    let (nr, _) = normals(r, z);
    let reach = POLE_BLEND * largest(r).max(1e-9);
    let mut meridional = Vec::with_capacity(r.len());
    let mut hoop = Vec::with_capacity(r.len());
    for i in 0..r.len() {
        let bend = wrapped_turn(heading[i + 1] - heading[i]) / ((steps[i + 1] + steps[i]) / 2.0).max(1e-12);
        let near_axis = (r[i] / reach).clamp(0.0, 1.0);
        meridional.push(bend);
        hoop.push(near_axis * nr[i] / r[i].max(1e-9) + (1.0 - near_axis) * bend);
    }
    (meridional, hoop)
}

pub fn smoothed(values: &[f64], passes: usize) -> Vec<f64> {
    let n = values.len();
    let mut out = values.to_vec();
    for _ in 0..passes {
        let before = out.clone();
        for i in 0..n {
            let left = if i == 0 { before[1] } else { before[i - 1] };
            let right = if i == n - 1 { before[n - 2] } else { before[i + 1] };
            out[i] = 0.25 * left + 0.5 * before[i] + 0.25 * right;
        }
    }
    out
}

pub fn rebuilt(r: &[f64], lengths: &[f64], top: f64) -> Vec<f64> {
    let mut z = Vec::with_capacity(r.len());
    z.push(0.0);
    for i in 1..r.len() {
        let dr = r[i] - r[i - 1];
        let length = lengths[i - 1];
        let dz = (length * length - dr * dr).max((0.05 * length) * (0.05 * length)).sqrt();
        z.push(z[i - 1] + dz);
    }
    let last = z[r.len() - 1];
    z.iter().map(|value| (value - last) + top).collect()
}

pub fn outer_diameter(r: &[f64], z: &[f64], t: &[f64]) -> f64 {
    let (nr, _) = normals(r, z);
    let mut widest = 0.0f64;
    for i in 1..r.len() {
        widest = widest.max(r[i] + nr[i] * t[i] / 2.0);
    }
    2.0 * widest
}

pub fn outer_length(r: &[f64], z: &[f64], t: &[f64]) -> f64 {
    let (_, nz) = normals(r, z);
    let mut low = f64::INFINITY;
    let mut high = f64::NEG_INFINITY;
    for i in 0..r.len() {
        let height = z[i] + nz[i] * t[i] / 2.0;
        low = low.min(height);
        high = high.max(height);
    }
    high - low
}


pub fn cavity_volume(r: &[f64], z: &[f64], t: &[f64]) -> f64 {
    let (nr, nz) = normals(r, z);
    let mut inner_r: Vec<f64> = (0..r.len()).map(|i| r[i] - nr[i] * t[i] / 2.0).collect();
    let mut inner_z: Vec<f64> = (0..r.len()).map(|i| z[i] - nz[i] * t[i] / 2.0).collect();
    inner_r[0] = 0.0;
    let last = (0..inner_r.len()).filter(|&i| inner_r[i] <= 0.0).max().unwrap_or(0);
    if last > 0 && last + 1 < inner_r.len() {
        let share = -inner_r[last] / (inner_r[last + 1] - inner_r[last]).max(1e-12);
        let bottom_z = inner_z[last] + (inner_z[last + 1] - inner_z[last]) * share;
        inner_r = std::iter::once(0.0).chain(inner_r[last + 1..].iter().copied()).collect();
        inner_z = std::iter::once(bottom_z).chain(inner_z[last + 1..].iter().copied()).collect();
    }
    let mut total = 0.0;
    for i in 1..inner_r.len() {
        let (a, b) = (inner_r[i - 1], inner_r[i]);
        total += PI * (b * b + b * a + a * a) * (inner_z[i] - inner_z[i - 1]) / 3.0;
    }
    total.abs()
}
