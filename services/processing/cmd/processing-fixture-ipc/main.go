//go:build unix

// processing-fixture-ipc demonstrates a bounded fixture exchange over a local pipe.
package main

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input"
)

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}

func run(args []string) error {
	if len(args) == 0 {
		return errors.New("USAGE: send or receive")
	}
	switch args[0] {
	case "send":
		flags := flag.NewFlagSet("send", flag.ContinueOnError)
		flags.SetOutput(io.Discard)
		chunk := flags.Int("chunk", 0, "maximum bytes per payload write")
		pause := flags.Duration("pause", 0, "delay between payload fragments")
		gap := flags.Duration("gap", 0, "delay between frames")
		if flags.Parse(args[1:]) != nil || flags.NArg() == 0 || *chunk < 0 || *pause < 0 || *gap < 0 {
			return errors.New("INVALID_SENDER_ARGUMENTS")
		}
		signal.Ignore(syscall.SIGPIPE)
		defer os.Stdout.Close()
		return send(os.Stdout, flags.Args(), *chunk, *pause, *gap)
	case "receive":
		flags := flag.NewFlagSet("receive", flag.ContinueOnError)
		flags.SetOutput(io.Discard)
		limit := flags.Int("limit", 0, "stop after this many valid frames, or zero for EOF")
		if flags.Parse(args[1:]) != nil || flags.NArg() != 0 || *limit < 0 {
			return errors.New("INVALID_RECEIVER_ARGUMENTS")
		}
		defer os.Stdin.Close()
		return receive(os.Stdin, os.Stdout, *limit)
	default:
		return errors.New("INVALID_ROLE")
	}
}

func send(out io.Writer, paths []string, chunk int, pause, gap time.Duration) error {
	for i, path := range paths {
		if i > 0 {
			time.Sleep(gap)
		}
		scenario, err := input.Read(path)
		if err != nil {
			return err
		}
		body, err := json.Marshal(scenario)
		if err != nil || len(body) == 0 || len(body) > input.MaxBytes {
			return errors.New("FRAME_SIZE_OR_ENCODING")
		}
		if err := writeFrame(out, body, chunk, pause); err != nil {
			if errors.Is(err, syscall.EPIPE) {
				return errors.New("FRAME_WRITE: EPIPE")
			}
			return errors.New("FRAME_WRITE")
		}
		fmt.Fprintf(os.Stderr, "sent=%d bytes=%d\n", i+1, len(body))
	}
	return nil
}

func writeFrame(out io.Writer, body []byte, chunk int, pause time.Duration) error {
	var header [4]byte
	binary.BigEndian.PutUint32(header[:], uint32(len(body)))
	if err := writeExact(out, header[:]); err != nil {
		return err
	}
	if chunk == 0 {
		chunk = len(body)
	}
	for len(body) > 0 {
		n := min(chunk, len(body))
		if err := writeExact(out, body[:n]); err != nil {
			return err
		}
		body = body[n:]
		if len(body) > 0 {
			time.Sleep(pause)
		}
	}
	return nil
}

func writeExact(out io.Writer, data []byte) error {
	n, err := out.Write(data)
	if err == nil && n != len(data) {
		return io.ErrShortWrite
	}
	return err
}

func receive(in io.Reader, out io.Writer, limit int) error {
	count := 0
	for limit == 0 || count < limit {
		var header [4]byte
		if _, err := io.ReadFull(in, header[:]); err != nil {
			if errors.Is(err, io.EOF) {
				_, err := fmt.Fprintf(out, "EOF frames=%d\n", count)
				return err
			}
			return errors.New("FRAME_TRUNCATED_HEADER")
		}
		size := binary.BigEndian.Uint32(header[:])
		if size == 0 || size > input.MaxBytes {
			return errors.New("FRAME_SIZE")
		}
		body := make([]byte, size)
		if _, err := io.ReadFull(in, body); err != nil {
			return errors.New("FRAME_TRUNCATED_PAYLOAD")
		}
		var scenario input.Scenario
		if err := input.StrictDecode(body, &scenario); err != nil {
			return errors.New("FRAME_JSON")
		}
		count++
		if _, err := fmt.Fprintf(out, "frame=%d bytes=%d sha256=%x\n", count, len(body), sha256.Sum256(body)); err != nil {
			return err
		}
	}
	_, err := fmt.Fprintf(out, "LIMIT frames=%d\n", count)
	return err
}
