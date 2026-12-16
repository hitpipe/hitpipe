//go:build linux && amd64 && cgo

.text
.globl count_refunds
.type count_refunds, @function
count_refunds:
    xor %eax, %eax
    test %rsi, %rsi
    je .Ldone
.Lnext:
    cmpq $0, (%rdi)
    je .Lskip
    inc %rax
.Lskip:
    add $8, %rdi
    dec %rsi
    jne .Lnext
.Ldone:
    ret
.size count_refunds, .-count_refunds
.section .note.GNU-stack,"",@progbits
