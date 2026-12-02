use crate::error::KernelResult;

pub const SLIDE: f64 = 0.002;
pub const FRICTION_DEPTH: f64 = 0.002;
pub const RECORD: usize = 15;
pub const MESHES: f64 = 0.0;
pub const SPHERE: f64 = 1.0;
pub const PEDESTAL: f64 = 2.0;
pub const COLLIDER: usize = 5;

pub struct MeshState<'a> {
    pub anchor: &'a mut [f64],
    pub clear: &'a mut [f64],
    pub plane_point: &'a mut [f64],
    pub plane_normal: &'a mut [f64],
    pub has_plane: &'a mut [i32],
    pub corner_point: &'a mut [f64],
    pub corner_normal: &'a mut [f64],
    pub has_corner: &'a mut [i32],
}

pub type Refresh<'r> = dyn FnMut(&[f64], &mut [f64]) -> KernelResult<()> + 'r;

pub struct Contact<'a> {
    pub previous: &'a [f64],
    pub thickness: f64,
}

fn dot(first: &[f64], second: &[f64]) -> f64 {
    (first[0] * second[0] + first[1] * second[1]) + first[2] * second[2]
}

fn length(values: &[f64]) -> f64 {
    dot(values, values).sqrt()
}

fn push_out(points: &mut [f64], previous: &[f64], inside: &[bool], depth: &[f64], normal: &[f64], friction: f64, carried: &mut [f64]) {
    for (vertex, _) in inside.iter().enumerate().filter(|(_, inside)| **inside) {
        for axis in 0..3 {
            points[3 * vertex + axis] += depth[vertex] * normal[3 * vertex + axis];
        }
        carried[vertex] += depth[vertex];
    }
    if friction <= 0.0 {
        return;
    }
    for vertex in 0..carried.len() {
        if carried[vertex] <= 0.0 {
            continue;
        }
        let along = &normal[3 * vertex..3 * vertex + 3];
        let motion = [points[3 * vertex] - previous[3 * vertex], points[3 * vertex + 1] - previous[3 * vertex + 1], points[3 * vertex + 2] - previous[3 * vertex + 2]];
        let projection = dot(&motion, along);
        let tangent = [motion[0] - projection * along[0], motion[1] - projection * along[1], motion[2] - projection * along[2]];
        let size = length(&tangent);
        let keep = (1.0 - friction * carried[vertex].min(FRICTION_DEPTH) / size.max(1e-12)).clamp(0.0, 1.0);
        for axis in 0..3 {
            points[3 * vertex + axis] -= (1.0 - keep) * tangent[axis];
        }
    }
    carried.iter_mut().for_each(|value| *value = 0.0);
}

pub fn sphere(points: &mut [f64], contact: &Contact, centre: &[f64], radius: f64, friction: f64, carried: &mut [f64]) {
    let count = carried.len();
    let mut normal = vec![0.0; 3 * count];
    let mut depth = vec![0.0; count];
    for vertex in 0..count {
        let offset = [points[3 * vertex] - centre[0], points[3 * vertex + 1] - centre[1], points[3 * vertex + 2] - centre[2]];
        let reach = length(&offset);
        for axis in 0..3 {
            normal[3 * vertex + axis] = offset[axis] / reach.max(1e-12);
        }
        depth[vertex] = radius + contact.thickness - reach;
    }
    let inside: Vec<bool> = depth.iter().map(|depth| *depth > 0.0).collect();
    push_out(points, contact.previous, &inside, &depth, &normal, friction, carried);
}

pub fn pedestal(points: &mut [f64], contact: &Contact, centre: &[f64], radius: f64, friction: f64, carried: &mut [f64]) {
    let count = carried.len();
    let mut normal = vec![0.0; 3 * count];
    let mut depth = vec![0.0; count];
    let mut inside = vec![false; count];
    for vertex in 0..count {
        let offset = [points[3 * vertex] - centre[0], points[3 * vertex + 1] - centre[1]];
        let reach = (offset[0] * offset[0] + offset[1] * offset[1]).sqrt();
        let side = radius + contact.thickness - reach;
        let top = centre[2] + contact.thickness - points[3 * vertex + 2];
        inside[vertex] = side > 0.0 && top > 0.0;
        if side < top {
            normal[3 * vertex] = offset[0] / reach.max(1e-12);
            normal[3 * vertex + 1] = offset[1] / reach.max(1e-12);
            depth[vertex] = side;
        } else {
            normal[3 * vertex + 2] = 1.0;
            depth[vertex] = top;
        }
    }
    push_out(points, contact.previous, &inside, &depth, &normal, friction, carried);
}

