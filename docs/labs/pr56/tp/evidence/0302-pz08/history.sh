#!/bin/bash
# Run from a full clone. Persist summaries only.
set -euo pipefail
tag=$1
sha=$(git rev-parse "$tag^{commit}")
test "$(git rev-parse --is-shallow-repository)" = false
date -u
echo "tag=$tag head=$sha"
echo "roots=$(git rev-list --max-parents=0 "$sha")"
echo "reachable=$(git rev-list --count "$sha") merges=$(git rev-list --count --merges "$sha")"
gitleaks version
echo "gitleaks git . --log-opts='-m $sha' --redact=100 --no-banner"
gitleaks git . --log-opts="-m $sha" --redact=100 --no-banner 2>&1 | grep -E 'commits scanned|scanned ~|no leaks found|leaks found:'
echo 'history exit=0'
# Include every distinct historical blob once, even if a diff was empty.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 - "$sha" "$tmp" <<'PY'
import sys,pathlib,subprocess
sha,out=sys.argv[1:]
objects=subprocess.check_output(['git','rev-list','--objects','--no-object-names',sha])
proc=subprocess.Popen(['git','cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
count=0
for obj in objects.splitlines():
    proc.stdin.write(obj+b'\n')
    proc.stdin.flush()
    name,kind,size=proc.stdout.readline().split()
    data=proc.stdout.read(int(size))
    assert name==obj and proc.stdout.read(1)==b'\n'
    if kind==b'blob':
        (pathlib.Path(out)/name.decode()).write_bytes(data)
        count+=1
proc.stdin.close()
assert proc.wait()==0
print("unique git blobs exported:",count)
PY
echo 'gitleaks dir <blobs> --redact=100 --no-banner'
report=$(mktemp)
trap 'rm -rf "$tmp" "$report"' EXIT
code=0
gitleaks dir "$tmp" --redact=100 --no-banner --report-format json --report-path "$report" 2>&1 | grep -E 'scanned ~|no leaks found|leaks found:' || code=$?
echo "blobs exit=$code"
test "$code" -le 1
python3 - "$report" "$sha" <<'PYEND'
import base64,json,sys,pathlib,subprocess,re
paths=dict(row.split(' ',1) for row in subprocess.check_output(['git','rev-list','--objects',sys.argv[2]],text=True).splitlines() if ' ' in row)
hits=json.load(open(sys.argv[1]))
for hit in hits:
    obj=pathlib.Path(hit['File']).name
    line=hit['StartLine']
    name=paths[obj]
    assert name.endswith('/go.sum') and hit['RuleID']=='generic-api-key'
    row=subprocess.check_output(['git','cat-file','blob',obj]).splitlines()[line-1]
    module,version,checksum=row.split()
    assert re.fullmatch(rb'h1:[a-zA-Z0-9+/]{43}=',checksum)
    assert len(base64.b64decode(checksum[3:],validate=True))==32
    assert module in (b'golang.org/x/oauth2',b'github.com/getkin/kin-openapi',b'github.com/speakeasy-api/openapi')
    assert hit['EndColumn']>len(module)+len(version)+20 and re.fullmatch(rb'v[0-9.]+',version)
    print("generic-api-key",name,line,"h1 digest (32 bytes), false positive")
print("classified",len(hits),"unresolved 0")
PYEND
