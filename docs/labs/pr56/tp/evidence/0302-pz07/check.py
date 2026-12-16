"""Offline regression protocol. Run only via run.sh with assertions enabled."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

mode, sha = sys.argv[1:]
assert mode in ('before', 'after') and __debug__
seed = Path('testdata/valid.json').read_bytes()
limit = 1 << 20
cases = [('normal', len(seed)), ('below', limit-1), ('edge', limit),
         ('over', limit+1), ('repeat', limit+1), ('control', len(seed))]
out = Path('/out')
path = Path('/tmp/fixture.json')
ids = set()
print(mode, sha)
print('case      bytes   exit   read_B  open/close  SHA256    result')
for case, size in cases:
    data = seed.ljust(size, b' ')
    assert len(data) == size and json.loads(data) == json.loads(seed)
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    trace = out / (case+'.trace')
    cmd = ['strace','-f','-yy','-s','0','-e','trace=openat,read,close,fstat,newfstatat,statx',
           '-P',str(path),'-o',str(trace),'/tmp/check','--fixture',str(path),'--format','json']
    proc = subprocess.run(cmd, capture_output=True, timeout=15)
    for name in ('stdout','stderr'):
        (out/(case+'.'+name)).write_bytes(getattr(proc,name))
    text = trace.read_text()
    opened = len(re.findall(r'openat\(.* = \d+<',text))
    closed = len(re.findall(r'close\(.* = 0',text))
    reads = re.findall(r'\bread\(.* = (\d+)',text)
    total = sum(map(int,reads))
    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert after == digest and opened == closed > 0, text
    start = b'start processing-contractcheck offline\n'
    assert proc.stderr.startswith(start)
    rest = proc.stderr[len(start):]
    event_id = None
    if size <= limit:
        assert proc.returncode == 0 and total == 2*size and opened == 2
        assert proc.stdout == b'{"status":"VALID","reason":"FINANCIAL_ELIGIBILITY_ONLY"}\n'
        assert rest == b'result status=VALID reason=FINANCIAL_ELIGIBILITY_ONLY\n'
        result = 'VALID'
    else:
        assert proc.returncode == 2 and not proc.stdout and opened == 1
        if mode == 'before':
            assert total == limit+1 and rest == b'FIXTURE_SIZE_OR_READ\n'
            result = 'FIXTURE_SIZE_OR_READ'
        else:
            assert not re.search(r'\bread\(',text) and 'st_size=1048577' in text
            match = re.fullmatch(rb'FIXTURE_TOO_LARGE id=([A-Z2-7]{26,})\n',rest)
            assert match and match[1] not in ids
            ids.add(match[1])
            event_id = match[1].decode()
            result = 'FIXTURE_TOO_LARGE'
    row = dict(case=case, size=size, argv=cmd, exit=proc.returncode, read_bytes=total,
               opens=opened, closes=closed, sha_before=digest, sha_after=after,
               result=result, event_id=event_id)
    (out/(case+'.json')).write_text(json.dumps(row,indent=2)+'\n')
    print(f'{case:8} {size:7}   {proc.returncode}   {total:8}     {opened}/{closed}      same      {result}')
    if event_id:
        print('  id='+event_id+'  stdout=empty  descriptor=closed')
print('PASS: exact stdout/stderr allowlist, hashes and descriptor balance')
