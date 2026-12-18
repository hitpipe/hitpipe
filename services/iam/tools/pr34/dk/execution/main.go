// Command execution reproduces the HIT-174 IAM measurements on synthetic inputs.
package main

import (
	"context"
	"flag"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"sync"
	"sync/atomic"
	"time"

	lookup "github.com/hitpipe/hitpipe/services/iam/internal/adapters/fixtures/sessionlookup"
	auth "github.com/hitpipe/hitpipe/services/iam/internal/application/authenticatesession"
	"github.com/hitpipe/hitpipe/services/iam/internal/domain/sessionpolicy"
)

const (
	warmups = 2
	samples = 7
)

type workload struct {
	name     string
	workers  int
	run      func()
	duration []time.Duration
}

func chunks(total, workers int, process func(start, end int)) {
	if workers == 0 {
		process(0, total)
		return
	}
	var work sync.WaitGroup
	for i := range workers {
		start, end := total*i/workers, total*(i+1)/workers
		work.Go(func() { process(start, end) })
	}
	work.Wait()
}

func measurements(total int, variants []workload, prepare func(), verify func() bool) {
	for i := -warmups; i < samples; i++ {
		for j := range variants {
			variant := &variants[(j+i+warmups)%len(variants)]
			prepare()
			start := time.Now()
			variant.run()
			elapsed := time.Since(start)
			if !verify() {
				log.Fatalf("%s: results differ from oracle", variant.name)
			}
			if i >= 0 {
				variant.duration = append(variant.duration, elapsed)
			}
		}
	}
	baseline := median(variants[0].duration)
	for _, variant := range variants {
		times := variant.duration
		mid := median(times)
		speed := float64(baseline) / float64(mid)
		fmt.Printf("%s raw=%v median=%s min=%s max=%s throughput=%.0f/s speedup=%.3fx",
			variant.name, times, mid, slices.Min(times), slices.Max(times), float64(total)/mid.Seconds(), speed)
		if variant.workers > 1 {
			workers := float64(variant.workers)
			fraction := (1/speed - 1/workers) / (1 - 1/workers)
			fmt.Printf(" efficiency=%.3f sequential_estimate=%.3f", speed/workers, fraction)
			if fraction < 0 || fraction > 1 {
				fmt.Print(" (outside model bounds)")
			}
		}
		fmt.Println()
	}
}

func median(times []time.Duration) time.Duration {
	ordered := slices.Clone(times)
	slices.Sort(ordered)
	return ordered[len(ordered)/2]
}

func evaluate() {
	const total = 524288
	now := time.Date(2026, 5, 1, 13, 0, 0, 0, time.UTC)
	observation := sessionpolicy.Observation{At: now, Trusted: true}
	input := make([]sessionpolicy.Snapshot, total)
	output := make([]sessionpolicy.Decision, total)
	want := make([]sessionpolicy.Decision, total)
	for i := range input {
		snapshot := sessionpolicy.Snapshot{
			Found: true, CreatedAt: now.Add(-time.Hour),
			ExpiresAt: now.Add(time.Hour), IdleExpiresAt: now.Add(30 * time.Minute),
		}
		switch i % 4 {
		case 1:
			snapshot.Found = false
		case 2:
			snapshot.Revoked = true
		case 3:
			snapshot.IdleExpiresAt = now
		}
		input[i] = snapshot
		want[i] = sessionpolicy.Evaluate(snapshot, observation)
	}
	variants := []workload{}
	for _, count := range []int{0, 2, 4, runtime.NumCPU()} {
		name := "loop"
		if count > 0 {
			name = fmt.Sprintf("pool-%d", count)
		}
		for i := range count {
			fmt.Printf("%s chunk=%d range=[%d,%d)\n", name, i, total*i/count, total*(i+1)/count)
		}
		variants = append(variants, workload{
			name: name, workers: count,
			run: func() {
				chunks(total, count, func(start, end int) {
					for i := start; i < end; i++ {
						output[i] = sessionpolicy.Evaluate(input[i], observation)
					}
				})
			},
		})
	}
	measurements(total, variants, func() { clear(output) }, func() bool { return slices.Equal(output, want) })
	fmt.Printf("exact ordered state/reason equality: %d results per run\n", total)
	fmt.Printf("first four: %v\n", output[:4])
}

func fixture(path string) (sessionpolicy.Snapshot, sessionpolicy.Observation) {
	file, err := os.Open(path)
	if err != nil {
		log.Fatal(err)
	}
	snapshot, observation, decodeErr := lookup.Decode(file)
	if err := file.Close(); err != nil {
		log.Fatal(err)
	}
	if decodeErr != nil {
		log.Fatal(decodeErr)
	}
	return snapshot, observation
}

