package input

import (
	"testing"
	"time"
)

func TestFixtureOffset(t *testing.T) {
	for _, tc := range []struct {
		offset string
		valid  bool
	}{
		{"+00:60", false}, {"-01:60", false}, {"+24:00", false}, {"-24:00", false},
		{"+00:59", true}, {"-23:59", true}, {"Z", true}, {"+01:00", true},
	} {
		t.Run(tc.offset, func(t *testing.T) {
			stamp := "2026-10-18T09:00:00" + tc.offset
			for _, body := range []string{
				`{"now":"` + stamp + `"}`,
				`{"facts":{"session_created_at":"` + stamp + `"}}`,
			} {
				var s Scenario
				err := StrictDecode([]byte(body), &s)
				if (err == nil) != tc.valid {
					t.Errorf("%s: err=%v, want valid=%t", body, err, tc.valid)
				}
				if tc.valid {
					want, err := time.Parse(time.RFC3339, stamp)
					got := s.Now
					if s.Facts.SessionCreatedAt != nil {
						got = *s.Facts.SessionCreatedAt
					}
					if err != nil || !got.Equal(want) {
						t.Errorf("timestamp changed: %s", body)
					}
				}
			}
		})
	}
}
