interface Order {
  name: string;
  city: string;
  amount: number;
}

function parse(line: string): Order {
  const p = line.split(",");
  if (p.length !== 3) {
    throw new Error(`bad line: ${line}`);
  }
  const amount = Number.parseInt(p[2], 10);
  if (Number.isNaN(amount)) {
    throw new Error(`not a number: ${p[2]}`);
  }
  return { name: p[0], city: p[1], amount };
}

function main(): void {
  const text = "ann,paris,120\nbob,rome,80\ncid,paris,30\ndan,oslo,200\nbad line";
  const orders: Order[] = [];
  for (const line of text.split("\n")) {
    try {
      orders.push(parse(line));
    } catch {
      continue;
    }
  }
  const byCity = new Map<string, number>();
  for (const o of orders) {
    byCity.set(o.city, (byCity.get(o.city) ?? 0) + o.amount);
  }
  const cities = [...byCity.keys()].sort((a, b) => byCity.get(b)! - byCity.get(a)!);
  orders.sort((a, b) => b.amount - a.amount);
  const top = orders.slice(0, 3).map((o) => o.name);
  const big = orders.filter((o) => o.amount > 100).length;
  const avg = Math.floor(orders.reduce((s, o) => s + o.amount, 0) / orders.length);
  console.log(cities, top, big, avg);
}

main();
