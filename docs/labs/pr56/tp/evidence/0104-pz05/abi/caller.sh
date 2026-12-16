set -eu
for mode in debug release; do
    echo "$mode"
    x86_64-linux-gnu-objdump -d -Mintel --no-show-raw-insn --disassemble=inspect_refunds /out/$mode | sed -n '/<inspect_refunds>:/,/^$/p'
done
