"""std/regex against Python's re: nested groups, empty branches, classes with ranges over letters of 1 to 4 bytes,
flags for parts, \\b and \\B, and bytes that are no part of UTF-8 in the pattern and in the text.

    python tests/tools/regex_letters.py [target/release/lychee.exe] [--seed N] [--patterns N]

Python has no bytes beside letters, so here such a byte is a letter of the last private plane.
"""
import argparse
import os
import random
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SUFFIX = ".exe" if os.name == "nt" else ""
PROGRAM = r'''
import "std/regex"
fn unhex(s str) str {
	out := make([]byte, 0)
	i := 0
	while i + 1 < len(s) {
		append(out, byte(v(s[i]) * 16 + v(s[i + 1])))
		i += 2
	}
	return str(out)
}
fn v(c byte) int {
	if c >= 'a' { return int(c) - 87 }
	return int(c) - 48
}
fn hex(s str) str {
	out := make([]byte, 0)
	for c in s {
		append(out, "0123456789abcdef"[int(c) >> 4])
		append(out, "0123456789abcdef"[int(c) & 15])
	}
	return str(out)
}
fn show(m Match) str { return "${m.start}:${m.end}:${hex(m.text)}:${join(map(m.groups, g => hex(g)), ",")}" }
fn one(line str) str {
	p := split(line, " ")
	re := regex_compile(unhex(p[0])) catch e { return "error ${e}" }
	out := make([]str, 0)
	for t in p[1..] {
		text := unhex(t)
		first := "-"
		if m := regex_find(re, text) { first = show(m) }
		append(out, "${regex_match(re, text)};${first};${join(map(regex_find_all(re, text), m => show(m)), "/")};${hex(regex_replace(re, text, "<$1|$0>"))};${join(map(regex_split(re, text), x => hex(x)), ",")}")
	}
	return join(out, " ")
}
fn main() {
	while true {
		if line := read_line() { println(one(line)) } else { break }
	}
}
'''
RAW=0x10FF00
ASC="abcABC_0- .\n"; TWO="éÉèдД÷"; THREE="€漢ạẠ–"; FOUR="😀𝒜"
RAWS=[0xE9,0xC3,0x80,0xFF,0xF0,0xE2]
def dec(b):
    s=b.decode("utf-8","surrogateescape")
    return "".join(chr(RAW+ord(c)-0xDC00) if 0xDC80<=ord(c)<=0xDCFF else c for c in s)
