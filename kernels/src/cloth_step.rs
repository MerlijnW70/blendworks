use crate::cloth_bending::{Bending, Implicit, Scratch};
use crate::cloth_contact::{meshes, pedestal, sphere, Contact, MeshState, Refresh, COLLIDER, MESHES, PEDESTAL, SPHERE};
use crate::cloth_self::SelfContact;
use crate::cloth_sum::pairwise;
use crate::error::{check, KernelResult};

pub const GRAVITY: [f64; 3] = [0.0, 0.0, -9.81];

pub struct Distances<'a> {
    pub edges: &'a [i32],
    pub length: &'a [f64],
    pub compliance: &'a [f64],
    pub groups: &'a [i32],
}

pub struct ClothShape<'a> {
    pub masses: &'a [f64],
    pub inverse_mass: &'a [f64],
    pub pinned: &'a [i32],
    pub pin_positions: &'a [f64],
    pub bending: Bending<'a>,
    pub triangles: &'a [i32],
    pub distances: Distances<'a>,
    pub self_contact: Option<SelfContact<'a>>,
    pub colliders: &'a [f64],
}

pub struct ClothLaw {
    pub step: f64,
    pub damping: f64,
    pub pressure: f64,
    pub friction: f64,
    pub thickness: f64,
    pub passes: usize,
}

pub struct Stepped {
    pub kinetic: f64,
    pub pairs: Option<usize>,
}

impl<'a> Distances<'a> {
    pub fn project(&self, points: &mut [f64], inverse_mass: &[f64], step: f64) {
        let squared = step * step;
        for group in self.groups.windows(2) {
            for edge in group[0] as usize..group[1] as usize {
                let (a, b) = (self.edges[2 * edge] as usize, self.edges[2 * edge + 1] as usize);
                let delta = [0, 1, 2].map(|axis| points[3 * b + axis] - points[3 * a + axis]);
                let reach = ((delta[0] * delta[0] + delta[1] * delta[1]) + delta[2] * delta[2]).sqrt();
                let normal = delta.map(|value| value / reach.max(1e-12));
                let (wa, wb) = (inverse_mass[a], inverse_mass[b]);
                let total = wa + wb + self.compliance[edge] / squared;
                let amount = -(reach - self.length[edge]) / total.max(1e-30);
                for axis in 0..3 {
                    points[3 * a + axis] -= (wa * amount) * normal[axis];
                    points[3 * b + axis] += (wb * amount) * normal[axis];
                }
            }
        }
    }
}

fn cross(first: [f64; 3], second: [f64; 3]) -> [f64; 3] {
    [first[1] * second[2] - first[2] * second[1], first[2] * second[0] - first[0] * second[2], first[0] * second[1] - first[1] * second[0]]
}

fn corner(points: &[f64], vertex: usize) -> [f64; 3] {
    [points[3 * vertex], points[3 * vertex + 1], points[3 * vertex + 2]]
}

fn pressure_forces(points: &[f64], triangles: &[i32], pressure: f64, forces: &mut [f64]) {
    let mut gathered = vec![0.0; forces.len()];
    let third = pressure / 3.0;
    for triangle in triangles.chunks(3) {
        let [a, b, c] = [0, 1, 2].map(|k| corner(points, triangle[k] as usize));
        let normal = cross([0, 1, 2].map(|k| b[k] - a[k]), [0, 1, 2].map(|k| c[k] - a[k]));
        let share = normal.map(|value| 0.5 * value * third);
        for &vertex in triangle {
            for axis in 0..3 {
                gathered[3 * vertex as usize + axis] += share[axis];
            }
        }
    }
    for (force, value) in forces.iter_mut().zip(gathered) {
        *force += value;
    }
}

impl<'a> ClothShape<'a> {
    fn pin(&self, points: &mut [f64]) {
        for (row, &vertex) in self.pinned.iter().enumerate() {
            points[3 * vertex as usize..3 * vertex as usize + 3].copy_from_slice(&self.pin_positions[3 * row..3 * row + 3]);
        }
    }

    fn mask(&self) -> Vec<f64> {
        self.inverse_mass.iter().map(|weight| if *weight > 0.0 { 1.0 } else { 0.0 }).collect()
    }

    fn integrate(&self, law: &ClothLaw, points: &mut [f64], velocity: &mut [f64], mask: &[f64]) {
        let count = self.masses.len();
        let mut scratch = Scratch::new(count);
        let mut forces = vec![0.0; 3 * count];
        self.bending.forces(points, &mut scratch, &mut forces);
        for (index, force) in forces.iter_mut().enumerate() {
            *force += self.masses[index / 3] * GRAVITY[index % 3];
        }
        if law.pressure > 0.0 {
            pressure_forces(points, self.triangles, law.pressure, &mut forces);
        }
        let rhs: Vec<f64> = (0..3 * count).map(|index| self.masses[index / 3] * velocity[index] + law.step * forces[index]).collect();
        let implicit = Implicit { bending: &self.bending, masses: self.masses, mask, step: law.step, damping: law.damping };
        velocity.copy_from_slice(&implicit.velocity(velocity, &rhs, &mut scratch));
    }