func service(adapter auth.SessionLookup, observation sessionpolicy.Observation) auth.Service {
	result, err := auth.New(adapter, lookup.NewFixedClock(observation))
	if err != nil {
		log.Fatal(err)
	}
	return result
}

func fileLookup(path string) *lookup.File {
	adapter, err := lookup.NewFile(path)
	if err != nil {
		log.Fatal(err)
	}
	return adapter
}

func ioCompare(paths []string, baseline bool) {
	const total = 8192
	ctx := context.Background()
	output := make([]auth.Result, total)
	want := make([]auth.Result, total)
	services := make([]auth.Service, len(paths))
	for i, path := range paths {
		snapshot, observation := fixture(path)
		services[i] = service(fileLookup(path), observation)
		fixed := service(lookup.NewFixed(snapshot, false), observation)
		for j := i; j < total; j += len(paths) {
			want[j] = fixed.Execute(ctx, "synthetic")
		}
	}
	run := func(services []auth.Service, workers int) func() {
		return func() {
			chunks(total, workers, func(start, end int) {
				for i := start; i < end; i++ {
					current := services[i%len(services)]
					output[i] = current.Execute(ctx, "synthetic")
				}
			})
		}
	}
	variants := []workload{{name: "file-loop", run: run(services, 0)}}
	if baseline {
		snapshot, observation := fixture(paths[0])
		fixed := service(lookup.NewFixed(snapshot, false), observation)
		variants = append(variants, workload{name: "fixed-loop", run: run([]auth.Service{fixed}, 0)})
	} else {
		variants = append(variants, workload{name: "file-pool-4", workers: 4, run: run(services, 4)})
	}
	measurements(total, variants, func() { clear(output) }, func() bool { return slices.Equal(output, want) })
	fmt.Printf("exact ordered state/reason equality: %d results per run, %d paths; samples %v\n",
		total, len(paths), output[:len(paths)])
}

func counterTrial(fixed bool) int64 {
	var value atomic.Int64
	read := make(chan struct{}, 2)
	write := make(chan struct{})
	var work sync.WaitGroup
	for range 2 {
		work.Go(func() {
			old := value.Load()
			read <- struct{}{}
			<-write
			if fixed {
				value.Add(1)
				return
			}
			value.Store(old + 1)
		})
	}
	<-read
	<-read
	close(write)
	work.Wait()
	return value.Load()
}

func counter() {
	const total = 4096
	for _, fixed := range []bool{false, true} {
		failures := 0
		for i := range total {
			got := counterTrial(fixed)
			if i == 0 {
				fmt.Printf("fixed=%t trial=%d got=%d expected=2\n", fixed, i+1, got)
			}
			if got != 2 {
				failures++
			}
		}
		fmt.Printf("fixed=%t controlled invariant violations=%d/%d (both Load before either write)\n", fixed, failures, total)
		if (!fixed && failures != total) || (fixed && failures != 0) {
			log.Fatal("counter experiment did not demonstrate the expected invariant")
		}
	}
	timeCounter := func(fixed bool) func() {
		return func() {
			for range total {
				counterTrial(fixed)
			}
		}
	}
	// The same scheduler barrier and start/join are included in each timing.
	measurements(total, []workload{
		{name: "split-load-store", run: timeCounter(false)},
		{name: "atomic-add", run: timeCounter(true)},
	}, func() {}, func() bool { return true })
}

func main() {
	mode := flag.String("mode", "", "cpu, io, baseline or counter")
	data := flag.String("fixtures", "testdata", "directory with IAM synthetic fixtures")
	flag.Parse()
	fmt.Printf("mode=%s go=%s os=%s arch=%s numCPU=%d GOMAXPROCS=%d warmups=%d samples=%d\n",
		*mode, runtime.Version(), runtime.GOOS, runtime.GOARCH, runtime.NumCPU(), runtime.GOMAXPROCS(0), warmups, samples)
	valid := filepath.Join(*data, "valid.json")
	switch *mode {
	case "cpu":
		evaluate()
	case "io":
		ioCompare([]string{valid, filepath.Join(*data, "idle-equal.json")}, false)
	case "baseline":
		ioCompare([]string{valid}, true)
	case "counter":
		counter()
	default:
		log.Fatal("choose -mode cpu, io, baseline or counter")
	}
}
