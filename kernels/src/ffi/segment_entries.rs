use super::{guarded, Buffers, BwBuffer};
use crate::error::KernelError;
use crate::photo_edges::{refine, Search};
use crate::photo_outline::{iso_outline, Field};

type Buffer = *const BwBuffer;

fn size(name: &str, value: i64) -> Result<usize, KernelError> {
    usize::try_from(value).map_err(|_| KernelError::invalid(format!("{} must be at least 0, got {}", name, value)))
}

#[no_mangle]
pub extern "C" fn bw_iso_outline(rows: i64, columns: i64, field: Buffer, level: f64, start_row: i64, start_column: i64, out: Buffer, count: *mut i64) -> i32 {
    guarded(|| unsafe {
        let (rows, columns) = (size("rows", rows)?, size("columns", columns)?);
        let mut buffers = Buffers::new();
        let values = buffers.f64s("field", field)?;
        let out = buffers.f64s_mut("out", out)?;
        let count = buffers.scalar("count", count)?;
        let points = iso_outline(&Field::new(rows, columns, values)?, level, size("start_row", start_row)?, size("start_column", start_column)?)?;
        if points.len() * 2 > out.len() {
            return Err(KernelError::invalid(format!("the outline has {} points, more than the {} the output holds", points.len(), out.len() / 2)));
        }
        for (index, (x, y)) in points.iter().enumerate() {
            out[2 * index] = *x;
            out[2 * index + 1] = *y;
        }
        *count = points.len() as i64;
        Ok(())
    })
}

#[no_mangle]
pub extern "C" fn bw_edge_refine(rows: i64, columns: i64, gray: Buffer, points: Buffer, normals: Buffer, reach: f64, least_strength: f64, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let (rows, columns) = (size("rows", rows)?, size("columns", columns)?);
        let mut buffers = Buffers::new();
        let gray = buffers.f64s("gray", gray)?;
        let points = buffers.f64s("points", points)?;
        let normals = buffers.f64s("normals", normals)?;
        let out = buffers.f64s_mut("out", out)?;
        refine(&Field::new(rows, columns, gray)?, points, normals, &Search { reach, least_strength }, out)
    })
}
