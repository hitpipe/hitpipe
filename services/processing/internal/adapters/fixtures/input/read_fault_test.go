package input

import (
	"errors"
	"os"
	"reflect"
	"syscall"
	"testing"
)

const validFixturePath = "../../../../testdata/valid.json"

// A real file supplies the first fragment. Subsequent reads fail in the test
// adapter, while Close is the real file close inherited from os.File.
type faultAfterFragment struct {
	*os.File
	bytesRead int
	injected  bool
}

func (f *faultAfterFragment) Read(p []byte) (int, error) {
	if f.bytesRead != 0 {
		f.injected = true
		return 0, syscall.EIO
	}
	n, err := f.File.Read(p[:min(len(p), 32)])
	f.bytesRead += n
	return n, err
}

func openFaultFixture(t *testing.T, path string) *faultAfterFragment {
	t.Helper()
	file, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		// Release the real descriptor even if the regression assertion fails.
		_ = file.Close()
	})
	return &faultAfterFragment{File: file}
}

func requireEmptyFailure(t *testing.T, got Scenario, err error, diagnostic string) {
	t.Helper()
	if err == nil || err.Error() != diagnostic {
		t.Fatalf("want %s, got %v", diagnostic, err)
	}
	if !reflect.DeepEqual(got, Scenario{}) {
		t.Fatal("a partial scenario escaped on failure")
	}
}

func TestReadClosesAfterPartialReadError(t *testing.T) {
	f := openFaultFixture(t, validFixturePath)
	got, err := readScenario(f)
	requireEmptyFailure(t, got, err, "FIXTURE_SIZE_OR_READ")
	if f.bytesRead != 32 || !f.injected {
		t.Fatalf("want EIO after 32 real bytes, got bytes=%d injected=%t", f.bytesRead, f.injected)
	}
	_, statErr := f.File.Stat()
	if !errors.Is(statErr, os.ErrClosed) {
		t.Fatalf("fixture descriptor still open after partial read failure (stat error: %v)", statErr)
	}
	t.Log("EIO injected after 32 bytes; descriptor closed; returned zero Scenario")
}
