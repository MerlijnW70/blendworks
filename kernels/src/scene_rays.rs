use std::sync::{Arc, Mutex};

use crate::error::{check, KernelError, KernelResult};
use crate::rays::Ray;
use crate::parts::span;
use crate::triangles::{mesh_of, Bvh, V};

pub struct SceneTree {
    mesh: Vec<[V; 3]>,
    tree: Bvh,
}

const RAYS_PER_THREAD: usize = 64;
const NODE_SLACK: f64 = 1e-6;

static SCENES: Mutex<Vec<Option<Arc<SceneTree>>>> = Mutex::new(Vec::new());

fn registry() -> KernelResult<std::sync::MutexGuard<'static, Vec<Option<Arc<SceneTree>>>>> {
    SCENES.lock().map_err(|_| KernelError::invalid("the scene registry was poisoned by an earlier failure"))
}

fn slot_of(id: i64, count: usize) -> KernelResult<usize> {
    let slot = usize::try_from(id - 1).map_err(|_| KernelError::invalid(format!("scene {} does not exist", id)))?;
    check(slot < count, || format!("scene {} does not exist", id))?;
    Ok(slot)
}

pub fn scene_open(coords: &[f64], triangles: &[i32]) -> KernelResult<i64> {
    let mesh = mesh_of(coords, triangles)?;
    let tree = Bvh::new(&mesh);
    let built = Arc::new(SceneTree { mesh, tree });
    let mut scenes = registry()?;
    let free = scenes.iter().position(Option::is_none);
    let slot = match free {
        Some(slot) => {
            scenes[slot] = Some(built);
            slot
        }
        None => {
            scenes.push(Some(built));
            scenes.len() - 1
        }
    };
    Ok(slot as i64 + 1)
}

pub fn scene_close(id: i64) -> KernelResult<()> {
    let mut scenes = registry()?;
    let slot = slot_of(id, scenes.len())?;
    check(scenes[slot].is_some(), || format!("scene {} is already closed", id))?;
    scenes[slot] = None;
    Ok(())
}

fn scene_of(id: i64) -> KernelResult<Arc<SceneTree>> {
    let scenes = registry()?;
    let slot = slot_of(id, scenes.len())?;
    scenes[slot].clone().ok_or_else(|| KernelError::invalid(format!("scene {} is closed", id)))
}

fn single(values: &[f64], at: usize) -> V {
    [values[3 * at] as f32, values[3 * at + 1] as f32, values[3 * at + 2] as f32]
}

pub fn scene_rays(id: i64, origins: &[f64], directions: &[f64], lengths: &[f64], threads: usize, out: &mut [f64]) -> KernelResult<()> {
    let scene = scene_of(id)?;
    let count = origins.len() / 3;
    check(origins.len() % 3 == 0 && directions.len() == origins.len(), || format!("{} origin values and {} direction values", origins.len(), directions.len()))?;
    check(lengths.len() == count && out.len() == 2 * count, || format!("{} lengths and {} outputs for {} rays", lengths.len(), out.len(), count))?;
    let cast = |first: usize, block: &mut [f64]| {
        for (offset, slot) in block.chunks_exact_mut(2).enumerate() {
            let at = first + offset;
            let ray = Ray::new(single(origins, at), single(directions, at));
            match ray.nearest_first(&scene.mesh, &scene.tree, lengths[at] as f32, NODE_SLACK) {
                Some((distance, triangle)) => {
                    slot[0] = f64::from(distance);
                    slot[1] = f64::from(triangle);
                }
                None => {
                    slot[0] = f64::INFINITY;
                    slot[1] = -1.0;
                }
            }
        }
    };
    let parts = threads.max(1).min((count + RAYS_PER_THREAD - 1) / RAYS_PER_THREAD).max(1);
    if parts == 1 {
        cast(0, out);
        return Ok(());
    }
    let cast = &cast;
    std::thread::scope(|scope| {
        let mut rest = &mut out[..];
        let mut first = 0;
        let mut handles = Vec::new();
        for index in 0..parts {
            let rows = span(count, parts, index).len();
            let (block, tail) = rest.split_at_mut(2 * rows);
            rest = tail;
            let start = first;
            first += rows;
            if index + 1 == parts {
                cast(start, block);
            } else {
                handles.push(scope.spawn(move || cast(start, block)));
            }
        }
        for handle in handles {
            if let Err(payload) = handle.join() {
                std::panic::resume_unwind(payload);
            }
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_scene_finds_the_nearest_of_two_planes_and_closes() {
        let coords = vec![-1.0, -1.0, 1.0, 1.0, -1.0, 1.0, 0.0, 1.0, 1.0, -1.0, -1.0, 2.0, 1.0, -1.0, 2.0, 0.0, 1.0, 2.0];
        let triangles = vec![3, 4, 5, 0, 1, 2];
        let id = scene_open(&coords, &triangles).unwrap();
        let mut out = vec![0.0; 4];
        scene_rays(id, &[0.0, 0.0, 0.0, 5.0, 5.0, 0.0], &[0.0, 0.0, 1.0, 0.0, 0.0, 1.0], &[10.0, 10.0], 1, &mut out).unwrap();
        assert_eq!(out[1], 1.0);
        assert!((out[0] - 1.0).abs() < 1e-6);
        assert_eq!(out[3], -1.0);
        scene_close(id).unwrap();
        assert!(scene_rays(id, &[0.0; 3], &[0.0, 0.0, 1.0], &[1.0], 1, &mut out[..2]).is_err());
    }
}
