set -eu
for mode in debug release; do
 echo "$mode"
 bash /out/trace.sh "$mode" three.gdb 2>&1 | grep -E 'hit Breakpoint|^68|^\$1|^=>|^   0x|optimized out' | sed -E 's|github.com/hitpipe/hitpipe/services/processing/internal/adapters/fixtures/input[.]||g'
done
