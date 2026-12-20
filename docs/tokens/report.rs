use std::collections::HashMap;

struct Order {
    name: String,
    city: String,
    amount: i64,
}

fn parse(line: &str) -> Result<Order, String> {
    let p: Vec<&str> = line.split(',').collect();
    if p.len() != 3 {
        return Err(format!("bad line: {}", line));
    }
    let amount = p[2].parse::<i64>().map_err(|e| e.to_string())?;
    Ok(Order { name: p[0].to_string(), city: p[1].to_string(), amount })
}

fn main() {
    let text = "ann,paris,120\nbob,rome,80\ncid,paris,30\ndan,oslo,200\nbad line";
    let mut orders: Vec<Order> = text.split('\n').filter_map(|l| parse(l).ok()).collect();
    let mut by_city: HashMap<String, i64> = HashMap::new();
    let mut cities: Vec<String> = Vec::new();
    for o in &orders {
        if !by_city.contains_key(&o.city) {
            cities.push(o.city.clone());
        }
        *by_city.entry(o.city.clone()).or_insert(0) += o.amount;
    }
    cities.sort_by_key(|c| -by_city[c]);
    orders.sort_by_key(|o| -o.amount);
    let top: Vec<&str> = orders.iter().take(3).map(|o| o.name.as_str()).collect();
    let big = orders.iter().filter(|o| o.amount > 100).count();
    let avg = orders.iter().map(|o| o.amount).sum::<i64>() / orders.len() as i64;
    println!("{:?} {:?} {} {}", cities, top, big, avg);
}
