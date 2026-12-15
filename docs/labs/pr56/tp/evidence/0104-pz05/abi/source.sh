set -eu
cd /src/cmd/refund-count-lab
grep -nE 'uint64_t count_refunds|out = count_refunds|C.inspect_refunds|a := ' main.go
cat -n count.S
