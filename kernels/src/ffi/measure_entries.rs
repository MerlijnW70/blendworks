use super::{guarded, Buffers, BwBuffer};
use crate::error::KernelError;
use crate::grid_cut::grid_cut;
use crate::regions::{distance_field, label_regions};
use crate::silhouette::fill_triangles;

type Buffer = *const BwBuffer;

fn size(name: &str, value: i64) -> Result<usize, KernelError> {
    usize::try_from(value).map_err(|_| KernelError::invalid(format!("{} must be at least 0, got {}", name, value)))
}

#[no_mangle]
pub extern "C" fn bw_grid_cut(rows: i64, columns: i64, terminal: Buffer, right: Buffer, down: Buffer, labels: Buffer) -> i32 {
    guarded(|| unsafe {
        let (rows, columns) = (size("rows", rows)?, size("columns", columns)?);
        let mut buffers = Buffers::new();
        let terminal = buffers.f64s("terminal", terminal)?;
        let right = buffers.f64s("right", right)?;
        let down = buffers.f64s("down", down)?;
        let labels = buffers.i32s_mut("labels", labels)?;
        grid_cut(rows, columns, terminal, right, down, labels)
    })
}

#[no_mangle]
pub extern "C" fn bw_label_regions(rows: i64, columns: i64, mask: Buffer, diagonal: i64, labels: Buffer, count: *mut i64) -> i32 {
    guarded(|| unsafe {
        let (rows, columns) = (size("rows", rows)?, size("columns", columns)?);
        let mut buffers = Buffers::new();
        let mask = buffers.i32s("mask", mask)?;
        let labels = buffers.i32s_mut("labels", labels)?;
        let count = buffers.scalar("count", count)?;
        *count = label_regions(rows, columns, mask, diagonal != 0, labels)?;
        Ok(())
    })
}

#[no_mangle]
pub extern "C" fn bw_distance_field(rows: i64, columns: i64, mask: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let (rows, columns) = (size("rows", rows)?, size("columns", columns)?);
        let mut buffers = Buffers::new();
        let mask = buffers.i32s("mask", mask)?;
        let out = buffers.f64s_mut("out", out)?;
        distance_field(rows, columns, mask, out)
    })
}

#[no_mangle]
pub extern "C" fn bw_fill_triangles(rows: i64, columns: i64, corners: Buffer, mask: Buffer) -> i32 {
    guarded(|| unsafe {
        let (rows, columns) = (size("rows", rows)?, size("columns", columns)?);
        let mut buffers = Buffers::new();
        let corners = buffers.f64s("corners", corners)?;
        let mask = buffers.i32s_mut("mask", mask)?;
        fill_triangles(rows, columns, corners, mask)
    })
}
