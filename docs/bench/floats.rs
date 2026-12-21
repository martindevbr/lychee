// The same work as floats.lych. Build: rustc -C opt-level=3 floats.rs

struct Body {
    x: f64,
    y: f64,
    z: f64,
    vx: f64,
    vy: f64,
    vz: f64,
    m: f64,
}

fn energy(bs: &[Body]) -> f64 {
    let mut e = 0.0;
    for (i, b) in bs.iter().enumerate() {
        e += 0.5 * b.m * (b.vx * b.vx + b.vy * b.vy + b.vz * b.vz);
        for c in &bs[i + 1..] {
            let (dx, dy, dz) = (b.x - c.x, b.y - c.y, b.z - c.z);
            e -= b.m * c.m / (dx * dx + dy * dy + dz * dz).sqrt();
        }
    }
    e
}

fn step(bs: &mut [Body], dt: f64) {
    for i in 0..bs.len() {
        let (left, right) = bs.split_at_mut(i + 1);
        let b = &mut left[i];
        for c in right {
            let (dx, dy, dz) = (b.x - c.x, b.y - c.y, b.z - c.z);
            let d2 = dx * dx + dy * dy + dz * dz;
            let mag = dt / (d2 * d2.sqrt());
            b.vx -= dx * c.m * mag;
            b.vy -= dy * c.m * mag;
            b.vz -= dz * c.m * mag;
            c.vx += dx * b.m * mag;
            c.vy += dy * b.m * mag;
            c.vz += dz * b.m * mag;
        }
    }
    for b in bs {
        b.x += dt * b.vx;
        b.y += dt * b.vy;
        b.z += dt * b.vz;
    }
}

fn mandel(n: i64) -> i64 {
    let mut inside = 0;
    for py in 0..n {
        for px in 0..n {
            let cr = 3.0 * px as f64 / n as f64 - 2.0;
            let ci = 2.0 * py as f64 / n as f64 - 1.0;
            let (mut zr, mut zi, mut k) = (0.0f64, 0.0f64, 0);
            while k < 100 && zr * zr + zi * zi <= 4.0 {
                let t = zr * zr - zi * zi + cr;
                zi = 2.0 * zr * zi + ci;
                zr = t;
                k += 1;
            }
            if k == 100 {
                inside += 1;
            }
        }
    }
    inside
}

fn matmul(a: &[f64], b: &[f64], c: &mut [f64], n: usize) {
    for i in 0..n {
        for j in 0..n {
            let mut s = 0.0;
            for k in 0..n {
                s += a[i * n + k] * b[k * n + j];
            }
            c[i * n + j] = s;
        }
    }
}

fn body(x: f64, y: f64, z: f64, vx: f64, vy: f64, vz: f64, m: f64) -> Body {
    Body { x, y, z, vx, vy, vz, m }
}

fn main() {
    let mut bs = vec![
        body(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 39.47),
        body(4.84, -1.16, -0.10, 0.606, 2.81, -0.02, 0.037),
        body(8.34, 4.12, -0.4, -1.01, 1.82, 0.008, 0.011),
        body(12.89, -15.11, -0.22, 1.08, 0.86, -0.01, 0.0017),
        body(15.37, -25.9, 0.179, 0.979, 0.594, -0.034, 0.002),
    ];
    for _ in 0..500000 {
        step(&mut bs, 0.01);
    }
    println!("{}", energy(&bs));
    println!("{}", mandel(700));
    let n = 300;
    let (a, b, mut c) = (vec![1.5; n * n], vec![2.5; n * n], vec![0.0; n * n]);
    for _ in 0..5 {
        matmul(&a, &b, &mut c, n);
    }
    println!("{}", c[77]);
}
