"""Forms of a Windows program below 1,024 bytes. A trial: nothing of this is in the compiler.

    lychee build --target windows docs/bench/hello.lych -o hello.exe
    python docs/bench/windows_forms.py hello.exe

Writes forms of that file (one section .text, an empty .bss) into a temporary directory, runs them,
and shows how the pages of the running process may be used and at which addresses five copies are.
docs/measurements/size.md says what came out.
"""
import ctypes, os, shutil, struct, subprocess, sys, tempfile, time
from ctypes import wintypes as w

src=open(sys.argv[1],"rb").read()
u32=lambda b,o: struct.unpack_from("<I",b,o)[0]
pe=u32(src,60); o=pe+24; sec=o+240
size,rva,raw,off=struct.unpack_from("<IIII",src,sec+8)
body=bytearray(src[off:off+size]); bss=u32(src,sec+40+12)
print("content of .text",size,"headers used",sec+80)
# A: everything as before, but the block of the last section is not filled up to 512
def unpadded(declared):
    h=bytearray(src[:off]); n=size
    struct.pack_into("<I",h,sec+16,n if declared=="exact" else 512)
    return bytes(h)+bytes(body)
# B: SectionAlignment = FileAlignment = align, addresses are places in the file
def low(align,one,salign=None):
    salign=salign or align
    n=1 if one else 2
    up=lambda v,a:(v+a-1)//a*a
    hs=up(sec+40*n,align); t=bytearray(body); new=up(hs,salign); d=new-rva
    zero=up(new+size,salign) if not one else up(new+size,8)
    def sh(at):
        v=u32(t,at)
        if v: struct.pack_into("<I",t,at,v+d)
    imp=u32(src,o+112+8)-rva; iat=u32(src,o+112+96)-rva; iatn=u32(src,o+112+100)
    ilt=u32(t,imp)-rva
    for k in (0,12,16): sh(imp+k)
    for k in range(0,iatn,8): sh(ilt+k); sh(iat+k)
    # relocations: one block without entries, its page
    rel=u32(src,o+112+40)-rva; struct.pack_into("<I",t,rel,0 if new<4096 else new&~4095)
    # the word nobody reads: lea rax,[rip+..]; ret
    k=t.find(b"\x48\x8d\x05"); assert t[k+7]==0xC3
    struct.pack_into("<i",t,k+3,zero-(new+k+7))
    h=bytearray(src[:sec+40*n]).ljust(hs,b"\0")
    struct.pack_into("<H",h,pe+6,n)
    entry=u32(src,o+16)+d
    for at,v in ((o+4,size),(o+12,0),(o+16,entry),(o+20,new),(o+32,salign),(o+36,align),(o+60,hs)): struct.pack_into("<I",h,at,v)
    for i in (1,5,12): struct.pack_into("<I",h,o+112+8*i,u32(src,o+112+8*i)+d)
    end=zero+8
    struct.pack_into("<I",h,o+56,up(end,salign))
    struct.pack_into("<IIII",h,sec+8,(end-new) if one else size,new,size,hs)
    if not one: struct.pack_into("<IIII",h,sec+48,8,zero,0,0)
    return bytes(h)+bytes(t)
# B again: one section whose zeros are in the file, so that file and memory are the same bytes
def flat(align,aslr=True,salign=None):
    b=bytearray(low(align,True,salign)); size2=u32(b,sec+8); new=u32(b,sec+12)
    b=b.ljust(new+size2,b"\0"); struct.pack_into("<I",b,sec+16,size2)
    struct.pack_into("<I",b,o+56,len(b)+(-len(b)%align)); b=b.ljust(len(b)+(-len(b)%align),b"\0")
    struct.pack_into("<I",b,sec+16,len(b)-new); struct.pack_into("<I",b,sec+8,len(b)-new)
    struct.pack_into("<I",b,sec+36,0xE0000060)
    if not aslr:
        c=struct.unpack_from("<H",b,o+70)[0]; struct.pack_into("<H",b,o+70,c&~0x60)
    return bytes(b)
k=ctypes.WinDLL("kernel32",use_last_error=True); p=ctypes.WinDLL("psapi")
class M(ctypes.Structure): _fields_=[("b",ctypes.c_void_p),("ab",ctypes.c_void_p),("ap",w.DWORD),("pad",w.DWORD),("size",ctypes.c_size_t),("state",w.DWORD),("prot",w.DWORD),("type",w.DWORD)]
k.VirtualQueryEx.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t]
P={1:"none",2:"R",4:"RW",8:"RW(copy)",0x10:"X",0x20:"RX",0x40:"RWX",0x80:"RWX(copy)"}
class Mit(ctypes.Structure): _fields_=[("f",w.DWORD),("perm",ctypes.c_ubyte)]
def look(exe):
    r,wr=os.pipe(); os.write(wr,b"x"*4096)
    try: q=subprocess.Popen([exe],stdout=wr)
    except OSError as e: os.close(wr); return "does not start: %s"%e,None
    time.sleep(.3); txt=[]; base=None
    if q.poll() is None:
        h=int(q._handle); mods=(ctypes.c_void_p*4)(); n=w.DWORD()
        p.EnumProcessModules(w.HANDLE(h),mods,ctypes.sizeof(mods),ctypes.byref(n)); base=mods[0]; a=base
        while base:
            m=M(); k.VirtualQueryEx(h,a,ctypes.byref(m),ctypes.sizeof(m))
            if m.ab!=base: break
            txt.append("+%x..%x %s (at first %s)"%(m.b-base,m.b-base+m.size,P.get(m.prot,hex(m.prot)),P.get(m.ap,hex(m.ap)))); a=m.b+m.size
        d=w.DWORD(); per=w.BOOL(); ok=k.GetProcessDEPPolicy(w.HANDLE(h),ctypes.byref(d),ctypes.byref(per))
        fl=(w.DWORD*2)(); k.GetProcessMitigationPolicy(w.HANDLE(h),1,fl,4); txt.append("ASLR flags %x"%fl[0])
    os.close(wr); os.read(r,4096); out=os.read(r,100); code=q.wait(20); os.close(r)
    return "%r exit %x; %s"%(out,code&0xffffffff,"; ".join(txt)),base

with tempfile.TemporaryDirectory() as d:
    for name, b in (("as built", src), ("last block not filled up, as its size says", unpadded("exact")), ("the same, but its size says 512", unpadded("full")), ("alignment 16", flat(16)), ("alignment 4", flat(4))):
        bases = set()
        for i in range(5):
            exe = os.path.join(d, "%d-%d.exe" % (len(b), i))
            open(exe, "wb").write(b)
            text, base = look(exe)
            bases.add(base)
        print("%s: %d bytes\n    %s\n    %d addresses for 5 copies" % (name, len(b), text, len(bases)))
