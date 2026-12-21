use crate::triangles::V;

pub(crate) const ROUNDING: f64 = 1e-5;

pub(crate) struct Ray {
    pub(crate) origin: V,
    pub(crate) direction: V,
    idot: [f32; 3],
    index: [usize; 6],
    kx: usize,
    ky: usize,
    kz: usize,
    sx: f32,
    sy: f32,
    sz: f32,
}

fn normalised(a: V) -> V {
    let d = a[0] * a[0] + a[1] * a[1] + a[2] * a[2];
    if d > 1.0e-35f32 {
        let f = 1.0f32 / d.sqrt();
        [a[0] * f, a[1] * f, a[2] * f]
    } else {
        [0.0; 3]
    }
}

impl Ray {
    pub(crate) fn new(origin: V, direction: V) -> Ray {
        let direction = normalised(direction);
        let mut idot = [0.0f32; 3];
        let mut index = [0usize; 6];
        for axis in 0..3 {
            let mut unit = [0.0f32; 3];
            unit[axis] = 1.0;
            let along = direction[0] * unit[0] + direction[1] * unit[1] + direction[2] * unit[2];
            idot[axis] = if along.abs() < f32::EPSILON { f32::MAX } else { 1.0f32 / along };
            let low = usize::from(idot[axis] < 0.0);
            index[2 * axis] = low + 2 * axis;
            index[2 * axis + 1] = (1 - low) + 2 * axis;
        }
        let [x, y, z] = direction.map(f32::abs);
        let kz = if x > y {
            if x > z {
                0
            } else {
                2
            }
        } else if y > z {
            1
        } else {
            2
        };
        let mut kx = if kz != 2 { kz + 1 } else { 0 };
        let mut ky = if kx != 2 { kx + 1 } else { 0 };
        if direction[kz] < 0.0 {
            std::mem::swap(&mut kx, &mut ky);
        }
        let inv = 1.0f32 / direction[kz];
        Ray { origin, direction, idot, index, kx, ky, kz, sx: direction[kx] * inv, sy: direction[ky] * inv, sz: inv }
    }

    pub(crate) fn enters(&self, corners: &[V; 3], best: f32) -> bool {
        let mut bv = [f32::MAX, -f32::MAX, f32::MAX, -f32::MAX, f32::MAX, -f32::MAX];
        for co in corners {
            for axis in 0..3 {
                let mut unit = [0.0f32; 3];
                unit[axis] = 1.0;
                let value = co[0] * unit[0] + co[1] * unit[1] + co[2] * unit[2];
                if value < bv[2 * axis] {
                    bv[2 * axis] = value;
                }
                if bv[2 * axis + 1] < value {
                    bv[2 * axis + 1] = value;
                }
            }
        }
        for axis in 0..3 {
            bv[2 * axis] -= f32::EPSILON;
            bv[2 * axis + 1] += f32::EPSILON;
        }
        let o = self.origin;
        let t1x = (bv[self.index[0]] - o[0]) * self.idot[0];
        let t2x = (bv[self.index[1]] - o[0]) * self.idot[0];
        let t1y = (bv[self.index[2]] - o[1]) * self.idot[1];
        let t2y = (bv[self.index[3]] - o[1]) * self.idot[1];
        let t1z = (bv[self.index[4]] - o[2]) * self.idot[2];
        let t2z = (bv[self.index[5]] - o[2]) * self.idot[2];
        if (t1x > t2y || t2x < t1y || t1x > t2z || t2x < t1z || t1y > t2z || t2y < t1z) || (t2x < 0.0 || t2y < 0.0 || t2z < 0.0) || (t1x > best || t1y > best || t1z > best) {
            return false;
        }
        let first = if t1x > t1y { t1x } else { t1y };
        let entry = if first > t1z { first } else { t1z };
        entry < best
    }

    pub(crate) fn distance(&self, corners: &[V; 3]) -> f32 {
        let o = self.origin;
        let rel = |v: &V| [v[0] - o[0], v[1] - o[1], v[2] - o[2]];
        let (a, b, c) = (rel(&corners[0]), rel(&corners[1]), rel(&corners[2]));
        let (kx, ky, kz) = (self.kx, self.ky, self.kz);
        let ax = a[kx] - self.sx * a[kz];
        let ay = a[ky] - self.sy * a[kz];
        let bx = b[kx] - self.sx * b[kz];
        let by = b[ky] - self.sy * b[kz];
        let cx = c[kx] - self.sx * c[kz];
        let cy = c[ky] - self.sy * c[kz];
        let u = cx * by - cy * bx;
        let v = ax * cy - ay * cx;
        let w = bx * ay - by * ax;
        if (u < 0.0 || v < 0.0 || w < 0.0) && (u > 0.0 || v > 0.0 || w > 0.0) {
            return f32::MAX;
        }
        let det = u + v + w;
        if det == 0.0 || !det.is_finite() {
            return f32::MAX;
        }
        let sign_det = det.to_bits() & 0x8000_0000;
        let t = (u * a[kz] + v * b[kz] + w * c[kz]) * self.sz;
        let sign_t = f32::from_bits(t.to_bits() ^ sign_det);
        if sign_t < 0.0 {
            return f32::MAX;
        }
        t * (1.0f32 / det)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn handles_axis_aligned_zero_and_degenerate_rays() {
        let zero = Ray::new([0.0; 3], [0.0; 3]);
        assert_eq!(zero.direction, [0.0; 3]);
        let tri = [[-1.0, -1.0, 2.0], [1.0, -1.0, 2.0], [0.0, 1.0, 2.0]];
        let ray = Ray::new([0.0, 0.0, 0.0], [0.0, 0.0, 3.0]);
        assert_eq!(ray.direction, [0.0, 0.0, 1.0]);
        assert!(ray.enters(&tri, 3.0));
        assert!(!ray.enters(&tri, 1.0));
        assert!((ray.distance(&tri) - 2.0).abs() < 1e-6);
        let parallel = Ray::new([0.0, 0.0, 2.0], [1.0, 0.0, 0.0]);
        assert_eq!(parallel.distance(&tri), f32::MAX);
    }
}
