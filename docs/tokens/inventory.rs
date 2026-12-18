use std::fs;

const LIMIT: i64 = 3;

struct Item {
    name: String,
    qty: i64,
}

fn total(items: &[Item]) -> i64 {
    items.iter().map(|it| it.qty).sum()
}

fn find_item<'a>(items: &'a [Item], name: &str) -> Option<&'a Item> {
    items.iter().find(|it| it.name == name)
}

fn parse_item(line: &str) -> Result<Item, String> {
    let parts: Vec<&str> = line.split('=').collect();
    if parts.len() != 2 {
        return Err(format!("bad line: {}", line));
    }
    let qty = parts[1].trim().parse::<i64>().map_err(|e| e.to_string())?;
    Ok(Item { name: parts[0].trim().to_string(), qty })
}

fn main() -> Result<(), String> {
    let data = fs::read_to_string("stock.txt").unwrap_or_else(|_| "nuts=4\nbolts=9".to_string());
    let mut items: Vec<Item> = Vec::new();
    for line in data.split('\n') {
        let it = match parse_item(line) {
            Ok(it) => it,
            Err(e) => {
                println!("skipped: {}", e);
                continue;
            }
        };
        items.push(it);
    }
    if let Some(b) = find_item(&items, "bolts") {
        println!("bolts: {}", b.qty);
    }
    println!("total={} over_limit={}", total(&items), total(&items) > LIMIT);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_total() {
        let items = vec![Item { name: "a".to_string(), qty: 2 }, Item { name: "b".to_string(), qty: 3 }];
        assert_eq!(total(&items), 5);
        assert_eq!(parse_item("x = 7").unwrap().qty, 7);
    }
}
