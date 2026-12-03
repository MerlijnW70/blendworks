use crate::error::{check, KernelError, KernelResult};
use crate::judge_cast::{point_of, single, CastTree, Hit, Ray};
use crate::parts::spans_exact;

type D = [f64; 3];

pub const TRIANGLE_POINTS: [D; 4] = [[1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0], [0.6, 0.2, 0.2], [0.2, 0.6, 0.2], [0.2, 0.2, 0.6]];
const OWN_FACE_RETRIES: usize = 8;
const ORDER_CELLS: f64 = 8.0;
const FIRST_STEP_DIVISOR: f64 = 16.0;
const STEP_GROWTH: f64 = 4.0;

pub struct Caster<'a> {
    pub tree: &'a CastTree,
    pub faces: &'a [i32],
    pub directions: Vec<D>,
    pub epsilon: f64,
    pub tolerance: f64,
}

fn along(point: D, direction: D, distance: f64) -> D {
    [point[0] + direction[0] * distance, point[1] + direction[1] * distance, point[2] + direction[2] * distance]
}

fn dot(first: D, second: D) -> f64 {
    first[0] * second[0] + first[1] * second[1] + first[2] * second[2]
}

fn blend(corners: &[D; 3], weights: D) -> D {
    let [a, b, c] = corners;
    let mut point = [0.0; 3];
    for axis in 0..3 {
        point[axis] = a[axis] * weights[0] + b[axis] * weights[1] + c[axis] * weights[2];
    }
    point
}

pub fn triangle_normal(corners: &[D; 3]) -> D {
    let [a, b, c] = corners;
    let ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    let ac = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    let x = ab[1] * ac[2] - ab[2] * ac[1];
    let y = ab[2] * ac[0] - ab[0] * ac[2];
    let z = ab[0] * ac[1] - ab[1] * ac[0];
    let length = (x * x + y * y + z * z).sqrt();
    [x / length, y / length, z / length]
}

pub fn round_half_even(value: f64) -> f64 {
    let floor = value.floor();
    let rest = value - floor;
    if rest < 0.5 {
        floor
    } else if rest > 0.5 {
        floor + 1.0
    } else if floor % 2.0 == 0.0 {
        floor
    } else {
        floor + 1.0
    }
}

fn widened(point: [f32; 3]) -> D {
    [f64::from(point[0]), f64::from(point[1]), f64::from(point[2])]
}

impl<'a> Caster<'a> {
    fn cast(&self, origin: D, direction: D, limit: f64) -> Option<(Hit, D, f64)> {
        let ray = Ray::new(point_of(origin), point_of(direction));
        ray.nearest(self.tree, single(limit)).map(|hit| {
            let point = widened(hit.point);
            let distance = f64::from(hit.distance);
            (hit, point, distance)
        })
    }

    fn own(&self, hit: &Hit, face: i32) -> bool {
        self.faces[hit.triangle] == face
    }

    pub fn order(&self, normal: D) -> Vec<usize> {
        let key = normal.map(|value| round_half_even(value * ORDER_CELLS));
        let mut indices: Vec<(f64, usize)> = self.directions.iter().enumerate().map(|(index, direction)| (-dot(*direction, key), index)).collect();
        indices.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        indices.into_iter().map(|(_, index)| index).collect()
    }

    fn escapes(&self, point: D, direction: D, side: D, face: i32) -> bool {
        let mut offset = self.epsilon;
        let mut origin = along(point, side, offset);
        for _ in 0..OWN_FACE_RETRIES {
            let (hit, at, distance) = match self.cast(origin, direction, f64::from(f32::MAX)) {
                Some(found) => found,
                None => return true,
            };
            if !self.own(&hit, face) {
                return false;
            }
            if distance <= 4.0 * offset {
                offset *= 4.0;
                origin = along(point, side, offset);
            } else {
                origin = along(at, direction, self.epsilon);
            }
        }
        false
    }

    fn layered(&self, point: D, normal: D, face: i32) -> bool {
        let mut origin = along(point, normal, -self.epsilon);
        let mut remaining = self.tolerance + self.epsilon;
        let mut step = self.epsilon / FIRST_STEP_DIVISOR;
        for _ in 0..OWN_FACE_RETRIES {
            let (hit, at, distance) = match self.cast(origin, normal, remaining) {
                Some(found) => found,
                None => return false,
            };
            if !self.own(&hit, face) {
                return true;
            }
            remaining -= distance + step;
            if remaining <= 0.0 {
                return false;
            }
            origin = along(at, normal, step);
            step *= STEP_GROWTH;
        }
        false
    }

