//go:build linux

package input

import (
	"bytes"
	"errors"
	"maps"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func descriptorSet(t *testing.T) map[string]string {
	t.Helper()
	const fdDir = "/proc/self/fd"
	entries, err := os.ReadDir(fdDir)
	if err != nil {
		t.Fatal(err)
	}
	result := make(map[string]string, len(entries))
	for _, entry := range entries {
		target, err := os.Readlink(filepath.Join(fdDir, entry.Name()))
		if errors.Is(err, os.ErrNotExist) {
			continue // os.ReadDir has already closed the enumeration descriptor.
		}
		if err != nil {
			t.Fatal(err)
		}
		result[entry.Name()] = target
	}
	return result
}

func TestFixtureResourceLifecycleLinux(t *testing.T) {
	const rounds = 8
	dir := t.TempDir()
	valid, readErr := os.ReadFile(validFixturePath)
	if readErr != nil {
		t.Fatal(readErr)
	}
	want, err := Read(validFixturePath) // Warm up runtime and establish the reference.
	if err != nil || want.Policy.ConfigID == "" {
		t.Fatalf("reference fixture: %v", err)
	}
	invalid := []byte(`{"policy":{"config_id":"synthetic"},`)
	normal := filepath.Join(dir, "normal.json")
	partial := filepath.Join(dir, "partial.json")
	malformed := filepath.Join(dir, "malformed.json")
	missing := filepath.Join(dir, "absent.json")
	files := map[string][]byte{normal: valid, partial: valid, malformed: invalid}
	for file, body := range files {
		if err := os.WriteFile(file, body, 0o600); err != nil {
			t.Fatal(err)
		}
	}

	type scenario struct {
		name   string
		expect string
		read   func(t *testing.T) (Scenario, error)
	}
	scenarios := []scenario{
		{"normal", "", func(t *testing.T) (Scenario, error) { return Read(normal) }},
		{"missing", "FIXTURE_UNAVAILABLE", func(t *testing.T) (Scenario, error) { return Read(missing) }},
		{"partial-eio", "FIXTURE_SIZE_OR_READ", func(t *testing.T) (Scenario, error) {
			f := openFaultFixture(t, partial)
			got, err := readScenario(f)
			if f.bytesRead != 32 || !f.injected {
				t.Fatalf("wrong fault sequence: bytes=%d injected=%t", f.bytesRead, f.injected)
			}
			return got, err
		}},
		{"malformed", "INVALID_JSON", func(t *testing.T) (Scenario, error) { return Read(malformed) }},
	}
	for _, tc := range scenarios {
		t.Run(tc.name, func(t *testing.T) {
			for attempt := 1; attempt <= rounds; attempt++ {
				before := descriptorSet(t)
				got, err := tc.read(t)
				after := descriptorSet(t)
				if !maps.Equal(before, after) {
					t.Fatalf("attempt=%d FD leak or change: before=%v after=%v", attempt, before, after)
				}
				if tc.expect != "" {
					requireEmptyFailure(t, got, err, tc.expect)
				} else if err != nil || !reflect.DeepEqual(got, want) {
					t.Fatalf("attempt=%d received the wrong snapshot: %v", attempt, err)
				}
				t.Logf("pid=%d attempt=%d FD_before=%v FD_after=%v result=%v", os.Getpid(), attempt, before, after, err)
			}
		})
	}

	// Run input checks after all observations, outside the fault cases.
	for file, want := range files {
		got, err := os.ReadFile(file)
		if err != nil || !bytes.Equal(got, want) {
			t.Fatalf("input changed: %s (%v)", filepath.Base(file), err)
		}
	}
	if _, err := os.Stat(missing); !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("missing fixture created or inaccessible: %v", err)
	}
	t.Log("all 32 lifecycle attempts passed; input files unchanged and missing file not created")
}
