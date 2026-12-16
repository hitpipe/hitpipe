set -eu
cd /out
case "$1" in
1)
cat before.sha
grep -E 'session_created_at|completed_at|"now"' late.json
set -x
for i in 1 2 3; do qemu-x86_64 ./before --fixture late.json --format json; done
;;
2)
cat before.sha
for name in late future; do
  echo "GDB: bash trace.sh $name"
  bash trace.sh "$name" >"$name.trace" 2>&1
  grep -E '^([0-9]+[[:space:]]+.*(After\(now|return result|Before\(p.ActivationAt)|created -|Status |Reason |\{"status")' "$name.trace"
done
;;
3) python3 cases.py compare ;;
4) python3 cases.py trace ;;
esac