    pub fn visible(&self, corners: &[D; 3], face: i32) -> bool {
        let normal = triangle_normal(corners);
        let backward = [-normal[0], -normal[1], -normal[2]];
        let points = TRIANGLE_POINTS.map(|weights| blend(corners, weights));
        let mut layered: [Option<bool>; 4] = [None; 4];
        for index in self.order(normal) {
            let direction = self.directions[index];
            let side = if dot(direction, normal) >= 0.0 { normal } else { backward };
            for (position, point) in points.iter().enumerate() {
                if layered[position] == Some(true) || !self.escapes(*point, direction, side, face) {
                    continue;
                }
                if layered[position].is_none() {
                    layered[position] = Some(self.layered(*point, normal, face));
                }
                if layered[position] == Some(false) {
                    return true;
                }
            }
        }
        false
    }
}

fn triple(values: &[f64], at: usize) -> D {
    [values[3 * at], values[3 * at + 1], values[3 * at + 2]]
}

pub struct VisibilityInput<'a> {
    pub vertices: &'a [f64],
    pub triangles: &'a [i32],
    pub faces: &'a [i32],
    pub directions: &'a [f64],
    pub epsilon: f64,
    pub tolerance: f64,
    pub tested: &'a [i32],
}

pub fn visibility(input: &VisibilityInput, threads: usize, out: &mut [i32]) -> KernelResult<()> {
    let count = input.triangles.len() / 3;
    check(input.faces.len() == count, || format!("{} faces for {} triangles", input.faces.len(), count))?;
    check(input.directions.len() % 3 == 0, || format!("{} direction values", input.directions.len()))?;
    check(out.len() == input.tested.len(), || format!("{} outputs for {} tested triangles", out.len(), input.tested.len()))?;
    let tree = CastTree::new(input.vertices, input.triangles)?;
    let directions = (0..input.directions.len() / 3).map(|at| triple(input.directions, at)).collect();
    let caster = Caster { tree: &tree, faces: input.faces, directions, epsilon: input.epsilon, tolerance: input.tolerance };
    let mut chosen = Vec::with_capacity(input.tested.len());
    for &position in input.tested {
        let at = usize::try_from(position).ok().filter(|&at| at < count).ok_or_else(|| KernelError::invalid(format!("tested triangle {} does not exist", position)))?;
        chosen.push(at);
    }
    let corners = |at: usize| {
        let triangle = &input.triangles[3 * at..3 * at + 3];
        [0, 1, 2].map(|corner| triple(input.vertices, triangle[corner] as usize))
    };
    let flags = spans_exact(chosen.len(), threads.min(chosen.len()).max(1), |_, range| range.map(|index| caster.visible(&corners(chosen[index]), input.faces[chosen[index]])).collect::<Vec<bool>>());
    for (slot, flag) in out.iter_mut().zip(flags.into_iter().flatten()) {
        *slot = i32::from(flag);
    }
    Ok(())
}

pub fn judge_cast(vertices: &[f64], triangles: &[i32], rays: &[f64], out: &mut [f64]) -> KernelResult<()> {
    check(rays.len() % 7 == 0 && out.len() == 5 * (rays.len() / 7), || format!("{} ray values and {} outputs", rays.len(), out.len()))?;
    let tree = CastTree::new(vertices, triangles)?;
    for (ray, slot) in rays.chunks_exact(7).zip(out.chunks_exact_mut(5)) {
        let cast = Ray::new(point_of([ray[0], ray[1], ray[2]]), point_of([ray[3], ray[4], ray[5]])).nearest(&tree, single(ray[6]));
        match cast {
            Some(hit) => {
                slot[0] = hit.triangle as f64;
                slot[1] = f64::from(hit.distance);
                slot[2..5].copy_from_slice(&widened(hit.point));
            }
            None => slot.copy_from_slice(&[-1.0, 0.0, 0.0, 0.0, 0.0]),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn python_rounding_sends_halves_to_the_even_neighbour() {
        assert_eq!(round_half_even(2.5), 2.0);
        assert_eq!(round_half_even(3.5), 4.0);
        assert_eq!(round_half_even(-2.5), -2.0);
        assert_eq!(round_half_even(-0.4), -0.0);
        assert_eq!(round_half_even(7.6), 8.0);
    }

    #[test]
    fn a_triangle_under_a_lid_is_hidden_and_the_lid_is_visible() {
        let vertices = vec![0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, -5.0, -5.0, 0.5, 5.0, -5.0, 0.5, 0.0, 5.0, 0.5, -5.0, -5.0, -0.5, 0.0, 5.0, -0.5, 5.0, -5.0, -0.5];
        let triangles = vec![0, 1, 2, 3, 4, 5, 6, 7, 8];
        let faces = vec![0, 1, 2];
        let directions: Vec<f64> = vec![0.0, 0.0, 1.0, 0.0, 0.0, -1.0, 0.6, 0.0, 0.8, 0.0, 0.6, -0.8];
        let input = VisibilityInput { vertices: &vertices, triangles: &triangles, faces: &faces, directions: &directions, epsilon: 1e-6, tolerance: 1e-5, tested: &[0, 1] };
        let mut out = vec![9; 2];
        visibility(&input, 2, &mut out).unwrap();
        assert_eq!(out, vec![0, 1]);
    }
}
