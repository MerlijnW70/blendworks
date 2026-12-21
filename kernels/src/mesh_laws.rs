use crate::error::{check, KernelResult};

pub const RECORD: usize = 14;
pub const DEGENERATE_AREA: f64 = 1e-12;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct LawReport {
    pub vertices: usize,
    pub edges: usize,
    pub triangles: usize,
    pub euler: i64,
    pub open_edges: usize,
    pub overshared_edges: usize,
    pub flipped_edges: usize,
    pub degenerate_faces: usize,
    pub nonfinite: usize,
    pub bad_faces: usize,
    pub volume: f64,
    pub components: usize,
    pub least_area: f64,
    pub faces: usize,
}

impl LawReport {
    pub fn write(&self, out: &mut [f64]) {
        let values = [
            self.vertices as f64,
            self.edges as f64,
            self.triangles as f64,
            self.euler as f64,
            self.open_edges as f64,
            self.overshared_edges as f64,
            self.flipped_edges as f64,
            self.degenerate_faces as f64,
            self.nonfinite as f64,
            self.bad_faces as f64,
            self.volume,
            self.components as f64,
            self.least_area,
            self.faces as f64,
        ];
        out.copy_from_slice(&values);
    }
}

pub struct MeshView<'a> {
    pub coords: &'a [f64],
    pub loops: &'a [i32],
    pub sizes: &'a [i32],
    pub triangles: &'a [i32],
    pub face_of: &'a [i32],
    pub faces: usize,
}

fn point(coords: &[f64], index: usize) -> [f64; 3] {
    [coords[3 * index], coords[3 * index + 1], coords[3 * index + 2]]
}

