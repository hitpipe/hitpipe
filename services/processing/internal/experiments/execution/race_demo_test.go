//go:build hit167_race_demo

package execution

import (
	"fmt"
	"testing"

	"github.com/hitpipe/hitpipe/services/processing/internal/domain/eligibility"
)

// Deliberately incorrect teaching variant. It is excluded from normal tests and builds.
func summarizeUnsafe(results []eligibility.Result, workers int) (total summary) {
	parallel(len(results), workers, func(_ int, from, to int) {
		for _, r := range results[from:to] {
			total[bucket(r.Status)]++
		}
	})
	return total
}

func TestUnsafeSummaryExperiment(t *testing.T) {
	const attempts, p = 30, 4
	results := make([]eligibility.Result, 1048576)
	sequential(results, scenarios(t))
	want := summarizeSerial(results)
	violations := 0
	for i := range attempts {
		got := summarizeUnsafe(results, p)
		if got != want {
			violations++
		}
		fmt.Printf("unsafe round=%d workers=%d expected=%v actual=%v violation=%t\n", i+1, p, want, got, got != want)
	}
	t.Logf("unsafe violations=%d/%d", violations, attempts)
	if violations == 0 {
		t.Fatal("race not observed as a summary mismatch in this run")
	}
}
