use super::{grid_of, guarded, BwBuffer, BwGrid, Buffers};
use crate::dunes::{dune_field, DuneLaw};
use crate::error::KernelError;
use crate::ice::{shallow_ice, IceLaw};
use crate::talus::{avalanche, run_blocks, Repose, Runout};

type Buffer = *const BwBuffer;

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub extern "C" fn bw_avalanche(grid: *const BwGrid, threads: i64, bedrock: Buffer, debris: Buffer, kept: Buffer, tangent: f64, share: f64, tolerance: f64, iterations: i64, out: Buffer, done: *mut i64) -> i32 {
    guarded(|| unsafe {
        let (grid, threads) = grid_of(grid, threads)?;
        let mut buffers = Buffers::new();
        let bedrock = buffers.f64s("bedrock", bedrock)?;
        let debris = buffers.f64s("debris", debris)?;
        let kept = buffers.f64s("kept", kept)?;
        let out = buffers.f64s_mut("out", out)?;
        let done = buffers.scalar("done", done)?;
        let iterations = usize::try_from(iterations).map_err(|_| KernelError::invalid(format!("iterations must be at least 0, got {}", iterations)))?;
        *done = avalanche(&grid, bedrock, debris, kept, &Repose { tangent, share, tolerance, iterations }, threads, out)? as i64;
        Ok(())
    })
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub extern "C" fn bw_shallow_ice(grid: *const BwGrid, bed: Buffer, start: Buffer, outlet: Buffer, stiffness: f64, equilibrium_line: f64, balance_gradient: f64, most_accumulation: f64, years: f64, courant: f64, most_step: f64, most_steps: i64, thickness: Buffer, flux: Buffer, steps: *mut i64) -> i32 {
    guarded(|| unsafe {
        let (grid, _) = grid_of(grid, 1)?;
        let mut buffers = Buffers::new();
        let bed = buffers.f64s("bed", bed)?;
        let start = buffers.f64s("start", start)?;
        let outlet = buffers.f64s("outlet", outlet)?;
        let thickness = buffers.f64s_mut("thickness", thickness)?;
        let flux = buffers.f64s_mut("flux", flux)?;
        let steps = buffers.scalar("steps", steps)?;
        let most_steps = usize::try_from(most_steps).map_err(|_| KernelError::invalid(format!("most steps must be at least 0, got {}", most_steps)))?;
        let law = IceLaw { stiffness, equilibrium_line, balance_gradient, most_accumulation, years, courant, most_step, most_steps };
        *steps = shallow_ice(&grid, bed, start, outlet, &law, thickness, flux)? as i64;
        Ok(())
    })
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub extern "C" fn bw_run_blocks(grid: *const BwGrid, surface: Buffer, target: Buffer, steep: Buffer, starts: Buffer, friction: Buffer, gravity: f64, impact_kept: f64, most_steps: i64, stops: Buffer, travelled: Buffer) -> i32 {
    guarded(|| unsafe {
        let (grid, _) = grid_of(grid, 1)?;
        let mut buffers = Buffers::new();
        let surface = buffers.f64s("surface", surface)?;
        let target = buffers.i32s("target", target)?;
        let steep = buffers.f64s("steep", steep)?;
        let starts = buffers.i32s("starts", starts)?;
        let friction = buffers.f64s("friction", friction)?;
        let stops = buffers.i32s_mut("stops", stops)?;
        let travelled = buffers.f64s_mut("travelled", travelled)?;
        let most_steps = usize::try_from(most_steps).map_err(|_| KernelError::invalid(format!("most steps must be at least 0, got {}", most_steps)))?;
        run_blocks(&grid, surface, target, steep, starts, friction, &Runout { gravity, impact_kept, most_steps }, stops, travelled)
    })
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub extern "C" fn bw_dunes(grid: *const BwGrid, ground: Buffer, sand: Buffer, plants: Buffer, hops: Buffer, shares: Buffer, slab: f64, shadow_tangent: f64, repose_tangent: f64, settle_sand: f64, settle_bare: f64, held_cover: f64, picks: i64, seed: i64, reach: i64, most_hops: i64, moved: *mut i64) -> i32 {
    guarded(|| unsafe {
        let (grid, _) = grid_of(grid, 1)?;
        let mut buffers = Buffers::new();
        let ground = buffers.f64s("ground", ground)?;
        let sand = buffers.f64s_mut("sand", sand)?;
        let plants = buffers.f64s("plants", plants)?;
        let hops = buffers.i32s("hops", hops)?;
        let shares = buffers.f64s("shares", shares)?;
        let moved = buffers.scalar("moved", moved)?;
        let count = |value: i64, name: &str| usize::try_from(value).map_err(|_| KernelError::invalid(format!("{} must be at least 0, got {}", name, value)));
        let law = DuneLaw { hops, shares, slab, shadow_tangent, repose_tangent, settle_sand, settle_bare, held_cover, picks: count(picks, "picks")?, seed: seed as u64, reach: count(reach, "reach")?, most_hops: count(most_hops, "most hops")? };
        *moved = dune_field(&grid, ground, sand, plants, &law)? as i64;
        Ok(())
    })
}
