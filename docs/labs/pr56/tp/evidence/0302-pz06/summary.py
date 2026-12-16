"""Recompute the complete protocol. Run with python3, assertions enabled."""
import json
from statistics import median

rows = [json.loads(s) for s in open("rows.ndjson")]
assert len(rows) == 297
assert all(r["OK"] and not r["Timeout"] and r["Exit"] == 0 and
           r["NS"] > 0 and r["KiB"] > 0 and r["PID"] > 0 and
           r["Stdout"] == '{"status":"VALID","reason":"FINANCIAL_ELIGIBILITY_ONLY"}\n' and
           r["Stderr"] == "start processing-contractcheck offline\nresult status=VALID reason=FINANCIAL_ELIGIBILITY_ONLY\n"
           for r in rows)

def series(phase, version, n, batches=1):
    group = [r for r in rows if (r["Phase"], r["Version"], r["Width"]) == (phase, version, n)]
    assert [(r["Batch"], r["Slot"]) for r in group] == [
        (b+1,i+1) for b in range(batches) for i in range(n)]
    return group

def stats(group):
    t = [r["NS"]/1e6 for r in group]
    m = median(t)
    rss = [r["KiB"]/1024 for r in group]
    return m, median(abs(x-m) for x in t), max(rss), min(t), max(t), min(rss)

print("A=4060506  B=31522ae  valid.json  processing-contractcheck --format json")
print("version  mode    batch.slot   PID    wall ms    peak MiB    exit  complete output")
for v in "AB":
    for n in (1,4):
        series("warm",v,n,3)
        for r in series("series",v,n,21):
            print(f'{v:8}  n={n}      {r["Batch"]:02}.{r["Slot"]}      {r["PID"]:5}    {r["NS"]/1e6:8.4f}    {r["KiB"]/1024:8.4f}    0     VALID + reason OK')
print("STRESS B=31522ae   valid.json   barrier launch   2 CPUs / 512 MiB")
print("phase     n    correct  errors  timeout    median ms     max ms     max RSS MiB")
for phase,n in [("stress",8),("stress",16),("stress",32),("control",1)]:
    group = series(phase,"B",n)
    m,_,rss,_,high,_ = stats(group)
    print(f'{phase:8} {n:2}    {len(group):2}/{n:<2}       0        0     {m:9.4f}  {high:9.4f}    {rss:10.4f}')
print("Control VALID + reason OK. Single limits 50 ms, 16 MiB:", "PASS" if m<=50 and rss<=16 else "FAIL")
print("QUALITY GATE v2   A=4060506 (reference)   B=31522ae (candidate)   trend only")
def gate(value,limit):
    return "PASS" if value<=limit else "REVIEW"
for n in (1,4):
    a,d,x,*_ = stats(series("series","A",n,21))
    b,_,y,*_ = stats(series("series","B",n,21))
    print("n =",n,"  complete:",21*n,"per version   A MAD ms =",round(d,6))
    print("metric          A          B      budget B   accept B   gate limit    regression")
    for name,old,new,budget,limit in [
        ("time ms",a,b,50 if n==1 else 100,a+max(a*.2,3*d)),
        ("RSS MiB",x,y,16,x+1)]:
        print(f'{name:8} {old:10.5f} {new:10.5f} {budget:10.1f}    {"PASS" if new<=budget else "FAIL":8} {limit:10.5f}    {gate(new,limit)}')
        assert gate(limit,limit)=="PASS" and gate(limit+.001,limit)=="REVIEW"
print("Boundary tests (4): equality PASS, +0.001 REVIEW")
for n in (1,4):
    for v in "AB":
        print(n,v,"median MAD peak min_ms max_ms min_RSS",*stats(series("series",v,n,21)))
