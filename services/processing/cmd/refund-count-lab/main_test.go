//go:build linux && amd64 && cgo

package main

import "testing"

func TestRefunds(t *testing.T) {
	a := []uint64{0, 100, 0, 250}
	for _, tc := range []struct {
		name  string
		input []uint64
		want  uint64
	}{
		{"normal", a, 2}, {"prefix", a[:2], 1}, {"empty", nil, 0},
		{"zeros", []uint64{0, 0}, 0}, {"one", []uint64{1}, 1},
		{"unsigned", []uint64{1 << 63, ^uint64(0)}, 2},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := refunds(tc.input); got != tc.want {
				t.Fatalf("got %d, want %d", got, tc.want)
			}
		})
	}
}
