use std::f64::consts::PI;

use crate::error::{check, KernelResult};
use crate::glass_wall::{cavity_volume, curvatures, largest, outer_diameter, outer_length, rebuilt, segment_lengths, smoothed};

const STEFAN_BOLTZMANN: f64 = 5.670374e-8;
const KELVIN: f64 = 273.15;
const GRAVITY: f64 = 9.81;
const COOLING_STEP: f64 = 0.25;
const MOST_CONDUCTION_PASSES: usize = 200;

pub struct GlassHeat {
    pub density: f64,
    pub specific_heat: f64,
    pub emissivity: f64,
    pub convection: f64,
    pub shop_air: f64,
    pub conduction_base: f64,
    pub conduction_slope: f64,
}

pub struct GlassFlow {
    pub vft: [f64; 3],
    pub solid_log_viscosity: f64,
}

pub struct BlowLaw {
    pub pressure: f64,
    pub most_seconds: f64,
    pub most_steps: usize,
    pub held: bool,
    pub swing: f64,
    pub until_diameter: Option<f64>,
    pub until_volume: Option<f64>,
    pub until_length: Option<f64>,
    pub longest_step: f64,
    pub strain_step: f64,
    pub smoothing_passes: usize,
    pub curvature_passes: usize,
    pub flattest: f64,
    pub pole_share: f64,
}

pub struct Wall<'a> {
    pub r: &'a mut [f64],
    pub z: &'a mut [f64],
    pub t: &'a mut [f64],
    pub temperature: &'a mut [f64],
}

pub struct Blown {
    pub seconds: f64,
    pub steps: usize,
}

impl GlassFlow {
    pub fn viscosity(&self, temperature: f64) -> f64 {
        let [a, b, t0] = self.vft;
        let gap = temperature - t0;
        let log = if gap > b / (self.solid_log_viscosity - a) { a + b / gap } else { self.solid_log_viscosity };
        10f64.powf(log)
    }
}

impl GlassHeat {
    fn radiant_flux(&self, temperature: f64, surroundings: f64) -> f64 {
        let hot = temperature + KELVIN;
        let around = surroundings + KELVIN;
        self.emissivity * STEFAN_BOLTZMANN * (around.powf(4.0) - hot.powf(4.0))
    }

    pub fn cooled(&self, temperature: &mut [f64], thickness: &[f64], seconds: f64) {
        let steps = ((seconds / COOLING_STEP).ceil() as usize).max(1);
        let step = seconds / steps as f64;
        for (value, wall) in temperature.iter_mut().zip(thickness) {
            let capacity = self.density * self.specific_heat * wall.max(1e-4);
            for _ in 0..steps {
                let flux = self.radiant_flux(*value, self.shop_air) + self.convection * (self.shop_air - *value);
                *value += flux * step / capacity;
            }
        }
    }

    pub fn conducted(&self, temperature: &mut [f64], r: &[f64], z: &[f64], seconds: f64) {
        let spacing: Vec<f64> = segment_lengths(r, z).iter().map(|length| length.max(1e-6)).collect();
        let diffusivity: Vec<f64> = (1..temperature.len())
            .map(|i| (self.conduction_base + self.conduction_slope * (temperature[i] + temperature[i - 1]) / 2.0) / (self.density * self.specific_heat))
            .collect();
        let closest = spacing.iter().copied().fold(f64::INFINITY, f64::min);
        let passes = (largest(&diffusivity) * seconds / (0.25 * closest * closest)).ceil() as usize;
        if passes == 0 {
            return;
        }
        let step = seconds / passes as f64;
        let count = spacing.len();
        let middle: Vec<f64> = (0..=count)
            .map(|i| {
                let left = if i == 0 { spacing[0] } else { spacing[i - 1] };
                let right = if i == count { spacing[count - 1] } else { spacing[i] };
                ((left + right) / 2.0).max(1e-6)
            })
            .collect();
        for _ in 0..passes.min(MOST_CONDUCTION_PASSES) {
            let mut change = vec![0.0; temperature.len()];
            for i in 0..count {
                let flow = diffusivity[i] * (temperature[i + 1] - temperature[i]) / spacing[i];
                change[i] += flow;
                change[i + 1] -= flow;
            }
            for (value, (delta, width)) in temperature.iter_mut().zip(change.iter().zip(&middle)) {
                *value += delta * step / width;
            }
        }
    }
}

