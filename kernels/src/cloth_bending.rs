use crate::cloth_sum::{masked_product_sum, product_sum};

pub const SOLVER_ITERATIONS: usize = 40;
pub const SOLVER_TOLERANCE: f64 = 1e-3;

pub struct Bending<'a> {
    pub edges: &'a [i32],
    pub weights: &'a [f64],
    pub inverse_area: &'a [f64],
    pub diagonal: &'a [f64],
    pub curved: &'a [f64],
}

pub struct Scratch {
    first: Vec<f64>,
    second: Vec<f64>,
    scaled: Vec<f64>,
    products: Vec<f64>,
}

impl Scratch {
    pub fn new(count: usize) -> Self {
        Scratch { first: vec![0.0; 3 * count], second: vec![0.0; 3 * count], scaled: vec![0.0; 3 * count], products: Vec::with_capacity(3 * count) }
    }
}

fn ends(edges: &[i32], edge: usize) -> (usize, usize) {
    (edges[2 * edge] as usize, edges[2 * edge + 1] as usize)
}

impl<'a> Bending<'a> {
    fn spread(&self, field: &[f64], first: &mut [f64], second: &mut [f64], out: &mut [f64]) {
        first.iter_mut().for_each(|value| *value = 0.0);
        second.iter_mut().for_each(|value| *value = 0.0);
        for (edge, weight) in self.weights.iter().enumerate() {
            let (a, b) = ends(self.edges, edge);
            for axis in 0..3 {
                let difference = (field[3 * b + axis] - field[3 * a + axis]) * weight;
                first[3 * a + axis] += difference;
                second[3 * b + axis] += difference;
            }
        }
        for ((value, a), b) in out.iter_mut().zip(first.iter()).zip(second.iter()) {
            *value = a - b;
        }
    }

    fn scale_by_area(&self, values: &mut [f64]) {
        for (index, value) in values.iter_mut().enumerate() {
            *value *= self.inverse_area[index / 3];
        }
    }

    pub fn stiffness(&self, values: &[f64], scratch: &mut Scratch, out: &mut [f64]) {
        let Scratch { first, second, scaled, .. } = scratch;
        self.spread(values, first, second, scaled);
        self.scale_by_area(scaled);
        self.spread(scaled, first, second, out);
    }

    pub fn forces(&self, points: &[f64], scratch: &mut Scratch, out: &mut [f64]) {
        let Scratch { first, second, scaled, .. } = scratch;
        self.spread(points, first, second, scaled);
        if !self.curved.is_empty() {
            for (value, curved) in scaled.iter_mut().zip(self.curved) {
                *value -= curved;
            }
        }
        self.scale_by_area(scaled);
        self.spread(scaled, first, second, out);
        out.iter_mut().for_each(|value| *value = -*value);
    }
}

pub struct Implicit<'a> {
    pub bending: &'a Bending<'a>,
    pub masses: &'a [f64],
    pub mask: &'a [f64],
    pub step: f64,
    pub damping: f64,
}

struct Fields {
    solution: Vec<f64>,
    residual: Vec<f64>,
    preconditioned: Vec<f64>,
    direction: Vec<f64>,
    applied: Vec<f64>,
    inverse: Vec<f64>,
    lumped: Vec<f64>,
}

impl<'a> Implicit<'a> {
    fn apply(&self, lumped: &[f64], values: &[f64], scratch: &mut Scratch, out: &mut [f64]) {
        self.bending.stiffness(values, scratch, out);
        let squared = self.step * self.step;
        for (index, value) in out.iter_mut().enumerate() {
            let vertex = index / 3;
            *value = (lumped[vertex] * values[index] + squared * *value) * self.mask[vertex];
        }
    }

    fn prepare(&self, velocity: &[f64], rhs: &[f64], scratch: &mut Scratch) -> Fields {
        let size = velocity.len();
        let factor = 1.0 + self.step * self.damping;
        let lumped: Vec<f64> = self.masses.iter().map(|mass| mass * factor).collect();
        let squared = self.step * self.step;
        let inverse: Vec<f64> = (0..size).map(|index| self.mask[index / 3] / (lumped[index / 3] + squared * self.bending.diagonal[index / 3])).collect();
        let solution: Vec<f64> = velocity.iter().enumerate().map(|(index, value)| value * self.mask[index / 3]).collect();
        let mut applied = vec![0.0; size];
        self.apply(&lumped, &solution, scratch, &mut applied);
        let residual: Vec<f64> = (0..size).map(|index| rhs[index] * self.mask[index / 3] - applied[index]).collect();
        let preconditioned: Vec<f64> = residual.iter().zip(&inverse).map(|(r, i)| r * i).collect();
        let direction = preconditioned.clone();
        Fields { solution, residual, preconditioned, direction, applied, inverse, lumped }
    }

    pub fn velocity(&self, velocity: &[f64], rhs: &[f64], scratch: &mut Scratch) -> Vec<f64> {
        let mut fields = self.prepare(velocity, rhs, scratch);
        let goal = SOLVER_TOLERANCE * SOLVER_TOLERANCE * masked_product_sum(rhs, rhs, self.mask, &mut scratch.products).max(1e-30);
        let mut product = product_sum(&fields.residual, &fields.preconditioned, &mut scratch.products);
        for _ in 0..SOLVER_ITERATIONS {
            if product_sum(&fields.residual, &fields.residual, &mut scratch.products) <= goal {
                break;
            }
            self.apply(&fields.lumped, &fields.direction, scratch, &mut fields.applied);
            let alpha = product / product_sum(&fields.direction, &fields.applied, &mut scratch.products).max(1e-300);
            for index in 0..fields.solution.len() {
                fields.solution[index] += alpha * fields.direction[index];
                fields.residual[index] -= alpha * fields.applied[index];
                fields.preconditioned[index] = fields.residual[index] * fields.inverse[index];
            }
            let following = product_sum(&fields.residual, &fields.preconditioned, &mut scratch.products);
            let beta = following / product.max(1e-300);
            for (direction, preconditioned) in fields.direction.iter_mut().zip(&fields.preconditioned) {
                *direction = preconditioned + beta * *direction;
            }
            product = following;
        }
        fields.solution
    }
}
