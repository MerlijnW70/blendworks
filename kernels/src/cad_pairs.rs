use crate::cad_distance::{triangle_distance, D3};
use crate::cad_volume::{overlap_volume, Grid};
use crate::error::{check, KernelResult};
use crate::team::spans_exact;
use crate::triangles::{Bvh, Node, V};

pub const PAIR_RECORD: usize = 3;

pub struct Part {
    pub corners: Vec<[D3; 3]>,
    pub(crate) tree: Bvh,
    pub low: D3,
    pub high: D3,
}

pub struct Settings {
    pub reach: f64,
    pub grid: Grid,
    pub threads: usize,
}

pub fn pair_count(parts: usize) -> usize {
    parts * parts.saturating_sub(1) / 2
}

pub fn pair_index(parts: usize, a: usize, b: usize) -> usize {
    a * parts - a * (a + 1) / 2 + (b - a - 1)
}

fn part_of(coords: &[f64], triangles: &[i32], vertices: std::ops::Range<usize>, faces: std::ops::Range<usize>) -> KernelResult<Part> {
    let count = vertices.end - vertices.start;
    let mut corners = Vec::with_capacity(faces.end - faces.start);
    let mut narrow: Vec<[V; 3]> = Vec::with_capacity(faces.end - faces.start);
    let mut low = [f64::INFINITY; 3];
    let mut high = [f64::NEG_INFINITY; 3];
    for face in faces {
        let mut corner = [[0.0; 3]; 3];
        for side in 0..3 {
            let local = triangles[3 * face + side];
            check(local >= 0 && (local as usize) < count, || format!("triangle {} names vertex {} of a part with {} vertices", face, local, count))?;
            let at = 3 * (vertices.start + local as usize);
            corner[side] = [coords[at], coords[at + 1], coords[at + 2]];
            for axis in 0..3 {
                low[axis] = low[axis].min(corner[side][axis]);
                high[axis] = high[axis].max(corner[side][axis]);
            }
        }
        narrow.push(corner.map(|point| point.map(|value| value as f32)));
        corners.push(corner);
    }
    check(!corners.is_empty(), || "every part needs at least one triangle".to_string())?;
    Ok(Part { tree: Bvh::new(&narrow), corners, low, high })
}

pub fn parts_of(coords: &[f64], triangles: &[i32], vertex_starts: &[i32], triangle_starts: &[i32], threads: usize) -> KernelResult<Vec<Part>> {
    check(vertex_starts.len() == triangle_starts.len() && vertex_starts.len() >= 2, || "vertex and triangle starts must both hold parts + 1 values".to_string())?;
    let parts = vertex_starts.len() - 1;
    for index in 0..parts {
        check(vertex_starts[index] >= 0 && vertex_starts[index] <= vertex_starts[index + 1] && triangle_starts[index] >= 0 && triangle_starts[index] <= triangle_starts[index + 1], || format!("the starts of part {} run backwards", index))?;
    }
    check(vertex_starts[parts] as usize * 3 == coords.len() && triangle_starts[parts] as usize * 3 == triangles.len(), || "the last starts must match the coordinates and triangles".to_string())?;
    let built = interleaved(parts, threads, |index| part_of(coords, triangles, vertex_starts[index] as usize..vertex_starts[index + 1] as usize, triangle_starts[index] as usize..triangle_starts[index + 1] as usize));
    built.into_iter().collect()
}

pub fn interleaved<R, F>(len: usize, threads: usize, work: F) -> Vec<R>
where
    R: Send,
    F: Fn(usize) -> R + Sync,
{
    let teams = threads.max(1).min(len.max(1));
    let shares = spans_exact(teams, teams, |team, _| (team..len).step_by(teams).map(|index| (index, work(index))).collect::<Vec<_>>());
    let mut found: Vec<(usize, R)> = shares.into_iter().flatten().collect();
    found.sort_by_key(|entry| entry.0);
    found.into_iter().map(|entry| entry.1).collect()
}

fn box_gap(low_a: &D3, high_a: &D3, low_b: &D3, high_b: &D3) -> f64 {
    let mut total = 0.0;
    for axis in 0..3 {
        let gap = (low_b[axis] - high_a[axis]).max(low_a[axis] - high_b[axis]).max(0.0);
        total += gap * gap;
    }
    total.sqrt()
}

fn node_gap(a: &Node, b: &Node) -> f64 {
    box_gap(&a.low, &a.high, &b.low, &b.high)
}

pub fn nearest(first: &Part, second: &Part, reach: f64) -> f64 {
    let mut best = reach;
    let mut stack = vec![(0usize, 0usize)];
    while let Some((a, b)) = stack.pop() {
        let (node_a, node_b) = (&first.tree.nodes[a], &second.tree.nodes[b]);
        if node_gap(node_a, node_b) >= best {
            continue;
        }
        if node_a.leaf && node_b.leaf {
            for &i in &first.tree.order[node_a.start..node_a.end] {
                for &j in &second.tree.order[node_b.start..node_b.end] {
                    let found = triangle_distance(&first.corners[i as usize], &second.corners[j as usize]);
                    if found < best {
                        best = found;
                        if best <= 0.0 {
                            return 0.0;
                        }
                    }
                }
            }
            continue;
        }
        let split_a = !node_a.leaf && (node_b.leaf || volume(node_a) >= volume(node_b));
        if split_a {
            stack.push((node_a.end, b));
            stack.push((node_a.start, b));
        } else {
            stack.push((a, node_b.end));
            stack.push((a, node_b.start));
        }
    }
    best
}

fn volume(node: &Node) -> f64 {
    (0..3).map(|axis| (node.high[axis] - node.low[axis]).max(0.0)).product()
}

fn contains_box(outer: &Part, inner: &Part) -> bool {
    (0..3).all(|axis| outer.low[axis] <= inner.low[axis] && inner.high[axis] <= outer.high[axis])
}

pub fn pair_record(parts: &[Part], a: usize, b: usize, settings: &Settings) -> [f64; PAIR_RECORD] {
    let (first, second) = (&parts[a], &parts[b]);
    let gap = box_gap(&first.low, &first.high, &second.low, &second.high);
    if gap >= settings.reach {
        return [gap, 0.0, 0.0];
    }
    let distance = nearest(first, second, settings.reach);
    let candidate = distance <= 0.0 || contains_box(first, second) || contains_box(second, first);
    let overlap = if candidate { overlap_volume(first, second, &settings.grid) } else { 0.0 };
    [distance, overlap, 1.0]
}

pub fn all_pairs(parts: &[Part], settings: &Settings, out: &mut [f64]) -> KernelResult<()> {
    let count = pair_count(parts.len());
    check(out.len() == count * PAIR_RECORD, || format!("out must hold {} values for {} pairs", count * PAIR_RECORD, count))?;
    let pairs: Vec<(usize, usize)> = (0..parts.len()).flat_map(|a| (a + 1..parts.len()).map(move |b| (a, b))).collect();
    let records = interleaved(pairs.len(), settings.threads, |index| pair_record(parts, pairs[index].0, pairs[index].1, settings));
    for (index, record) in records.into_iter().enumerate() {
        out[PAIR_RECORD * index..PAIR_RECORD * (index + 1)].copy_from_slice(&record);
    }
    Ok(())
}
