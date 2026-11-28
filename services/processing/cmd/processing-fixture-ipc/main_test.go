//go:build unix

package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"io"
	"strings"
	"testing"

	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input"
)

type byteReader struct{ io.Reader }

func (r byteReader) Read(p []byte) (int, error) {
	if len(p) > 1 {
		p = p[:1]
	}
	return r.Reader.Read(p)
}

func TestReceiveFramesAndBoundaries(t *testing.T) {
	scenario, err := input.Read("../../testdata/valid.json")
	if err != nil {
		t.Fatal(err)
	}
	body, err := json.Marshal(scenario)
	if err != nil {
		t.Fatal(err)
	}
	var frame bytes.Buffer
	if err := writeFrame(&frame, body, 0, 0); err != nil {
		t.Fatal(err)
	}
	var oversized, zero [4]byte
	binary.BigEndian.PutUint32(oversized[:], input.MaxBytes+1)
	data := frame.Bytes()
	for _, tc := range []struct {
		name    string
		in      []byte
		wantErr string
	}{
		{name: "several fragmented frames", in: bytes.Repeat(data, 2)},
		{name: "oversized", in: oversized[:], wantErr: "FRAME_SIZE"},
		{name: "empty frame", in: zero[:], wantErr: "FRAME_SIZE"},
		{name: "partial header", in: data[:2], wantErr: "FRAME_TRUNCATED_HEADER"},
		{name: "partial body", in: data[:len(data)-1], wantErr: "FRAME_TRUNCATED_PAYLOAD"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var out bytes.Buffer
			err := receive(byteReader{bytes.NewReader(tc.in)}, &out, 0)
			if tc.wantErr == "" {
				if err != nil || strings.Count(out.String(), "sha256=") != 2 || !strings.HasSuffix(out.String(), "EOF frames=2\n") {
					t.Fatalf("output=%q err=%v", out.String(), err)
				}
			} else if err == nil || err.Error() != tc.wantErr || out.Len() != 0 {
				t.Fatalf("output=%q err=%v", out.String(), err)
			}
		})
	}
}

func TestReceiveRejectsInvalidFixtureEnvelope(t *testing.T) {
	for _, tc := range []struct {
		name string
		body string
	}{
		{name: "invalid UTF-8", body: "{\"policy\":{\"config_id\":\"\xff\"}}"},
		{name: "null root", body: " \nnull\t"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var frame, out bytes.Buffer
			if err := writeFrame(&frame, []byte(tc.body), 0, 0); err != nil {
				t.Fatal(err)
			}
			err := receive(byteReader{&frame}, &out, 0)
			if err == nil || err.Error() != "FRAME_JSON" || out.Len() != 0 {
				t.Fatalf("output=%q err=%v; want empty output and FRAME_JSON", out.String(), err)
			}
		})
	}
}
