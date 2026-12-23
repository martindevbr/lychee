// The loops of loops.lych, in ordinary Rust with indexes where those have indexes.
// rustc -C opt-level=3 loops.rs; with -C overflow-checks=on it has the rules of Lychee.
use std::hint::black_box;
use std::time::Instant;
#[inline(never)] fn sum_each(xs: &[i64]) -> i64 { let mut t = 0; for x in xs { t += *x; } t }
#[inline(never)] fn sum_index(xs: &[i64]) -> i64 { let mut t = 0; for i in 0..xs.len() { t += xs[i]; } t }
#[inline(never)] fn spread(xs: &[i64]) -> i64 {
    let (mut lo, mut hi) = (xs[0], xs[0]);
    for &x in xs { if x < lo { lo = x; } if x > hi { hi = x; } }
    hi - lo
}
#[inline(never)] fn count_above(xs: &[i64], limit: i64) -> i64 { let mut n = 0; for &x in xs { if x > limit { n += 1; } } n }
#[inline(never)] fn sieve(n: usize) -> i64 {
    let mut composite = vec![false; n + 1];
    let mut count = 0;
    for i in 2..n + 1 {
        if !composite[i] { count += 1; let mut j = i * i; while j <= n { composite[j] = true; j += i; } }
    }
    count
}
#[inline(never)] fn matmul(a: &[i64], b: &[i64], c: &mut [i64], n: usize) -> i64 {
    for i in 0..n { for j in 0..n {
        let mut t = 0;
        for k in 0..n { t += a[i * n + k] * b[k * n + j]; }
        c[i * n + j] = t;
    } }
    c[n + 1]
}
fn search(xs: &[i64], v: i64) -> i64 { let (mut lo, mut hi) = (0, xs.len()); while lo < hi { let mid = (lo + hi) / 2; if xs[mid] < v { lo = mid + 1; } else { hi = mid; } } lo as i64 }
#[inline(never)] fn search_all(xs: &[i64]) -> i64 { let mut t = 0; for v in 0..xs.len() as i64 { t += search(xs, v * 3); } t }
#[inline(never)] fn words_in(s: &[u8]) -> i64 {
    let (mut n, mut inside) = (0, false);
    for i in 0..s.len() { if s[i] == b' ' { inside = false; } else if !inside { inside = true; n += 1; } }
    n
}
#[inline(never)] fn grid_sum(g: &[Vec<i64>]) -> i64 { let mut t = 0; for i in 0..g.len() { for j in 0..g[i].len() { t += g[i][j]; } } t }
#[inline(never)] fn blur(g: &[Vec<i64>], out: &mut [Vec<i64>], w: usize, h: usize) -> i64 {
    for y in 1..h - 1 { for x in 1..w - 1 { out[y][x] = (g[y - 1][x] + g[y + 1][x] + g[y][x - 1] + g[y][x + 1]) / 4; } }
    out[1][1]
}
#[inline(never)] fn dot(a: &[f64], b: &[f64]) -> f64 { let mut t = 0.0; for i in 0..a.len() { t += a[i] * b[i]; } t }
#[inline(never)] fn add_into(a: &mut [i64], b: &[i64]) -> i64 { for i in 0..a.len().min(b.len()) { a[i] = a[i] + b[i]; } a[1] }
#[inline(never)] fn running(xs: &[i64], out: &mut [i64]) -> i64 { let mut t = 0; for (i, x) in xs.iter().enumerate() { t += x; out[i] = t; } t }
#[inline(never)] fn insertion(xs: &mut [i64]) -> i64 {
    for i in 1..xs.len() { let v = xs[i]; let mut j = i as i64 - 1; while j >= 0 && xs[j as usize] > v { xs[j as usize + 1] = xs[j as usize]; j -= 1; } xs[(j + 1) as usize] = v; }
    xs[0]
}
#[inline(never)] fn axpy(y: &mut [f64], a: f64, x: &[f64]) -> f64 { for i in 0..y.len() { y[i] += a * x[i]; } y[7] }
#[inline(never)] fn stencil(u: &[f64], v: &mut [f64], k: f64) -> f64 { for i in 1..u.len() - 1 { v[i] = u[i] + k * (u[i - 1] - 2.0 * u[i] + u[i + 1]); } v[7] }
#[inline(never)] fn lengths(x: &[f64], y: &[f64], out: &mut [f64]) -> f64 { for i in 0..x.len() { out[i] = (x[i] * x[i] + y[i] * y[i]).sqrt(); } out[7] }
#[inline(never)] fn matmul_rows(a: &[f64], b: &[f64], c: &mut [f64], n: usize) -> f64 {
    for i in 0..n * n { c[i] = 0.0; }
    for i in 0..n { for k in 0..n { let t = a[i * n + k]; for j in 0..n { c[i * n + j] += t * b[k * n + j]; } } }
    c[n + 1]
}
fn bench(name: &str, steps: usize, mut f: impl FnMut() -> i64) {
    let mut reps = 1u64;
    let mut keep = 0;
    loop { let t = Instant::now(); for _ in 0..reps { keep ^= std::hint::black_box(&mut f)(); } if t.elapsed().as_millis() >= 20 { break; } reps *= 2; }
    let mut best = f64::MAX;
    for _ in 0..9 { let t = Instant::now(); for _ in 0..reps { keep ^= std::hint::black_box(&mut f)(); } best = best.min(t.elapsed().as_secs_f64()); }
    std::hint::black_box(keep);
    println!("{} {:.3} {}", name, best * 1e9 / (reps as f64 * steps as f64), f());
}
fn main() {
    let (n, m) = (4000usize, 100usize);
    let xs: Vec<i64> = (0..n as i64).map(|i| i * 7919 % 1000).collect();
    let mut ys: Vec<i64> = (0..n as i64).map(|i| i % 3).collect();
    let up: Vec<i64> = (0..n as i64).map(|i| i * 3).collect();
    let fs: Vec<f64> = xs.iter().map(|x| *x as f64).collect();
    let a: Vec<i64> = (0..m * m).map(|k| (k / m + k % m) as i64).collect();
    let b: Vec<i64> = (0..m * m).map(|k| (k / m) as i64 - (k % m) as i64).collect();
    let mut c = vec![0i64; m * m];
    let g: Vec<Vec<i64>> = (0..m).map(|i| vec![i as i64; m]).collect();
    let mut out = vec![vec![0i64; m]; m];
    let text = "some words of a text ".repeat(200).into_bytes();
    bench("sum_each", n, || sum_each(black_box(&xs)));
    bench("sum_index", n, || sum_index(black_box(&xs)));
    bench("spread", n, || spread(black_box(&xs)));
    bench("count_above", n, || count_above(black_box(&xs), 500));
    bench("sieve", 100000, || sieve(black_box(100000)));
    bench("matmul", m * m * m, || matmul(black_box(&a), &b, &mut c, m));
    bench("search", n, || search_all(black_box(&up)));
    bench("words_in", text.len(), || words_in(black_box(&text)));
    bench("grid_sum", m * m, || grid_sum(black_box(&g)));
    bench("blur", m * m, || blur(black_box(&g), &mut out, m, m));
    bench("dot", n, || dot(black_box(&fs), &fs) as i64);
    bench("add_into", n, || add_into(&mut up.clone(), &ys));
    bench("running", n, || running(&xs, &mut ys));
    let mut gs: Vec<f64> = ys.iter().map(|x| *x as f64).collect();
    let mut hs = vec![0f64; n];
    let fa: Vec<f64> = a.iter().map(|x| *x as f64).collect();
    let fb: Vec<f64> = b.iter().map(|x| *x as f64).collect();
    let mut fc = vec![0f64; m * m];
    bench("axpy", n, || axpy(&mut gs, black_box(0.0), &fs) as i64);
    bench("stencil", n, || stencil(&fs, &mut hs, black_box(0.25)) as i64);
    bench("lengths", n, || lengths(&fs, &gs, &mut hs) as i64);
    bench("matmul_rows", m * m * m, || matmul_rows(&fa, &fb, &mut fc, m) as i64);
    bench("insertion", 400 * 100, || insertion(&mut xs[..400].to_vec()));
}
