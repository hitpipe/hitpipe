package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestTimelineTrace(t *testing.T) {
	raw, err := os.ReadFile("../../testdata/valid.json")
	if err != nil {
		t.Fatal(err)
	}
	const stamp = `"2026-10-18T09:00:00Z"`
	for _, tc := range []struct{ name, value, fields, status string }{
		{"normal", stamp, "created_vs_completed=-1 created_vs_now=-1", "VALID"},
		{"equal", `"2026-10-18T10:00:01Z"`, "created_vs_completed=0 created_vs_now=-1", "VALID"},
		{"late", `"2026-10-18T10:00:02Z"`, "created_vs_completed=1 created_vs_now=-1", "INCOMPLETE"},
		{"future", `"2026-10-18T10:00:06Z"`, "created_vs_completed=1 created_vs_now=1", "INCOMPLETE"},
		{"missing", "null", "timeline=unknown", "INCOMPLETE"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "input.json")
			if err := os.WriteFile(path, bytes.Replace(raw, []byte(stamp), []byte(tc.value), 1), 0600); err != nil {
				t.Fatal(err)
			}
			args := []string{"--fixture", path, "--format", "json"}
			var plain, trace, diag, extra bytes.Buffer
			if run(args, &plain, &diag) != 0 || run(append(args, "--trace-timeline"), &trace, &extra) != 0 {
				t.Fatal("unexpected exit")
			}
			if plain.String() != trace.String() || !strings.Contains(trace.String(), `"status":"`+tc.status+`"`) {
				t.Fatal("unexpected output", trace.String())
			}
			line := "stage=snapshot " + tc.fields + "\n"
			if strings.Contains(diag.String(), "stage=") || strings.Count(extra.String(), line) != 1 || strings.Replace(extra.String(), line, "", 1) != diag.String() {
				t.Fatal("unexpected diagnostics", extra.String())
			}
		})
	}
}
