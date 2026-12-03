use crate::error::{check, KernelResult};

const FAR: f64 = 1e20;

fn checked(rows: usize, columns: usize, lengths: &[(&str, usize)]) -> KernelResult<()> {
    check(rows > 0 && columns > 0, || "the grid needs at least one row and one column".to_string())?;
    for (name, length) in lengths {
        check(*length == rows * columns, || format!("{} holds {} values for a {}x{} grid", name, length, rows, columns))?;
    }
    Ok(())
}

pub fn label_regions(rows: usize, columns: usize, mask: &[i32], diagonal: bool, labels: &mut [i32]) -> KernelResult<i64> {
    checked(rows, columns, &[("mask", mask.len()), ("labels", labels.len())])?;
    let steps: &[(i64, i64)] = if diagonal {
        &[(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    } else {
        &[(-1, 0), (0, -1), (0, 1), (1, 0)]
    };
    labels.iter_mut().for_each(|label| *label = 0);
    let mut count = 0i32;
    let mut stack = Vec::new();
    for start in 0..mask.len() {
        if mask[start] == 0 || labels[start] != 0 {
            continue;
        }
        count += 1;
        labels[start] = count;
        stack.push(start);
        while let Some(node) = stack.pop() {
            let (row, column) = ((node / columns) as i64, (node % columns) as i64);
            for (dr, dc) in steps {
                let (r, c) = (row + dr, column + dc);
                if r < 0 || c < 0 || r >= rows as i64 || c >= columns as i64 {
                    continue;
                }
                let other = r as usize * columns + c as usize;
                if mask[other] != 0 && labels[other] == 0 {
                    labels[other] = count;
                    stack.push(other);
                }
            }
        }
    }
    Ok(i64::from(count))
}

fn lower_envelope(values: &[f64], out: &mut [f64], hull: &mut Vec<usize>, starts: &mut Vec<f64>) {
    hull.clear();
    starts.clear();
    for (index, value) in values.iter().enumerate() {
        if *value >= FAR {
            continue;
        }
        let at = index as f64;
        loop {
            match hull.last() {
                None => {
                    hull.push(index);
                    starts.push(f64::NEG_INFINITY);
                    break;
                }
                Some(&last) => {
                    let other = last as f64;
                    let crossing = ((value + at * at) - (values[last] + other * other)) / (2.0 * at - 2.0 * other);
                    if crossing <= *starts.last().expect("the hull and its starts grow together") {
                        hull.pop();
                        starts.pop();
                    } else {
                        hull.push(index);
                        starts.push(crossing);
                        break;
                    }
                }
            }
        }
    }
    if hull.is_empty() {
        out.iter_mut().for_each(|value| *value = FAR);
        return;
    }
    let mut piece = 0;
    for (index, value) in out.iter_mut().enumerate() {
        let at = index as f64;
        while piece + 1 < hull.len() && starts[piece + 1] < at {
            piece += 1;
        }
        let source = hull[piece] as f64;
        *value = (at - source) * (at - source) + values[hull[piece]];
    }
}

pub fn distance_field(rows: usize, columns: usize, mask: &[i32], out: &mut [f64]) -> KernelResult<()> {
    checked(rows, columns, &[("mask", mask.len()), ("out", out.len())])?;
    let mut hull = Vec::new();
    let mut starts = Vec::new();
    let mut column_values = vec![0.0; rows];
    let mut column_out = vec![0.0; rows];
    let mut squared = vec![0.0; rows * columns];
    for column in 0..columns {
        for row in 0..rows {
            column_values[row] = if mask[row * columns + column] == 0 { 0.0 } else { FAR };
        }
        lower_envelope(&column_values, &mut column_out, &mut hull, &mut starts);
        for row in 0..rows {
            squared[row * columns + column] = column_out[row];
        }
    }
    let mut row_out = vec![0.0; columns];
    for row in 0..rows {
        lower_envelope(&squared[row * columns..(row + 1) * columns], &mut row_out, &mut hull, &mut starts);
        for column in 0..columns {
            out[row * columns + column] = if row_out[column] >= FAR { FAR.sqrt() } else { row_out[column].sqrt() };
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{distance_field, label_regions};

    #[test]
    fn diagonal_touch_joins_only_with_diagonals() {
        let mask = vec![1, 0, 0, 1];
        let mut labels = vec![0; 4];
        assert_eq!(label_regions(2, 2, &mask, false, &mut labels).unwrap(), 2);
        assert_eq!(label_regions(2, 2, &mask, true, &mut labels).unwrap(), 1);
    }

    #[test]
    fn distance_inside_a_bar_grows_to_its_middle() {
        let (rows, columns) = (7, 3);
        let mask: Vec<i32> = (0..rows * columns).map(|node| i32::from(node / columns > 0 && node / columns < rows - 1)).collect();
        let mut out = vec![0.0; rows * columns];
        distance_field(rows, columns, &mask, &mut out).unwrap();
        let middle: Vec<f64> = (0..rows).map(|row| out[row * columns + 1]).collect();
        assert_eq!(middle, vec![0.0, 1.0, 2.0, 3.0, 2.0, 1.0, 0.0]);
    }

    #[test]
    fn distance_is_euclidean_across_a_corner() {
        let mut mask = vec![1; 25];
        mask[0] = 0;
        let mut out = vec![0.0; 25];
        distance_field(5, 5, &mask, &mut out).unwrap();
        assert!((out[4 * 5 + 3] - 5.0).abs() < 1e-12);
    }
}