def enc(s): return b"".join(bytes([ord(c)-RAW]) if RAW<=ord(c)<=RAW+255 else c.encode() for c in s)
WORD="0-9A-Za-z_\u00aa\u00b5\u00ba\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u1fff\u3005-\u3007\u3021-\ufe0f\U00010000-\U0001efff\U0001fb00-\U0010feff"
SIGNLESS="["+WORD+"]"
EDGE=f"(?:(?<={SIGNLESS})(?!{SIGNLESS})|(?<!{SIGNLESS})(?={SIGNLESS}))"
NOEDGE=f"(?!{EDGE})"
def esc(c): return "\\U%08x"%ord(c) if ord(c)>127 or not c.isalnum() else c
class G:
    def __init__(s,r,nul): s.r=r;s.g=0;s.nul=nul;s.d=0
    def ch(s):
        x=s.r.random()
        return s.r.choice(ASC if x<.6 else TWO if x<.8 else THREE if x<.92 else FOUR)
    def lit(s,c):
        if c=="\n": return b"\\n"
        if c in".^$*+?()[]{}|\\-" : return b"\\"+c.encode()
        return c.encode()
    # returns (lychee bytes, python str, nullable, bare)
    def atom(s):
        r=s.r;x=r.random();s.d+=1
        try:
            if s.d>5: x=min(x,.55)
            if x<.38: c=s.ch(); return s.lit(c),esc(c),False,False
            if x<.42: b=r.choice(RAWS); return b"(?:"+bytes([b])+b")","(?:"+esc(chr(RAW+b))+")",False,False
            if x<.45: b=r.choice([0xE9,0x80,0x41,0xC9]); return b"\\x%02x"%b, ("[%s%s]"%(esc(chr(b)),esc(chr(RAW+b))) if b>127 else esc(chr(b))),False,False
            if x<.49: return b".","(?:.)",False,False
            if x<.65: a,b=s.cls(); return a,b,False,False
            if x<.70:
                k=r.choice("dwsDWS"); m={"d":"0-9","w":"0-9A-Za-z_","s":"\\t-\\r "}[k.lower()]
                # their own meaning, whatever the case flag says
                return b"\\"+k.encode(),"(?-i:[%s%s])"%("^" if k.isupper() else "",m),False,False
            if x<.76:
                k=r.choice(["^","$","\\b","\\B"])
                a={"^":"(?:^)","$":"(?:$E)","\\b":EDGE,"\\B":NOEDGE}[k]
                return k.encode(),a,True,True
            a,b,n,_=s.alt()
            y=r.random()
            if y<.5: s.g+=1; return None,(a,b,n),None,None
            if y<.7:
                f="".join(sorted(set(r.choice("ims") for _ in range(r.randint(1,2)))))
                return b"(?"+f.encode()+b":"+a+b")",("F",f,b),n,False
            return b"(?:"+a+b")",("N",b),n,False
        finally: s.d-=1
    def cls(s):
        r=s.r;neg=r.random()<.35;a=b"";b=""
        for _ in range(r.randint(1,4)):
            y=r.random()
            if y<.45: c=s.ch(); a+=s.lit(c); b+=esc(c)
            elif y<.8:
                c,d=sorted([s.ch(),s.ch()]); a+=s.lit(c)+b"-"+s.lit(d); b+=esc(c)+"-"+esc(d)
            elif y<.88:
                k=r.choice("dws"); a+=b"\\"+k.encode(); b+={"d":"0-9","w":"0-9A-Za-z_","s":"\\t-\\r "}[k]
            elif y<.94:
                l,h=sorted([r.randint(0x70,255),r.randint(0x70,255)]); a+=b"\\x%02x-\\x%02x"%(l,h); b+=esc(chr(l))+"-"+esc(chr(h))
                if h>127: b+=esc(chr(RAW+max(l,128)))+"-"+esc(chr(RAW+h))
            else:
                w=r.choice(RAWS); a+=bytes([w]); b+=esc(chr(RAW+w))
                # a raw byte must not join what follows
                a+=b"a"; b+="a"
        return b"["+(b"^" if neg else b"")+a+b"]","["+("^" if neg else "")+b+"]"
    def rep(s):
        i=s.g
        a,b,n,bare=s.atom()
        if a is None:
            # number of the group is the place of its parenthesis: renumbered below by order
            (a,b,n)=b; a=b"("+a+b")"; b=("C",b); bare=False
        if bare or s.r.random()<.6: return a,b,n
        if n and not s.nul: return a,b,n
        q=s.r.choice(["*","+","?","{2}","{0,2}","{1,3}","{2,}","{0}","{3}","{1,}"])
        z=s.r.choice(["","","?"])
        return a+(q+z).encode(),("Q",b,q+z),n or q in("*","?","{0,2}","{0}")
    def cat(s):
        k=s.r.choice([0,1,1,2,2,3,4]) ; a=b"";b=[];n=True
        for _ in range(k):
            x,y,m=s.rep(); a+=x;b.append(y);n=n and m
        return a,("L",b),n
    def alt(s):
        s.d+=1
        k=s.r.choice([1,1,1,2,2,3]); xs=[s.cat() for _ in range(k)]
        s.d-=1
        return b"|".join(x[0] for x in xs),("A",[x[1] for x in xs]),any(x[2] for x in xs),False
def flat(t,m):
    if isinstance(t,str):
        return t.replace("$E","$" if m else "\\Z")
    k=t[0]
    if k=="L": return "".join(flat(x,m) for x in t[1])
    if k=="A": return "|".join(flat(x,m) for x in t[1])
    if k=="N": return "(?:"+flat(t[1],m)+")"
    if k=="C": return "("+flat(t[1],m)+")"
    if k=="Q": return "(?:"+flat(t[1],m)+")"+t[2] if not(isinstance(t[1],tuple) and t[1][0]=="C") else flat(t[1],m)+t[2]
    if k=="F": return "(?"+t[1]+":"+flat(t[2],m or "m" in t[1])+")"
    raise 0
