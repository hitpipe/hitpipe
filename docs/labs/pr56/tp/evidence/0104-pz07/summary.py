import json,statistics as st,collections,pathlib,re,sys
root=pathlib.Path(__file__).parent
lines=(root/'series.log').read_text().splitlines()
assert lines[-1]=='PASS'
data=collections.defaultdict(dict)
for line in lines:
    if line.startswith('{'):
        d=json.loads(line)
        key=(d['N'],d['Name'])
        assert d['Round'] not in data[key] and d['NS']>0
        data[key][d['Round']]=d['NS']/d['Loops']/1e6
assert len(data)==16
for k in data:assert set(data[k])==set(range(-3,11))
section=sys.argv[1] if len(sys.argv)>1 else 'all'
print('Go 1.27.2 linux/arm64 | GOMAXPROCS=1 | warmup 3 + measured 11 | ms/batch')
print('SHA',(root/'measure.sha').read_text().strip())
def summary(n,name):
    x=[data[n,name][i] for i in range(11)]
    print('%-13s median=%10.6f  min=%10.6f  max=%10.6f'%(name,st.median(x),min(x),max(x)))
for n in [262147,4099]:
    if section=='4':break
    print(next(l.split(': ')[-1] for l in lines if f'N={n} ' in l))
    for name in {'1':['rows','project','column','project_scan'],'2':['column','pack','bits','pack_scan'],'all':['rows','project','column','project_scan','pack','bits','pack_scan']}[section]:
        summary(n,name)
if section in ('2','all'):
    print('objdump: packedCount / math/bits.OnesCount64')
    print('\n'.join(l.strip().expandtabs(2) for l in (root/'asm.txt').read_text().splitlines() if 'VCNT' in l or 'VUADDLV' in l))
if section in ('4','all'):
    print('1000 calls: fresh File.Read vs reuse of second snapshot by path')
    for name in ['fresh','reuse']:summary(1000,name)
    print('\n'.join(lines[lines.index(next(x for x in lines if x.startswith('static:'))):-2]))
if section=='all':
    load=(root/'load.log').read_text().splitlines()[1::3]
    print('loadavg(1m) samples:',len(load),'range',min(float(x.split()[0]) for x in load),max(float(x.split()[0]) for x in load))
