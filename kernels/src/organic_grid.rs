use crate::cad_distance::{add, scale, D3};
use crate::error::{KernelError, KernelResult};

pub const GRID_RECORD: usize = 7;
pub const MOST_VOXELS: usize = 1 << 27;

#[derive(Clone, Copy, Debug)]
pub struct Grid3 {
    pub origin: D3,
    pub step: f64,
    pub size: [usize; 3],
}

impl Grid3 {
    pub fn from_spec(spec: &[f64]) -> KernelResult<Grid3> {
        if spec.len() != GRID_RECORD {
            return Err(KernelError::invalid(format!("the grid spec holds {} numbers, not {}", spec.len(), GRID_RECORD)));
        }
        if !spec.iter().all(|value| value.is_finite()) || spec[3] <= 0.0 {
            return Err(KernelError::invalid("the grid origin must be finite and its step positive"));
        }
        let mut size = [0usize; 3];
        for axis in 0..3 {
            let count = spec[4 + axis];
            if count < 2.0 || count.fract() != 0.0 {
                return Err(KernelError::invalid(format!("grid size {} along axis {} must be a whole number of at least 2", count, axis)));
            }
            size[axis] = count as usize;
        }
        let grid = Grid3 { origin: [spec[0], spec[1], spec[2]], step: spec[3], size };
        if grid.count() > MOST_VOXELS {
            return Err(KernelError::invalid(format!("the grid holds {} voxels, more than {}", grid.count(), MOST_VOXELS)));
        }
        Ok(grid)
    }

    pub fn count(&self) -> usize {
        self.size[0] * self.size[1] * self.size[2]
    }

    pub fn plane(&self) -> usize {
        self.size[0] * self.size[1]
    }

    pub fn index(&self, x: usize, y: usize, z: usize) -> usize {
        (z * self.size[1] + y) * self.size[0] + x
    }

    pub fn point(&self, x: usize, y: usize, z: usize) -> D3 {
        add(self.origin, scale([x as f64, y as f64, z as f64], self.step))
    }

    pub fn check(&self, name: &str, values: &[f64]) -> KernelResult<()> {
        if values.len() != self.count() {
            return Err(KernelError::invalid(format!("{} holds {} values, the grid {}", name, values.len(), self.count())));
        }
        Ok(())
    }

    pub fn span(&self, low: D3, high: D3) -> Option<[[usize; 2]; 3]> {
        let mut span = [[0usize; 2]; 3];
        for axis in 0..3 {
            let first = ((low[axis] - self.origin[axis]) / self.step).ceil().max(0.0);
            let last = ((high[axis] - self.origin[axis]) / self.step).floor().min((self.size[axis] - 1) as f64);
            if matches!(first.partial_cmp(&last), None | Some(std::cmp::Ordering::Greater)) {
                return None;
            }
            span[axis] = [first as usize, last as usize + 1];
        }
        Some(span)
    }
}

pub fn plane_groups(planes: usize, threads: usize) -> Vec<[usize; 2]> {
    let threads = threads.max(1).min(planes.max(1));
    let each = (planes + threads - 1) / threads;
    (0..threads).map(|index| [index * each, ((index + 1) * each).min(planes)]).filter(|range| range[0] < range[1]).collect()
}

pub fn by_planes<T: Send, F>(values: &mut [T], plane: usize, threads: usize, work: F)
where
    F: Fn(usize, &mut [T]) + Sync,
{
    let planes = values.len() / plane.max(1);
    let groups = plane_groups(planes, threads);
    if groups.len() <= 1 {
        work(0, values);
        return;
    }
    let work = &work;
    std::thread::scope(|scope| {
        let mut rest = values;
        for range in &groups {
            let (head, tail) = rest.split_at_mut((range[1] - range[0]) * plane);
            rest = tail;
            let first = range[0];
            scope.spawn(move || work(first, head));
        }
    });
}

pub fn smin(a: f64, b: f64, blend: f64) -> f64 {
    if blend <= 0.0 {
        return a.min(b);
    }
    let h = (blend - (a - b).abs()).max(0.0) / blend;
    a.min(b) - h * h * blend * 0.25
}

pub fn falloff(distance: f64, radius: f64) -> f64 {
    if radius <= 0.0 || distance >= radius {
        return 0.0;
    }
    let x = distance / radius;
    let w = 1.0 - x * x;
    w * w * w
}

pub fn smoothstep(x: f64) -> f64 {
    let t = x.clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
