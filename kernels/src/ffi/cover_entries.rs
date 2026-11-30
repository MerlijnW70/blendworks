//! Exported ground cover and meadow path kernels. Like `entries`, each reads its buffers through
//! `Buffers`, which checks them, and hands safe slices to the kernel; these kernels take no grid
//! description, only a thread count, or the grid size of a path search.

use super::{guarded, Buffers, BwBuffer};
use crate::cover::{box_gaps, triangle_gaps, view_distances};
use crate::error::KernelError;
use crate::nearest::nearest_distances;
use crate::paths::{walk_times, Reached, Walk};
use crate::rays::{tree_crossings, tree_rays, Stored};
use crate::triangles::{triangle_distances, triangle_tree, tree_distances};
use crate::team::check_threads;

type Buffer = *const BwBuffer;

#[no_mangle]
pub extern "C" fn bw_view_distances(threads: i64, points: Buffer, origins: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let points = buffers.f64s("points", points)?;
        let origins = buffers.f64s("origins", origins)?;
        let out = buffers.f64s_mut("out", out)?;
        view_distances(points, origins, threads, out)
    })
}

#[no_mangle]
pub extern "C" fn bw_triangle_gaps(threads: i64, corners: Buffer, origins: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let corners = buffers.f64s("corners", corners)?;
        let origins = buffers.f64s("origins", origins)?;
        let out = buffers.f64s_mut("out", out)?;
        triangle_gaps(corners, origins, threads, out)
    })
}

#[no_mangle]
pub extern "C" fn bw_box_gaps(threads: i64, points: Buffer, lows: Buffer, highs: Buffer, gaps: Buffer, enclosed: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let points = buffers.f64s("points", points)?;
        let lows = buffers.f64s("lows", lows)?;
        let highs = buffers.f64s("highs", highs)?;
        let gaps = buffers.f64s_mut("gaps", gaps)?;
        let enclosed = buffers.i32s_mut("enclosed", enclosed)?;
        box_gaps(points, lows, highs, threads, gaps, enclosed)
    })
}

/// Per point (x, y), the distance to the nearest sample (x, y) as `mathutils.kdtree.KDTree.find` gives it.
#[no_mangle]
pub extern "C" fn bw_nearest_distances(threads: i64, samples: Buffer, points: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let samples = buffers.f64s("samples", samples)?;
        let points = buffers.f64s("points", points)?;
        let out = buffers.f64s_mut("out", out)?;
        nearest_distances(samples, points, threads, out)
    })
}

/// Per point, the distance to the nearest triangle as `mathutils.bvhtree.BVHTree.find_nearest` gives it.
#[no_mangle]
pub extern "C" fn bw_triangle_distances(threads: i64, coords: Buffer, triangles: Buffer, points: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let coords = buffers.f64s("coords", coords)?;
        let triangles = buffers.i32s("triangles", triangles)?;
        let points = buffers.f64s("points", points)?;
        let out = buffers.f64s_mut("out", out)?;
        triangle_distances(coords, triangles, points, threads, out)
    })
}

/// Builds the search tree of a mesh into `bounds` (6 per node), `links` (3 per node) and `order`
/// (one per triangle) and writes the node count to `nodes`.
#[no_mangle]
pub extern "C" fn bw_triangle_tree(coords: Buffer, triangles: Buffer, bounds: Buffer, links: Buffer, order: Buffer, nodes: *mut i64) -> i32 {
    guarded(|| unsafe {
        let mut buffers = Buffers::new();
        let coords = buffers.f64s("coords", coords)?;
        let triangles = buffers.i32s("triangles", triangles)?;
        let bounds = buffers.f64s_mut("bounds", bounds)?;
        let links = buffers.i32s_mut("links", links)?;
        let order = buffers.i32s_mut("order", order)?;
        let nodes = buffers.scalar("nodes", nodes)?;
        *nodes = triangle_tree(coords, triangles, bounds, links, order)? as i64;
        Ok(())
    })
}

/// `bw_triangle_distances` through a tree `bw_triangle_tree` built for the same mesh.
#[no_mangle]
pub extern "C" fn bw_tree_distances(threads: i64, coords: Buffer, triangles: Buffer, bounds: Buffer, links: Buffer, order: Buffer, nodes: i64, points: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let coords = buffers.f64s("coords", coords)?;
        let triangles = buffers.i32s("triangles", triangles)?;
        let bounds = buffers.f64s("bounds", bounds)?;
        let links = buffers.i32s("links", links)?;
        let order = buffers.i32s("order", order)?;
        let points = buffers.f64s("points", points)?;
        let out = buffers.f64s_mut("out", out)?;
        let nodes = usize::try_from(nodes).map_err(|_| KernelError::invalid(format!("nodes must be at least 1, got {}", nodes)))?;
        tree_distances(coords, triangles, bounds, links, order, nodes, points, threads, out)
    })
}

