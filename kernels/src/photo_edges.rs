use crate::error::{KernelError, KernelResult};
use crate::photo_outline::Field;

pub const RECORD: usize = 4;
const PEAK_SHARE: f64 = 0.2;
const CLIMB_STEPS: usize = 2;

pub struct Search {
    pub reach: f64,
    pub least_strength: f64,
}

fn clamped(field: &Field, row: i64, column: i64) -> f64 {
    field.at(row.clamp(0, field.rows as i64 - 1), column.clamp(0, field.columns as i64 - 1))
}

pub fn sobel(field: &Field, row: i64, column: i64) -> (f64, f64) {
    let at = |down: i64, right: i64| clamped(field, row + down, column + right);
    let gx = (at(-1, 1) + 2.0 * at(0, 1) + at(1, 1)) - (at(-1, -1) + 2.0 * at(0, -1) + at(1, -1));
    let gy = (at(1, -1) + 2.0 * at(1, 0) + at(1, 1)) - (at(-1, -1) + 2.0 * at(-1, 0) + at(-1, 1));
    (gx / 8.0, gy / 8.0)
}

fn strength_at_pixel(field: &Field, row: i64, column: i64, normal: (f64, f64)) -> f64 {
    let (gx, gy) = sobel(field, row, column);
    (gx * normal.0 + gy * normal.1).abs()
}

fn nearest_pixel(x: f64, y: f64) -> (i64, i64) {
    ((y - 0.5).round() as i64, (x - 0.5).round() as i64)
}

fn nearest_peak(field: &Field, point: (f64, f64), normal: (f64, f64), search: &Search) -> Option<(i64, i64, f64)> {
    let steps = search.reach.ceil() as i64;
    let samples: Vec<(i64, i64, i64, f64)> = (-steps - 1..=steps + 1).map(|index| {
        let (row, column) = nearest_pixel(point.0 + index as f64 * normal.0, point.1 + index as f64 * normal.1);
        (index, row, column, strength_at_pixel(field, row, column, normal))
    }).collect();
    let strongest = samples.iter().map(|sample| sample.3).fold(0.0, f64::max);
    let least = search.least_strength.max(PEAK_SHARE * strongest);
    samples.windows(3)
        .filter(|window| window[1].3 >= least && window[1].3 >= window[0].3 && window[1].3 >= window[2].3)
        .map(|window| window[1])
        .min_by_key(|sample| sample.0.abs())
        .map(|(_, row, column, strength)| (row, column, strength))
}

fn climbed(field: &Field, start: (i64, i64, f64), normal: (f64, f64)) -> (i64, i64, f64) {
    let mut found = start;
    for _ in 0..CLIMB_STEPS {
        let (row, column, strength) = found;
        let best = [(-1, 0), (1, 0), (0, -1), (0, 1)].iter()
            .map(|&(down, right)| (row + down, column + right, strength_at_pixel(field, row + down, column + right, normal)))
            .fold(found, |best, next| if next.2 > best.2 { next } else { best });
        if best == found {
            break;
        }
        found = best;
    }
    found
}

fn parabola_peak(before: f64, value: f64, after: f64) -> Option<f64> {
    let curvature = before - 2.0 * value + after;
    if curvature >= 0.0 || before > value || after > value {
        return None;
    }
    Some((0.5 * (before - after) / curvature).clamp(-0.5, 0.5))
}

pub fn refine_point(field: &Field, point: (f64, f64), normal: (f64, f64), search: &Search) -> [f64; RECORD] {
    let unchanged = |strength: f64| [point.0, point.1, 0.0, strength];
    let Some((row, column, strength)) = nearest_peak(field, point, normal, search) else { return unchanged(0.0) };
    let (row, column, strength) = climbed(field, (row, column, strength), normal);
    let centre = (column as f64 + 0.5, row as f64 + 0.5);
    let (gx, gy) = sobel(field, row, column);
    let axes = if gx.abs() >= gy.abs() { [(0, 1), (1, 0)] } else { [(1, 0), (0, 1)] };
    let fitted = axes.iter().find_map(|&(down, right)| {
        let before = strength_at_pixel(field, row - down, column - right, normal);
        let after = strength_at_pixel(field, row + down, column + right, normal);
        parabola_peak(before, strength, after).map(|fraction| (centre.0 + fraction * right as f64, centre.1 + fraction * down as f64))
    });
    let Some(edge) = fitted else { return unchanged(strength) };
    let offset = (edge.0 - point.0) * normal.0 + (edge.1 - point.1) * normal.1;
    if strength < search.least_strength || offset.abs() > search.reach {
        return unchanged(strength);
    }
    [point.0 + offset * normal.0, point.1 + offset * normal.1, offset, strength]
}

pub fn refine(field: &Field, points: &[f64], normals: &[f64], search: &Search, out: &mut [f64]) -> KernelResult<()> {
    let count = points.len() / 2;
    if points.len() % 2 != 0 || normals.len() != points.len() || out.len() != count * RECORD {
        return Err(KernelError::invalid(format!("{} point values, {} normal values and {} outputs do not make {} points", points.len(), normals.len(), out.len(), count)));
    }
    if !(search.reach > 0.0 && search.least_strength >= 0.0) {
        return Err(KernelError::invalid(format!("reach {} must be positive and the least strength {} at least 0", search.reach, search.least_strength)));
    }
    for index in 0..count {
        let refined = refine_point(field, (points[2 * index], points[2 * index + 1]), (normals[2 * index], normals[2 * index + 1]), search);
        out[index * RECORD..(index + 1) * RECORD].copy_from_slice(&refined);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn step_edge(size: usize, edge: f64) -> Vec<f64> {
        (0..size * size).map(|index| ((index % size) as f64 + 1.0 - edge).clamp(0.0, 1.0)).collect()
    }

    #[test]
    fn moves_a_point_onto_a_sub_pixel_edge() {
        let values = step_edge(32, 15.3);
        let field = Field::new(32, 32, &values).unwrap();
        let search = Search { reach: 3.0, least_strength: 0.01 };
        let refined = refine_point(&field, (14.0, 16.0), (1.0, 0.0), &search);
        assert!((refined[0] - 15.3).abs() < 0.1, "edge found at {}", refined[0]);
        assert!((refined[2] - 1.3).abs() < 0.1);
        assert_eq!(refined[1], 16.0);
    }

    #[test]
    fn takes_the_nearest_edge_over_a_stronger_one_further_in() {
        let values: Vec<f64> = (0..32 * 32).map(|index| match index % 32 { column if column < 14 => 0.2, column if column < 18 => 0.4, _ => 1.0 }).collect();
        let field = Field::new(32, 32, &values).unwrap();
        let refined = refine_point(&field, (14.5, 16.0), (1.0, 0.0), &Search { reach: 4.0, least_strength: 0.01 });
        assert!((refined[0] - 14.0).abs() < 0.15, "edge found at {}", refined[0]);
    }

    #[test]
    fn keeps_a_point_where_there_is_no_edge() {
        let values = vec![0.5; 32 * 32];
        let field = Field::new(32, 32, &values).unwrap();
        let refined = refine_point(&field, (10.0, 10.0), (0.0, 1.0), &Search { reach: 2.0, least_strength: 0.01 });
        assert_eq!(refined[..3], [10.0, 10.0, 0.0]);
    }
}
