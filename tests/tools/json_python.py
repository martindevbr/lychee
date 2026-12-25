"""std/json against the json module of Python, on random, broken and shaped texts.

    python tests/tools/json_python.py SEED COUNT path/to/lychee

Expected differences: a number too large for a float is refused here, and json_decode looks at every value of a name that
stands twice, Python only at the last (`typed5-refuse`)."""
import json,random,subprocess,sys,math
from concurrent.futures import ThreadPoolExecutor
READER = r'''import "std/json"
struct K { z ?int }
struct N { a ?int  b ?str  c ?float  d ?[]int  e ?K  f ?bool }
fn hexv(c byte) int {
	if c >= 'a' { return int(c) - 87 }
	return int(c) - 48
}
fn unhex(s str) str {
	b := make([]byte, 0)
	for i in 0..len(s) / 2 { append(b, byte(hexv(s[2 * i]) * 16 + hexv(s[2 * i + 1]))) }
	return str(b)
}
fn one(t str) str {
	r := make([]str, 0)
	if j := try_(t) { append(r, json_text(j)) } else { append(r, "!") }
	k := json_decode[K]("{\"q\":" + t + ",\"z\":5}") or K{z: none}
	if z := k.z { append(r, "s${z}") } else { append(r, "!") }
	if x := ds(t) { append(r, json_encode(x)) } else { append(r, "!") }
	if x := di(t) { append(r, json_encode(x)) } else { append(r, "!") }
	if x := df(t) { append(r, json_encode(x)) } else { append(r, "!") }
	if x := dm(t) { append(r, json_encode(x)) } else { append(r, "!") }
	if x := dn(t) { append(r, json_encode(x)) } else { append(r, "!") }
	return join(r, "\t")
}
fn try_(t str) ?Json {
	r := json_parse(t) catch e { return none }
	return r
}
fn ds(t str) ?[]str {
	r := json_decode[[]str](t) catch e { return none }
	return r
}
fn di(t str) ?[]int {
	r := json_decode[[]int](t) catch e { return none }
	return r
}
fn df(t str) ?[]float {
	r := json_decode[[]float](t) catch e { return none }
	return r
}
fn dm(t str) ?map[str]int {
	r := json_decode[map[str]int](t) catch e { return none }
	return r
}
fn dn(t str) ?N {
	r := json_decode[N](t) catch e { return none }
	return r
}
fn main() {
	while line := read_line() { println(one(unhex(line))) }
}
'''

def bad(x): raise ValueError
def loads(t):
    return json.loads(t,parse_constant=bad)
R=random.Random(int(sys.argv[1])); N=int(sys.argv[2])
def st(d=0):
    k=R.random()
    o='"'
    for _ in range(R.choice([0,1,2,5,7,8,9,16,30])):
        o+=R.choice(['a','b','{','}','[',':',',','é','€','😀','\\n','\\t','\\"','\\\\','\\/','\\b','\\f','\\r','\\u0041','\\u00e9','\\ud83d\\ude00','\\ud83d','\\ude00','\\u0000','\x7f',' ','null','\u2028','\\ud83dx','\\ud83d\\u0041','\\uD83D\\uDE00'])
        if R.random()<.02: o+=R.choice(['\t','\n','\x00','\x1f','\\x','\\','\\u12','\\u12g4','\\U0041','\\\'','\\0','\\ ','\\\n','\\é','\\u+123','\\u 123','\\u-123','\\u0x1'])
    return o+'"'
def num():
    return R.choice(['0','-0','1','-1','12','1.5','-0.0','1e5','1E+5','1e-7','123456789012345678','9223372036854775807','-9223372036854775808','9223372036854775808','1e-400','0.1','100','0e1','0.0e0','5e-324','1.7976931348623157e308','%r'%R.gauss(0,1e6),str(R.randint(-10**20,10**20)),'%re%d'%(R.random(),R.randint(-30,30))]) if R.random()<.93 else R.choice(['01','-01','00','-','+1','.5','1.','1.e5','1e','1e+','0x1','1_0','--1','-.5','00.5','1.5.5','-00','012.5','NaN','Infinity','-Infinity','1a','0e','-0e+','٣','1e5.5','09'])
def ws(): return R.choice(['']*8+[' ','\n','\t','\r\n','  ']) if R.random()<.995 else R.choice(['\x0b','\x0c','\u00a0','\ufeff','/**/','//\n','\x00'])
def val(d,f=None):
    k=R.random()
    if d>3: k*=.7
    if k<.25: return st()
    if k<.55: return num()
    if k<.7: return R.choice(['true','false','null']) if R.random()<.97 else R.choice(['True','nul','nullx','tru','NULL','none','undefined'])
    if k<.85: return '['+','.join(ws()+val(d+1)+ws() for _ in range(R.randint(0,4)))+ws()+']'
    return '{'+','.join(ws()+R.choice([st(),'"a"','"b"','"c"','"d"','"e"','"f"','"z"','"\\u0061"'])+ws()+':'+ws()+val(d+1)+ws() for _ in range(R.randint(0,4)))+ws()+'}'
