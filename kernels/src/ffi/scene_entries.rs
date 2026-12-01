use super::{guarded, Buffers, BwBuffer};
use crate::scene_rays::{scene_close, scene_open, scene_rays};
use crate::team::check_threads;

type Buffer = *const BwBuffer;

#[no_mangle]
pub extern "C" fn bw_scene_open(coords: Buffer, triangles: Buffer, id: *mut i64) -> i32 {
    guarded(|| unsafe {
        let mut buffers = Buffers::new();
        let coords = buffers.f64s("coords", coords)?;
        let triangles = buffers.i32s("triangles", triangles)?;
        let id = buffers.scalar("id", id)?;
        *id = scene_open(coords, triangles)?;
        Ok(())
    })
}

#[no_mangle]
pub extern "C" fn bw_scene_rays(threads: i64, id: i64, origins: Buffer, directions: Buffer, lengths: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let origins = buffers.f64s("origins", origins)?;
        let directions = buffers.f64s("directions", directions)?;
        let lengths = buffers.f64s("lengths", lengths)?;
        let out = buffers.f64s_mut("out", out)?;
        scene_rays(id, origins, directions, lengths, threads, out)
    })
}

#[no_mangle]
pub extern "C" fn bw_scene_close(id: i64) -> i32 {
    guarded(|| scene_close(id))
}
