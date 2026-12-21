use crate::error::{check, KernelResult};

fn row_span(corners: &[[f64; 2]; 3], centre: f64) -> Option<(f64, f64)> {
    let mut low = f64::INFINITY;
    let mut high = f64::NEG_INFINITY;
    for index in 0..3 {
        let a = corners[index];
        let b = corners[(index + 1) % 3];
        let (top, bottom) = if a[1] <= b[1] { (a, b) } else { (b, a) };
        if centre < top[1] || centre > bottom[1] {
            continue;
        }
        let height = bottom[1] - top[1];
        let x = if height > 0.0 { top[0] + (centre - top[1]) / height * (bottom[0] - top[0]) } else { top[0].min(bottom[0]) };
        let far = if height > 0.0 { x } else { top[0].max(bottom[0]) };
        low = low.min(x.min(far));
        high = high.max(x.max(far));
    }
    if low <= high {
        Some((low, high))
    } else {
        None
    }
}

fn filled(corners: &[[f64; 2]; 3], rows: usize, columns: usize, mask: &mut [i32]) {
    let top = corners.iter().map(|c| c[1]).fold(f64::INFINITY, f64::min);
    let bottom = corners.iter().map(|c| c[1]).fold(f64::NEG_INFINITY, f64::max);
    let first = (top - 0.5).ceil().max(0.0);
    let last = (bottom - 0.5).floor().min(rows as f64 - 1.0);
    if matches!(first.partial_cmp(&last), None | Some(std::cmp::Ordering::Greater)) {
        return;
    }
    for row in first as usize..=last as usize {
        if let Some((low, high)) = row_span(corners, row as f64 + 0.5) {
            let start = (low - 0.5).ceil().max(0.0);
            let end = (high - 0.5).floor().min(columns as f64 - 1.0);
            if start <= end {
                let offset = row * columns;
                for cell in &mut mask[offset + start as usize..=offset + end as usize] {
                    *cell = 1;
                }
            }
        }
    }
}

pub fn fill_triangles(rows: usize, columns: usize, corners: &[f64], mask: &mut [i32]) -> KernelResult<()> {
    check(rows > 0 && columns > 0, || "the grid needs at least one row and one column".to_string())?;
    check(mask.len() == rows * columns, || format!("mask holds {} values for a {}x{} grid", mask.len(), rows, columns))?;
    check(corners.len() % 6 == 0, || format!("corners hold {} values, not six per triangle", corners.len()))?;
    for triangle in corners.chunks_exact(6) {
        if triangle.iter().any(|value| !value.is_finite()) {
            continue;
        }
        let points = [[triangle[0], triangle[1]], [triangle[2], triangle[3]], [triangle[4], triangle[5]]];
        filled(&points, rows, columns, mask);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_square_of_two_triangles_fills_exactly_the_pixels_whose_centres_it_covers() {
        let mut mask = vec![0; 6 * 6];
        let square = [1.0, 1.0, 5.0, 1.0, 5.0, 4.0, 1.0, 1.0, 5.0, 4.0, 1.0, 4.0];
        fill_triangles(6, 6, &square, &mut mask).unwrap();
        let covered: i32 = mask.iter().sum();
        assert_eq!(covered, 4 * 3);
        assert_eq!(mask[6 + 1], 1);
        assert_eq!(mask[0], 0);
        assert_eq!(mask[4 * 6 + 1], 0);
    }

    #[test]
    fn a_triangle_off_the_grid_leaves_it_empty_and_a_bad_buffer_is_refused() {
        let mut mask = vec![0; 4 * 4];
        fill_triangles(4, 4, &[-9.0, -9.0, -5.0, -9.0, -5.0, -5.0], &mut mask).unwrap();
        assert_eq!(mask.iter().sum::<i32>(), 0);
        assert!(fill_triangles(4, 4, &[1.0, 2.0], &mut mask).is_err());
    }
}
