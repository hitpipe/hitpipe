set -eux
date -u
uname -srmp
go version
qemu-x86_64 --version
gdb-multiarch --version | head -1
cat /out/before.sha
sha256sum /out/before testdata/valid.json
sed 's/T09:00:00Z/T10:00:01Z/' testdata/valid.json >/out/equal.json
sha256sum /out/{normal,equal,late,future}.json
python3 /out/cases.py initial
for input in late future normal equal; do
    bash /out/trace.sh "$input"
done
