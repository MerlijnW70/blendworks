pub type D3 = [f64; 3];

pub fn sub(a: D3, b: D3) -> D3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

pub fn add(a: D3, b: D3) -> D3 {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}

pub fn scale(a: D3, f: f64) -> D3 {
    [a[0] * f, a[1] * f, a[2] * f]
}

pub fn dot(a: D3, b: D3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

pub fn cross(a: D3, b: D3) -> D3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn distance_squared(a: D3, b: D3) -> f64 {
    let gap = sub(a, b);
    dot(gap, gap)
}

pub fn closest_on_triangle(p: D3, a: D3, b: D3, c: D3) -> D3 {
    let ab = sub(b, a);
    let ac = sub(c, a);
    let ap = sub(p, a);
    let d1 = dot(ab, ap);
    let d2 = dot(ac, ap);
    if d1 <= 0.0 && d2 <= 0.0 {
        return a;
    }
    let bp = sub(p, b);
    let d3 = dot(ab, bp);
    let d4 = dot(ac, bp);
    if d3 >= 0.0 && d4 <= d3 {
        return b;
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 {
        return add(a, scale(ab, d1 / (d1 - d3)));
    }
    let cp = sub(p, c);
    let d5 = dot(ab, cp);
    let d6 = dot(ac, cp);
    if d6 >= 0.0 && d5 <= d6 {
        return c;
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 {
        return add(a, scale(ac, d2 / (d2 - d6)));
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0.0 && (d4 - d3) >= 0.0 && (d5 - d6) >= 0.0 {
        let along = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return add(b, scale(sub(c, b), along));
    }
    let total = va + vb + vc;
    if total.abs() < f64::MIN_POSITIVE {
        return a;
    }
    add(a, add(scale(ab, vb / total), scale(ac, vc / total)))
}

fn clamp01(value: f64) -> f64 {
    value.max(0.0).min(1.0)
}

pub fn segment_segment_squared(p1: D3, q1: D3, p2: D3, q2: D3) -> f64 {
    let d1 = sub(q1, p1);
    let d2 = sub(q2, p2);
    let r = sub(p1, p2);
    let a = dot(d1, d1);
    let e = dot(d2, d2);
    let f = dot(d2, r);
    let tiny = 1e-30;
    let (s, t);
    if a <= tiny && e <= tiny {
        return dot(r, r);
    }
    if a <= tiny {
        s = 0.0;
        t = clamp01(f / e);
    } else {
        let c = dot(d1, r);
        if e <= tiny {
            t = 0.0;
            s = clamp01(-c / a);
        } else {
            let b = dot(d1, d2);
            let denominator = a * e - b * b;
            let first = if denominator > tiny { clamp01((b * f - c * e) / denominator) } else { 0.0 };
            let second = (b * first + f) / e;
            if second < 0.0 {
                t = 0.0;
                s = clamp01(-c / a);
            } else if second > 1.0 {
                t = 1.0;
                s = clamp01((b - c) / a);
            } else {
                t = second;
                s = first;
            }
        }
    }
    distance_squared(add(p1, scale(d1, s)), add(p2, scale(d2, t)))
}

pub fn segment_pierces(p: D3, q: D3, a: D3, b: D3, c: D3) -> bool {
    let direction = sub(q, p);
    let ab = sub(b, a);
    let ac = sub(c, a);
    let normal = cross(ab, ac);
    let denominator = dot(direction, normal);
    if denominator.abs() <= 1e-300 {
        return false;
    }
    let t = dot(sub(a, p), normal) / denominator;
    if !(0.0..=1.0).contains(&t) {
        return false;
    }
    let hit = add(p, scale(direction, t));
    let u = dot(cross(sub(b, a), sub(hit, a)), normal);
    let v = dot(cross(sub(c, b), sub(hit, b)), normal);
    let w = dot(cross(sub(a, c), sub(hit, c)), normal);
    u >= 0.0 && v >= 0.0 && w >= 0.0
}

pub fn triangle_distance(first: &[D3; 3], second: &[D3; 3]) -> f64 {
    for index in 0..3 {
        let (p, q) = (first[index], first[(index + 1) % 3]);
        if segment_pierces(p, q, second[0], second[1], second[2]) {
            return 0.0;
        }
        let (p, q) = (second[index], second[(index + 1) % 3]);
        if segment_pierces(p, q, first[0], first[1], first[2]) {
            return 0.0;
        }
    }
    let mut best = f64::INFINITY;
    for index in 0..3 {
        best = best.min(distance_squared(first[index], closest_on_triangle(first[index], second[0], second[1], second[2])));
        best = best.min(distance_squared(second[index], closest_on_triangle(second[index], first[0], first[1], first[2])));
        for other in 0..3 {
            best = best.min(segment_segment_squared(first[index], first[(index + 1) % 3], second[other], second[(other + 1) % 3]));
        }
    }
    best.sqrt()
}
