"""Recompute the evidence for the two pinned candidates. Missing inputs stop execution."""
from pathlib import Path
import hashlib, json, re, sys, subprocess, tarfile

root = Path(__file__).resolve().parent
packages = Path(sys.argv[1])
name = 'processing-1.0.1-linux-arm64'
def require(ok):
    if not ok:
        raise ValueError("inconsistent evidence: no transfer")
def git(*args):
    return subprocess.check_output(['git','-C',root,*args],text=True).strip()
def records(path):
    decoder = json.JSONDecoder()
    s = path.read_text().strip()
    while s:
        item, pos = decoder.raw_decode(s)
        yield item
        s = s[pos:].lstrip()

inv, gate, identity = [], [], []
for rc in ['rc1','rc2']:
    tag = '0302-pz08-tp-'+rc
    d = root/'raw'/rc
    installed = d/'installed'
    def read(fn):
        return json.loads((d/fn).read_text())
    sha = git('rev-parse',tag+'^{commit}')
    artifact = read('artifact.json')
    run = artifact['workflow_run']
    require(sha==run['head_sha'])
    ci = read('ci.json')
    require(len(ci)>=2 and all(r['headSha']==sha and r['conclusion']=='success' for r in ci))
    require(run['id'] in [r['databaseId'] for r in ci])
    mut=read('mutations.json')
    require(mut['baseline_sha']==sha and mut['clean'] and mut['detected']==mut['compiled']==6)
    package = packages/rc/(name+'.tar.gz')
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    require(digest==(d/(name+'.tar.gz.sha256')).read_text().split()[0])
    files = {f:h for h,f in (s.split() for s in (d/'files.sha256').read_text().splitlines())}
    with tarfile.open(package) as archive:
        require({m.name for m in archive if m.isfile()}=={name+'/'+f for f in files})
        for f,h in files.items():
            require(hashlib.sha256(archive.extractfile(name+'/'+f).read()).hexdigest()==h)
        version=archive.extractfile(name+'/VERSION').read().decode().splitlines()
    source=git('log','-1','--format=%H',sha,'--',':(top)services/processing')
    require(version==['version=1.0.1','source='+source])
    identity.extend([f"{tag}  build {run['id']}  artifact {artifact['id']}",
                     f"tag commit {sha}",f"source     {source}",package.name,"SHA256 "+digest+" OK"])
    info=(d/'buildinfo.txt').read_text()
    go=info.splitlines()[0].split()[-1]
    require('CGO_ENABLED=0' in info and 'GOARCH=arm64' in info)
    imports={line.split()[0] for line in (d/'imports.txt').read_text().splitlines()}
    require('encoding/json' in imports and len((d/'modules.txt').read_text().splitlines())==1)
    report=list(records(d/'scan.json'))
    cfg=report[0]['config']
    require(cfg['scan_mode']=='binary' and cfg['scanner_version']=='v1.11.0')
    ids={r['osv']['id'] for r in report if 'osv' in r}
    hits={r['finding']['osv'] for r in report if 'finding' in r}
    require(len(ids)>0 and hits<=ids)
    paths={h:{t['package'] for r in report if r.get('finding',{}).get('osv')==h for t in r['finding']['trace'] if 'package' in t} for h in hits}
    relevant={h for h in paths if not paths[h] or paths[h]&imports}
    inv.append(f"{tag}  Processing 1.0.1  {go}  {len(files)} files  {len(imports)} imports")
    inv.append(f"govulncheck {cfg['scanner_version']} binary  DB {cfg['db_last_modified']}")
    inv.append(f"unique OSV records {len(ids)}  matched IDs {len(hits)}  relevant {len(relevant)}")
    for h in sorted(paths):
        inv.append(h+' '+('HOLD '+','.join(sorted(paths[h]&imports)) if h in relevant else 'outside import graph'))
    if not hits: inv.append('No finding records. PASS for the checked Go binary.')
    history=(d/'history-reviewed.log').read_text()
    require('head='+sha in history and 'history exit=0' in history and 'classified 3 unresolved 0' in history)
    for mode in ['slim','observe']:
        log=(installed/(mode+'.log')).read_text()
        require(log.endswith('exit=0\n') and files['processing-contractcheck']+'  /usr/local/lib/hitpipe/processing-contractcheck' in log)
        require('version=1.0.1 commit='+source+' dirty=false buildmode=release' in log)
    events=set()
    for case,n in zip(['normal','below','edge','over','repeat','control'],[1195,1048575,1048576,1048577,1048577,1195]):
        row=read('installed/'+case+'.json')
        require(row['size']==n and row['sha_before']==row['sha_after'] and row['opens']==row['closes'])
        trace=(installed/(case+'.trace')).read_text()
        if n>1048576:
            require(row['exit']==2 and row['read_bytes']==0 and 'read(' not in trace)
            require(row['event_id'] and 'FIXTURE_TOO_LARGE id='+row['event_id'] in (installed/(case+'.stderr')).read_text())
            require((installed/(case+'.stdout')).stat().st_size==0)
            events.add(row['event_id'])
        else:
            require(row['exit']==0 and row['result']=='VALID' and row['read_bytes']==2*n)
    require(len(events)==2)
    perf=(installed/'performance.log').read_text()
    metrics=[l for l in perf.splitlines() if l.startswith(('time ms','RSS MiB'))]
    rows=list(records(installed/'rows.ndjson'))
    require(len(rows)==297 and all(r['OK'] for r in rows) and len(metrics)==4)
    require(all(l.split()[-3]=='PASS' for l in metrics) and '16 MiB: PASS' in perf)
    trend='REVIEW' if any(l.endswith('REVIEW') for l in metrics) else 'PASS'
    require(all(digest in (root/f).read_text() or rc=='rc1' for f in ('guide.md',)))
    require(all(tag in (root/f).read_text() for f in ['quality.md'] if rc=='rc2'))
    gate.extend([tag+'  '+sha[:12]+'  build '+str(run['id']),
        'Identity PASS   CI PASS   Mutation 6/6   History PASS (3 classified)',
        'Install PASS    TP-SEC-07 6/6   Quality Gate v2 PASS   Trend '+trend,
        'Package + quality report + guide PRESENT',
        'Composition FAIL   HOLD   '+','.join(sorted(relevant)) if relevant else 'Composition PASS   TRANSFER   offline training only'])
for f,lines in [('identity',identity),('inventory',inv),('gate',gate)]:
    (root/(f+'.log')).write_text('\n'.join(lines)+'\n')
    print(*lines,sep='\n')
