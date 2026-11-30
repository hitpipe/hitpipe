package sessionlookup_test

import (
	"bytes"
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/hitpipe/hitpipe/services/iam/internal/adapters/fixtures/sessionlookup"
	"github.com/hitpipe/hitpipe/services/iam/internal/domain/sessionpolicy"
)

// observedContext records the descriptor at Lookup's context checks. Cancelling
// at the first check with an open descriptor exercises the early return after open.
type observedContext struct {
	context.Context
	cancel  context.CancelFunc
	path    string
	checks  int
	maxOpen int
	t       *testing.T
}

func (c *observedContext) Err() error {
	c.checks++
	opened := fixtureFDs(c.t, c.path)
	c.maxOpen = max(c.maxOpen, opened)
	if opened > 0 && c.cancel != nil {
		c.cancel()
	}
	return c.Context.Err()
}

func fixtureFDs(t *testing.T, path string) int {
	t.Helper()
	const directory = "/proc/self/fd"
	entries, err := os.ReadDir(directory)
	if err != nil {
		t.Skipf("descriptor observation requires procfs: %v", err)
	}
	matching := 0
	for _, entry := range entries {
		target, err := os.Readlink(filepath.Join(directory, entry.Name()))
		if err == nil && target == path {
			matching++
		}
	}
	return matching
}

func TestFileDescriptorOwnership(t *testing.T) {
	valid, err := os.ReadFile("../../../../testdata/valid.json")
	if err != nil {
		t.Fatal(err)
	}
	want, _, err := sessionlookup.Decode(bytes.NewReader(valid))
	if err != nil || want == (sessionpolicy.Snapshot{}) {
		t.Fatalf("valid synthetic fixture: %v", err)
	}
	for _, tc := range []struct {
		name        string
		wantChecks  int
		wantMaxOpen int
	}{
		{name: "success", wantChecks: 3, wantMaxOpen: 1},
		{name: "missing_path", wantChecks: 1},
		{name: "read_error", wantChecks: 2, wantMaxOpen: 1},
		{name: "early_cancellation", wantChecks: 2, wantMaxOpen: 1},
	} {
		t.Run(tc.name, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "fixture")
			switch tc.name {
			case "success", "early_cancellation":
				if err := os.WriteFile(path, valid, 0o600); err != nil {
					t.Fatal(err)
				}
			case "read_error":
				if err := os.Mkdir(path, 0o700); err != nil {
					t.Fatal(err)
				}
			}
			adapter, err := sessionlookup.NewFile(path)
			if err != nil {
				t.Fatal(err)
			}
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			observer := &observedContext{Context: ctx, path: path, t: t}
			if tc.name == "early_cancellation" {
				observer.cancel = cancel
			}
			before := fixtureFDs(t, path)
			got, lookupErr := adapter.Lookup(observer, "synthetic")
			after := fixtureFDs(t, path)
			empty := got == (sessionpolicy.Snapshot{})
			t.Logf("pid=%d target_fd before=%d during=%d after=%d context_checks=%d empty=%t error=%v",
				os.Getpid(), before, observer.maxOpen, after, observer.checks, empty, lookupErr)
			if before != 0 || observer.maxOpen != tc.wantMaxOpen || after != 0 || observer.checks != tc.wantChecks {
				t.Fatal("unexpected resource lifetime")
			}
			if tc.name == "success" {
				if lookupErr != nil || got != want {
					t.Fatalf("unexpected fixture result: %+v %v", got, lookupErr)
				}
			} else if !empty || lookupErr == nil || lookupErr.Error() != "lookup_unavailable" {
				t.Fatal("failure exposed a result or leaked error details")
			}
		})
	}
}
