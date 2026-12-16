package input

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestPreflightClosesWithoutScenario(t *testing.T) {
	p := filepath.Join(t.TempDir(), "large.json")
	f, err := os.Create(p)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = f.Close() })
	if err = f.Truncate(MaxBytes + 1); err != nil {
		t.Fatal(err)
	}
	s, err := readOpened(f)
	requireEmptyFailure(t, s, err, "FIXTURE_TOO_LARGE")
	if !errors.Is(err, ErrTooLarge) {
		t.Fatal("missing preflight signal")
	}
	if _, err = f.Stat(); !errors.Is(err, os.ErrClosed) {
		t.Fatal("descriptor leaked")
	}
	t.Log("empty scenario, closed descriptor, preflight code")
}

func TestPreflightGrowthAfterStat(t *testing.T) {
	f, err := os.CreateTemp(t.TempDir(), "fixture")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = f.Close() })
	info, err := f.Stat()
	if err != nil || info.Size() != 0 {
		t.Fatal("unexpected initial size")
	}
	if err = f.Truncate(MaxBytes + 1); err != nil {
		t.Fatal(err)
	}
	// Exercise the existing fallback directly after the size observation.
	s, err := readScenario(f)
	requireEmptyFailure(t, s, err, "FIXTURE_SIZE_OR_READ")
	if _, err = f.Stat(); !errors.Is(err, os.ErrClosed) {
		t.Fatal("descriptor leaked")
	}
	t.Log("growth after Stat: bounded reader rejected, descriptor closed")
}