fn minus(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

struct Sets {
    parent: Vec<usize>,
}

impl Sets {
    fn new(size: usize) -> Self {
        Sets { parent: (0..size).collect() }
    }

    fn root(&mut self, mut item: usize) -> usize {
        while self.parent[item] != item {
            self.parent[item] = self.parent[self.parent[item]];
            item = self.parent[item];
        }
        item
    }

    fn join(&mut self, a: usize, b: usize) {
        let (ra, rb) = (self.root(a), self.root(b));
        if ra != rb {
            let (low, high) = if ra < rb { (ra, rb) } else { (rb, ra) };
            self.parent[high] = low;
        }
    }
}

impl<'a> MeshView<'a> {
    pub fn validate(&self) -> KernelResult<()> {
        check(self.coords.len() % 3 == 0, || format!("coords must hold x, y, z per vertex, got {} values", self.coords.len()))?;
        check(self.triangles.len() % 3 == 0, || format!("triangles must hold three corners each, got {} values", self.triangles.len()))?;
        check(self.face_of.len() * 3 == self.triangles.len(), || "face_of must name one face per triangle".to_string())?;
        check(self.face_of.iter().all(|&face| face >= 0 && (face as usize) < self.faces), || format!("face_of must name faces below {}", self.faces))?;
        check(self.sizes.len() == self.faces, || format!("sizes must hold one loop count per face, got {} for {} faces", self.sizes.len(), self.faces))?;
        let total: i64 = self.sizes.iter().map(|&size| size as i64).sum();
        check(self.sizes.iter().all(|&size| size >= 0) && total == self.loops.len() as i64, || "sizes must add up to the loops".to_string())?;
        Ok(())
    }

    fn sound_triangles(&self) -> Vec<(usize, [usize; 3])> {
        let count = self.coords.len() / 3;
        let mut sound = Vec::with_capacity(self.triangles.len() / 3);
        for (triangle, corners) in self.triangles.chunks_exact(3).enumerate() {
            let inside = corners.iter().all(|&corner| corner >= 0 && (corner as usize) < count);
            let distinct = corners[0] != corners[1] && corners[1] != corners[2] && corners[0] != corners[2];
            if inside && distinct {
                sound.push((triangle, [corners[0] as usize, corners[1] as usize, corners[2] as usize]));
            }
        }
        sound
    }

    fn sound_faces(&self) -> (Vec<&'a [i32]>, usize) {
        let count = self.coords.len() / 3;
        let (mut sound, mut bad, mut start) = (Vec::with_capacity(self.faces), 0, 0);
        for &size in self.sizes.iter() {
            let face = &self.loops[start..start + size as usize];
            start += size as usize;
            let inside = face.len() >= 3 && face.iter().all(|&corner| corner >= 0 && (corner as usize) < count);
            let mut sorted: Vec<i32> = face.to_vec();
            sorted.sort_unstable();
            sorted.dedup();
            if inside && sorted.len() == face.len() {
                sound.push(face);
            } else {
                bad += 1;
            }
        }
        (sound, bad)
    }

    pub fn laws(&self) -> KernelResult<LawReport> {
        self.validate()?;
        let count = self.coords.len() / 3;
        let nonfinite = (0..count).filter(|&index| !point(self.coords, index).iter().all(|value| value.is_finite())).count();
        let sound = self.sound_triangles();
        let (faces, bad_faces) = self.sound_faces();
        let mut referenced = vec![false; count];
        let mut keys: Vec<(usize, usize, bool)> = Vec::with_capacity(self.loops.len());
        let mut sets = Sets::new(count);
        for corners in faces.iter() {
            for side in 0..corners.len() {
                let (a, b) = (corners[side] as usize, corners[(side + 1) % corners.len()] as usize);
                referenced[a] = true;
                keys.push((a.min(b), a.max(b), a < b));
                sets.join(a, b);
            }
        }
        keys.sort_unstable();
        let edges = edge_counts(&keys);
        let used = referenced.iter().filter(|&&flag| flag).count();
        let components = (0..count).filter(|&index| referenced[index] && sets.root(index) == index).count();
        let (volume, degenerate_faces, least_area) = self.measures(&sound);
        Ok(LawReport {
            vertices: used,
            edges: edges.total,
            triangles: sound.len(),
            euler: used as i64 - edges.total as i64 + faces.len() as i64,
            open_edges: edges.open,
            overshared_edges: edges.overshared,
            flipped_edges: edges.flipped,
            degenerate_faces,
            nonfinite,
            bad_faces,
            volume,
            components,
            least_area,
            faces: self.faces,
        })
    }

    fn measures(&self, sound: &[(usize, [usize; 3])]) -> (f64, usize, f64) {
        let mut areas = vec![0.0f64; self.faces];
        let mut six_volume = 0.0;
        for &(triangle, [a, b, c]) in sound.iter() {
            let (pa, pb, pc) = (point(self.coords, a), point(self.coords, b), point(self.coords, c));
            let normal = cross(minus(pb, pa), minus(pc, pa));
            areas[self.face_of[triangle] as usize] += dot(normal, normal).sqrt() / 2.0;
            six_volume += dot(pa, cross(pb, pc));
        }
        let degenerate = areas.iter().filter(|&&area| area.partial_cmp(&DEGENERATE_AREA) != Some(std::cmp::Ordering::Greater)).count();
        let least = areas.iter().cloned().fold(f64::INFINITY, f64::min);
        (six_volume / 6.0, degenerate, if least.is_finite() { least } else { 0.0 })
    }
}

struct EdgeCounts {
    total: usize,
    open: usize,
    overshared: usize,
    flipped: usize,
}

fn edge_counts(keys: &[(usize, usize, bool)]) -> EdgeCounts {
    let mut counts = EdgeCounts { total: 0, open: 0, overshared: 0, flipped: 0 };
    let mut start = 0;
    while start < keys.len() {
        let mut end = start;
        while end < keys.len() && keys[end].0 == keys[start].0 && keys[end].1 == keys[start].1 {
            end += 1;
        }
        let uses = end - start;
        let forward = keys[start..end].iter().filter(|key| key.2).count();
        counts.total += 1;
        if uses == 1 {
            counts.open += 1;
        } else if uses > 2 {
            counts.overshared += 1;
        } else if forward != 1 {
            counts.flipped += 1;
        }
        start = end;
    }
    counts
}

#[cfg(test)]
mod tests {
    use super::*;

    const QUADS: [[i32; 4]; 6] = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]];

    fn quads(kept: &[usize]) -> (Vec<i32>, Vec<i32>) {
        (kept.iter().flat_map(|&face| QUADS[face].to_vec()).collect(), vec![4; kept.len()])
    }

    fn cube() -> (Vec<f64>, Vec<i32>, Vec<i32>) {
        let coords = vec![0., 0., 0., 1., 0., 0., 1., 1., 0., 0., 1., 0., 0., 0., 1., 1., 0., 1., 1., 1., 1., 0., 1., 1.];
        let mut triangles = Vec::new();
        let mut face_of = Vec::new();
        for (face, quad) in QUADS.iter().enumerate() {
            triangles.extend_from_slice(&[quad[0], quad[1], quad[2], quad[0], quad[2], quad[3]]);
            face_of.extend_from_slice(&[face as i32, face as i32]);
        }
        (coords, triangles, face_of)
    }

    #[test]
    fn a_closed_cube_keeps_every_law() {
        let (coords, triangles, face_of) = cube();
        let (loops, sizes) = quads(&[0, 1, 2, 3, 4, 5]);
        let report = MeshView { coords: &coords, loops: &loops, sizes: &sizes, triangles: &triangles, face_of: &face_of, faces: 6 }.laws().unwrap();
        assert_eq!((report.open_edges, report.overshared_edges, report.flipped_edges, report.degenerate_faces), (0, 0, 0, 0));
        assert_eq!((report.euler, report.components), (2, 1));
        assert!((report.volume - 1.0).abs() < 1e-12);
    }

    #[test]
    fn an_open_box_reports_its_open_edges() {
        let (coords, triangles, face_of) = cube();
        let (loops, sizes) = quads(&[1, 2, 3, 4, 5]);
        let face_of: Vec<i32> = face_of[2..].iter().map(|face| face - 1).collect();
        let report = MeshView { coords: &coords, loops: &loops, sizes: &sizes, triangles: &triangles[6..], face_of: &face_of, faces: 5 }.laws().unwrap();
        assert_eq!((report.open_edges, report.euler, report.degenerate_faces), (4, 1, 0));
    }
}