def fixtuple(t): return t
def mk(r,nul):
    g=G(r,nul); a,b,n,_=g.alt(); return a,b
def text(r,pb):
    n=r.choice([0,1,2,4,8,14]); out=b""
    pool=(ASC+"aabbAB"+TWO+THREE+FOUR)
    for _ in range(n):
        x=r.random()
        out+= bytes([r.choice(RAWS)]) if x<.1 else r.choice("abcABC0éÉ").encode() if x<.55 else r.choice(pool).encode()
    return out
def compare(EXE, SEED, N):
    r=random.Random(SEED); cases=[];skip=0
    while len(cases)<N:
        nul=r.random()<.15
        a,b=mk(r,nul)
        f="".join(sorted(set(r.choice("ims") for _ in range(r.randint(0,3))))) if r.random()<.5 else ""
        py=flat(b,"m" in f)
        if f: a=b"(?"+f.encode()+b")"+a; py="(?"+f+":"+py+")"
        try: p=re.compile(py)
        except (re.error,OverflowError,RecursionError) as e: skip+=1; continue
        if b"\n" in a: a=a.replace(b"\n",b"\\n")
        cases.append((a,py,p,nul,[text(r,a) for _ in range(5)]))
    inp="\n".join(" ".join(x.hex() for x in [a]+ts) for a,_,_,_,ts in cases)+"\n"
    # an empty pattern gives an empty word, which is fine
    t0=time.time()
    o=subprocess.run([EXE],input=inp.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    lines=o.stdout.decode().split("\n")[:-1]
    if len(lines)!=len(cases): print("DIED",o.returncode,o.stderr[-500:],len(lines)); print(cases[len(lines)][0],cases[len(lines)][1]); 
    bad=0;done=0;errs=0
    kinds={}
    for (a,py,p,nul,ts),l in zip(cases,lines):
        if l.startswith("error"):
            errs+=1; k=l.split(" at pos")[0]; kinds[k]=kinds.get(k,0)+1
            if "nothing to repeat" not in l and bad<8: bad+=1; print("ERR",a,l)
            continue
        for t,res in zip(ts,l.split(" ")):
            s=dec(t); off=[0]
            for c in s: off.append(off[-1]+len(enc(c)))
            ms=[];pos=0
            while pos<=len(s):
                m=p.search(s,pos)
                if not m: break
                ms.append(m); pos=m.end() if m.end()>m.start() else m.end()+1
            def sh(m): return "%d:%d:%s:%s"%(off[m.start()],off[m.end()],enc(m[0]).hex(),",".join(enc(g or "").hex() for g in m.groups()))
            done+=1
            if nul:
                want=("true" if ms else "false")+";"+(str(off[ms[0].start()]) if ms else "-")
                got=res.split(";"); got=got[0]+";"+got[1].split(":")[0]
            else:
                rp="";sp=[];at=0;at2=0
                for m in ms:
                    rp+=s[at:m.start()]+"<"+((m.groups()[0] or "") if p.groups else "")+"|"+m[0]+">"; at=m.end()
                    if m.end()>m.start(): sp.append(s[at2:m.start()]); at2=m.end()
                rp+=s[at:]; sp.append(s[at2:])
                want=("true" if ms else "false")+";"+(sh(ms[0]) if ms else "-")+";"+"/".join(sh(m) for m in ms)+";"+enc(rp).hex()+";"+",".join(enc(x).hex() for x in sp)
                got=res
            if got!=want:
                bad+=1
                if bad<=6: print("DIFF",a,"\n  text",t,"\n  got ",got,"\n  want",want)
    print(f"seed {SEED}: {len(cases)} patterns, {done} texts, {bad} bad, errors {kinds}, python refused {skip}, {time.time()-t0:.1f}s")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee" + SUFFIX))
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--patterns", type=int, default=10000)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "main.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(PROGRAM)
        exe = os.path.join(d, "main" + SUFFIX)
        subprocess.run([os.path.abspath(a.lychee), "build", "main.lych", "-o", exe], cwd=d, check=True, stdout=subprocess.DEVNULL)
        return compare(exe, a.seed, a.patterns) != 0


if __name__ == "__main__":
    sys.exit(main())
