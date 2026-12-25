"""Random programs with `x := []` or `x := {}`, each beside the same program with the type written out.

    python tests/tools/open_types_pairs.py FROM TO path/to/lychee

Both must give the same executable. Two differences are none: `mark`, the header of a list of references says so from the
start, and `cap`, the room of an empty []bool. DIFF is an error of the compiler; `e018` is a first use that shows no type.
OPENONLY and OTHER are to be looked at: there a use fits only one of the two types. Failing pairs stay in target/open_types.
The exit code is 1 when a pair differs, when the messages of a pair with errors differ, or when the compiler dies."""
import subprocess,sys,itertools,os,hashlib,random
from concurrent.futures import ThreadPoolExecutor
L=os.path.abspath(sys.argv[3]) if len(sys.argv)>3 else "lychee"
H=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","target","open_types")
PRE='''import "std/json"
struct S { a int  t str  xs []str }
struct G { items ELEM  o ?ELEM  n int }
enum En { A(ELEM)  B }
fn mk(n int) S { return S{a: n, t: "t${n}", xs: ["x${n}"]} }
fn take(x ELEM) int { return len(x) }
fn takeo(x ?ELEM) int { if y := x { return len(y) }
	return -1 }
fn two(x ELEM, y ELEM) int { return len(x) + len(y) }
fn idg[T](x T) T { return x }
fn firstg[T](x []T) int { return len(x) }
fn addg[T](x []T, v T) { append(x, v) }
fn may(b bool) !ELEM { if b { fail "no" }
	return NEWVAL }
fn work(x ELEM, k int) { if len(x) > 90 { println("${k}") } }
'''
LT={'int':['1','len("ab")','n'], 'str':['"a${n}"','"lit"'], 'float':['1.5'], 'bool':['n > 1'],
 'S':['mk(n)','S{a: n, t: "q", xs: []}'], '[]int':['[n, 2]'], '[]str':['["a${n}"]','split("a,b", ",")'], 'map[str][]str':['{"k${n}": ["v"]}'],
 '[][]S':['[[mk(n)]]'], '?str':[], 'fn(int) int':['(z int) => z + n']}
LT['int'][2]='n'
# `m[k] or VALUE` shows the type of a map
ORS={'int':'0','float':'0.0','str':'""','bool':'false'}
def uses(ismap,T,rnd):
    v=lambda: rnd.choice(LT[T])
    if ismap: E='map[str]'+T; new='{"nk": %s}'%v(); b=['X["k"] = %s'%v(),'X["k${n}"] = %s'%v(),'println("${has(X, "k")}")','delete(X, "k")','for k, q in X { println(k) }','println("${len(keys(X))}")','if q := X["k"] { println("q") }','X["k"] = %s\n\tX["j"] = %s'%(v(),v()),'if has(X, "k") { println("h") }','if !X.has("q${n}") { X["q${n}"] = %s }'%v(),'println("${contains(X, "k")}")','if has(X, "k${n}") { delete(X, "k${n}") }','if has(X, "k${len(X)}") { println("n") }']
    else:
        E='[]'+T; new='[%s]'%v()
        b=['append(X, %s)'%v(),'append(X, %s, %s)'%(v(),v()),'append(X, [%s]...)'%v(),'X.append(%s)'%v(),'append(X, X...)','append(X, X)','append(X, Y)','append(Y, X)','append(X, Y...)','addg(X, %s)'%v(),'println("${firstg(X)}")','for q in X { println("i") }','for i, q in X { println("${i}") }','println("${len(X[0..0])}")','X[0] = %s'%v(),'println("${len([X, [%s]])}")'%v(),'X = append(X, %s)'%v(),'push(X, %s)'%v(),'reverse(X)','if len(X) > 0 { pop(X) }','X = X[..]','append(X, [])','append(X, []...)','c := X[..]\n\tprintln("${len(c)}")','append([%s], X...)'%v(), 'println("${len(map(X, q => 1))}")','println("${len(filter(X, q => true))}")','append(X, X[0])']
    if ismap and T in ORS: b+=['X["k"] = X["k"] or %s'%ORS[T],'X["k${n}"] = (X["k${n}"] or %s) + %s'%(ORS[T],v()) if T!='bool' else 'X["k"] = !(X["k"] or false)','println("${X["j"] or %s}")'%ORS[T],'if (X["k"] or %s) == %s { println("d") }'%(ORS[T],ORS[T])]
    b+=['println("${len(X)}")','println("${X}")','println(str(X))','X = NEWVAL','X = Y','Y = X','X = []' if not ismap else 'X = {}','println("${take(X)}")','println("${takeo(X)}")','println("${two(X, Y)}")','println("${two(X, X)}")','g = G{items: X, n: 1}','g.items = X','g.o = X','e = A(X)','w := idg(X)\n\tprintln("${len(w)}")','w := X\n\tprintln("${len(w)}")','f := () => len(X)\n\tprintln("${f()}")','f := () => take(X)\n\tprintln("${f()}")','t := spawn(work, X, 2)\n\twait(t)','X = may(n > 2) or Y','X = may(n > 2) or X','X = may(n > 2)?','X = may(true) catch er { return NEWVAL }','send(ch, X)','all["z"] = X','append(lol, X)','lol[0] = X','if n > 3 { return X }','fail "x${len(X)}"' ,'println("${X == Y}")','println("${X == NEWVAL}")','println("${X == X}")','if n > 50 { fail "no" }','r := attempt(() => { Y = Y })','select_ := n','tup := {"a": X}\n\tprintln("${len(tup)}")','tup := [X]\n\tprintln("${len(tup)}")','tup := [X, X]\n\tprintln("${len(tup)}")','tup := [X, Y]\n\tprintln("${len(tup)}")','live := json_encode(X)\n\tprintln(live)','assert len(X) < 90','assert X == NEWVAL','X','o := X or Y','X?','g = G{items: NEWVAL, o: X, n: 2}','match X { else { } }','println(X)','while len(X) < 2 { X = NEWVAL\n\t\tbreak }','var z ELEM = X\n\tprintln("${len(z)}")','var z ?ELEM = X\n\tprintln("${z == none}")']
    return E,new,b
