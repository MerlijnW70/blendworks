use super::{guarded, Buffers, BwBuffer};
use crate::cloth_bending::Bending;
use crate::cloth_contact::{MeshState, RECORD};
use crate::cloth_self::SelfContact;
use crate::cloth_step::{ClothLaw, ClothShape, Distances};
use crate::error::{KernelError, KernelResult};

type Buffer = *const BwBuffer;
pub type Query = Option<extern "C" fn(i64, *const f64, *mut f64) -> i32>;

#[repr(C)]
pub struct BwClothLaw {
    pub step: f64,
    pub damping: f64,
    pub pressure: f64,
    pub friction: f64,
    pub thickness: f64,
    pub passes: i64,
    pub self_radius: f64,
    pub self_gap: f64,
}

unsafe fn law_of(law: *const BwClothLaw) -> KernelResult<(ClothLaw, f64, f64)> {
    if law.is_null() || (law as usize) % std::mem::align_of::<BwClothLaw>() != 0 {
        return Err(KernelError::invalid("the cloth law must be a valid, aligned pointer"));
    }
    let given = unsafe { &*law };
    let passes = usize::try_from(given.passes).map_err(|_| KernelError::invalid(format!("passes must be at least 0, got {}", given.passes)))?;
    if !(given.step > 0.0 && given.step.is_finite()) {
        return Err(KernelError::invalid(format!("the step must be positive, got {}", given.step)));
    }
    let law = ClothLaw { step: given.step, damping: given.damping, pressure: given.pressure, friction: given.friction, thickness: given.thickness, passes };
    Ok((law, given.self_radius, given.self_gap))
}

fn asker(query: Query) -> impl FnMut(&[f64], &mut [f64]) -> KernelResult<()> {
    move |positions: &[f64], records: &mut [f64]| {
        let query = query.ok_or_else(|| KernelError::invalid("mesh colliders need a contact query"))?;
        let count = positions.len() / 3;
        if records.len() != RECORD * count {
            return Err(KernelError::invalid("contact records must hold one row per position"));
        }
        if query(count as i64, positions.as_ptr(), records.as_mut_ptr()) != 0 {
            return Err(KernelError::invalid("the mesh contact query failed"));
        }
        Ok(())
    }
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub extern "C" fn bw_cloth_step(
    law: *const BwClothLaw, masses: Buffer, inverse_mass: Buffer, pinned: Buffer, pin_positions: Buffer, bend_edges: Buffer, bend_weights: Buffer, inverse_area: Buffer,
    diagonal: Buffer, curved: Buffer, triangles: Buffer, distance_edges: Buffer, distance_length: Buffer, compliance: Buffer, groups: Buffer, rest: Buffer, colliders: Buffer,
    anchor: Buffer, clear: Buffer, plane_point: Buffer, plane_normal: Buffer, has_plane: Buffer, corner_point: Buffer, corner_normal: Buffer, has_corner: Buffer,
    points: Buffer, velocity: Buffer, out: Buffer, query: Query,
) -> i32 {
    guarded(|| unsafe {
        let (law, self_radius, self_gap) = law_of(law)?;
        let mut buffers = Buffers::new();
        let bending = Bending {
            edges: buffers.i32s("bend_edges", bend_edges)?,
            weights: buffers.f64s("bend_weights", bend_weights)?,
            inverse_area: buffers.f64s("inverse_area", inverse_area)?,
            diagonal: buffers.f64s("diagonal", diagonal)?,
            curved: buffers.f64s("curved", curved)?,
        };
        let distances = Distances {
            edges: buffers.i32s("distance_edges", distance_edges)?,
            length: buffers.f64s("distance_length", distance_length)?,
            compliance: buffers.f64s("compliance", compliance)?,
            groups: buffers.i32s("groups", groups)?,
        };
        let rest = buffers.f64s("rest", rest)?;
        let self_contact = if self_radius > 0.0 { Some(SelfContact { rest, radius: self_radius, gap: self_gap }) } else { None };
        let shape = ClothShape {
            masses: buffers.f64s("masses", masses)?,
            inverse_mass: buffers.f64s("inverse_mass", inverse_mass)?,
            pinned: buffers.i32s("pinned", pinned)?,
            pin_positions: buffers.f64s("pin_positions", pin_positions)?,
            bending,
            triangles: buffers.i32s("triangles", triangles)?,
            distances,
            self_contact,
            colliders: buffers.f64s("colliders", colliders)?,
        };
        let mut state = MeshState {
            anchor: buffers.f64s_mut("anchor", anchor)?,
            clear: buffers.f64s_mut("clear", clear)?,
            plane_point: buffers.f64s_mut("plane_point", plane_point)?,
            plane_normal: buffers.f64s_mut("plane_normal", plane_normal)?,
            has_plane: buffers.i32s_mut("has_plane", has_plane)?,
            corner_point: buffers.f64s_mut("corner_point", corner_point)?,
            corner_normal: buffers.f64s_mut("corner_normal", corner_normal)?,
            has_corner: buffers.i32s_mut("has_corner", has_corner)?,
        };
        let points = buffers.f64s_mut("points", points)?;
        let velocity = buffers.f64s_mut("velocity", velocity)?;
        let out = buffers.f64s_mut("out", out)?;
        if out.len() != 2 {
            return Err(KernelError::invalid("out must hold the kinetic energy and the self contact pairs"));
        }
        shape.validate(points, velocity, &state)?;
        let mut ask = asker(query);
        let stepped = shape.step(&law, points, velocity, &mut state, &mut ask)?;
        out[0] = stepped.kinetic;
        out[1] = stepped.pairs.map(|pairs| pairs as f64).unwrap_or(-1.0);
        Ok(())
    })
}
