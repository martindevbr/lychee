// The report of csv.lych in Go: totals of a file made by csv_file.py.
package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
)

type sum struct {
	rows, quantity int
	total          float64
}

func main() {
	f, err := os.Open(os.Args[1])
	if err != nil {
		panic(err)
	}
	r := csv.NewReader(bufio.NewReaderSize(f, 65536))
	r.ReuseRecord = len(os.Args) > 2
	r.Read()
	cities := map[string]*sum{}
	months := map[string]float64{}
	for {
		x, err := r.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			panic(err)
		}
		q, _ := strconv.Atoi(x[5])
		p, _ := strconv.ParseFloat(x[6], 64)
		v := p * float64(q)
		s := cities[x[3]]
		if s == nil {
			s = &sum{}
			cities[x[3]] = s
		}
		s.rows++
		s.quantity += q
		s.total += v
		months[x[1][:7]] += v
	}
	names := []string{}
	for k := range cities {
		names = append(names, k)
	}
	sort.Strings(names)
	for _, k := range names {
		fmt.Println(k, cities[k].rows, cities[k].quantity, strconv.FormatFloat(cities[k].total, 'f', 2, 64))
	}
	names = names[:0]
	for k := range months {
		names = append(names, k)
	}
	sort.Strings(names)
	for _, k := range names {
		fmt.Println(k, strconv.FormatFloat(months[k], 'f', 2, 64))
	}
}
