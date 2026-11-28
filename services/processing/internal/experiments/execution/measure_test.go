package execution

import (
	"fmt"
	"os"
	"runtime"
	"slices"
	"testing"

	"github.com/hitpipe/hitpipe/services/processing/internal/domain/eligibility"
)

func TestMeasureExecution(t *testing.T) {
	if os.Getenv("HIT167_MEASURE") != "1" {
		t.Skip("opt-in performance measurement")
	}
	const n = 1 << 20
	cases := scenarios(t)
	want, results := make([]eligibility.Result, n), make([]eligibility.Result, n)
	sequential(want, cases)
	verifyResults := func() {
		if !slices.Equal(results, want) {
			t.Fatal("measured output differs")
		}
	}
	fmt.Printf("environment,num_cpu=%d,gomaxprocs=%d\n", runtime.NumCPU(), runtime.GOMAXPROCS(0))
	fmt.Println("columns,series,variant,workers,warmup,round,items,bytes,elapsed_ns")
	workers := slices.Compact([]int{1, 2, 4, runtime.NumCPU()})
	cpu := []variant{{"sequential", 1, func() { sequential(results, cases) }, verifyResults}}
	for _, p := range workers {
		cpu = append(cpu, variant{"parallel", p, func() { batch(results, cases, p) }, verifyResults})
	}
	measure(t, "cpu", n, 0, cpu)

	paths, expected, byteCount := files(t, 512)
	fileOut := make([]fileResult, len(paths))
	verifyIO := func() { verifyFiles(t, fileOut, expected) }
	readFiles(paths, fileOut, 0)
	verifyIO()
	io := []variant{{"sequential", 1, func() { readFiles(paths, fileOut, 0) }, verifyIO}}
	for _, p := range workers {
		io = append(io, variant{"concurrent", p, func() { readFiles(paths, fileOut, p) }, verifyIO})
	}
	measure(t, "io", len(paths), byteCount, io)

	const p = 4
	wantCounts := summarizeSerial(want)
	for i := range 30 {
		for _, mode := range []struct {
			label string
			value summary
		}{{"mutex", summarizeMutex(want, p)}, {"local", summarizeLocal(want, p)}} {
			fmt.Printf("safe round=%d workers=%d mode=%s expected=%v actual=%v violation=%t\n", i+1, p, mode.label, wantCounts, mode.value, mode.value != wantCounts)
			if mode.value != wantCounts {
				t.Fatal("measured manifest: safe invariant failed")
			}
		}
	}
	var gotCounts summary
	verifyCounts := func() {
		if gotCounts != wantCounts {
			t.Fatalf("want %v, got %v", wantCounts, gotCounts)
		}
	}
	measure(t, "summary", n, 0, []variant{
		{"mutex", p, func() { gotCounts = summarizeMutex(want, p) }, verifyCounts},
		{"local", p, func() { gotCounts = summarizeLocal(want, p) }, verifyCounts},
	})

	measure(t, "projection", n, 0, []variant{
		{"copy", 1, func() { evaluateCopy(results, cases) }, verifyResults},
		{"borrow", 1, func() { sequential(results, cases) }, verifyResults},
	})
}
