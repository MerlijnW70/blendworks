use crate::cad_distance::D3;
use crate::cad_pairs::Part;

const JITTER_U: f64 = 0.618_033_988_749_894_9;
const JITTER_V: f64 = 0.414_213_562_373_095_1;

pub struct Grid {
    pub finest: f64,
    pub rows: usize,
}

struct Line {
    axis: usize,
    u: usize,
    v: usize,
    at_u: f64,
    at_v: f64,
}

fn crossing(line: &Line, corners: &[D3; 3]) -> Option<f64> {
    let (a, b, c) = (corners[0], corners[1], corners[2]);
    let edge = |p: D3, q: D3| (q[line.u] - p[line.u]) * (line.at_v - p[line.v]) - (q[line.v] - p[line.v]) * (line.at_u - p[line.u]);
    let (first, second, third) = (edge(a, b), edge(b, c), edge(c, a));
    let positive = first > 0.0 && second > 0.0 && third > 0.0;
    let negative = first < 0.0 && second < 0.0 && third < 0.0;
    if !(positive || negative) {
        return None;
    }
    let total = first + second + third;
    Some((second * a[line.axis] + third * b[line.axis] + first * c[line.axis]) / total)
}

fn crossings(part: &Part, line: &Line, into: &mut Vec<f64>) {
    into.clear();
    let mut stack = vec![0usize];
    while let Some(index) = stack.pop() {
        let node = &part.tree.nodes[index];
        if line.at_u < node.low[line.u] || line.at_u > node.high[line.u] || line.at_v < node.low[line.v] || line.at_v > node.high[line.v] {
            continue;
        }
        if node.leaf {
            for &triangle in &part.tree.order[node.start..node.end] {
                if let Some(t) = crossing(line, &part.corners[triangle as usize]) {
                    into.push(t);
                }
            }
            continue;
        }
        stack.push(node.end);
        stack.push(node.start);
    }
    into.sort_by(|a, b| a.total_cmp(b));
}

fn shared_length(first: &[f64], second: &[f64], low: f64, high: f64) -> f64 {
    if first.len() % 2 != 0 || second.len() % 2 != 0 {
        return 0.0;
    }
    let mut total = 0.0;
    let (mut i, mut j) = (0, 0);
    while i < first.len() && j < second.len() {
        let start = first[i].max(second[j]).max(low);
        let end = first[i + 1].min(second[j + 1]).min(high);
        if end > start {
            total += end - start;
        }
        if first[i + 1] < second[j + 1] {
            i += 2;
        } else {
            j += 2;
        }
    }
    total
}

pub fn overlap_volume(first: &Part, second: &Part, grid: &Grid) -> f64 {
    let low: D3 = [0, 1, 2].map(|axis| first.low[axis].max(second.low[axis]));
    let high: D3 = [0, 1, 2].map(|axis| first.high[axis].min(second.high[axis]));
    let size: D3 = [0, 1, 2].map(|axis| (high[axis] - low[axis]).max(0.0));
    if size.iter().any(|&extent| extent <= 0.0) {
        return 0.0;
    }
    let axis = (0..3).max_by(|&a, &b| size[a].total_cmp(&size[b])).unwrap_or(0);
    let (u, v) = ((axis + 1) % 3, (axis + 2) % 3);
    let cell = grid.finest.max((size[u] * size[v] / grid.rows.max(1) as f64).sqrt());
    let columns = ((size[u] / cell).ceil() as usize).max(1);
    let rows = ((size[v] / cell).ceil() as usize).max(1);
    let (step_u, step_v) = (size[u] / columns as f64, size[v] / rows as f64);
    let (mut along_first, mut along_second) = (Vec::new(), Vec::new());
    let mut total = 0.0;
    for row in 0..rows {
        for column in 0..columns {
            let at_u = low[u] + (column as f64 + 0.5 + 1e-4 * JITTER_U) * step_u;
            let at_v = low[v] + (row as f64 + 0.5 + 1e-4 * JITTER_V) * step_v;
            let line = Line { axis, u, v, at_u, at_v };
            crossings(first, &line, &mut along_first);
            if along_first.is_empty() {
                continue;
            }
            crossings(second, &line, &mut along_second);
            total += shared_length(&along_first, &along_second, low[axis], high[axis]);
        }
    }
    total * step_u * step_v
}
