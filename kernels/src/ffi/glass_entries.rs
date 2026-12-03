use super::{guarded, Buffers, BwBuffer};
use crate::error::{KernelError, KernelResult};
use crate::glass_blow::{blow, BlowLaw, GlassFlow, GlassHeat, Wall};

type Buffer = *const BwBuffer;

#[repr(C)]
pub struct BwBlowLaw {
    pub pressure: f64,
    pub most_seconds: f64,
    pub most_steps: i64,
    pub held: i64,
    pub swing: f64,
    pub until_diameter: f64,
    pub until_volume: f64,
    pub until_length: f64,
    pub longest_step: f64,
    pub strain_step: f64,
    pub smoothing_passes: i64,
    pub curvature_passes: i64,
    pub flattest: f64,
    pub pole_share: f64,
    pub vft_a: f64,
    pub vft_b: f64,
    pub vft_t0: f64,
    pub solid_log_viscosity: f64,
    pub density: f64,
    pub specific_heat: f64,
    pub emissivity: f64,
    pub convection: f64,
    pub shop_air: f64,
    pub conduction_base: f64,
    pub conduction_slope: f64,
}

fn count(name: &str, value: i64) -> KernelResult<usize> {
    usize::try_from(value).map_err(|_| KernelError::invalid(format!("{} must be at least 0, got {}", name, value)))
}

fn positive(name: &str, value: f64) -> KernelResult<f64> {
    if value > 0.0 && value.is_finite() {
        Ok(value)
    } else {
        Err(KernelError::invalid(format!("{} must be positive, got {}", name, value)))
    }
}

fn target(value: f64) -> Option<f64> {
    if value > 0.0 {
        Some(value)
    } else {
        None
    }
}

unsafe fn laws_of(law: *const BwBlowLaw) -> KernelResult<(BlowLaw, GlassFlow, GlassHeat)> {
    if law.is_null() || (law as usize) % std::mem::align_of::<BwBlowLaw>() != 0 {
        return Err(KernelError::invalid("the blow law must be a valid, aligned pointer"));
    }
    let given = unsafe { &*law };
    let blow_law = BlowLaw {
        pressure: given.pressure,
        most_seconds: given.most_seconds,
        most_steps: count("most_steps", given.most_steps)?,
        held: given.held != 0,
        swing: given.swing,
        until_diameter: target(given.until_diameter),
        until_volume: target(given.until_volume),
        until_length: target(given.until_length),
        longest_step: positive("longest_step", given.longest_step)?,
        strain_step: positive("strain_step", given.strain_step)?,
        smoothing_passes: count("smoothing_passes", given.smoothing_passes)?,
        curvature_passes: count("curvature_passes", given.curvature_passes)?,
        flattest: positive("flattest", given.flattest)?,
        pole_share: positive("pole_share", given.pole_share)?,
    };
    let flow = GlassFlow { vft: [given.vft_a, given.vft_b, given.vft_t0], solid_log_viscosity: given.solid_log_viscosity };
    let heat = GlassHeat {
        density: positive("density", given.density)?,
        specific_heat: positive("specific_heat", given.specific_heat)?,
        emissivity: given.emissivity,
        convection: given.convection,
        shop_air: given.shop_air,
        conduction_base: given.conduction_base,
        conduction_slope: given.conduction_slope,
    };
    Ok((blow_law, flow, heat))
}

#[no_mangle]
pub extern "C" fn bw_glass_blow(law: *const BwBlowLaw, r: Buffer, z: Buffer, t: Buffer, temperature: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let (blow_law, flow, heat) = laws_of(law)?;
        let mut buffers = Buffers::new();
        let mut wall = Wall {
            r: buffers.f64s_mut("r", r)?,
            z: buffers.f64s_mut("z", z)?,
            t: buffers.f64s_mut("t", t)?,
            temperature: buffers.f64s_mut("temperature", temperature)?,
        };
        let out = buffers.f64s_mut("out", out)?;
        if out.len() != 2 {
            return Err(KernelError::invalid("out must hold the seconds and the steps"));
        }
        let blown = blow(&mut wall, &blow_law, &flow, &heat)?;
        out[0] = blown.seconds;
        out[1] = blown.steps as f64;
        Ok(())
    })
}
