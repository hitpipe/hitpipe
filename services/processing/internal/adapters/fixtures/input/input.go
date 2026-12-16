// Package input reads bounded synthetic fixtures. It is not an authenticated
// SourceFacts wire adapter and has no provider or production connector capability.
package input

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"reflect"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/hitpipe/hitpipe/services/processing/internal/domain/eligibility"
)

const MaxBytes = 1 << 20

// ErrTooLarge identifies a regular file rejected before reading its body.
var ErrTooLarge = errors.New("FIXTURE_TOO_LARGE")

// Scenario is an offline diagnostic envelope, not a canonical API request.
type Scenario struct {
	Policy eligibility.Policy `json:"policy"`
	Facts  eligibility.Facts  `json:"facts"`
	Now    time.Time          `json:"now"`
}

// Read loads an independent value snapshot. Errors never disclose file contents.
func Read(path string) (Scenario, error) {
	f, err := os.Open(path)
	if err != nil {
		return Scenario{}, errors.New("FIXTURE_UNAVAILABLE")
	}
	return readOpened(f)
}

// readOpened owns f. Check the descriptor, never re-resolve the path.
// Keep the bounded reader below for streams and changes after Stat.
func readOpened(f *os.File) (Scenario, error) {
	info, err := f.Stat()
	if err != nil {
		_ = f.Close()
		return Scenario{}, errors.New("FIXTURE_UNAVAILABLE")
	}
	if info.Mode().IsRegular() && info.Size() > MaxBytes {
		if err := f.Close(); err != nil {
			return Scenario{}, errors.New("FIXTURE_SIZE_OR_READ")
		}
		return Scenario{}, ErrTooLarge
	}
	return readScenario(f)
}

// readScenario owns the open resource and closes it before decoding.
func readScenario(f io.ReadCloser) (Scenario, error) {
	b, readErr := io.ReadAll(io.LimitReader(f, MaxBytes+1))
	closeErr := f.Close()
	if readErr != nil || closeErr != nil || len(b) > MaxBytes {
		return Scenario{}, errors.New("FIXTURE_SIZE_OR_READ")
	}
	var s Scenario
	if err := StrictDecode(b, &s); err != nil {
		return Scenario{}, err
	}
	return s, nil
}

// StrictDecode requires a UTF-8 JSON object with the exact fixture field names.
// It rejects duplicate/unknown keys, trailing JSON and invalid typed numbers.
// Its error is safe for diagnostic output. It does not validate OAS.
func StrictDecode(b []byte, out any) error {
	body := bytes.TrimLeft(b, " \t\r\n")
	if len(body) == 0 || body[0] != '{' || !utf8.Valid(b) {
		return errors.New("INVALID_JSON")
	}
	d := json.NewDecoder(bytes.NewReader(b))
	if err := walk(d, reflect.TypeOf(out)); err != nil {
		return errors.New("INVALID_JSON")
	}
	if _, err := d.Token(); err != io.EOF {
		return errors.New("INVALID_JSON")
	}
	d = json.NewDecoder(bytes.NewReader(b))
	d.DisallowUnknownFields()
	if err := d.Decode(out); err != nil {
		return errors.New("INVALID_JSON_SHAPE")
	}
	return nil
}

// Go's fallback time parser normalizes offsets such as +00:60 to +01:00.
// Check the original token before decoding it into a time.Time.
var fixtureZone = regexp.MustCompile(`(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])$`)

func walk(d *json.Decoder, shape reflect.Type) error {
	for shape != nil && shape.Kind() == reflect.Pointer {
		shape = shape.Elem()
	}
	t, err := d.Token()
	if err != nil {
		return err
	}
	if stamp, ok := t.(string); ok && shape == reflect.TypeFor[time.Time]() && !fixtureZone.MatchString(stamp) {
		return errors.New("invalid timestamp offset")
	}
	delim, ok := t.(json.Delim)
	if !ok {
		return nil
	}
	switch delim {
	case '{':
		if shape == nil || shape.Kind() != reflect.Struct {
			return errors.New("object shape")
		}
		// encoding/json also accepts case-folded aliases. Resolve names exactly
		// before Decode can assign either an alias or a later overlapping value.
		fields := map[string]reflect.Type{}
		for i := 0; i < shape.NumField(); i++ {
			field := shape.Field(i)
			name, _, _ := strings.Cut(field.Tag.Get("json"), ",")
			if !field.IsExported() || name == "-" {
				continue
			}
			if name == "" {
				name = field.Name
			}
			fields[name] = field.Type
		}
		seen := map[string]bool{}
		for d.More() {
			k, e := d.Token()
			if e != nil {
				return e
			}
			key, ok := k.(string)
			if !ok || seen[key] {
				return errors.New("duplicate")
			}
			seen[key] = true
			field, exists := fields[key]
			if !exists {
				return errors.New("noncanonical field")
			}
			if e = walk(d, field); e != nil {
				return e
			}
		}
	case '[':
		if shape == nil || (shape.Kind() != reflect.Array && shape.Kind() != reflect.Slice) {
			return errors.New("array shape")
		}
		for d.More() {
			if e := walk(d, shape.Elem()); e != nil {
				return e
			}
		}
	default:
		return errors.New("delimiter")
	}
	_, err = d.Token()
	return err
}
