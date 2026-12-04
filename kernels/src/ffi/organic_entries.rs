use super::{guarded, Buffers, BwBuffer};
use crate::error::KernelError;
use crate::organic_envelope::{envelope_field, Surface};
use crate::organic_grid::Grid3;
use crate::organic_mesh::iso_mesh;
use crate::organic_ops::{finish_field, Limits, Room, Work};
use crate::team::check_threads;

type Buffer = *const BwBuffer;

#[no_mangle]
pub extern "C" fn bw_organic_envelope(grid: Buffer, coords: Buffer, triangles: Buffer, threads: i64, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let grid = Grid3::from_spec(buffers.f64s("grid", grid)?)?;
        let surface = Surface::checked(buffers.f64s("coords", coords)?, buffers.i32s("triangles", triangles)?)?;
        envelope_field(&grid, &surface, threads, buffers.f64s_mut("out", out)?)
    })
}

#[no_mangle]
pub extern "C" fn bw_organic_finish(grid: Buffer, envelope: Buffer, ops: Buffer, shapes: Buffer, locks: Buffer, limits: Buffer, room: Buffer, nearest: Buffer, neighbours: i64, threads: i64, field: Buffer, report: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        if neighbours < 0 {
            return Err(KernelError::invalid("the neighbour count must not be negative"));
        }
        let mut buffers = Buffers::new();
        let grid = Grid3::from_spec(buffers.f64s("grid", grid)?)?;
        let envelope = buffers.f64s("envelope", envelope)?;
        let work = Work { ops: buffers.f64s("ops", ops)?, shapes: buffers.f64s("shapes", shapes)?, locks: buffers.f64s("locks", locks)?, limits: Limits::from_record(buffers.f64s("limits", limits)?)?,
            room: Room { room: buffers.f64s("room", room)?, nearest: buffers.f64s("nearest", nearest)?, neighbours: neighbours as usize },
        };
        let field = buffers.f64s_mut("field", field)?;
        let report = buffers.f64s_mut("report", report)?;
        finish_field(&grid, envelope, &work, threads, field, report)
    })
}

#[no_mangle]
pub extern "C" fn bw_organic_mesh(grid: Buffer, field: Buffer, vertices: Buffer, triangles: Buffer, vertex_count: *mut i64, triangle_count: *mut i64) -> i32 {
    guarded(|| unsafe {
        let mut buffers = Buffers::new();
        let grid = Grid3::from_spec(buffers.f64s("grid", grid)?)?;
        let mesh = iso_mesh(&grid, buffers.f64s("field", field)?)?;
        let vertices = buffers.f64s_mut("vertices", vertices)?;
        let triangles = buffers.i32s_mut("triangles", triangles)?;
        let vertex_count = buffers.scalar("vertex_count", vertex_count)?;
        let triangle_count = buffers.scalar("triangle_count", triangle_count)?;
        *vertex_count = mesh.vertices.len() as i64;
        *triangle_count = mesh.triangles.len() as i64;
        if mesh.vertices.len() * 3 > vertices.len() || mesh.triangles.len() * 3 > triangles.len() {
            return Err(KernelError::invalid(format!("the mesh has {} vertices and {} triangles, more than the output holds", mesh.vertices.len(), mesh.triangles.len())));
        }
        for (index, vertex) in mesh.vertices.iter().enumerate() {
            vertices[index * 3..index * 3 + 3].copy_from_slice(vertex);
        }
        for (index, triangle) in mesh.triangles.iter().enumerate() {
            for corner in 0..3 {
                triangles[index * 3 + corner] = triangle[corner] as i32;
            }
        }
        Ok(())
    })
}
