// resources is an isolated exercise in binary framing over an inherited pipe.
package main

import (
	"encoding/binary"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"syscall"
	"time"
)

const maxPayload = 1024

func writeFrame(w io.Writer, payload string, split bool) error {
	if len(payload) == 0 || len(payload) > maxPayload {
		return fmt.Errorf("payload must have 1..%d bytes", maxPayload)
	}
	header := binary.BigEndian.AppendUint16(nil, uint16(len(payload)))
	if !split {
		_, err := w.Write(append(header, payload...))
		return err
	}

	// Keep the first header byte, the second and the body in separate writes.
	// The delay makes the fragment boundaries observable in the Linux trace.
	for _, part := range [][]byte{header[:1], header[1:], []byte(payload)} {
		if _, err := w.Write(part); err != nil {
			return err
		}
		time.Sleep(75 * time.Millisecond)
	}
	return nil
}

func readFrame(r io.Reader) ([]byte, error) {
	var header [2]byte
	if _, err := io.ReadFull(r, header[:]); err != nil {
		if err == io.EOF {
			return nil, err // Only EOF before the first byte is a clean end.
		}
		return nil, fmt.Errorf("frame header: %w", err)
	}
	size := int(binary.BigEndian.Uint16(header[:]))
	if size == 0 || size > maxPayload {
		return nil, fmt.Errorf("invalid frame length %d (allowed 1..%d)", size, maxPayload)
	}
	payload := make([]byte, size)
	if _, err := io.ReadFull(r, payload); err != nil {
		if err == io.EOF {
			err = io.ErrUnexpectedEOF
		}
		return nil, fmt.Errorf("frame body: %w", err)
	}
	return payload, nil
}

func send(args []string, pipe *os.File) error {
	flags := flag.NewFlagSet("send", flag.ContinueOnError)
	split := flags.Bool("split", false, "write header bytes and body separately")
	fault := flags.String("fault", "", "exercise: oversize, truncated-header or truncated-body")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if *fault != "" {
		if flags.NArg() != 0 {
			return errors.New("--fault requires no payload arguments")
		}
		var partial []byte
		switch *fault {
		case "oversize":
			partial = binary.BigEndian.AppendUint16(nil, maxPayload+1)
		case "truncated-header":
			partial = []byte{0}
		case "truncated-body":
			partial = []byte{0, 3, 'x'}
		default:
			return fmt.Errorf("unknown fault %q", *fault)
		}
		_, err := pipe.Write(partial)
		return err
	}
	for _, payload := range flags.Args() {
		if err := writeFrame(pipe, payload, *split); err != nil {
			return err
		}
	}
	return nil
}

func receive(args []string, pipe *os.File, output io.Writer) error {
	flags := flag.NewFlagSet("receive", flag.ContinueOnError)
	stop := flags.Bool("stop-after-one", false, "exercise: close after publishing the first frame")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if flags.NArg() != 0 {
		return errors.New("receive takes no payload arguments")
	}
	for {
		payload, err := readFrame(pipe)
		if err == io.EOF {
			fmt.Fprintln(os.Stderr, "receive: eof")
			return nil
		}
		if err != nil {
			return err
		}
		if _, err := fmt.Fprintf(output, "frame=%q\n", payload); err != nil {
			return err
		}
		if *stop {
			fmt.Fprintln(os.Stderr, "receive: closed after one frame")
			return nil
		}
	}
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: resources send [--split] [--fault MODE] [PAYLOAD...] | receive [--stop-after-one]")
		os.Exit(2)
	}
	mode := os.Args[1]
	var err error
	switch mode {
	case "send":
		signal.Ignore(syscall.SIGPIPE) // Report EPIPE as a write error.
		err = errors.Join(send(os.Args[2:], os.Stdout), os.Stdout.Close())
	case "receive":
		err = errors.Join(receive(os.Args[2:], os.Stdin, os.Stdout), os.Stdin.Close())
	default:
		fmt.Fprintf(os.Stderr, "unknown mode %q\n", mode)
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "%s: %v\n", mode, err)
		os.Exit(1)
	}
}