WRAP=['%s','if n > 1 { %s }','if n > 1 { %s } else { println("no") }','for i9 in 0..0 { %s }','for i9 in 0..3 { %s }','while n > 40 { %s\n\t\tbreak }','if true { X9 := 1\n\t\t%s }','match e { A(_) { %s }  B { } }','{ %s }']
def prog(rnd,k):
    ismap=rnd.random()<.35; T=rnd.choice([t for t in LT if LT[t]])
    E,new,b=uses(ismap,T,rnd)
    n=rnd.randint(1,4); body=[]
    first=['println("${take(X)}")','X = NEWVAL','X = Y','g.items = X','e = A(X)','send(ch, X)','lol[0] = X','g.o = X','if n > 3 { return X }','println("${takeo(X)}")']+([b[0],b[1],b[3],b[7]]+[u for u in b if 'has(' in u or '] or ' in u] if ismap else [b[0],b[1],b[2],b[3],b[17]])
    for i in range(n):
        u=rnd.choice(first if i==0 and rnd.random()<.7 else b)
        # names of helpers stay apart
        w=rnd.choice(WRAP[:8]) if rnd.random()<.45 else '%s'
        if w=='%s' and (':= ' in u): u='if true { %s }'%u
        body.append('\t'+w.replace('%s',u.replace('X9','X9')).replace('X9','q9'))
    typed= 'var x %s = %s'
    head='\tvar y ELEM = NEWVAL\n\tg := G{items: y, n: 0}\n\te := A(y)\n\tch := make(chan ELEM, 90)\n\tall := {"y": y}\n\tlol := [y]\n'
    yopen=rnd.random()<.12
    def make(op):
        em='{}' if ismap else '[]'
        d='\tx := '+em if op else (('\tvar x ELEM = {}') if ismap else '\tvar x ELEM = []')
        d2=''
        if yopen:
            d2='\n\ty2 := '+em if op else (('\n\tvar y2 ELEM = {}') if ismap else '\n\tvar y2 ELEM = []')
        bb='\n'.join(body)
        import re
        bb=re.sub(r'\bX\b','x',bb); bb=re.sub(r'\bY\b','y2' if yopen else 'y',bb)
        gen=k%3==0
        s=PRE+('fn run%s(n int%s) !ELEM {\n'%(('[Q]',', qq Q') if gen else ('','')))+head+d+d2+'\n'+bb+'\n\tif len(all) > 90 { println("${g} ${e} ${len(lol)}")\n\t\tsend(ch, y) }\n\treturn x\n}\nfn main() {\n\tfor i in 1..6 {\n\t\tr := run(i%s) catch err { println("f")\n\t\t\tcontinue }\n\t\tprintln("${len(r)}")\n\t}\n\tprintln("${live_objects()}")\n}\n'%(', "s"' if gen else '')
        return s.replace('NEWVAL',new.replace('n)','7)').replace('${n}','7').replace('[n','[7').replace('+ n','+ 7').replace('a: n','a: 7').replace('n > 1','7 > 1') if False else 'newv(1)').replace('fn take(','fn newv(n int) ELEM { return %s }\nfn take('%new).replace('ELEM',E)
    return make(True),make(False)
