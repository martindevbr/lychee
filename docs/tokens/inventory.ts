import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert";

const LIMIT = 3;

interface Item {
  name: string;
  qty: number;
}

function total(items: Item[]): number {
  return items.reduce((sum, it) => sum + it.qty, 0);
}

function findItem(items: Item[], name: string): Item | undefined {
  return items.find((it) => it.name === name);
}

function parseItem(line: string): Item {
  const parts = line.split("=");
  if (parts.length !== 2) {
    throw new Error(`bad line: ${line}`);
  }
  const qty = Number.parseInt(parts[1].trim(), 10);
  if (Number.isNaN(qty)) {
    throw new Error(`not a number: ${parts[1]}`);
  }
  return { name: parts[0].trim(), qty };
}

function main(): void {
  let data = "nuts=4\nbolts=9";
  try {
    data = readFileSync("stock.txt", "utf8");
  } catch {}
  const items: Item[] = [];
  for (const line of data.split("\n")) {
    try {
      items.push(parseItem(line));
    } catch (e) {
      console.log(`skipped: ${(e as Error).message}`);
      continue;
    }
  }
  const b = findItem(items, "bolts");
  if (b !== undefined) {
    console.log(`bolts: ${b.qty}`);
  }
  console.log(`total=${total(items)} over_limit=${total(items) > LIMIT}`);
}

test("total", () => {
  assert.strictEqual(total([{ name: "a", qty: 2 }, { name: "b", qty: 3 }]), 5);
  assert.strictEqual(parseItem("x = 7").qty, 7);
});

main();
