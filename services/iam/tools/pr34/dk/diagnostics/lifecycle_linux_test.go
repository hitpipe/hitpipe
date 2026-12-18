package diagnostics

import (
	"context"
	"crypto/sha256"
	"errors"
	"os"
	"path/filepath"
	"syscall"
	"testing"

	fixtures "github.com/hitpipe/hitpipe/services/iam/internal/adapters/fixtures/sessionlookup"
	auth "github.com/hitpipe/hitpipe/services/iam/internal/application/authenticatesession"
	"github.com/hitpipe/hitpipe/services/iam/internal/domain/sessionpolicy"
)

const (
	repetitions = 32
	firstChunk  = 16
)

type readAfterFragment struct {
	file     *os.File
	read     int
	injected bool
}

func (r *readAfterFragment) Read(p []byte) (int, error) {
	if r.read > 0 {
		r.injected = true
		return 0, syscall.EIO
	}
	n, err := r.file.Read(p[:min(len(p), firstChunk)])
	r.read += n
	return n, err
}

// readFaultLookup is an isolated instructional copy of the file ownership
// boundary. It injects an error after one real read, then lets Decode reject it.
type readFaultLookup struct {
	path           string
	fragmentErrors int
	opened         []*os.File
}

func (f *readFaultLookup) Lookup(_ context.Context, _ string) (sessionpolicy.Snapshot, error) {
	file, err := os.Open(f.path)
	if err != nil {
		return sessionpolicy.Snapshot{}, err
	}
	// Keep objects reachable until the assertion so GC cannot hide a leak.
	f.opened = append(f.opened, file)
	defer file.Close()
	reader := &readAfterFragment{file: file}
	snapshot, _, err := fixtures.Decode(reader)
	if reader.read == firstChunk && reader.injected && err != nil {
		f.fragmentErrors++
	}
	return snapshot, err
}

func testFile(t *testing.T, path string, data []byte) {
	t.Helper()
	if err := os.WriteFile(path, data, 0o600); err != nil {
		t.Fatal(err)
	}
}

func readFile(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

type descriptorCount struct {
	total int
	owned int
}

func descriptors(t *testing.T, path string) descriptorCount {
	t.Helper()
	const directory = "/proc/self/fd"
	fds, err := os.ReadDir(directory)
	if err != nil {
		t.Fatal(err)
	}
	count := descriptorCount{}
	for _, fd := range fds {
		target, err := os.Readlink(filepath.Join(directory, fd.Name()))
		// os.ReadDir closes its own directory FD before we can inspect it.
		if errors.Is(err, os.ErrNotExist) {
			continue
		}
		if err != nil {
			t.Fatal(err)
		}
		count.total++
		if target == path {
			count.owned++
		}
	}
	return count
}

func TestFixtureDescriptorLifecycle(t *testing.T) {
	// Resolve links such as /tmp symlinks to match the kernel's descriptor targets.
	dir, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	fixture := filepath.Join("..", "..", "..", "..", "testdata", "valid.json")
	data := readFile(t, fixture)
	original := sha256.Sum256(data)
	file, err := os.Open(fixture)
	if err != nil {
		t.Fatal(err)
	}
	_, observation, decodeErr := fixtures.Decode(file)
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
	if decodeErr != nil {
		t.Fatal(decodeErr)
	}

	normalPath := filepath.Join(dir, "normal-fixture.json")
	faultPath := filepath.Join(dir, "fault-fixture.json")
	missingPath := filepath.Join(dir, "missing-fixture.json")
	testFile(t, normalPath, data)
	testFile(t, faultPath, data)
	normal, err := fixtures.NewFile(normalPath)
	if err != nil {
		t.Fatal(err)
	}
	missing, err := fixtures.NewFile(missingPath)
	if err != nil {
		t.Fatal(err)
	}
	fault := &readFaultLookup{path: faultPath}
	t.Cleanup(func() {
		for _, file := range fault.opened {
			if err := file.Close(); err != nil && !errors.Is(err, os.ErrClosed) {
				t.Errorf("clean up teaching scenario: %v", err)
			}
		}
	})

	unavailable := auth.Result{State: "unavailable", Reason: "lookup_unavailable"}
	scenarios := []struct {
		name, path string
		adapter    auth.SessionLookup
		want       auth.Result
	}{
		{"normal", normalPath, normal, auth.Result{State: "valid", Reason: "session_valid"}},
		{"missing", missingPath, missing, unavailable},
		{"read-after-fragment", faultPath, fault, unavailable},
	}
	for _, scenario := range scenarios {
		t.Run(scenario.name, func(t *testing.T) {
			service, err := auth.New(scenario.adapter, fixtures.NewFixedClock(observation))
			if err != nil {
				t.Fatal(err)
			}
			before := descriptors(t, scenario.path)
			for i := range repetitions {
				if got := service.Execute(context.Background(), "fixture"); got != scenario.want {
					t.Fatalf("iteration=%d got=%+v want=%+v", i+1, got, scenario.want)
				}
			}
			after := descriptors(t, scenario.path)
			t.Logf("runs=%d state=%s reason=%s total_fd=%d->%d fixture_fd=%d->%d",
				repetitions, scenario.want.State, scenario.want.Reason, before.total, after.total, before.owned, after.owned)
			if after != before || after.owned != 0 {
				t.Errorf("descriptor accounting: got %+v, want %+v", after, before)
			}
			if scenario.name == "missing" {
				_, err := os.Stat(scenario.path)
				if !errors.Is(err, os.ErrNotExist) {
					t.Fatalf("missing fixture state: %v", err)
				}
				t.Log("missing file stayed missing")
			} else {
				actual := sha256.Sum256(readFile(t, scenario.path))
				if actual != original {
					t.Fatal("fixture was changed")
				}
				t.Logf("fixture unchanged sha256=%x", actual)
			}
			if scenario.name == "read-after-fragment" {
				t.Logf("injected EIO after %d bytes: %d/%d iterations", firstChunk, fault.fragmentErrors, repetitions)
				if fault.fragmentErrors != repetitions {
					t.Errorf("injection reached %d/%d iterations", fault.fragmentErrors, repetitions)
				}
			}
		})
	}
}
