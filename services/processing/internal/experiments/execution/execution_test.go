// Package execution contains offline experiments over synthetic Processing inputs.
package execution

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"sync"
	"testing"

	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input"
	"github.com/hitpipe/hitpipe/services/processing/internal/domain/eligibility"
)

const fixturePath = "../../../testdata/valid.json"

func scenarios(t *testing.T) [4]input.Scenario {
	t.Helper()
	base, err := input.Read(fixturePath)
	if err != nil {
		t.Fatal(err)
	}
	refund, unknown, exact := base, base, base
	refunded, limit := int64(1), int64(1<<53-1)
	refund.Facts.AmountRefunded = &refunded
	unknown.Facts.AmountRefunded = nil
	exact.Facts.AmountTotal, exact.Facts.AmountReceived, exact.Facts.AmountCaptured = &limit, &limit, &limit
	return [4]input.Scenario{base, refund, unknown, exact}
}

func sequential(out []eligibility.Result, cases [4]input.Scenario) {
	for i := range out {
		c := cases[i%len(cases)]
		out[i] = eligibility.Evaluate(c.Policy, c.Facts, c.Now)
	}
}

// Each worker owns a disjoint, contiguous range. Wait publishes all writes.
func parallel(length, workers int, visit func(worker, from, to int)) {
	var group sync.WaitGroup
	for i := range workers {
		from, to := length*i/workers, length*(i+1)/workers
		group.Go(func() { visit(i, from, to) })
	}
	group.Wait()
}

func batch(out []eligibility.Result, cases [4]input.Scenario, workers int) {
	parallel(len(out), workers, func(_ int, from, to int) {
		for i := from; i < to; i++ {
			c := cases[i%len(cases)]
			out[i] = eligibility.Evaluate(c.Policy, c.Facts, c.Now)
		}
	})
}

type fileResult struct {
	data []byte
	err  error
}

func files(t *testing.T, n int) ([]string, [][]byte, int64) {
	t.Helper()
	raw, err := os.ReadFile(fixturePath)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	paths, expected := make([]string, n), make([][]byte, n)
	var total int64
	for i := range paths {
		paths[i] = filepath.Join(dir, fmt.Sprintf("order-%04d.json", i))
		expected[i] = bytes.Join([][]byte{raw, bytes.Repeat([]byte(" "), 4096+i-len(raw))}, nil)
		if err := os.WriteFile(paths[i], expected[i], 0600); err != nil {
			t.Fatal(err)
		}
		total += int64(len(expected[i]))
	}
	return paths, expected, total
}

func readFiles(paths []string, out []fileResult, workers int) {
	read := func(_ int, from, to int) {
		for i := from; i < to; i++ {
			out[i].data, out[i].err = os.ReadFile(paths[i])
		}
	}
	if workers == 0 {
		read(0, 0, len(paths))
		return
	}
	parallel(len(paths), workers, read)
}

func compareFiles(got []fileResult, want [][]byte) error {
	for i, r := range got {
		if r.err != nil || !bytes.Equal(r.data, want[i]) {
			return fmt.Errorf("file %d: byte equality or read failed: %v", i, r.err)
		}
	}
	return nil
}

func compareResults(got, want []eligibility.Result) error {
	for i := range want {
		if got[i] != want[i] {
			return fmt.Errorf("result %d: got %v, want %v", i, got[i], want[i])
		}
	}
	return nil
}

type summary [4]uint64

func bucket(status eligibility.Status) int {
	switch status {
	case eligibility.Valid:
		return 0
	case eligibility.Ineligible:
		return 1
	case eligibility.Incomplete:
		return 2
	case eligibility.RefreshRequired:
		return 3
	default:
		panic("experiment: unexpected status")
	}
}

func summarizeSerial(results []eligibility.Result) (total summary) {
	for _, r := range results {
		total[bucket(r.Status)]++
	}
	return total
}

func summarizeMutex(results []eligibility.Result, workers int) (total summary) {
	var guard sync.Mutex
	parallel(len(results), workers, func(_ int, from, to int) {
		for _, r := range results[from:to] {
			b := bucket(r.Status)
			guard.Lock()
			total[b]++
			guard.Unlock()
		}
	})
	return total
}

func summarizeLocal(results []eligibility.Result, workers int) (total summary) {
	parts := make([]summary, workers)
	parallel(len(results), workers, func(worker, from, to int) {
		parts[worker] = summarizeSerial(results[from:to])
	})
	for _, part := range parts {
		for i, count := range part {
			total[i] += count
		}
	}
	return total
}

func copyValue[T any](src *T) *T {
	if src == nil {
		return nil
	}
	value := *src
	return &value
}

