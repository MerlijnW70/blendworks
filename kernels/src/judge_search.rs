use crate::judge_tree::TreeNode;

const LEAF_SIZE: usize = 2;

pub struct SearchNode {
    pub bounds: [f32; 6],
    pub first: usize,
    pub count: usize,
    pub left: usize,
    pub right: usize,
}

pub struct SearchTree {
    pub nodes: Vec<SearchNode>,
    pub order: Vec<usize>,
}

fn union(leaves: &[TreeNode], members: &[usize]) -> [f32; 6] {
    let mut bounds = [f32::MAX, -f32::MAX, f32::MAX, -f32::MAX, f32::MAX, -f32::MAX];
    for &member in members {
        let leaf = &leaves[member].bounds;
        for axis in 0..3 {
            bounds[2 * axis] = bounds[2 * axis].min(leaf[2 * axis]);
            bounds[2 * axis + 1] = bounds[2 * axis + 1].max(leaf[2 * axis + 1]);
        }
    }
    bounds
}

impl SearchTree {
    pub fn new(leaves: &[TreeNode], count: usize) -> SearchTree {
        let mut tree = SearchTree { nodes: Vec::new(), order: (0..count).collect() };
        if count > 0 {
            tree.split(leaves, 0, count);
        }
        tree
    }

    fn split(&mut self, leaves: &[TreeNode], first: usize, end: usize) -> usize {
        let index = self.nodes.len();
        let bounds = union(leaves, &self.order[first..end]);
        self.nodes.push(SearchNode { bounds, first, count: end - first, left: 0, right: 0 });
        if end - first <= LEAF_SIZE {
            return index;
        }
        let centre = |leaf: usize, axis: usize| leaves[leaf].bounds[2 * axis] + leaves[leaf].bounds[2 * axis + 1];
        let mut low = [f32::MAX; 3];
        let mut high = [-f32::MAX; 3];
        for &leaf in &self.order[first..end] {
            for axis in 0..3 {
                low[axis] = low[axis].min(centre(leaf, axis));
                high[axis] = high[axis].max(centre(leaf, axis));
            }
        }
        let axis = (0..3).max_by(|&a, &b| (high[a] - low[a]).total_cmp(&(high[b] - low[b]))).unwrap_or(0);
        let middle = first + (end - first) / 2;
        self.order[first..end].select_nth_unstable_by(middle - first, |&a, &b| centre(a, axis).total_cmp(&centre(b, axis)).then(a.cmp(&b)));
        let left = self.split(leaves, first, middle);
        let right = self.split(leaves, middle, end);
        let node = &mut self.nodes[index];
        node.count = 0;
        node.left = left;
        node.right = right;
        index
    }
}
