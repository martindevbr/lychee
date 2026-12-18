package main

import (
	"fmt"
	"html"
	"net/http"
	"sync/atomic"
)

func main() {
	var hits atomic.Int64
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		switch r.URL.Path {
		case "/":
			name := r.URL.Query().Get("name")
			if name == "" {
				name = "world"
			}
			w.Header().Set("Content-Type", "text/html")
			fmt.Fprintf(w, "<h1>Hello, %s!</h1>", html.EscapeString(name))
		case "/api/hits":
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprintf(w, "{\"hits\":%d}", hits.Load())
		default:
			http.Error(w, "not found", http.StatusNotFound)
		}
	})
	if err := http.ListenAndServe(":8080", nil); err != nil {
		panic(err)
	}
}
