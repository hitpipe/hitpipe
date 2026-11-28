package input

import (
	"os"
	"path/filepath"
	"testing"
)

func TestStrictFixture(t *testing.T) {
	for _, s := range []string{
		`{"x":1,"x":2}`, `{"nested":{"x":1,"x":2}}`, `{} {}`, `{"x":1}`, `{"now":null,"now":null}`, `[]`, `{"facts":{"amount_total":1.2}}`,
	} {
		var v Scenario
		if StrictDecode([]byte(s), &v) == nil {
			t.Fatalf("accepted invalid fixture %s", s)
		}
	}
	s, e := Read("../../../../testdata/valid.json")
	if e != nil || s.Facts.AmountTotal == nil || *s.Facts.AmountTotal != 12000 {
		t.Fatalf("fixture %+v %v", s, e)
	}
}
func TestReadFailure(t *testing.T) {
	if _, e := Read(filepath.Join(t.TempDir(), "missing")); e == nil {
		t.Fatal("missing accepted")
	}
	p := filepath.Join(t.TempDir(), "large.json")
	if e := os.WriteFile(p, make([]byte, MaxBytes+1), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e := Read(p); e == nil {
		t.Fatal("oversized accepted")
	}
}

func TestReadTypedDecodeFailureReturnsEmptyScenario(t *testing.T) {
	path := filepath.Join(t.TempDir(), "typed-invalid.json")
	data := []byte(`{"policy":{"config_id":"synthetic"},"facts":{"amount_total":"invalid"}}`)
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
	got, err := Read(path)
	if err == nil || err.Error() != "INVALID_JSON_SHAPE" {
		t.Fatalf("got error %v, want INVALID_JSON_SHAPE", err)
	}
	if got.Policy.ConfigID != "" || got.Facts.AmountTotal != nil || !got.Now.IsZero() {
		t.Fatal("failed read exposed a partially decoded scenario")
	}
}

func TestReadRejectsInvalidFixtureEnvelope(t *testing.T) {
	for _, tc := range []struct {
		name string
		body string
	}{
		{name: "invalid UTF-8", body: "{\"policy\":{\"config_id\":\"\xff\"}}"},
		{name: "null root", body: " \nnull\t"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "invalid.json")
			if err := os.WriteFile(path, []byte(tc.body), 0600); err != nil {
				t.Fatal(err)
			}
			got, err := Read(path)
			if err == nil || err.Error() != "INVALID_JSON" || got.Policy.ConfigID != "" {
				t.Fatalf("got config ID %q, error %v; want empty scenario and INVALID_JSON", got.Policy.ConfigID, err)
			}
		})
	}
}
