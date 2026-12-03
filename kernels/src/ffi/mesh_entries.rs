use super::{guarded, Buffers, BwBuffer};
use crate::error::KernelError;
use crate::mesh_laws::{MeshView, RECORD};

type Buffer = *const BwBuffer;

#[no_mangle]
pub extern "C" fn bw_mesh_laws(coords: Buffer, loops: Buffer, sizes: Buffer, triangles: Buffer, face_of: Buffer, faces: i64, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let faces = usize::try_from(faces).map_err(|_| KernelError::invalid(format!("faces must be at least 0, got {}", faces)))?;
        let mut buffers = Buffers::new();
        let view = MeshView { coords: buffers.f64s("coords", coords)?, loops: buffers.i32s("loops", loops)?, sizes: buffers.i32s("sizes", sizes)?, triangles: buffers.i32s("triangles", triangles)?, face_of: buffers.i32s("face_of", face_of)?, faces };
        let out = buffers.f64s_mut("out", out)?;
        if out.len() != RECORD {
            return Err(KernelError::invalid(format!("out must hold {} values", RECORD)));
        }
        view.laws()?.write(out);
        Ok(())
    })
}