fn refresh(points: &[f64], contact: &Contact, state: &mut MeshState, query: &mut Refresh) -> KernelResult<()> {
    let count = state.clear.len();
    let stale: Vec<usize> = (0..count)
        .filter(|&vertex| {
            let moved = [points[3 * vertex] - state.anchor[3 * vertex], points[3 * vertex + 1] - state.anchor[3 * vertex + 1], points[3 * vertex + 2] - state.anchor[3 * vertex + 2]];
            length(&moved) > (0.5 * (state.clear[vertex] - contact.thickness)).max(SLIDE)
        })
        .collect();
    if stale.is_empty() {
        return Ok(());
    }
    let positions: Vec<f64> = stale.iter().flat_map(|&vertex| points[3 * vertex..3 * vertex + 3].iter().copied()).collect();
    let mut records = vec![0.0; RECORD * stale.len()];
    query(&positions, &mut records)?;
    for (row, &vertex) in stale.iter().enumerate() {
        store(state, vertex, &positions[3 * row..3 * row + 3], &records[RECORD * row..RECORD * (row + 1)]);
    }
    Ok(())
}

fn store(state: &mut MeshState, vertex: usize, position: &[f64], record: &[f64]) {
    state.anchor[3 * vertex..3 * vertex + 3].copy_from_slice(position);
    state.clear[vertex] = record[1];
    if record[0] == 0.0 {
        state.has_plane[vertex] = 0;
        return;
    }
    state.plane_point[3 * vertex..3 * vertex + 3].copy_from_slice(&record[2..5]);
    state.plane_normal[3 * vertex..3 * vertex + 3].copy_from_slice(&record[5..8]);
    state.has_plane[vertex] = 1;
    state.has_corner[vertex] = if record[8] != 0.0 { 1 } else { 0 };
    if record[8] != 0.0 {
        state.corner_point[3 * vertex..3 * vertex + 3].copy_from_slice(&record[9..12]);
        state.corner_normal[3 * vertex..3 * vertex + 3].copy_from_slice(&record[12..15]);
    }
}

fn plane_depths(points: &[f64], thickness: f64, point: &[f64], normal: &[f64], has: &[i32]) -> (Vec<f64>, Vec<bool>) {
    let count = has.len();
    let mut depth = vec![0.0; count];
    let mut inside = vec![false; count];
    for vertex in 0..count {
        let offset = [points[3 * vertex] - point[3 * vertex], points[3 * vertex + 1] - point[3 * vertex + 1], points[3 * vertex + 2] - point[3 * vertex + 2]];
        depth[vertex] = thickness - dot(&offset, &normal[3 * vertex..3 * vertex + 3]);
        inside[vertex] = has[vertex] != 0 && depth[vertex] > 0.0;
    }
    (depth, inside)
}

pub fn meshes(points: &mut [f64], contact: &Contact, state: &mut MeshState, friction: f64, carried: &mut [f64], query: &mut Refresh) -> KernelResult<()> {
    refresh(points, contact, state, query)?;
    if state.has_corner.iter().any(|has| *has != 0) {
        let (depth, inside) = plane_depths(points, contact.thickness, state.corner_point, state.corner_normal, state.has_corner);
        push_out(points, contact.previous, &inside, &depth, state.corner_normal, 0.0, carried);
    }
    let (depth, inside) = plane_depths(points, contact.thickness, state.plane_point, state.plane_normal, state.has_plane);
    push_out(points, contact.previous, &inside, &depth, state.plane_normal, friction, carried);
    Ok(())
}
