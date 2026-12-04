use crate::cad_distance::{cross, dot, scale, sub, D3};
use crate::error::{KernelError, KernelResult};

pub const SHAPE_RECORD: usize = 16;
pub const ROUND_CONE: f64 = 1.0;
pub const ELLIPSOID: f64 = 2.0;

#[derive(Clone, Copy, Debug)]
pub enum Shape {
    RoundCone { a: D3, b: D3, ra: f64, rb: f64 },
    Ellipsoid { centre: D3, axes: [D3; 3], radii: D3 },
}

fn triple(record: &[f64], at: usize) -> D3 {
    [record[at], record[at + 1], record[at + 2]]
}

fn length(v: D3) -> f64 {
    dot(v, v).sqrt()
}

fn unit(v: D3) -> Option<D3> {
    let size = length(v);
    if size > 1e-12 {
        Some(scale(v, 1.0 / size))
    } else {
        None
    }
}

impl Shape {
    pub fn from_record(record: &[f64]) -> KernelResult<Shape> {
        if !record.iter().all(|value| value.is_finite()) {
            return Err(KernelError::invalid("every shape number must be finite"));
        }
        if record[0] == ROUND_CONE {
            let (ra, rb) = (record[7], record[8]);
            if !(ra > 0.0 && rb > 0.0) {
                return Err(KernelError::invalid(format!("a round cone needs two positive radii, got {} and {}", ra, rb)));
            }
            return Ok(Shape::RoundCone { a: triple(record, 1), b: triple(record, 4), ra, rb });
        }
        if record[0] == ELLIPSOID {
            let radii = [record[7], record[8], record[15]];
            if !radii.iter().all(|radius| *radius > 0.0) {
                return Err(KernelError::invalid("an ellipsoid needs three positive radii"));
            }
            let first = unit(triple(record, 9)).ok_or_else(|| KernelError::invalid("an ellipsoid needs a first axis"))?;
            let along = triple(record, 12);
            let second = unit(sub(along, scale(first, dot(along, first)))).ok_or_else(|| KernelError::invalid("an ellipsoid's second axis must not lie along its first"))?;
            return Ok(Shape::Ellipsoid { centre: triple(record, 1), axes: [first, second, cross(first, second)], radii });
        }
        Err(KernelError::invalid(format!("shape type {} is not a round cone (1) or ellipsoid (2)", record[0])))
    }

    pub fn bounds(&self) -> (D3, D3) {
        match *self {
            Shape::RoundCone { a, b, ra, rb } => {
                let mut low = [0.0; 3];
                let mut high = [0.0; 3];
                for axis in 0..3 {
                    low[axis] = (a[axis] - ra).min(b[axis] - rb);
                    high[axis] = (a[axis] + ra).max(b[axis] + rb);
                }
                (low, high)
            }
            Shape::Ellipsoid { centre, radii, .. } => {
                let reach = radii[0].max(radii[1]).max(radii[2]);
                ([centre[0] - reach, centre[1] - reach, centre[2] - reach], [centre[0] + reach, centre[1] + reach, centre[2] + reach])
            }
        }
    }

    pub fn distance(&self, p: D3) -> f64 {
        match *self {
            Shape::RoundCone { a, b, ra, rb } => round_cone(p, a, b, ra, rb),
            Shape::Ellipsoid { centre, axes, radii } => ellipsoid(p, centre, &axes, radii),
        }
    }
}

fn sign(value: f64) -> f64 {
    if value > 0.0 {
        1.0
    } else if value < 0.0 {
        -1.0
    } else {
        0.0
    }
}

fn round_cone(p: D3, a: D3, b: D3, r1: f64, r2: f64) -> f64 {
    let ba = sub(b, a);
    let l2 = dot(ba, ba);
    if l2 < 1e-24 {
        return length(sub(p, a)) - r1.max(r2);
    }
    let rr = r1 - r2;
    let a2 = l2 - rr * rr;
    if a2 <= 0.0 {
        return (length(sub(p, a)) - r1).min(length(sub(p, b)) - r2);
    }
    let il2 = 1.0 / l2;
    let pa = sub(p, a);
    let y = dot(pa, ba);
    let z = y - l2;
    let side = sub(scale(pa, l2), scale(ba, y));
    let x2 = dot(side, side);
    let y2 = y * y * l2;
    let z2 = z * z * l2;
    let k = sign(rr) * rr * rr * x2;
    if sign(z) * a2 * z2 > k {
        return (x2 + z2).sqrt() * il2 - r2;
    }
    if sign(y) * a2 * y2 < k {
        return (x2 + y2).sqrt() * il2 - r1;
    }
    ((x2 * a2 * il2).sqrt() + y * rr) * il2 - r1
}

fn ellipsoid(p: D3, centre: D3, axes: &[D3; 3], radii: D3) -> f64 {
    let local = sub(p, centre);
    let q = [dot(local, axes[0]), dot(local, axes[1]), dot(local, axes[2])];
    let k0 = length([q[0] / radii[0], q[1] / radii[1], q[2] / radii[2]]);
    let k1 = length([q[0] / (radii[0] * radii[0]), q[1] / (radii[1] * radii[1]), q[2] / (radii[2] * radii[2])]);
    if k1 < 1e-30 {
        return -radii[0].min(radii[1]).min(radii[2]);
    }
    k0 * (k0 - 1.0) / k1
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_round_cone_is_exact_at_its_ends_and_along_its_side() {
        let a = [0.0, 0.0, 0.0];
        let b = [0.0, 0.0, 1.0];
        assert!((round_cone([0.0, 0.0, -2.0], a, b, 0.5, 0.1) - 1.5).abs() < 1e-12);
        assert!((round_cone([0.0, 0.0, 3.0], a, b, 0.5, 0.1) - 1.9).abs() < 1e-12);
        assert!((round_cone([2.0, 0.0, 0.5], a, b, 0.3, 0.3) - 1.7).abs() < 1e-12);
    }

    #[test]
    fn an_ellipsoid_is_zero_on_its_axes_ends() {
        let axes = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]];
        let radii = [0.3, 0.2, 0.1];
        for point in [[0.3, 0.0, 0.0], [0.0, 0.2, 0.0], [0.0, 0.0, 0.1]] {
            assert!(ellipsoid(point, [0.0; 3], &axes, radii).abs() < 1e-12);
        }
        assert!(ellipsoid([0.0; 3], [0.0; 3], &axes, radii) < 0.0);
    }
}
