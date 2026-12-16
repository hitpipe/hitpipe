package eligibility

import (
	"testing"
	"time"
)

func TestSessionTimeAtCollection(t *testing.T) {
	policy, facts, now := example()
	for _, tc := range []struct {
		name    string
		created time.Time
		status  Status
		reason  string
	}{
		{"normal", *facts.SessionCreatedAt, Valid, "FINANCIAL_ELIGIBILITY_ONLY"},
		{"equal", facts.CompletedAt, Valid, "FINANCIAL_ELIGIBILITY_ONLY"},
		{"equal_offset", facts.CompletedAt.In(time.FixedZone("east", 3600)), Valid, "FINANCIAL_ELIGIBILITY_ONLY"},
		{"one_ns_late", facts.CompletedAt.Add(time.Nanosecond), Incomplete, "INVALID_FACT"},
		{"one_second_late", facts.CompletedAt.Add(time.Second), Incomplete, "INVALID_FACT"},
		{"at_now", now, Incomplete, "INVALID_FACT"},
		{"future", now.Add(time.Second), Incomplete, "INVALID_FACT"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := facts
			f.SessionCreatedAt = &tc.created
			assertResult(t, Evaluate(policy, f, now), tc.status, tc.reason)
		})
	}
}
