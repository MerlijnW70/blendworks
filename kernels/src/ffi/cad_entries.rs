use super::{guarded, Buffers, BwBuffer};
use crate::cad_pairs::{all_pairs, parts_of, Settings};
use crate::cad_volume::Grid;
use crate::error::KernelError;
use crate::team::check_threads;

type Buffer = *const BwBuffer;

#[no_mangle]
pub extern "C" fn bw_cad_pairs(coords: Buffer, triangles: Buffer, vertex_starts: Buffer, triangle_starts: Buffer, reach: f64, finest: f64, rows: i64, threads: i64, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        if !(reach.is_finite() && reach > 0.0 && finest.is_finite() && finest > 0.0 && rows >= 1) {
            return Err(KernelError::invalid(format!("reach {} and finest {} must be positive and rows {} at least 1", reach, finest, rows)));
        }
        let mut buffers = Buffers::new();
        let coords = buffers.f64s("coords", coords)?;
        let triangles = buffers.i32s("triangles", triangles)?;
        let vertex_starts = buffers.i32s("vertex_starts", vertex_starts)?;
        let triangle_starts = buffers.i32s("triangle_starts", triangle_starts)?;
        let out = buffers.f64s_mut("out", out)?;
        let parts = parts_of(coords, triangles, vertex_starts, triangle_starts, threads)?;
        all_pairs(&parts, &Settings { reach, grid: Grid { finest, rows: rows as usize }, threads }, out)
    })
}
