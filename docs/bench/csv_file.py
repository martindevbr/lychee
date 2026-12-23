"""Writes the file that csv.lych and csv.go read: python docs/bench/csv_file.py sales.csv [megabytes]"""
import random
import sys

r = random.Random(1)
names = ["Ana Lima", "Bolt & Sons", "Café Müller", "Northwind", "Zoë"]
cities = ["Lisbon", "Porto Alegre", "São Paulo", "Berlin", "Osaka", "Austin", "Leeds"]
size = int(sys.argv[2]) * 1000000 if len(sys.argv) > 2 else 100000000
with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
    n = f.write("id,date,customer,city,product,quantity,price,note\n")
    i = 0
    while n < size:
        i += 1
        note = r.choice(["", "", "", '"fragile, handle with care"', "urgent"])
        n += f.write("%d,2026-%02d-%02d,%s%d,%s,p%d,%d,%d.%02d,%s\n" % (i, r.randrange(1, 13), r.randrange(1, 29), r.choice(names), r.randrange(500), r.choice(cities), r.randrange(300), r.randrange(1, 20), r.randrange(1, 900), r.randrange(100), note))
