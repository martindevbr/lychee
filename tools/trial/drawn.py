# drawn.py TARGET: the reviewer's random programs and inputs in the checking mode, against the computer where that says something.
import sys,os,re,subprocess,time
from concurrent.futures import ThreadPoolExecutor
T=sys.argv[1]; L=os.path.abspath('target/release/lychee'); D='tools/trial/in/'
os.makedirs('target/r',exist_ok=True)
SIM='9=0@20 9=1@50 9=0@90 9=1@91 9=0@120 9=1@150 9=0@180 9=1@220 report'
def run(f,chip,mode='check',sim=None,sec=2400):
    t=time.time()
    try:
        p=subprocess.run([L,'test' if re.search(r'^fn main\(',open(f).read(),re.M) is None else 'run']+(['--target',T] if chip else [])+[f],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=sec,env={**os.environ,'LYCHEE_LOST':mode,'LYCHEE_SIM':sim or 'report'})
        return p.returncode,p.stdout.decode('utf8','replace'),time.time()-t
    except subprocess.TimeoutExpired: return 'time','',sec
def clean(s): return '\n'.join(l for l in s.split('\n') if not re.search('instructions; RAM|report of a trap|^handlers ',l))
def fuzz(job):
    name,s,turns,mode=job; src=open(D+name+'.lych').read().replace('SEED}','%d}'%(s*7919+3)).replace('TURNS',str(turns))
    c='target/r/%s_%d_%s_%s.lych'%(name,s,mode,T); open(c,'w').write(src); n=c.replace('.lych','_n.lych'); open(n,'w').write('\n'.join(l for l in src.split('\n') if '//CHIP' not in l))
    a=run(n,False); b=run(c,True,mode,SIM if name=='fuzz3' else None)
    same=a[1]==clean(b[1]); oom='out of memory' in b[1][-600:]
    k='LOST' if 'lost object used' in b[1] or b[0]==3 else 'TIME' if 'time' in (a[0],b[0]) else 'SAME' if same else 'OOM' if oom else 'DIFF'
    return '%s %s %s %s seed %d rc %s %s %ds %s%s'%(k,T,mode,name,s,a[0],b[0],b[2],'BLIND' if 'no search after' in b[1] else '','' if k=='SAME' else b[1].strip()[-500:].replace('\n',' | '))
def given(f):
    a=run(D+f,True,'1',SIM if f=='events.lych' else None); b=run(D+f,True,'check',SIM if f=='events.lych' else None)
    k='LOST' if 'lost object used' in b[1] or b[0]==3 else 'TIME' if 'time' in (a[0],b[0]) else 'SAME' if (a[0],clean(a[1]))==(b[0],clean(b[1])) else 'DIFF'
    return '%s %s given %s rc %s %s %d/%ds %s'%(k,T,f,a[0],b[0],a[2],b[2],'' if k=='SAME' else 'NORMAL '+a[1].strip()[-250:].replace('\n',' | ')+' CHECK '+b[1].strip()[-500:].replace('\n',' | '))
LAST=int(os.environ.get("LAST","40"))
jobs=[(n,s,t,'check') for n,t,c in(('fuzz',300,LAST),('fuzz2',300,LAST),('fuzz3',60,LAST)) for s in range(1,c+1)]
with ThreadPoolExecutor(4) as ex:
    for o in ex.map(given,sorted(f for f in os.listdir(D) if not f.startswith('fuzz'))): print('::'+o,flush=True)
    for o in ex.map(fuzz,jobs): print('::'+o,flush=True)
