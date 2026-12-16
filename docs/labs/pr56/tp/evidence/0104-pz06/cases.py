from pathlib import Path
import subprocess,sys,json
mode=sys.argv[1]
root=Path('/out')
def check(binary,name,trace=False):
    cmd=['qemu-x86_64','./'+binary,'--fixture',name+'.json','--format','json']
    if trace: cmd.append('--trace-timeline')
    p=subprocess.run(cmd,cwd=root,capture_output=True,text=True)
    data=json.loads(p.stdout)
    print(name, 'exit='+str(p.returncode),data['status'],data['reason'],flush=True)
    assert p.returncode==0
    if trace:
        lines=[l for l in p.stderr.splitlines() if l.startswith('stage=')]
        assert len(lines)==1
        print(lines[0])
    return data['status'],data['reason']
valid=('VALID','FINANCIAL_ELIGIBILITY_ONLY')
bad=('INCOMPLETE','INVALID_FACT')
if mode=='initial':
    print('qemu-x86_64 ./before --fixture <name>.json --format json')
    for name in ['normal','late','future']:
        for _ in range(3): assert check('before',name)==(bad if name=='future' else valid)
else:
    for binary in (['before','after'] if mode=='compare' else ['after']):
        print(binary,(root/(binary+'.sha')).read_text().strip())
        for name in ['normal','equal','late','future']:
            got=check(binary,name,mode=='trace')
            expected=bad if name in ['late','future'] else valid
            if mode=='compare':print('  expected',*expected,'PASS' if got==expected else 'FAIL')
            assert got==(valid if binary=='before' and name=='late' else expected)
