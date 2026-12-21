use super::{guarded, Buffers, BwBuffer};
use crate::judge_visibility::{visibility, VisibilityInput};
use crate::team::check_threads;

type Buffer = *const BwBuffer;

#[no_mangle]
pub extern "C" fn bw_judge_visibility(threads: i64, vertices: Buffer, triangles: Buffer, faces: Buffer, directions: Buffer, epsilon: f64, tolerance: f64, tested: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let input = VisibilityInput {
            vertices: buffers.f64s("vertices", vertices)?,
            triangles: buffers.i32s("triangles", triangles)?,
            faces: buffers.i32s("faces", faces)?,
            directions: buffers.f64s("directions", directions)?,
            epsilon,
            tolerance,
            tested: buffers.i32s("tested", tested)?,
        };
        let out = buffers.i32s_mut("out", out)?;
        visibility(&input, threads, out)
    })
}
