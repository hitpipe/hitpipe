//go:build linux && amd64 && cgo

package main

/*
#include <stdint.h>
#include <stddef.h>

uint64_t count_refunds(const uint64_t *amounts, size_t count);

static __attribute__((noinline))
void inspect_refunds(const uint64_t *a, size_t n, uint64_t *out) {
    *out = count_refunds(a, n);
}
*/
import "C"

import (
	"fmt"
	"unsafe"
)

func refunds(a []uint64) uint64 {
	var out C.uint64_t
	C.inspect_refunds((*C.uint64_t)(unsafe.Pointer(unsafe.SliceData(a))), C.size_t(len(a)), &out)
	return uint64(out)
}

func main() {
	a := []uint64{0, 100, 0, 250}
	for _, values := range [][]uint64{a, a[:2], nil} {
		fmt.Printf("amounts=%v refunds=%d\n", values, refunds(values))
	}
}