/// # Safety
/// The buffers must be valid as `Buffers` requires.
unsafe fn stored<'a>(buffers: &mut Buffers, coords: Buffer, triangles: Buffer, bounds: Buffer, links: Buffer, order: Buffer, nodes: i64) -> Result<Stored<'a>, KernelError> {
    Ok(unsafe { Stored {
        coords: buffers.f64s("coords", coords)?,
        triangles: buffers.i32s("triangles", triangles)?,
        bounds: buffers.f64s("bounds", bounds)?,
        links: buffers.i32s("links", links)?,
        order: buffers.i32s("order", order)?,
        nodes: usize::try_from(nodes).map_err(|_| KernelError::invalid(format!("nodes must be at least 1, got {}", nodes)))?,
    } })
}

/// Ray hits on the mesh of a stored tree; an empty `lengths` casts without a limit.
#[no_mangle]
pub extern "C" fn bw_tree_rays(threads: i64, coords: Buffer, triangles: Buffer, bounds: Buffer, links: Buffer, order: Buffer, nodes: i64, origins: Buffer, directions: Buffer, lengths: Buffer, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let mesh = stored(&mut buffers, coords, triangles, bounds, links, order, nodes)?;
        let origins = buffers.f64s("origins", origins)?;
        let directions = buffers.f64s("directions", directions)?;
        let lengths = buffers.f64s("lengths", lengths)?;
        let out = buffers.f64s_mut("out", out)?;
        tree_rays(&mesh, origins, directions, lengths, threads, out)
    })
}

/// Surface crossings of rays from points on the mesh of a stored tree; `walk` holds the direction
/// and the step past each hit.
#[no_mangle]
pub extern "C" fn bw_tree_crossings(threads: i64, coords: Buffer, triangles: Buffer, bounds: Buffer, links: Buffer, order: Buffer, nodes: i64, points: Buffer, walk: Buffer, limit: i64, out: Buffer) -> i32 {
    guarded(|| unsafe {
        let threads = check_threads(threads)?;
        let mut buffers = Buffers::new();
        let mesh = stored(&mut buffers, coords, triangles, bounds, links, order, nodes)?;
        let points = buffers.f64s("points", points)?;
        let walk = buffers.f64s("walk", walk)?;
        let out = buffers.i32s_mut("out", out)?;
        let limit = usize::try_from(limit).map_err(|_| KernelError::invalid(format!("limit must not be negative, got {}", limit)))?;
        tree_crossings(&mesh, points, walk, limit, threads, out)
    })
}

/// Least walking times from (start_row, start_column); `walk` holds the cell size, the steepest
/// slope, the trail discount and Tobler's speed, rate and offset, in that order.
#[no_mangle]
pub extern "C" fn bw_walk_times(rows: i64, columns: i64, heights: Buffer, water: Buffer, trodden: Buffer, start_row: i64, start_column: i64, walk: Buffer, times: Buffer, previous: Buffer) -> i32 {
    guarded(|| unsafe {
        let size = |value: i64, name: &str| usize::try_from(value).map_err(|_| KernelError::invalid(format!("{} must be at least 0, got {}", name, value)));
        let (rows, columns) = (size(rows, "rows")?, size(columns, "columns")?);
        let start = (size(start_row, "the start row")?, size(start_column, "the start column")?);
        let mut buffers = Buffers::new();
        let heights = buffers.f64s("heights", heights)?;
        let water = buffers.i32s("water", water)?;
        let trodden = buffers.i32s("trodden", trodden)?;
        let walk = buffers.f64s("walk", walk)?;
        if walk.len() != 6 {
            return Err(KernelError::invalid(format!("walk holds 6 values, got {}", walk.len())));
        }
        let walk = Walk { cell: walk[0], steepest: walk[1], trail_discount: walk[2], speed: walk[3], rate: walk[4], offset: walk[5] };
        let times = buffers.f64s_mut("times", times)?;
        let previous = buffers.i32s_mut("previous", previous)?;
        walk_times(rows, columns, heights, water, trodden, start, walk, Reached { times, previous })
    })
}
