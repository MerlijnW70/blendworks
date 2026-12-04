use crate::error::{KernelError, KernelResult};

const TOP: usize = 0;
const RIGHT: usize = 1;
const BOTTOM: usize = 2;
const LEFT: usize = 3;

pub struct Field<'a> {
    pub rows: usize,
    pub columns: usize,
    pub values: &'a [f64],
}

impl<'a> Field<'a> {
    pub fn new(rows: usize, columns: usize, values: &'a [f64]) -> KernelResult<Self> {
        if rows == 0 || columns == 0 || values.len() != rows * columns {
            return Err(KernelError::invalid(format!("the field holds {} values, not {} x {}", values.len(), rows, columns)));
        }
        Ok(Field { rows, columns, values })
    }

    pub fn at(&self, row: i64, column: i64) -> f64 {
        if row < 0 || column < 0 || row as usize >= self.rows || column as usize >= self.columns {
            return 0.0;
        }
        self.values[row as usize * self.columns + column as usize]
    }
}

struct Cell {
    row: i64,
    column: i64,
}

impl Cell {
    fn corners(&self, field: &Field) -> [f64; 4] {
        [field.at(self.row, self.column), field.at(self.row, self.column + 1), field.at(self.row + 1, self.column + 1), field.at(self.row + 1, self.column)]
    }

    fn across(&self, edge: usize) -> Cell {
        match edge {
            TOP => Cell { row: self.row - 1, column: self.column },
            RIGHT => Cell { row: self.row, column: self.column + 1 },
            BOTTOM => Cell { row: self.row + 1, column: self.column },
            _ => Cell { row: self.row, column: self.column - 1 },
        }
    }
}

fn opposite(edge: usize) -> usize {
    (edge + 2) % 4
}

fn segments(corners: &[f64; 4], level: f64) -> Vec<(usize, usize)> {
    let inside = |index: usize| corners[index] > level;
    let case = (inside(0) as usize) << 3 | (inside(1) as usize) << 2 | (inside(2) as usize) << 1 | inside(3) as usize;
    let centre_inside = corners.iter().sum::<f64>() / 4.0 > level;
    match case {
        1 | 14 => vec![(LEFT, BOTTOM)],
        2 | 13 => vec![(BOTTOM, RIGHT)],
        3 | 12 => vec![(LEFT, RIGHT)],
        4 | 11 => vec![(TOP, RIGHT)],
        6 | 9 => vec![(TOP, BOTTOM)],
        7 | 8 => vec![(LEFT, TOP)],
        5 if centre_inside => vec![(LEFT, TOP), (BOTTOM, RIGHT)],
        5 => vec![(TOP, RIGHT), (LEFT, BOTTOM)],
        10 if centre_inside => vec![(TOP, RIGHT), (LEFT, BOTTOM)],
        10 => vec![(LEFT, TOP), (BOTTOM, RIGHT)],
        _ => Vec::new(),
    }
}

fn exit_of(corners: &[f64; 4], level: f64, entry: usize) -> Option<usize> {
    segments(corners, level).into_iter().find_map(|(a, b)| if a == entry { Some(b) } else if b == entry { Some(a) } else { None })
}

fn crossing(cell: &Cell, corners: &[f64; 4], level: f64, edge: usize) -> (f64, f64) {
    let (from, to) = match edge {
        TOP => (0, 1),
        RIGHT => (1, 2),
        BOTTOM => (3, 2),
        _ => (0, 3),
    };
    let span = corners[to] - corners[from];
    let share = if span.abs() > f64::EPSILON { ((level - corners[from]) / span).clamp(0.0, 1.0) } else { 0.5 };
    let (x, y) = (cell.column as f64 + 0.5, cell.row as f64 + 0.5);
    match edge {
        TOP => (x + share, y),
        RIGHT => (x + 1.0, y + share),
        BOTTOM => (x + share, y + 1.0),
        _ => (x, y + share),
    }
}

pub fn iso_outline(field: &Field, level: f64, start_row: usize, start_column: usize) -> KernelResult<Vec<(f64, f64)>> {
    if start_row >= field.rows || start_column >= field.columns || field.at(start_row as i64, start_column as i64) <= level
        || field.at(start_row as i64 - 1, start_column as i64) > level {
        return Err(KernelError::invalid(format!("the start pixel ({}, {}) must be inside with its upper neighbour outside", start_row, start_column)));
    }
    let first = Cell { row: start_row as i64 - 1, column: start_column as i64 };
    let most = 4 * (field.rows + 2) * (field.columns + 2);
    let mut cell = Cell { row: first.row, column: first.column };
    let mut entry = LEFT;
    let mut points = Vec::new();
    loop {
        let corners = cell.corners(field);
        let exit = exit_of(&corners, level, entry).ok_or_else(|| KernelError::invalid("the outline left the level set".to_string()))?;
        points.push(crossing(&cell, &corners, level, exit));
        cell = cell.across(exit);
        entry = opposite(exit);
        if (cell.row == first.row && cell.column == first.column && entry == LEFT) || points.len() > most {
            break;
        }
    }
    if points.len() > most {
        return Err(KernelError::invalid("the outline did not close".to_string()));
    }
    Ok(points)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn disc(size: usize, radius: f64) -> Vec<f64> {
        let centre = size as f64 / 2.0;
        (0..size * size).map(|index| {
            let (row, column) = ((index / size) as f64 + 0.5, (index % size) as f64 + 0.5);
            (radius - ((row - centre).powi(2) + (column - centre).powi(2)).sqrt() + 0.5).clamp(0.0, 1.0)
        }).collect()
    }

    #[test]
    fn traces_a_soft_disc_at_its_radius() {
        let values = disc(64, 20.0);
        let field = Field::new(64, 64, &values).unwrap();
        let start = (0..64 * 64).find(|&index| values[index] > 0.5).unwrap();
        let points = iso_outline(&field, 0.5, start / 64, start % 64).unwrap();
        assert!(points.len() > 100);
        for (x, y) in points {
            let distance = ((x - 32.0).powi(2) + (y - 32.0).powi(2)).sqrt();
            assert!((distance - 20.0).abs() < 0.1, "{} off the radius", distance);
        }
    }

    #[test]
    fn closes_around_a_shape_on_the_frame() {
        let values = vec![1.0; 9];
        let field = Field::new(3, 3, &values).unwrap();
        let points = iso_outline(&field, 0.5, 0, 0).unwrap();
        assert_eq!(points.len(), 12);
        assert!(points.iter().all(|&(x, y)| (-0.01..=3.01).contains(&x) && (-0.01..=3.01).contains(&y)));
    }

    #[test]
    fn refuses_a_start_that_is_not_on_the_top_edge() {
        let values = vec![1.0; 9];
        let field = Field::new(3, 3, &values).unwrap();
        assert!(iso_outline(&field, 0.5, 1, 1).is_err());
    }
}
