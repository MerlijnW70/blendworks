use std::collections::VecDeque;

use crate::error::{check, KernelResult};

const FREE: u8 = 0;
const SOURCE: u8 = 1;
const SINK: u8 = 2;
const TERMINAL: u8 = 4;
const NONE: u8 = 5;
const STEPS: usize = 4;

struct Network {
    rows: usize,
    columns: usize,
    residual: Vec<f64>,
    terminal: Vec<f64>,
    tree: Vec<u8>,
    parent: Vec<u8>,
    stamp: Vec<u32>,
    depth: Vec<u32>,
    clock: u32,
    active: VecDeque<usize>,
    orphans: VecDeque<usize>,
}

fn opposite(direction: usize) -> usize {
    (direction + 2) % STEPS
}

impl Network {
    fn neighbour(&self, node: usize, direction: usize) -> Option<usize> {
        let (row, column) = (node / self.columns, node % self.columns);
        match direction {
            0 if column + 1 < self.columns => Some(node + 1),
            1 if row + 1 < self.rows => Some(node + self.columns),
            2 if column > 0 => Some(node - 1),
            3 if row > 0 => Some(node - self.columns),
            _ => None,
        }
    }

    fn towards_child(&self, node: usize, direction: usize, child: usize) -> f64 {
        if self.tree[node] == SOURCE {
            self.residual[node * STEPS + direction]
        } else {
            self.residual[child * STEPS + opposite(direction)]
        }
    }

    fn grow(&mut self) -> Option<(usize, usize)> {
        while let Some(&node) = self.active.front() {
            if self.tree[node] == FREE {
                self.active.pop_front();
                continue;
            }
            for direction in 0..STEPS {
                let other = match self.neighbour(node, direction) {
                Some(found) => found,
                None => continue,
            };
                if self.towards_child(node, direction, other) <= 0.0 {
                    continue;
                }
                if self.tree[other] == FREE {
                    self.tree[other] = self.tree[node];
                    self.parent[other] = opposite(direction) as u8;
                    self.stamp[other] = self.stamp[node];
                    self.depth[other] = self.depth[node] + 1;
                    self.active.push_back(other);
                } else if self.tree[other] != self.tree[node] {
                    return Some(if self.tree[node] == SOURCE { (node, direction) } else { (other, opposite(direction)) });
                }
            }
            self.active.pop_front();
        }
        None
    }

    fn bottleneck(&self, from: usize, direction: usize) -> f64 {
        let mut least = self.residual[from * STEPS + direction];
        let mut node = from;
        while self.parent[node] != TERMINAL {
            let up = self.parent[node] as usize;
            let parent = self.neighbour(node, up).expect("a tree parent is a neighbour");
            least = least.min(self.residual[parent * STEPS + opposite(up)]);
            node = parent;
        }
        least = least.min(self.terminal[node]);
        let mut node = self.neighbour(from, direction).expect("the bridge joins neighbours");
        while self.parent[node] != TERMINAL {
            let up = self.parent[node] as usize;
            least = least.min(self.residual[node * STEPS + up]);
            node = self.neighbour(node, up).expect("a tree parent is a neighbour");
        }
        least.min(-self.terminal[node])
    }

    fn push(&mut self, node: usize, direction: usize, flow: f64) -> bool {
        let other = self.neighbour(node, direction).expect("flow runs between neighbours");
        self.residual[node * STEPS + direction] -= flow;
        self.residual[other * STEPS + opposite(direction)] += flow;
        self.residual[node * STEPS + direction] <= 0.0
    }

    fn augment(&mut self, from: usize, direction: usize) {
        let flow = self.bottleneck(from, direction);
        self.push(from, direction, flow);
        let mut node = from;
        while self.parent[node] != TERMINAL {
            let up = self.parent[node] as usize;
            let parent = self.neighbour(node, up).expect("a tree parent is a neighbour");
            if self.push(parent, opposite(up), flow) {
                self.parent[node] = NONE;
                self.orphans.push_back(node);
            }
            node = parent;
        }
        self.terminal[node] -= flow;
        if self.terminal[node] <= 0.0 {
            self.parent[node] = NONE;
            self.orphans.push_back(node);
        }
        let mut node = self.neighbour(from, direction).expect("the bridge joins neighbours");
        while self.parent[node] != TERMINAL {
            let up = self.parent[node] as usize;
            let parent = self.neighbour(node, up).expect("a tree parent is a neighbour");
            if self.push(node, up, flow) {
                self.parent[node] = NONE;
                self.orphans.push_back(node);
            }
            node = parent;
        }
        self.terminal[node] += flow;
        if self.terminal[node] >= 0.0 {
            self.parent[node] = NONE;
            self.orphans.push_back(node);
        }
    }

    fn rooted_depth(&mut self, start: usize) -> Option<u32> {
        let mut node = start;
        let mut steps = 0u32;
        loop {
            if self.stamp[node] == self.clock {
                steps += self.depth[node];
                break;
            }
            match self.parent[node] {
                TERMINAL => {
                    self.stamp[node] = self.clock;
                    self.depth[node] = 1;
                    steps += 1;
                    break;
                }
                NONE => return None,
                up => {
                    node = self.neighbour(node, up as usize).expect("a tree parent is a neighbour");
                    steps += 1;
                }
            }
        }
        let mut node = start;
        let mut left = steps;
        while self.stamp[node] != self.clock {
            self.stamp[node] = self.clock;
            self.depth[node] = left;
            left -= 1;
            node = self.neighbour(node, self.parent[node] as usize).expect("a tree parent is a neighbour");
        }
        Some(steps)
    }

