package execution

import (
	"fmt"
	"math"
	"os"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"testing"
	"time"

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
	resetResults := func() { clear(results) }
	verifyResults := func() error { return compareResults(results, want) }
	fmt.Printf("environment,num_cpu=%d,gomaxprocs=%d\n", runtime.NumCPU(), runtime.GOMAXPROCS(0))
	fmt.Println("columns,series,variant,workers,warmup,round,items,bytes,elapsed_ns")
	workers := workerCounts(runtime.NumCPU())
	cpu := []variant{{"sequential", 1, resetResults, func() { sequential(results, cases) }, verifyResults}}
	for _, p := range workers {
		cpu = append(cpu, variant{"parallel", p, resetResults, func() { batch(results, cases, p) }, verifyResults})
	}
	measure(t, "cpu", n, 0, cpu)

	paths, expected, byteCount := files(t, 512)
	fileOut := make([]fileResult, len(paths))
	resetIO := func() { clear(fileOut) }
	verifyIO := func() error { return compareFiles(fileOut, expected) }
	resetIO()
	readFiles(paths, fileOut, 0)
	if err := verifyIO(); err != nil {
		t.Fatal(err)
	}
	io := []variant{{"sequential", 1, resetIO, func() { readFiles(paths, fileOut, 0) }, verifyIO}}
	for _, p := range workers {
		io = append(io, variant{"concurrent", p, resetIO, func() { readFiles(paths, fileOut, p) }, verifyIO})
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
	resetCounts := func() { gotCounts = summary{} }
	verifyCounts := func() error {
		if gotCounts != wantCounts {
			return fmt.Errorf("want %v, got %v", wantCounts, gotCounts)
		}
		return nil
	}
	measure(t, "summary", n, 0, []variant{
		{"mutex", p, resetCounts, func() { gotCounts = summarizeMutex(want, p) }, verifyCounts},
		{"local", p, resetCounts, func() { gotCounts = summarizeLocal(want, p) }, verifyCounts},
	})

	measure(t, "projection", n, 0, []variant{
		{"copy", 1, resetResults, func() { evaluateCopy(results, cases) }, verifyResults},
		{"borrow", 1, resetResults, func() { sequential(results, cases) }, verifyResults},
	})
}

func workerCounts(logical int) []int {
	workers := []int{1, 2, 4, logical}
	slices.Sort(workers)
	return slices.Compact(workers)
}

func TestWorkerCounts(t *testing.T) {
	for _, cpus := range []int{1, 2, 4, 10} {
		t.Run(strconv.Itoa(cpus), func(t *testing.T) {
			want := []int{1, 2, 4}
			if cpus == 10 {
				want = append(want, 10)
			}
			if got := workerCounts(cpus); !slices.Equal(got, want) {
				t.Fatalf("logical CPUs=%d got=%v want=%v", cpus, got, want)
			}
		})
	}
	if value := os.Getenv("HIT167_EXPECT_CPU"); value != "" {
		want, err := strconv.Atoi(value)
		if err != nil || runtime.NumCPU() != want {
			t.Fatalf("visible logical CPUs=%d want=%q", runtime.NumCPU(), value)
		}
		t.Logf("visible logical CPUs=%d workers=%v", runtime.NumCPU(), workerCounts(runtime.NumCPU()))
	}
}

type variant struct {
	name    string
	workers int
	reset   func()
	run     func()
	verify  func() error
}

func (v variant) sample() (time.Duration, error) {
	v.reset()
	start := time.Now()
	v.run()
	elapsed := time.Since(start)
	return elapsed, v.verify()
}

func TestResetDetectsSkippedOutput(t *testing.T) {
	t.Run("evaluate", func(t *testing.T) {
		want := make([]eligibility.Result, 8)
		sequential(want, scenarios(t))
		got := slices.Clone(want)
		v := variant{"skips one evaluation", 1,
			func() { clear(got) }, func() { copy(got, want[:len(want)-1]) },
			func() error { return compareResults(got, want) }}
		v.run()
		if err := v.verify(); err != nil {
			t.Fatalf("old output should mask the omission: %v", err)
		}
		if _, err := v.sample(); err == nil || !strings.Contains(err.Error(), "result 7:") {
			t.Fatalf("omission should be detected after reset, got %v", err)
		}
	})
	t.Run("files", func(t *testing.T) {
		paths, want, _ := files(t, 3)
		got := make([]fileResult, len(paths))
		readFiles(paths, got, 0)
		v := variant{"skips one file", 1,
			func() { clear(got) }, func() { readFiles(paths[:2], got[:2], 0) },
			func() error { return compareFiles(got, want) }}
		v.run()
		if err := v.verify(); err != nil {
			t.Fatalf("old output should mask the omission: %v", err)
		}
		if _, err := v.sample(); err == nil || !strings.Contains(err.Error(), "file 2:") {
			t.Fatalf("omission should be detected after reset, got %v", err)
		}
	})
}

func windowMedian(window []time.Duration) time.Duration {
	values := slices.Clone(window)
	slices.Sort(values)
	return values[len(values)/2]
}

func measure(t *testing.T, series string, work int, byteCount int64, variants []variant) {
	t.Helper()
	fmt.Printf("phase,%s,start,%s\n", series, time.Now().UTC().Format(time.RFC3339Nano))
	defer func() {
		fmt.Printf("phase,%s,end,%s\n", series, time.Now().UTC().Format(time.RFC3339Nano))
	}()
	const warmupLimit, runs, window, consecutive, tolerance = 30, 7, 3, 2, 15.0
	warm := make([][]time.Duration, len(variants))
	round := func(n int, warming bool) {
		for i := range variants {
			at := (n - 1 + i) % len(variants)
			v := variants[at]
			elapsed, err := v.sample()
			if err != nil {
				t.Fatalf("%s/%s p=%d round=%d: %v", series, v.name, v.workers, n, err)
			}
			if warming {
				warm[at] = append(warm[at], elapsed)
			}
			fmt.Printf("sample,%s,%s,%d,%t,%d,%d,%d,%d\n", series, v.name, v.workers, warming, n, work, byteCount, elapsed.Nanoseconds())
		}
	}
	streak := 0
	for n := 1; n <= warmupLimit; n++ {
		round(n, true)
		if n < 2*window {
			continue
		}
		var largest float64
		for _, times := range warm {
			before := windowMedian(times[n-2*window : n-window])
			after := windowMedian(times[n-window : n])
			change := 100 * math.Abs(float64(after-before)) / float64(before)
			largest = max(largest, change)
		}
		if largest <= tolerance {
			streak++
		} else {
			streak = 0
		}
		fmt.Printf("stability,%s,%d,%.6f,%d\n", series, n, largest, streak)
		if streak == consecutive {
			for i := 1; i <= runs; i++ {
				round(n+i, false)
			}
			return
		}
	}
	t.Fatalf("%s: no common warmup stability after %d rounds", series, warmupLimit)
}
