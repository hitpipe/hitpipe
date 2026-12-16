package main

import (
	"bytes"
	"os"
	"path/filepath"
	"regexp"
	"testing"

	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input"
)

func TestFixtureBudget(t *testing.T) {
	data, err := os.ReadFile("../../testdata/valid.json")
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "private-path-marker.json")
	body := append(data, bytes.Repeat([]byte(" "), input.MaxBytes+1-len(data))...)
	safe := regexp.MustCompile("^start processing-contractcheck offline\nFIXTURE_TOO_LARGE id=[A-Z2-7]{26,}\n$")
	for _, n := range []int{input.MaxBytes - 1, input.MaxBytes, input.MaxBytes + 1, len(data)} {
		if err := os.WriteFile(path, body[:n], 0600); err != nil {
			t.Fatal(err)
		}
		var out, diag bytes.Buffer
		code := run([]string{"--fixture", path, "--format", "json"}, &out, &diag)
		if n > input.MaxBytes {
			if code != 2 || out.Len() != 0 || !safe.Match(diag.Bytes()) {
				t.Fatal("expected only the safe early rejection event")
			}
		} else if code != 0 || out.String() != "{\"status\":\"VALID\",\"reason\":\"FINANCIAL_ELIGIBILITY_ONLY\"}\n" {
			t.Fatalf("valid size %d rejected", n)
		}
		t.Logf("bytes=%d exit=%d", n, code)
	}
}
