use crate::error::{check, KernelError, KernelResult};
use crate::judge_cast::{point_of, P};
use crate::judge_search::SearchTree;

const TREE_TYPE: usize = 4;
const LEVELS: usize = 32;
const BOX_MARGIN: f32 = f32::EPSILON;

pub struct TreeNode {
    pub bounds: [f32; 6],
    pub children: [usize; TREE_TYPE],
    pub count: usize,
    pub main_axis: usize,
    pub triangle: Option<usize>,
    pub parent: usize,
    pub slot: usize,
    pub depth: usize,
}

pub struct CastTree {
    pub corners: Vec<[P; 3]>,
    pub nodes: Vec<TreeNode>,
    pub root: Option<usize>,
    pub search: SearchTree,
}

struct Levels {
    leaves: usize,
    per_child: [usize; LEVELS],
    on_level: [usize; LEVELS],
    remain: usize,
}

impl Levels {
    fn new(leaves: usize) -> Levels {
        let mut per_child = [0usize; LEVELS];
        let mut on_level = [0usize; LEVELS];
        per_child[0] = 1;
        while per_child[0] < leaves {
            per_child[0] *= TREE_TYPE;
        }
        on_level[0] = 1;
        let mut depth = 1;
        while depth < LEVELS && per_child[depth - 1] != 0 {
            on_level[depth] = on_level[depth - 1] * TREE_TYPE;
            per_child[depth] = per_child[depth - 1] / TREE_TYPE;
            depth += 1;
        }
        let remain = leaves - per_child[1];
        let nodes = (remain + TREE_TYPE - 2) / (TREE_TYPE - 1);
        Levels { leaves, per_child, on_level, remain: remain + nodes }
    }

    fn first_leaf(&self, depth: usize, child: usize) -> usize {
        let lowest = child * self.per_child[depth - 1];
        if lowest <= self.remain {
            return lowest;
        }
        if self.per_child[depth] != 0 {
            return self.leaves - (self.on_level[depth - 1] - child) * self.per_child[depth];
        }
        self.remain
    }
}

fn hull(corners: &[P; 3]) -> [f32; 6] {
    let mut bounds = [f32::MAX, -f32::MAX, f32::MAX, -f32::MAX, f32::MAX, -f32::MAX];
    for corner in corners {
        for axis in 0..3 {
            if corner[axis] < bounds[2 * axis] {
                bounds[2 * axis] = corner[axis];
            }
            if corner[axis] > bounds[2 * axis + 1] {
                bounds[2 * axis + 1] = corner[axis];
            }
        }
    }
    for axis in 0..3 {
        bounds[2 * axis] -= BOX_MARGIN;
        bounds[2 * axis + 1] += BOX_MARGIN;
    }
    bounds
}

fn refit(nodes: &[TreeNode], members: &[usize]) -> [f32; 6] {
    let mut bounds = [f32::MAX, -f32::MAX, f32::MAX, -f32::MAX, f32::MAX, -f32::MAX];
    for &member in members {
        let leaf = &nodes[member].bounds;
        for axis in 0..3 {
            if leaf[2 * axis] < bounds[2 * axis] {
                bounds[2 * axis] = leaf[2 * axis];
            }
            if leaf[2 * axis + 1] > bounds[2 * axis + 1] {
                bounds[2 * axis + 1] = leaf[2 * axis + 1];
            }
        }
    }
    bounds
}

fn largest_axis(bounds: &[f32; 6]) -> usize {
    let size = [bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4]];
    if size[0] > size[1] {
        if size[0] > size[2] {
            return 1;
        }
        return 5;
    }
    if size[1] > size[2] {
        return 3;
    }
    5
}

struct Splitter<'a> {
    nodes: &'a [TreeNode],
    axis: usize,
}

impl<'a> Splitter<'a> {
    fn key(&self, leaf: usize) -> f32 {
        self.nodes[leaf].bounds[self.axis]
    }

    fn median_of_three(&self, order: &[usize], low: usize, middle: usize, high: usize) -> f32 {
        let (a, b, c) = (self.key(order[low]), self.key(order[middle]), self.key(order[high]));
        if b < a {
            if c < b {
                return b;
            }
            if c < a {
                return c;
            }
            return a;
        }
        if c < b {
            if c < a {
                return a;
            }
            return c;
        }
        b
    }

    fn partition(&self, order: &mut [usize], mut low: usize, mut high: usize, pivot: f32) -> usize {
        loop {
            while self.key(order[low]) < pivot {
                low += 1;
            }
            high -= 1;
            while pivot < self.key(order[high]) {
                high -= 1;
            }
            if low >= high {
                return low;
            }
            order.swap(low, high);
            low += 1;
        }
    }

    fn insertion_sort(&self, order: &mut [usize], low: usize, high: usize) {
        for i in low..high {
            let moving = order[i];
            let mut j = i;
            while j != low && self.key(moving) < self.key(order[j - 1]) {
                order[j] = order[j - 1];
                j -= 1;
            }
            order[j] = moving;
        }
    }

    fn select(&self, order: &mut [usize], mut begin: usize, mut end: usize, nth: usize) {
        while end - begin > 3 {
            let pivot = self.median_of_three(order, begin, (begin + end) / 2, end - 1);
            let cut = self.partition(order, begin, end, pivot);
            if cut <= nth {
                begin = cut;
            } else {
                end = cut;
            }
        }
        self.insertion_sort(order, begin, end);
    }