// Copy the pointed data only. The evaluator reads both input representations.
func copyProjection(c input.Scenario) input.Scenario {
	c.Policy.LiveMode = copyValue(c.Policy.LiveMode)
	f := &c.Facts
	f.LiveMode = copyValue(f.LiveMode)
	f.SessionCreatedAt = copyValue(f.SessionCreatedAt)
	f.Mode = copyValue(f.Mode)
	f.PaymentStatus = copyValue(f.PaymentStatus)
	f.Currency = copyValue(f.Currency)
	f.AmountTotal = copyValue(f.AmountTotal)
	f.LineItemsComplete = copyValue(f.LineItemsComplete)
	f.LineItemCount = copyValue(f.LineItemCount)
	f.PriceID = copyValue(f.PriceID)
	f.Quantity = copyValue(f.Quantity)
	f.PaymentIntentStatus = copyValue(f.PaymentIntentStatus)
	f.AmountReceived = copyValue(f.AmountReceived)
	f.ChargeSucceeded = copyValue(f.ChargeSucceeded)
	f.ChargeCaptured = copyValue(f.ChargeCaptured)
	f.AmountCaptured = copyValue(f.AmountCaptured)
	f.AmountRefunded = copyValue(f.AmountRefunded)
	f.Disputed = copyValue(f.Disputed)
	f.AllCurrenciesEqual = copyValue(f.AllCurrenciesEqual)
	f.Complete = copyValue(f.Complete)
	return c
}

func evaluateCopy(out []eligibility.Result, cases [4]input.Scenario) {
	for i := range out {
		c := copyProjection(cases[i%len(cases)])
		out[i] = eligibility.Evaluate(c.Policy, c.Facts, c.Now)
	}
}

func TestExecutionEquivalence(t *testing.T) {
	cases := scenarios(t)
	want := make([]eligibility.Result, 1027)
	sequential(want, cases)
	wantFirst := [...]eligibility.Result{
		{Status: eligibility.Valid, Reason: "FINANCIAL_ELIGIBILITY_ONLY"},
		{Status: eligibility.Ineligible, Reason: "REFUND"},
		{Status: eligibility.Incomplete, Reason: "UNKNOWN_FACT"},
		{Status: eligibility.Valid, Reason: "FINANCIAL_ELIGIBILITY_ONLY"},
	}
	if !slices.Equal(want[:len(wantFirst)], wantFirst[:]) {
		t.Fatalf("unexpected fixture outcomes: %v", want[:len(wantFirst)])
	}
	got := make([]eligibility.Result, len(want))
	for _, p := range []int{1, 2, 4, 10} {
		clear(got)
		batch(got, cases, p)
		if err := compareResults(got, want); err != nil {
			t.Fatalf("p=%d: %v", p, err)
		}
	}
	clear(got)
	evaluateCopy(got, cases)
	if err := compareResults(got, want); err != nil {
		t.Fatal(err)
	}
	c := copyProjection(cases[0])
	*c.Facts.AmountRefunded = 1
	*c.Policy.LiveMode = true
	if *cases[0].Facts.AmountRefunded != 0 || *cases[0].Policy.LiveMode || copyProjection(cases[2]).Facts.AmountRefunded != nil {
		t.Fatal("copy changed known zero/false or unknown")
	}
	paths, expected, _ := files(t, 13)
	fileOut := make([]fileResult, len(paths))
	for _, p := range []int{0, 1, 2, 4, 10} {
		clear(fileOut)
		readFiles(paths, fileOut, p)
		if err := compareFiles(fileOut, expected); err != nil {
			t.Fatalf("p=%d: %v", p, err)
		}
	}
}

func TestSummaryInvariant(t *testing.T) {
	results := make([]eligibility.Result, 32771)
	sequential(results, scenarios(t))
	want := summarizeSerial(results)
	for attempt := range 30 {
		for _, p := range []int{2, 4, 10} {
			if m, l := summarizeMutex(results, p), summarizeLocal(results, p); m != want || l != want {
				t.Fatalf("attempt=%d p=%d mutex=%v local=%v want=%v", attempt, p, m, l, want)
			}
		}
	}
	t.Logf("30 runs per variant per p=2,4,10; all preserved %v", want)
}

func TestSummaryFullScaleInvariant(t *testing.T) {
	const size, p, repeats = 1 << 20, 4, 3
	results := make([]eligibility.Result, size)
	sequential(results, scenarios(t))
	want := summarizeSerial(results)
	for _, method := range []struct {
		name string
		run  func([]eligibility.Result, int) summary
	}{{"mutex", summarizeMutex}, {"local", summarizeLocal}} {
		t.Run(method.name, func(t *testing.T) {
			for round := range repeats {
				if got := method.run(results, p); got != want {
					t.Fatalf("round=%d size=%d p=%d got=%v want=%v", round+1, size, p, got, want)
				}
			}
			t.Logf("size=%d p=%d passed=%d/%d summary=%v", size, p, repeats, repeats, want)
		})
	}
}
