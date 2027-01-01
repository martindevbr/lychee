# suites.py TARGET PART PARTS: every suite and program, normal and LYCHEE_LOST=check, with 64 MB and with the memory of a board.
import sys,os,re,time,subprocess
sys.path.insert(0,'tests/tools')
T,part,parts=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
os.environ['CHIP_TARGET']=T
import chip,wasm
from concurrent.futures import ThreadPoolExecutor
fs=sorted(chip.suites()+chip.programs())[part::parts]
def run(f,test,env,sec):
    t=time.time()
    try:
        p=subprocess.run([chip.lyc(),'test' if test else 'run','--target',T,f],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=sec,env=env,cwd=chip.ROOT)
        return p.returncode,p.stdout.decode('utf8','replace'),time.time()-t
    except subprocess.TimeoutExpired: return 'time','',sec
def one(f):
    n=os.path.relpath(f,chip.ROOT).replace(os.sep,'/'); src=open(f,encoding='utf8').read()
    test=re.search(r'^fn main\(',src,re.M) is None; use=n; gone=0; out=[]
    base={**chip.ENV,'LYCHEE_OPT':'','LYCHEE_SIM':'90000000000000'}
    while True:
        a=run(use,test,{**base,'LYCHEE_LOST':'1'},1500)
        lines=[int(m) for m in re.findall(re.escape(use)+r':(\d+):\d+ E051',a[1])] if test else []
        if not lines: break
        src,k=wasm.without(src,lines); gone+=k
        use=os.path.dirname(n)+'/chip_part_'+T+'_'+os.path.basename(n)
        open(use,'w',encoding='utf8').write(src)
    for ram in ('big','board'):
        env=dict(base)
        if ram=='board':
            env.pop('LYCHEE_RAM'); env.pop('LYCHEE_STACK')
            a=run(use,test,{**env,'LYCHEE_LOST':'1'},1500)
        b=run(use,test,{**env,'LYCHEE_LOST':'check'},4000) if a[0] in (0,1,2,3) and not (ram=='board' and a[0]) else ('not run','',0)
        k='SAME' if a[0]==b[0] and (test or a[1]==b[1]) else 'DIFF'
        if b[0]=='not run': k='NORUN'
        if 'time' in (a[0],b[0]): k='TIME'
        if 'lost object used' in b[1] or 'damaged' in b[1] or b[0]==3: k='LOST'
        s=[x for x in a[1].split('\n') if x.startswith('tests:')]
        out.append(' '.join(map(str,(k,T,ram,n,a[0],b[0],'%d/%ds'%(a[2],b[2]),(s or [''])[-1],'(%d left out)'%gone if gone else '','BLIND' if 'no search after' in b[1] else '',a[1].strip()[-250:].replace('\n',' | ') if k=='NORUN' or a[0] else '',' CHECK: '+b[1].strip()[-700:].replace('\n',' | ') if k not in('SAME','NORUN') else ''))))
    return out
with ThreadPoolExecutor(4) as ex:
    for o in ex.map(one,fs):
        for l in o: print('::'+l,flush=True)