fn hanging_stress(r: &[f64], z: &[f64], t: &[f64], density: f64, law: &BlowLaw) -> Vec<f64> {
    let n = r.len();
    if law.swing <= 0.0 {
        return vec![0.0; n];
    }
    let lengths = segment_lengths(r, z);
    let scale = largest(r).max(1e-4);
    let mut carried = 0.0;
    let mut stress = Vec::with_capacity(n);
    for i in 0..n {
        if i > 0 {
            let mean_r = (r[i] + r[i - 1]) / 2.0;
            let mean_t = (t[i] + t[i - 1]) / 2.0;
            carried += 2.0 * PI * mean_r * lengths[i - 1] * mean_t;
        }
        let weight = carried * density * GRAVITY * law.swing;
        stress.push(weight / (2.0 * PI * r[i].max(law.pole_share * scale) * t[i]));
    }
    stress
}

fn strain_rates(wall: &Wall, eta: &[f64], pull: &[f64], law: &BlowLaw) -> (Vec<f64>, Vec<f64>) {
    let (meridional, hoop) = curvatures(wall.r, wall.z);
    let meridional = smoothed(&meridional, law.curvature_passes);
    let hoop = smoothed(&hoop, law.curvature_passes);
    let scale = largest(wall.r).max(1e-4);
    let mut along_rate = Vec::with_capacity(eta.len());
    let mut hoop_rate = Vec::with_capacity(eta.len());
    for i in 0..eta.len() {
        let bend = hoop[i].max(1.0 / (law.flattest * scale));
        let along_bend = meridional[i].max(0.05 * bend).min(law.flattest * bend);
        let along_stress = law.pressure / (2.0 * wall.t[i] * bend) + pull[i];
        let hoop_stress = law.pressure / (wall.t[i] * bend) * (1.0 - along_bend / (2.0 * bend));
        along_rate.push((2.0 * along_stress - hoop_stress) / (6.0 * eta[i]));
        hoop_rate.push((2.0 * hoop_stress - along_stress) / (6.0 * eta[i]));
    }
    (smoothed(&along_rate, law.smoothing_passes), smoothed(&hoop_rate, law.smoothing_passes))
}

fn reached(wall: &Wall, law: &BlowLaw) -> bool {
    if let Some(diameter) = law.until_diameter {
        if outer_diameter(wall.r, wall.z, wall.t) >= diameter {
            return true;
        }
    }
    if let Some(length) = law.until_length {
        if outer_length(wall.r, wall.z, wall.t) >= length {
            return true;
        }
    }
    match law.until_volume {
        Some(volume) => cavity_volume(wall.r, wall.z, wall.t) >= volume,
        None => false,
    }
}

pub fn validate(wall: &Wall) -> KernelResult<()> {
    let n = wall.r.len();
    check(n >= 3, || format!("a wall needs at least 3 stations, got {}", n))?;
    check(wall.z.len() == n && wall.t.len() == n && wall.temperature.len() == n, || "r, z, t and temperature must have one value per station".to_string())?;
    check(wall.t.iter().all(|value| *value > 0.0 && value.is_finite()), || "every wall thickness must be positive".to_string())?;
    check(wall.r.iter().chain(wall.z.iter()).chain(wall.temperature.iter()).all(|value| value.is_finite()), || "the wall must be finite".to_string())
}

pub fn blow(wall: &mut Wall, law: &BlowLaw, flow: &GlassFlow, heat: &GlassHeat) -> KernelResult<Blown> {
    validate(wall)?;
    let n = wall.r.len();
    let mut lengths = segment_lengths(wall.r, wall.z);
    let top = wall.z[n - 1];
    let (mut elapsed, mut steps) = (0.0, 0usize);
    while elapsed < law.most_seconds && steps < law.most_steps && !reached(wall, law) {
        let pull = hanging_stress(wall.r, wall.z, wall.t, heat.density, law);
        let eta: Vec<f64> = wall.temperature.iter().map(|value| flow.viscosity(*value)).collect();
        let (along_rate, mut hoop_rate) = strain_rates(wall, &eta, &pull, law);
        if law.held {
            hoop_rate[n - 1] = 0.0;
        }
        let fastest = along_rate.iter().chain(hoop_rate.iter()).map(|rate| rate.abs()).fold(1e-12, f64::max);
        let step = law.longest_step.min(law.strain_step / fastest).min(law.most_seconds - elapsed);
        for (radius, rate) in wall.r.iter_mut().zip(&hoop_rate) {
            *radius *= (rate * step).exp();
        }
        wall.r[0] = 0.0;
        for i in 0..n - 1 {
            lengths[i] *= ((along_rate[i + 1] + along_rate[i]) / 2.0 * step).exp();
        }
        let z = rebuilt(wall.r, &lengths, top);
        wall.z.copy_from_slice(&z);
        for i in 0..n {
            wall.t[i] *= (-(along_rate[i] + hoop_rate[i]) * step).exp();
        }
        heat.cooled(wall.temperature, wall.t, step);
        heat.conducted(wall.temperature, wall.r, wall.z, step);
        elapsed += step;
        steps += 1;
    }
    Ok(Blown { seconds: elapsed, steps })
}
