// processing-contractcheck is an offline diagnostic of the reusable policy.
package main

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input"
	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/sourcefacts"
	"github.com/hitpipe/hitpipe/services/processing/internal/application/evaluatepaidorder"
	"github.com/hitpipe/hitpipe/services/processing/internal/domain/eligibility"
	"io"
	"os"
)

var version = "dev"
var commit = "unknown"
var dirty = "true"
var buildMode = "unconfigured"

func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr)) }
func run(args []string, out, diagnostics io.Writer) int {
	fs := flag.NewFlagSet("processing-contractcheck", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fixture := fs.String("fixture", "", "synthetic scenario JSON")
	format := fs.String("format", "text", "text or json")
	trace := fs.Bool("trace-timeline", false, "log session time ordering without raw values")
	showVersion := fs.Bool("version", false, "version metadata")
	if fs.Parse(args) != nil || fs.NArg() != 0 {
		fmt.Fprintln(diagnostics, "INVALID_ARGUMENTS")
		return 2
	}
	if *showVersion {
		if _, err := fmt.Fprintf(out, "version=%s commit=%s dirty=%s buildmode=%s\n", version, commit, dirty, buildMode); err != nil {
			return 3
		}
		return 0
	}
	if *fixture == "" || (*format != "json" && *format != "text") {
		fmt.Fprintln(diagnostics, "INVALID_CONFIGURATION")
		return 2
	}
	fmt.Fprintln(diagnostics, "start processing-contractcheck offline")
	s, err := input.Read(*fixture)
	if err != nil {
		if errors.Is(err, input.ErrTooLarge) {
			fmt.Fprintf(diagnostics, "%s id=%s\n", input.ErrTooLarge, rand.Text())
		} else {
			fmt.Fprintln(diagnostics, err)
		}
		return 2
	}
	if !eligibility.ValidatePolicy(s.Policy) || s.Now.IsZero() {
		fmt.Fprintln(diagnostics, "INVALID_POLICY")
		return 2
	}
	var reader evaluatepaidorder.SourceFactsReader = sourcefacts.File{Path: *fixture}
	if *trace {
		reader = timelineReader{reader, diagnostics, s.Now}
	}
	r := evaluatepaidorder.EvaluatePaidOrder(context.Background(), evaluatepaidorder.Request{Policy: s.Policy, CaseID: s.Facts.CaseID, SessionID: s.Facts.SessionID, Now: s.Now}, reader)
	if *format == "json" {
		if json.NewEncoder(out).Encode(r) != nil {
			return 3
		}
	} else {
		if _, err := fmt.Fprintf(out, "%s %s\n", r.Status, r.Reason); err != nil {
			return 3
		}
	}
	fmt.Fprintf(diagnostics, "result status=%s reason=%s\n", r.Status, r.Reason)
	return 0
}
