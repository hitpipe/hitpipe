package main

import (
	"encoding/json"
	"math/bits"
	"os"
	"runtime"
	"testing"
	"time"
	"unsafe"

	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input"
	"github.com/hitpipe/hitpipe/services/processing/internal/domain/eligibility"
)

// The batch contract is defined only for known synthetic amounts.
func rowsCount(rows []eligibility.Facts) int {
	n := 0
	for i := range rows {
		if *rows[i].AmountRefunded != 0 {
			n++
		}
	}
	return n
}
func project(rows []eligibility.Facts) []*int64 {
	c := make([]*int64, len(rows))
	for i := range rows {
		c[i] = rows[i].AmountRefunded
	}
	return c
}
func columnCount(col []*int64) int {
	n := 0
	for _, p := range col {
		if *p != 0 {
			n++
		}
	}
	return n
}
func pack(col []*int64) []uint64 {
	b := make([]uint64, (len(col)+63)/64)
	for i, p := range col {
		if *p != 0 {
			b[i/64] |= 1 << uint(i%64)
		}
	}
	return b
}

//go:noinline
func packedCount(b []uint64) int {
	n := 0
	for _, v := range b {
		n += bits.OnesCount64(v)
	}
	return n
}

func checkBatch(t *testing.T, rows []eligibility.Facts, want int) {
	c := project(rows)
	b := pack(c)
	for i, r := range rows {
		if r.AmountRefunded != c[i] || (b[i/64]&(1<<uint(i%64)) != 0) != (*r.AmountRefunded != 0) {
			t.Fatalf("mismatch at %d", i)
		}
	}
	if rowsCount(rows) != want || columnCount(c) != want || packedCount(b) != want {
		t.Fatal("wrong total")
	}
}

func TestRefundLayouts(t *testing.T) {
	for _, n := range []int{0, 1, 63, 64, 65, 127, 128, 129} {
		for _, step := range []int{0, 1, 3} {
			a := make([]eligibility.Facts, n)
			want := 0
			for i := range a {
				x := int64(0)
				if step > 0 && i%step == 0 {
					x = 9007199254740991
					want++
				}
				a[i].AmountRefunded = &x
			}
			checkBatch(t, a, want)
		}
	}
}

type sample struct {
	Name            string
	N, Round, Loops int
	NS              int64
	Result          int
}
type trial struct {
	name  string
	loops int
	run   func() int
	want  int
}

func series(t *testing.T, n int, tests []trial) {
	for r := -3; r < 11; r++ {
		for i := range tests {
			x := tests[(i+r+3)%len(tests)]
			runtime.GC()
			start := time.Now()
			got := 0
			for j := 0; j < x.loops; j++ {
				got = x.run()
				if got != x.want {
					t.Fatalf("%s got %d want %d", x.name, got, x.want)
				}
			}
			elapsed := time.Since(start)
			if err := json.NewEncoder(os.Stdout).Encode(sample{x.name, n, r, x.loops, elapsed.Nanoseconds(), got}); err != nil {
				t.Fatal(err)
			}
		}
	}
}

func TestBatchSeries(t *testing.T) {
	if os.Getenv("PZ07") != "1" {
		t.Skip("opt-in performance series")
	}
	var src [2]eligibility.Facts
	for i, name := range []string{"valid", "refunded"} {
		s, err := input.Read("../../testdata/" + name + ".json")
		if err != nil || s.Facts.AmountRefunded == nil || *s.Facts.AmountRefunded != int64(i) {
			t.Fatal("fixture contract", err)
		}
		src[i] = s.Facts
	}
	for _, n := range []int{262147, 4099} {
		rows := make([]eligibility.Facts, n)
		want := 0
		var state uint32 = 42
		for i := range rows {
			state = 1664525*state + 1013904223
			idx := state >> 31
			rows[i] = src[idx]
			want += int(idx)
		}
		checkBatch(t, rows, want)
		col := project(rows)
		words := pack(col)
		t.Logf("N=%d equal=true count=%d rows_B=%d column_B=%d packed_B=%d", n, want, uintptr(n)*unsafe.Sizeof(rows[0]), uintptr(n)*unsafe.Sizeof(col[0]), len(words)*8)
		loops := 1 + 1048576/n
		series(t, n, []trial{
			{"rows", loops, func() int { return rowsCount(rows) }, want},
			{"project", loops, func() int { v := project(rows); runtime.KeepAlive(v); return len(v) }, n},
			{"column", loops, func() int { return columnCount(col) }, want},
			{"project_scan", loops, func() int { return columnCount(project(rows)) }, want},
			{"pack", loops, func() int { v := pack(col); runtime.KeepAlive(v); return len(v) }, len(words)},
			{"bits", loops * 256, func() int { return packedCount(words) }, want},
			{"pack_scan", loops, func() int { return packedCount(pack(col)) }, want},
		})
		runtime.KeepAlive(rows)
	}
}
