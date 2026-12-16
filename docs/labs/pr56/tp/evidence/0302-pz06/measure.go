// Linux only. One independent wait4 record per child.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"sync"
	"syscall"
	"time"
)

type Row struct {
	Phase, Version                string
	Width, Batch, Slot, PID, Exit int
	Started                       time.Time
	NS, KiB                       int64
	Timeout, OK                   bool
	Stdout, Stderr                string
}

func batch(phase, v string, n, i int) bool {
	rows := make([]Row, n)
	start := make(chan struct{})
	var ready, done sync.WaitGroup
	ready.Add(n)
	done.Add(n)
	for j := range rows {
		go func(j int) {
			defer done.Done()
			var out, errout bytes.Buffer
			ready.Done()
			<-start
			ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
			defer cancel()
			cmd := exec.CommandContext(ctx, "./"+v, "--fixture", "valid.json", "--format", "json")
			cmd.Stdout = &out
			cmd.Stderr = &errout
			t := time.Now()
			err := cmd.Run()
			dt := time.Since(t)
			r := Row{Phase: phase, Version: v, Width: n, Batch: i, Slot: j + 1, Started: t, NS: dt.Nanoseconds(), Timeout: ctx.Err() != nil, Exit: -1, Stdout: out.String(), Stderr: errout.String()}
			if cmd.ProcessState != nil {
				r.PID = cmd.ProcessState.Pid()
				r.Exit = cmd.ProcessState.ExitCode()
				r.KiB = cmd.ProcessState.SysUsage().(*syscall.Rusage).Maxrss
			}
			if cmd.Process == nil {
				r.Stderr = fmt.Sprint(err)
			}
			r.OK = err == nil && !r.Timeout && r.KiB > 0 && r.Stdout == "{\"status\":\"VALID\",\"reason\":\"FINANCIAL_ELIGIBILITY_ONLY\"}\n" && r.Stderr == "start processing-contractcheck offline\nresult status=VALID reason=FINANCIAL_ELIGIBILITY_ONLY\n"
			rows[j] = r
		}(j)
	}
	ready.Wait()
	close(start)
	done.Wait()
	ok := true
	for _, r := range rows {
		if err := json.NewEncoder(os.Stdout).Encode(r); err != nil {
			panic(err)
		}
		ok = ok && r.OK
	}
	return ok
}
func main() {
	for _, n := range []int{1, 4} {
		for i := 1; i <= 24; i++ {
			phase, k := "series", i-3
			if i <= 3 {
				phase, k = "warm", i
			}
			order := []string{"A", "B"}
			if i%2 == 0 {
				order = []string{"B", "A"}
			}
			for _, v := range order {
				if !batch(phase, v, n, k) {
					os.Exit(1)
				}
			}
		}
	}
	ok := true
	for _, n := range []int{8, 16, 32} {
		if !batch("stress", "B", n, 1) {
			ok = false
			break
		}
	}
	if !batch("control", "B", 1, 1) || !ok {
		os.Exit(1)
	}
}