    fn split(&self, order: &mut [usize], nth: &[usize; TREE_TYPE + 1]) {
        for i in 0..TREE_TYPE - 1 {
            if nth[i] >= nth[TREE_TYPE] {
                break;
            }
            self.select(order, nth[i], nth[TREE_TYPE], nth[i + 1]);
        }
    }
}

fn corners_of(vertices: &[f64], triangles: &[i32]) -> KernelResult<Vec<[P; 3]>> {
    check(vertices.len() % 3 == 0 && triangles.len() % 3 == 0, || format!("{} vertex values and {} triangle indices", vertices.len(), triangles.len()))?;
    let count = vertices.len() / 3;
    let mut corners = Vec::with_capacity(triangles.len() / 3);
    for triangle in triangles.chunks_exact(3) {
        let mut points = [[0.0f32; 3]; 3];
        for (slot, &vertex) in points.iter_mut().zip(triangle) {
            let at = usize::try_from(vertex).ok().filter(|&at| at < count).ok_or_else(|| KernelError::invalid(format!("vertex {} does not exist", vertex)))?;
            *slot = point_of([vertices[3 * at], vertices[3 * at + 1], vertices[3 * at + 2]]);
        }
        corners.push(points);
    }
    Ok(corners)
}

impl CastTree {
    pub fn new(vertices: &[f64], triangles: &[i32]) -> KernelResult<CastTree> {
        let corners = corners_of(vertices, triangles)?;
        let leaves = corners.len();
        let mut nodes: Vec<TreeNode> = corners
            .iter()
            .enumerate()
            .map(|(index, corner)| TreeNode { bounds: hull(corner), children: [0; TREE_TYPE], count: 0, main_axis: 0, triangle: Some(index), parent: usize::MAX, slot: 0, depth: 0 })
            .collect();
        if leaves == 0 {
            return Ok(CastTree { corners, nodes, root: None, search: SearchTree::new(&[], 0) });
        }
        let branches = ((leaves + TREE_TYPE - 3) / (TREE_TYPE - 1)).max(1);
        let branch = |number: usize| leaves + number - 1;
        for _ in 0..branches + TREE_TYPE {
            nodes.push(TreeNode { bounds: [0.0; 6], children: [0; TREE_TYPE], count: 0, main_axis: 0, triangle: None, parent: usize::MAX, slot: 0, depth: 0 });
        }
        let mut order: Vec<usize> = (0..leaves).collect();
        if leaves == 1 {
            let bounds = refit(&nodes, &order);
            let root = &mut nodes[branch(1)];
            root.bounds = bounds;
            root.main_axis = largest_axis(&bounds) / 2;
            root.children[0] = 0;
            root.count = 1;
            nodes[0].parent = branch(1);
            nodes[0].depth = 1;
            let search = SearchTree::new(&nodes, leaves);
            return Ok(CastTree { corners, nodes, root: Some(branch(1)), search });
        }
        let levels = Levels::new(leaves);
        let mut first = 1;
        let mut depth = 1;
        while first <= branches {
            let next = first * TREE_TYPE - 2;
            let stop = next.min(branches + 1);
            for j in first..stop {
                let level_index = j - first;
                let begin = levels.first_leaf(depth, level_index);
                let end = levels.first_leaf(depth, level_index + 1);
                let bounds = refit(&nodes, &order[begin..end]);
                let axis = largest_axis(&bounds);
                let mut nth = [0usize; TREE_TYPE + 1];
                nth[0] = begin;
                nth[TREE_TYPE] = end;
                for (k, slot) in nth.iter_mut().enumerate().take(TREE_TYPE).skip(1) {
                    *slot = levels.first_leaf(depth + 1, j * TREE_TYPE - 2 + k - next);
                }
                Splitter { nodes: &nodes, axis }.split(&mut order, &nth);
                let mut children = [0usize; TREE_TYPE];
                let mut count = 0;
                for (k, child) in children.iter_mut().enumerate() {
                    let level_child = j * TREE_TYPE - 2 + k - next;
                    let child_begin = levels.first_leaf(depth + 1, level_child);
                    let child_end = levels.first_leaf(depth + 1, level_child + 1);
                    if child_end > child_begin + 1 {
                        *child = branch(j * TREE_TYPE - 2 + k);
                    } else if child_end == child_begin + 1 {
                        *child = order[child_begin];
                    } else {
                        break;
                    }
                    count += 1;
                }
                let node = &mut nodes[branch(j)];
                node.bounds = bounds;
                node.main_axis = axis / 2;
                node.children = children;
                node.count = count;
            }
            first = next;
            depth += 1;
        }
        link(&mut nodes, branch(1));
        let search = SearchTree::new(&nodes, leaves);
        Ok(CastTree { corners, nodes, root: Some(branch(1)), search })
    }
}

fn link(nodes: &mut [TreeNode], root: usize) {
    let mut pending = vec![root];
    while let Some(index) = pending.pop() {
        let (children, count, depth) = (nodes[index].children, nodes[index].count, nodes[index].depth);
        for (slot, &child) in children[..count].iter().enumerate() {
            nodes[child].parent = index;
            nodes[child].slot = slot;
            nodes[child].depth = depth + 1;
            pending.push(child);
        }
    }
}