def shaped():
    k=R.randint(0,4); n=R.randint(0,5)
    if k==0: return '['+','.join(st() for _ in range(n))+']'
    if k==1: return '['+','.join(num() for _ in range(n))+']'
    if k==2: return '{'+','.join(st()+':'+num() for _ in range(n))+'}'
    if k==3: return '{'+','.join(R.choice(['"a":'+num(),'"b":'+st(),'"c":'+num(),'"d":['+num()+','+num()+']','"e":{"z":'+num()+'}','"f":true','"a":null','"q":'+val(2),'"e":{"y":'+val(3)+'}'])for _ in range(n))+'}'
    return ws()+num()+ws()
def mut(t):
    if not t: return t
    i=R.randrange(len(t)+1)
    k=R.randint(0,4)
    if k==0: return t[:i]+t[i+1:]
    if k==1: return t[:i]
    if k==2: return t[:i]+R.choice('{}[],:"\\0123-+.eE \n\t\x01ntfu/')+t[i:]
    if k==3: j=R.randrange(len(t)+1); return t[:min(i,j)]+t[max(i,j):]
    return t+R.choice([']','}',' x','1',',',' ','null','"'])
T=[]
for _ in range(N):
    t=shaped() if R.random()<.5 else val(0)
    if R.random()<.3: t=mut(t)
    T.append(t)
inp='\n'.join(t.encode().hex() for t in T)+'\n'
def run(p): 
    r=subprocess.run([p],input=inp.encode(),capture_output=True); 
    if r.returncode: print(p,'END',r.returncode,r.stderr[-300:])
    return r.stdout.decode('utf-8','replace').split('\n')
import os,tempfile
D=tempfile.mkdtemp()
open(os.path.join(D,'js.lych'),'w',newline='\n').write(READER)
EXE=os.path.join(D,'js.exe')
subprocess.run([os.path.abspath(sys.argv[3]),'build',os.path.join(D,'js.lych'),'-o',EXE],check=True)
new=run(EXE)
def norm(x,top=True):
    if isinstance(x,str): 
        return x.encode('utf-16','surrogatepass').decode('utf-16','replace')
    if isinstance(x,bool) or x is None: return x
    if isinstance(x,(int,float)):
        try: return float(x)
        except OverflowError: return math.inf
    if isinstance(x,list): return [norm(y) for y in x]
    return {norm(k):norm(v) for k,v in x.items()}
from collections import Counter,defaultdict
c=Counter(); ex=defaultdict(list)
def note(k,t,*a):
    c[k]+=1
    ex[k].append((len(t),t)+a)
if len(new)!=N+1: print('LINES',len(new))
for t,a in zip(T,new):
    a=a.split('\t')
    try: v=loads(t); ok=True
    except (ValueError,RecursionError): ok=False
    c['valid' if ok else 'invalid']+=1
    inf=ok and 'inf' in repr(norm(v))
    if ok!=(a[0]!='!'): note('parse-accept' if not ok else 'parse-refuse',t)
    elif ok and not inf:
        try: w=loads(a[0])
        except ValueError: note('text-broken',t,a[0]); w=None
        else:
            if norm(w)!=norm(v): note('parse-value',t,a[0])
    if ok!=(a[1]=='s5'):
        # the text may close the object itself
        try: q=loads('{"q":'+t+',"z":5}'); okk=q.get('z')==5
        except ValueError: okk=False
        if okk!=(a[1]=='s5'): note('skip',t,a[1])
    def typ(i,f):
        x=f(v) if ok else None
        if (x is None)!=(a[i]=='!'): note('typed%d-%s'%(i,'accept' if x is None else 'refuse'),t,a[i])
        elif x is not None and not inf and norm(loads(a[i]))!=norm(x): note('typed%d-value'%i,t,a[i])
    I=lambda x: isinstance(x,int) and not isinstance(x,bool) and -2**63<=x<2**63
    F=lambda x: isinstance(x,(int,float)) and not isinstance(x,bool)
    typ(2,lambda v: v if isinstance(v,list) and all(isinstance(x,str) for x in v) else None)
    typ(3,lambda v: v if isinstance(v,list) and all(I(x) for x in v) else None)
    typ(4,lambda v: v if isinstance(v,list) and all(F(x) for x in v) else None)
    typ(5,lambda v: v if isinstance(v,dict) and all(I(x) for x in v.values()) else None)
print(c)
for k in ex: print("==", k, *(ascii(e) for e in sorted(ex[k], key=lambda z: z[0])[:8]), sep="\n   ")
# A number that is too large is refused here (parse-refuse, skip, typed4-refuse), and of a name that stands twice every value counts.
sys.exit(any(k not in ('valid','invalid','parse-refuse','skip','typed4-refuse','typed5-refuse') for k in c) or len(new)!=N+1)