OPTS=['','','none','inline','borrow','cycles','consts','copies','dce','rc','reuse','fields','parts','vectors']
def one(seed):
    import re
    rnd=random.Random(seed); a,b=prog(rnd,seed); r=[]
    for nm,s in(('a',a),('b',b)):
        d=H+'/%s%d'%(nm,seed); os.makedirs(d,exist_ok=True); open(d+'/p.lych','w',newline='\n').write(s)
        out=d+'/p.bin'
        if os.path.exists(out): os.remove(out)
        p=subprocess.run([L,'build','p.lych','--target','linux','-o','p.bin'],cwd=d,capture_output=True,text=True,timeout=60,env=dict(os.environ,**({'LYCHEE_OPT':OPTS[seed%len(OPTS)]} if OPTS[seed%len(OPTS)] else {})))
        r.append((p.returncode,p.stdout+p.stderr,hashlib.md5(open(out,'rb').read()).hexdigest() if os.path.exists(out) else None))
    (ca,ta,ha),(cb,tb,hb)=r
    import re
    codes=set(re.findall(r'E\d\d\d',ta))
    NORM=0
    if ha and hb and ha!=hb:
        X=rb'\x01\x00\x00\x00([\x00\x01])\x00\x00\x02'
        A,B=[open(H+'/%s%d/p.bin'%(q,seed),'rb').read() for q in 'ab']
        plain=any('[]'+t+' {' in a.split('fn take(')[1].split('\n')[0] or 'x []'+t+')' in a for t in('int','float','bool'))
        up=all(p>=q for p,q in zip(re.findall(X,A),re.findall(X,B)))
        if up and re.sub(X,b'#',A)==re.sub(X,b'#',B): NORM='plain' if plain else 'mark'
    k=('MARKPLAIN' if NORM=='plain' else 'mark') if NORM else 'same' if ha and ha==hb else 'DIFF' if ha and hb else 'OPENONLY' if ha else 'e018' if hb and codes=={'E018'} else 'OTHER '+','.join(sorted(codes)) if hb else 'both'
    if k=='DIFF' and '[]bool' in a:
        q=[re.sub(r'store \[v\d+ \+ 8\], (0|15)\b','S',re.sub(r'__new(32|48)\(\d+\)','N',subprocess.run([L,'opt','p.lych'],cwd=H+'/%s%d'%(z,seed),capture_output=True,text=True).stdout)) for z in 'ab']
        if q[0]==q[1] and len(q[0])>9000: k='cap'
    if k=='both':
        cb_=set(re.findall(r'E\d\d\d',tb))
        if 'E' not in ta or not codes: k='CRASH'
        elif not codes<=cb_|{'E018'}: k='bothdiff'
    if 'trap' in ta.lower() or 'internal' in ta.lower() or ca not in(0,1): k='CRASH%d'%ca
    if k in('cap','mark','same','e018','both'):
        for nm in 'ab':
            for f in('p.lych','p.bin'):
                try: os.remove(H+'/%s%d/%s'%(nm,seed,f))
                except OSError: pass
            try: os.rmdir(H+'/%s%d'%(nm,seed))
            except OSError: pass
    return seed,k,ta
if __name__=='__main__':
    from collections import Counter
    c=Counter(); ex={}
    with ThreadPoolExecutor(3) as p:
        for s,k,t in p.map(one,range(int(sys.argv[1]),int(sys.argv[2]))):
            c[k]+=1; ex.setdefault(k,[]).append((s,t))
    print(c)
    for k in ex:
        if k not in('cap','mark','same','e018'): print('==',k,[s for s,_ in ex[k]][:12]); print('\n'.join(sorted({l[l.find(' E0'):][:150] for _,t in ex[k][:400] for l in t.split(chr(10)) if ' E0' in l and 'E018' not in l})[:25]))
    sys.exit(any(k in('DIFF','MARKPLAIN','bothdiff') or k.startswith('CRASH') for k in c))
