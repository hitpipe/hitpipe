package main

import (
	"context"
	"fmt"
	"io"
	"time"

	app "github.com/hitpipe/hitpipe/services/processing/internal/application/evaluatepaidorder"
)

// Observe the snapshot actually supplied to the evaluator, without re-reading it.
type timelineReader struct {
	source      app.SourceFactsReader
	diagnostics io.Writer
	now         time.Time
}

func (r timelineReader) Read(ctx context.Context, q app.Query) (app.Snapshot, error) {
	snapshot, err := r.source.Read(ctx, q)
	if err != nil {
		return snapshot, err
	}
	f := snapshot.Facts
	if f.SessionCreatedAt == nil || f.SessionCreatedAt.IsZero() || f.CompletedAt.IsZero() {
		fmt.Fprintln(r.diagnostics, "stage=snapshot timeline=unknown")
	} else {
		fmt.Fprintf(r.diagnostics, "stage=snapshot created_vs_completed=%d created_vs_now=%d\n",
			f.SessionCreatedAt.Compare(f.CompletedAt), f.SessionCreatedAt.Compare(r.now))
	}
	return snapshot, nil
}
