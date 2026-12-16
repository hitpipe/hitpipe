from pathlib import Path
import subprocess
s=Path('testdata/valid.json').read_bytes()
for name,old,new in [('normal','usd','usd'),('future','09:00:00','10:00:06'),('late','09:00:00','10:00:02'),('badbytes','cs_synthetic',b'cs_\xff'),('null','"facts": {','"facts": null, "other": {'),('subsecond','10:00:10Z','10:00:10.0000000001Z'),('negative','"amount_refunded": 0','"amount_refunded": -1'),('short','"case_synthetic"','""'),('blank','"case_synthetic"','"   "'),('surrogate','cs_synthetic',r'cs_\ud800')]:
 p=Path('/out')/(name+'.json')
 p.write_bytes(s.replace(old.encode(),new if type(new)==bytes else new.encode()))
 r=subprocess.run(['/out/base','--fixture',str(p),'--format','json'],capture_output=True)
 print(name,r.returncode,(r.stdout+r.stderr).decode().strip())
