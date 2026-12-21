//! Compiled terrain kernels for Blendworks: flow receivers, the breadth-first receiver queue,
//! accumulation, lake routing, Priority-Flood, implicit stream-power incision, hillslope
//! diffusion and thermal slides, and the ground cover distances and meadow path searches. Every
//! kernel is safe Rust on slices; `ffi` is the only module with unsafe code.
#![deny(unsafe_code)]

pub mod accumulate;
pub mod basin_tree;
pub mod cad_distance;
pub mod cad_pairs;
pub mod cad_volume;
pub mod cloth_bending;
pub mod cloth_contact;
pub mod cloth_self;
pub mod cloth_step;
pub mod cloth_sum;
pub mod cover;
pub mod diffusion;
pub mod dinf;
pub mod donors;
pub mod dunes;
pub mod error;
#[allow(unsafe_code)]
pub mod ffi;
pub mod flats;
pub mod flood;
pub mod glass_blow;
pub mod glass_wall;
pub mod grid;
pub mod grid_cut;
pub mod ice;
pub mod incision;
pub mod judge_cast;
pub mod judge_search;
pub mod judge_tree;
pub mod judge_visibility;
pub mod lakes;
pub mod nearest;
pub mod levels;
pub mod mesh_laws;
pub mod order;
pub mod organic_envelope;
pub mod organic_grid;
pub mod organic_mesh;
pub mod organic_ops;
pub mod organic_shapes;
pub mod parts;
pub mod paths;
pub mod photo_edges;
pub mod photo_outline;
pub mod pow;
pub(crate) mod ray_math;
pub mod rays;
pub mod scene_rays;
pub mod receivers;
pub mod regions;
pub mod shared;
pub mod silhouette;
pub mod talus;
pub mod team;
pub mod thermal;
pub mod threshold;
pub mod triangles;
