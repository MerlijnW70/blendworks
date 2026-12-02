const LANES: usize = 8;
const BLOCK: usize = 128;

pub fn pairwise(values: &[f64]) -> f64 {
    let count = values.len();
    if count < LANES {
        let mut total = 0.0;
        for value in values {
            total += value;
        }
        return total;
    }
    if count <= BLOCK {
        let mut lanes = [0.0; LANES];
        lanes.copy_from_slice(&values[..LANES]);
        let whole = count - count % LANES;
        let mut index = LANES;
        while index < whole {
            for (lane, value) in lanes.iter_mut().zip(&values[index..index + LANES]) {
                *lane += value;
            }
            index += LANES;
        }
        let mut total = ((lanes[0] + lanes[1]) + (lanes[2] + lanes[3])) + ((lanes[4] + lanes[5]) + (lanes[6] + lanes[7]));
        for value in &values[whole..] {
            total += value;
        }
        return total;
    }
    let mut half = count / 2;
    half -= half % LANES;
    pairwise(&values[..half]) + pairwise(&values[half..])
}

pub fn product_sum(first: &[f64], second: &[f64], scratch: &mut Vec<f64>) -> f64 {
    scratch.clear();
    scratch.extend(first.iter().zip(second).map(|(a, b)| a * b));
    pairwise(scratch)
}

pub fn masked_product_sum(first: &[f64], second: &[f64], mask: &[f64], scratch: &mut Vec<f64>) -> f64 {
    scratch.clear();
    scratch.extend(first.iter().zip(second).enumerate().map(|(index, (a, b))| a * b * mask[index / 3]));
    pairwise(scratch)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn short_sums_add_in_order_and_long_ones_in_blocks() {
        assert_eq!(pairwise(&[]), 0.0);
        assert_eq!(pairwise(&[1.0, 2.0, 3.0]), 6.0);
        let values: Vec<f64> = (0..1000).map(|index| 1.0 / (index as f64 + 1.0)).collect();
        let total = pairwise(&values);
        let plain: f64 = values.iter().sum();
        assert!((total - plain).abs() < 1e-12);
    }
}