    fn collide(&self, points: &mut [f64], contact: &Contact, friction: f64, state: &mut MeshState, carried: &mut [Vec<f64>], query: &mut Refresh) -> KernelResult<()> {
        for (row, collider) in self.colliders.chunks(COLLIDER).enumerate() {
            let (kind, centre, radius) = (collider[0], &collider[1..4], collider[4]);
            if kind == MESHES {
                meshes(points, contact, state, friction, &mut carried[row], query)?;
            } else if kind == SPHERE {
                sphere(points, contact, centre, radius, friction, &mut carried[row]);
            } else if kind == PEDESTAL {
                pedestal(points, contact, centre, radius, friction, &mut carried[row]);
            }
        }
        Ok(())
    }

    pub fn step(&self, law: &ClothLaw, points: &mut [f64], velocity: &mut [f64], state: &mut MeshState, query: &mut Refresh) -> KernelResult<Stepped> {
        let count = self.masses.len();
        let mask = self.mask();
        self.integrate(law, points, velocity, &mask);
        let previous = points.to_vec();
        for (point, speed) in points.iter_mut().zip(velocity.iter()) {
            *point += law.step * speed;
        }
        self.pin(points);
        let pairs = self.self_contact.as_ref().and_then(|contact| contact.resolve(points, self.inverse_mass));
        let contact = Contact { previous: &previous, thickness: law.thickness };
        let mut carried = vec![vec![0.0; count]; self.colliders.len() / COLLIDER];
        for _ in 0..law.passes {
            self.distances.project(points, self.inverse_mass, law.step);
            self.collide(points, &contact, 0.0, state, &mut carried, query)?;
        }
        self.collide(points, &contact, law.friction, state, &mut carried, query)?;
        self.pin(points);
        let mut energies = Vec::with_capacity(count);
        for vertex in 0..count {
            for axis in 0..3 {
                velocity[3 * vertex + axis] = (points[3 * vertex + axis] - previous[3 * vertex + axis]) / law.step;
            }
            if mask[vertex] > 0.0 {
                let speed = corner(velocity, vertex);
                energies.push(self.masses[vertex] * ((speed[0] * speed[0] + speed[1] * speed[1]) + speed[2] * speed[2]));
            }
        }
        Ok(Stepped { kinetic: 0.5 * pairwise(&energies), pairs })
    }

    pub fn validate(&self, points: &[f64], velocity: &[f64], state: &MeshState) -> KernelResult<()> {
        let count = self.masses.len();
        check(points.len() == 3 * count && velocity.len() == 3 * count, || format!("points and velocity must hold {} values", 3 * count))?;
        check(self.inverse_mass.len() == count && self.bending.inverse_area.len() == count && self.bending.diagonal.len() == count, || format!("the per-vertex fields must hold {} values", count))?;
        check(self.pin_positions.len() == 3 * self.pinned.len(), || "pin positions must hold three values per pinned vertex".to_string())?;
        check(self.bending.edges.len() == 2 * self.bending.weights.len(), || "bending edges must hold two ends per weight".to_string())?;
        check(self.bending.curved.is_empty() || self.bending.curved.len() == 3 * count, || "the curved rest field must be empty or hold three values per vertex".to_string())?;
        check(self.triangles.len() % 3 == 0, || "triangles must hold three corners each".to_string())?;
        self.distances.validate()?;
        check(self.colliders.len() % COLLIDER == 0, || format!("colliders must hold {} values each", COLLIDER))?;
        if let Some(contact) = &self.self_contact {
            check(contact.rest.len() == 2 * count && contact.radius > 0.0, || "self contact needs a positive radius and two rest values per vertex".to_string())?;
        }
        let state_sizes = state.clear.len() == count && state.has_plane.len() == count && state.has_corner.len() == count;
        let state_points = [&state.anchor[..], &state.plane_point[..], &state.plane_normal[..], &state.corner_point[..], &state.corner_normal[..]].iter().all(|field| field.len() == 3 * count);
        check(state_sizes && state_points, || format!("the mesh contact state must hold {} vertices", count))?;
        indices_below("pinned", self.pinned, count)?;
        indices_below("bending edges", self.bending.edges, count)?;
        indices_below("triangles", self.triangles, count)?;
        indices_below("distance edges", self.distances.edges, count)
    }
}

impl<'a> Distances<'a> {
    fn validate(&self) -> KernelResult<()> {
        check(self.edges.len() == 2 * self.length.len() && self.compliance.len() == self.length.len(), || "distance edges, lengths and compliances must match".to_string())?;
        let ordered = self.groups.windows(2).all(|pair| pair[0] <= pair[1]);
        let covering = self.groups.first() == Some(&0) && self.groups.last().map(|last| *last as usize) == Some(self.length.len());
        check(ordered && covering, || "distance groups must be rising starts from 0 to the edge count".to_string())
    }
}

fn indices_below(name: &str, values: &[i32], count: usize) -> KernelResult<()> {
    check(values.iter().all(|value| *value >= 0 && (*value as usize) < count), || format!("{} must hold vertex indices below {}", name, count))
}
