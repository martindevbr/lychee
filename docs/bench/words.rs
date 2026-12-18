use std::collections::HashMap;
fn main() {
    let words = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"];
    let mut counts: HashMap<String, i64> = HashMap::new();
    let mut total = 0usize;
    for i in 0..300000usize {
        let line = format!("{} {} {} {}", words[i % 8], words[(i * 7) % 8], i % 100, words[(i / 3) % 8]);
        for w in line.split(' ') {
            *counts.entry(w.to_string()).or_insert(0) += 1;
            total += w.to_uppercase().len();
        }
    }
    println!("{} {} {}", total, counts.len(), counts["alpha"]);
}
