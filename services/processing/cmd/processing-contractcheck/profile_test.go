package main

import (
	"bytes"
	"os"
	"testing"
)

// Exercise the actual CLI in-process. Exclude process startup and terminal latency.
func TestOrderFlow(t *testing.T) {
	if os.Getenv("PZ07") != "1" {
		t.Skip("opt-in performance profile")
	}
	for i := 0; i < 60000; i++ {
		name, want := "valid", `{"status":"VALID","reason":"FINANCIAL_ELIGIBILITY_ONLY"}`
		if i%2 != 0 {
			name, want = "refunded", `{"status":"INELIGIBLE","reason":"REFUND"}`
		}
		var out, diag bytes.Buffer
		if run([]string{"--fixture", "../../testdata/" + name + ".json", "--format", "json"}, &out, &diag) != 0 || out.String() != want+"\n" {
			t.Fatalf("request %d failed: %s %s", i, out.String(), diag.String())
		}
	}
	t.Log("60000 calls to run, alternating valid/refunded, all stdout and exit codes match")
}
