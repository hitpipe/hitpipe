//go:build pz07control

package main

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"testing"

	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/sourcefacts"
	app "github.com/hitpipe/hitpipe/services/processing/internal/application/evaluatepaidorder"
)

// Experimental only. Reusing an entry by path cannot establish freshness.
var cache map[string]app.Snapshot

type cached struct{ file sourcefacts.File }

func (c cached) Read(ctx context.Context, q app.Query) (app.Snapshot, error) {
	if s, ok := cache[c.file.Path]; ok {
		return s, nil
	}
	s, err := c.file.Read(ctx, q)
	if err == nil {
		cache[c.file.Path] = s
	}
	return s, err
}

type runner func([]string, io.Writer, io.Writer) int
type response struct {
	code             int
	out, diagnostics string
}

func request(fn runner, path string) response {
	var out, diag bytes.Buffer
	rc := fn([]string{"--fixture", path, "--format", "json"}, &out, &diag)
	return response{rc, out.String(), diag.String()}
}
func TestReuseSeries(t *testing.T) {
	paths := [2]string{"../../testdata/valid.json", "../../testdata/refunded.json"}
	want := [2]response{request(run, paths[0]), request(run, paths[1])}
	if want[0].code != 0 || want[1].code != 0 || want[0].out == want[1].out {
		t.Fatal("invalid baseline")
	}
	const size = 1000
	batch := func(fn runner) int {
		for i := 0; i < size; i++ {
			if request(fn, paths[i%2]) != want[i%2] {
				t.Fatalf("mismatch at %d", i)
			}
		}
		return size
	}
	series(t, size, []trial{
		{"fresh", 1, func() int { return batch(run) }, size},
		{"reuse", 1, func() int { cache = make(map[string]app.Snapshot); return batch(runCached) }, size},
	})
	fmt.Println("static: stdout, stderr and exit identical on every request")
	path := filepath.Join(t.TempDir(), "order.json")
	cache = make(map[string]app.Snapshot)
	for i, src := range paths {
		raw, err := os.ReadFile(src)
		if err != nil {
			t.Fatal(err)
		}
		if err = os.WriteFile(path, raw, 0600); err != nil {
			t.Fatal(err)
		}
		fresh, hit := request(run, path), request(runCached, path)
		fmt.Printf("same path step=%d input=%s equal=%t\nfresh %sreuse %s", i+1, filepath.Base(src), fresh == hit, fresh.out, hit.out)
		if fresh != want[i] || hit != want[0] {
			t.Fatalf("unexpected control result %d", i)
		}
	}
}