    fn adopt(&mut self, orphan: usize) {
        let side = self.tree[orphan];
        let mut best: Option<(usize, u32)> = None;
        for direction in 0..STEPS {
            let other = match self.neighbour(orphan, direction) {
                Some(found) => found,
                None => continue,
            };
            if self.tree[other] != side {
                continue;
            }
            let open = if side == SOURCE { self.residual[other * STEPS + opposite(direction)] } else { self.residual[orphan * STEPS + direction] };
            if open <= 0.0 {
                continue;
            }
            if let Some(found) = self.rooted_depth(other) {
                if best.map_or(true, |(_, least)| found < least) {
                    best = Some((direction, found));
                }
            }
        }
        if let Some((direction, found)) = best {
            self.parent[orphan] = direction as u8;
            self.stamp[orphan] = self.clock;
            self.depth[orphan] = found + 1;
            return;
        }
        for direction in 0..STEPS {
            let other = match self.neighbour(orphan, direction) {
                Some(found) => found,
                None => continue,
            };
            if self.tree[other] != side {
                continue;
            }
            let open = if side == SOURCE { self.residual[other * STEPS + opposite(direction)] } else { self.residual[orphan * STEPS + direction] };
            if open > 0.0 {
                self.active.push_back(other);
            }
            if self.parent[other] as usize == opposite(direction) {
                self.parent[other] = NONE;
                self.orphans.push_back(other);
            }
        }
        self.tree[orphan] = FREE;
    }

    fn settle(&mut self) {
        self.clock = self.clock.wrapping_add(1).max(1);
        while let Some(orphan) = self.orphans.pop_front() {
            self.adopt(orphan);
        }
    }
}

pub fn grid_cut(rows: usize, columns: usize, terminal: &[f64], right: &[f64], down: &[f64], labels: &mut [i32]) -> KernelResult<()> {
    let count = rows * columns;
    check(rows > 0 && columns > 0, || "the grid needs at least one row and one column".to_string())?;
    for (name, length) in [("terminal", terminal.len()), ("right", right.len()), ("down", down.len()), ("labels", labels.len())] {
        check(length == count, || format!("{} holds {} values for a {}x{} grid", name, length, rows, columns))?;
    }
    check(right.iter().chain(down.iter()).all(|value| value.is_finite() && *value >= 0.0), || "neighbour capacities must be finite and at least 0".to_string())?;
    check(terminal.iter().all(|value| !value.is_nan()), || "terminal capacities must be numbers".to_string())?;
    let mut network = Network {
        rows,
        columns,
        residual: vec![0.0; count * STEPS],
        terminal: terminal.to_vec(),
        tree: vec![FREE; count],
        parent: vec![NONE; count],
        stamp: vec![0; count],
        depth: vec![0; count],
        clock: 0,
        active: VecDeque::new(),
        orphans: VecDeque::new(),
    };
    for node in 0..count {
        if let Some(other) = network.neighbour(node, 0) {
            network.residual[node * STEPS] = right[node];
            network.residual[other * STEPS + 2] = right[node];
        }
        if let Some(other) = network.neighbour(node, 1) {
            network.residual[node * STEPS + 1] = down[node];
            network.residual[other * STEPS + 3] = down[node];
        }
        if terminal[node] != 0.0 {
            network.tree[node] = if terminal[node] > 0.0 { SOURCE } else { SINK };
            network.parent[node] = TERMINAL;
            network.active.push_back(node);
        }
    }
    while let Some((from, direction)) = network.grow() {
        network.augment(from, direction);
        network.settle();
    }
    for (label, tree) in labels.iter_mut().zip(network.tree.iter()) {
        *label = i32::from(*tree == SOURCE);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::grid_cut;

    #[test]
    fn a_weak_seam_splits_two_strong_halves() {
        let (rows, columns) = (3, 6);
        let terminal: Vec<f64> = (0..rows * columns).map(|node| if node % columns == 0 { 1e9 } else if node % columns == columns - 1 { -1e9 } else { 0.0 }).collect();
        let right: Vec<f64> = (0..rows * columns).map(|node| if node % columns == 3 { 0.1 } else { 5.0 }).collect();
        let down = vec![5.0; rows * columns];
        let mut labels = vec![0; rows * columns];
        grid_cut(rows, columns, &terminal, &right, &down, &mut labels).unwrap();
        for row in 0..rows {
            assert_eq!(&labels[row * columns..row * columns + columns], &[1, 1, 1, 1, 0, 0]);
        }
    }

    #[test]
    fn smoothing_overrules_one_noisy_pixel() {
        let (rows, columns) = (5, 5);
        let mut terminal = vec![1.0; rows * columns];
        terminal[12] = -1.0;
        let edges = vec![2.0; rows * columns];
        let mut labels = vec![0; rows * columns];
        grid_cut(rows, columns, &terminal, &edges, &edges, &mut labels).unwrap();
        assert!(labels.iter().all(|label| *label == 1));
    }

    #[test]
    fn without_smoothing_each_pixel_follows_its_own_cost() {
        let terminal = vec![1.0, -1.0, 2.0, -0.5];
        let edges = vec![0.0; 4];
        let mut labels = vec![0; 4];
        grid_cut(2, 2, &terminal, &edges, &edges, &mut labels).unwrap();
        assert_eq!(labels, vec![1, 0, 1, 0]);
    }

    #[test]
    fn the_cut_value_matches_the_cheapest_split() {
        let terminal = vec![3.0, 0.0, -3.0];
        let right = vec![2.0, 1.0, 0.0];
        let down = vec![0.0; 3];
        let mut labels = vec![0; 3];
        grid_cut(1, 3, &terminal, &right, &down, &mut labels).unwrap();
        assert_eq!(labels, vec![1, 1, 0]);
    }
}
