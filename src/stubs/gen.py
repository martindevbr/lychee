"""Writes src/stubs/crypto.rs: the machine code of the crypto primitives of std.

    python src/stubs/gen.py        (needs rustc for x86-64, used only as an assembler)

The assembly is below, in Intel syntax. It is built into a small program that prints the
bytes between two labels of each routine, so the compiler needs no assembler. The code is
position independent and carries its constants after the final `ret`.

Convention of Lychee calls: arguments in rcx, rdx, r8, r9, result in rax; rbx, rsi, rdi, rbp
and r12 to r15 are kept. Generated code holds no value in an xmm register across a call.
"""
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
S = {}
DOC = {}


def routine(name, doc, text):
    S[name] = text
    DOC[name] = doc


routine("cpu_crypto", "() -> 1 AES and PCLMULQDQ, 2 SHA, 4 AVX2 (enabled by the system), 8 always", """
    push rbx
    xor eax, eax
    cpuid
    mov r9d, eax
    mov r8d, 8
    mov eax, 1
    cpuid
    mov r10d, ecx
    mov eax, ecx
    and eax, 0x2080202
    cmp eax, 0x2080202
    jne 1f
    or r8d, 1
1:  xor r11d, r11d
    mov eax, r10d
    and eax, 0x18000000
    cmp eax, 0x18000000
    jne 2f
    xor ecx, ecx
    xgetbv
    and eax, 6
    cmp eax, 6
    jne 2f
    mov r11d, 1
2:  cmp r9d, 7
    jb 4f
    mov eax, 7
    xor ecx, ecx
    cpuid
    bt ebx, 29
    jnc 3f
    and r10d, 0x80200
    cmp r10d, 0x80200
    jne 3f
    or r8d, 2
3:  bt ebx, 5
    jnc 4f
    test r11d, r11d
    jz 4f
    or r8d, 4
4:  mov eax, r8d
    pop rbx
    ret
""")

# ---- AES counter mode
blocks = range(1, 9)
ctr8 = "\n".join(f"    movdqa xmm{i}, xmm0\n    paddd xmm0, xmm14\n    pshufb xmm{i}, xmm15\n    pxor xmm{i}, xmm13" for i in blocks)
enc8 = "\n".join(f"    aesenc xmm{i}, xmm13" for i in blocks)
last8 = "\n".join(f"    aesenclast xmm{i}, xmm13\n    movdqu xmm12, [r10 + {16 * (i - 1)}]\n    pxor xmm{i}, xmm12\n    movdqu [r11 + {16 * (i - 1)}], xmm{i}" for i in blocks)
routine("aes_ctr", "(args): args = [round keys, rounds, first counter block, src, dst, number of blocks]", f"""
    mov r8, [rcx]
    mov r9, [rcx + 8]
    mov rax, [rcx + 16]
    mov r10, [rcx + 24]
    mov r11, [rcx + 32]
    mov rdx, [rcx + 40]
    shl r9, 4
    add r9, r8
    movdqu xmm15, [rip + 90f]
    movdqu xmm14, [rip + 91f]
    movdqu xmm0, [rax]
    pshufb xmm0, xmm15
1:  cmp rdx, 8
    jb 3f
    movdqu xmm13, [r8]
{ctr8}
    lea rcx, [r8 + 16]
2:  movdqu xmm13, [rcx]
{enc8}
    add rcx, 16
    cmp rcx, r9
    jb 2b
    movdqu xmm13, [r9]
{last8}
    add r10, 128
    add r11, 128
    sub rdx, 8
    jmp 1b
3:  test rdx, rdx
    jz 5f
    movdqu xmm13, [r8]
    movdqa xmm1, xmm0
    paddd xmm0, xmm14
    pshufb xmm1, xmm15
    pxor xmm1, xmm13
    lea rcx, [r8 + 16]
4:  movdqu xmm13, [rcx]
    aesenc xmm1, xmm13
    add rcx, 16
    cmp rcx, r9
    jb 4b
    movdqu xmm13, [r9]
    aesenclast xmm1, xmm13
    movdqu xmm12, [r10]
    pxor xmm1, xmm12
    movdqu [r11], xmm1
    add r10, 16
    add r11, 16
    dec rdx
    jmp 3b
5:  ret
90: .byte 15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0
91: .long 1,0,0,0
""")


# ---- GHASH: four blocks per reduction, with H^4..H^1 stored as H*x (Gueron and Kounavis)
def clmul(x, power):
    """xmm3, xmm4, xmm5 (low, high, middle) += x * H^power"""
    return f"""    movdqu xmm6, [rdx + {16 * (power - 1)}]
    movdqa xmm7, {x}
    pclmulqdq xmm7, xmm6, 0x00
    pxor xmm3, xmm7
    movdqa xmm7, {x}
    pclmulqdq xmm7, xmm6, 0x11
    pxor xmm4, xmm7
    movdqa xmm7, {x}
    pclmulqdq xmm7, xmm6, 0x10
    pxor xmm5, xmm7
    pclmulqdq {x}, xmm6, 0x01
    pxor xmm5, {x}"""


zero = "    pxor xmm3, xmm3\n    pxor xmm4, xmm4\n    pxor xmm5, xmm5"
fold = "\n".join("""    movdqa xmm7, xmm14
    pclmulqdq xmm7, xmm3, 0x01
    pshufd xmm3, xmm3, 78
    pxor xmm3, xmm7""" for _ in range(2))
reduce_ = f"""    movdqa xmm7, xmm5
    pslldq xmm7, 8
    psrldq xmm5, 8
    pxor xmm3, xmm7
    pxor xmm4, xmm5
{fold}
    movdqa xmm0, xmm3
    pxor xmm0, xmm4"""
load4 = "\n".join(f"    movdqu xmm{8 + i}, [r8 + {16 * i}]\n    pshufb xmm{8 + i}, xmm15" for i in range(4))
routine("ghash", "(y, powers of H, data, number of blocks): y = 16 bytes in GCM order", f"""
    movdqu xmm15, [rip + 90f]
    movdqu xmm14, [rip + 91f]
    movdqu xmm0, [rcx]
    pshufb xmm0, xmm15
1:  cmp r9, 4
    jb 2f
{load4}
    pxor xmm8, xmm0
{zero}
{clmul("xmm8", 4)}
{clmul("xmm9", 3)}
{clmul("xmm10", 2)}
{clmul("xmm11", 1)}
{reduce_}
    add r8, 64
    sub r9, 4
    jmp 1b
2:  test r9, r9
    jz 3f
    movdqu xmm8, [r8]
    pshufb xmm8, xmm15
    pxor xmm8, xmm0
{zero}
{clmul("xmm8", 1)}
{reduce_}
    add r8, 16
    dec r9
    jmp 2b
3:  pshufb xmm0, xmm15
    movdqu [rcx], xmm0
    ret
90: .byte 15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0
91: .quad 1, 0xC200000000000000
""")

# ---- SHA-256
K = """428a2f98 71374491 b5c0fbcf e9b5dba5 3956c25b 59f111f1 923f82a4 ab1c5ed5 d807aa98 12835b01 243185be 550c7dc3 72be5d74 80deb1fe 9bdc06a7 c19bf174
e49b69c1 efbe4786 0fc19dc6 240ca1cc 2de92c6f 4a7484aa 5cb0a9dc 76f988da 983e5152 a831c66d b00327c8 bf597fc7 c6e00bf3 d5a79147 06ca6351 14292967
27b70a85 2e1b2138 4d2c6dfc 53380d13 650a7354 766a0abb 81c2c92e 92722c85 a2bfe8a1 a81a664b c24b8b70 c76c51a3 d192e819 d6990624 f40e3585 106aa070
19a4c116 1e376c08 2748774c 34b0bcb5 391c0cb3 4ed8aa4a 5b9cca4f 682e6ff3 748f82ee 78a5636f 84c87814 8cc70208 90befffa a4506ceb bef9a3f7 c67178f2""".split()
rounds = []
for i in range(16):
    r = f"xmm{3 + i % 4}"
    w = lambda j: f"xmm{3 + j % 4}"
    if i < 4:
        rounds.append(f"    movdqu {r}, [rdx + {16 * i}]\n    pshufb {r}, xmm8")
    else:
        rounds.append(f"    sha256msg1 {r}, {w(i - 3)}\n    movdqa xmm7, {w(i - 1)}\n    palignr xmm7, {w(i - 2)}, 4\n    paddd {r}, xmm7\n    sha256msg2 {r}, {w(i - 1)}")
    rounds.append(f"    movdqu xmm0, [rax + {16 * i}]\n    paddd xmm0, {r}\n    sha256rnds2 xmm2, xmm1\n    pshufd xmm0, xmm0, 0x0E\n    sha256rnds2 xmm1, xmm2")
nl = "\n"
routine("sha256", "(state of 8 words of 32 bits, data, number of blocks)", f"""
    lea rax, [rip + 91f]
    movdqu xmm8, [rip + 90f]
    movdqu xmm1, [rcx]
    movdqu xmm2, [rcx + 16]
    pshufd xmm1, xmm1, 0xB1
    pshufd xmm2, xmm2, 0x1B
    movdqa xmm7, xmm1
    palignr xmm1, xmm2, 8
    pblendw xmm2, xmm7, 0xF0
1:  test r8, r8
    jz 2f
    movdqa xmm9, xmm1
    movdqa xmm10, xmm2
{nl.join(rounds)}
    paddd xmm1, xmm9
    paddd xmm2, xmm10
    add rdx, 64
    dec r8
    jmp 1b
2:  pshufd xmm1, xmm1, 0x1B
    pshufd xmm2, xmm2, 0xB1
    movdqa xmm7, xmm1
    pblendw xmm1, xmm2, 0xF0
    palignr xmm2, xmm7, 8
    movdqu [rcx], xmm1
    movdqu [rcx + 16], xmm2
    ret
90: .byte 3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12
91: .long {", ".join("0x" + k for k in K)}
""")


# ---- ChaCha20, eight blocks at a time with AVX2. ymm0 to ymm15 hold the 16 words; the
# rotations of the b words borrow the register of an a word, kept on the stack meanwhile.
def quarter(cols):
    out = []
    add = lambda x, y: [f"    vpaddd ymm{q[x]}, ymm{q[x]}, ymm{q[y]}" for q in cols]
    xor = lambda x, y: [f"    vpxor ymm{q[x]}, ymm{q[x]}, ymm{q[y]}" for q in cols]
    shuf = lambda at: [f"    vpshufb ymm{q[3]}, ymm{q[3]}, [rsp + {at}]" for q in cols]

    def rot(n):
        t = cols[0][0]
        r = [f"    vmovdqa [rsp + 64], ymm{t}"]
        for q in cols:
            r += [f"    vpslld ymm{t}, ymm{q[1]}, {n}", f"    vpsrld ymm{q[1]}, ymm{q[1]}, {32 - n}", f"    vpor ymm{q[1]}, ymm{q[1]}, ymm{t}"]
        return r + [f"    vmovdqa ymm{t}, [rsp + 64]"]
    out += add(0, 1) + xor(3, 0) + shuf(0) + add(2, 3) + xor(1, 2) + rot(12)
    out += add(0, 1) + xor(3, 0) + shuf(32) + add(2, 3) + xor(1, 2) + rot(7)
    return nl.join(out)


def transpose8(half):
    """ymm0..7 hold 8 words of 8 blocks; writes them, XORed with src, to 8 blocks."""
    o = []
    for i in range(4):
        a, b = 2 * i, 2 * i + 1
        o += [f"    vpunpckldq ymm{8 + a}, ymm{a}, ymm{b}", f"    vpunpckhdq ymm{8 + b}, ymm{a}, ymm{b}"]
    for i in (0, 4):
        o += [f"    vpunpcklqdq ymm{i}, ymm{8 + i}, ymm{10 + i}", f"    vpunpckhqdq ymm{i + 1}, ymm{8 + i}, ymm{10 + i}",
              f"    vpunpcklqdq ymm{i + 2}, ymm{9 + i}, ymm{11 + i}", f"    vpunpckhqdq ymm{i + 3}, ymm{9 + i}, ymm{11 + i}"]
    for i in range(4):
        o += [f"    vperm2i128 ymm{8 + i}, ymm{i}, ymm{i + 4}, 0x20", f"    vperm2i128 ymm{12 + i}, ymm{i}, ymm{i + 4}, 0x31"]
    for i in range(8):
        at = 64 * i + 32 * half
        o += [f"    vpxor ymm{8 + i}, ymm{8 + i}, [rdx + {at}]", f"    vmovdqu [r8 + {at}], ymm{8 + i}"]
    return nl.join(o)


ST = 96  # broadcast state at rsp + 96, 16 * 32 bytes; words 8 to 15 of the result after it
OUT = ST + 512
SIZE = OUT + 256 + 32
routine("chacha20", "(state of 16 words of 32 bits, src, dst, number of 512-byte groups); the caller advances the counter", f"""
    mov rax, rsp
    sub rsp, {SIZE + 32}
    and rsp, -32
    mov [rsp + {SIZE - 32}], rax
    vbroadcasti128 ymm0, [rip + 90f]
    vmovdqa [rsp], ymm0
    vbroadcasti128 ymm0, [rip + 91f]
    vmovdqa [rsp + 32], ymm0
{nl.join(f"    vpbroadcastd ymm0, [rcx + {4 * i}]{nl}    vmovdqa [rsp + {ST + 32 * i}], ymm0" for i in range(16))}
    vmovdqa ymm0, [rsp + {ST + 32 * 12}]
    vpaddd ymm0, ymm0, [rip + 92f]
    vmovdqa [rsp + {ST + 32 * 12}], ymm0
1:  test r9, r9
    jz 3f
{nl.join(f"    vmovdqa ymm{i}, [rsp + {ST + 32 * i}]" for i in range(16))}
    mov eax, 10
2:
{quarter([(0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15)])}
{quarter([(0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)])}
    dec eax
    jnz 2b
{nl.join(f"    vpaddd ymm{i}, ymm{i}, [rsp + {ST + 32 * i}]" for i in range(16))}
{nl.join(f"    vmovdqa [rsp + {OUT + 32 * i}], ymm{8 + i}" for i in range(8))}
{transpose8(0)}
{nl.join(f"    vmovdqa ymm{i}, [rsp + {OUT + 32 * i}]" for i in range(8))}
{transpose8(1)}
    vpbroadcastd ymm0, [rip + 93f]
    vpaddd ymm0, ymm0, [rsp + {ST + 32 * 12}]
    vmovdqa [rsp + {ST + 32 * 12}], ymm0
    add rdx, 512
    add r8, 512
    dec r9
    jmp 1b
3:  vpxor ymm0, ymm0, ymm0
{nl.join(f"    vmovdqa [rsp + {ST + 32 * i}], ymm0" for i in range(24))}
    vzeroall
    mov rsp, [rsp + {SIZE - 32}]
    ret
90: .byte 2,3,0,1,6,7,4,5,10,11,8,9,14,15,12,13
91: .byte 3,0,1,2,7,4,5,6,11,8,9,10,15,12,13,14
92: .long 0,1,2,3,4,5,6,7
93: .long 8
""")

# ---- Poly1305 with 64-bit limbs
routine("poly1305", "(state [h0, h1, h2, r0, r1], data, number of blocks, 1 for whole blocks or 0)", """
    push rbx
    push rsi
    push rdi
    push rbp
    push r12
    push r13
    push r14
    push r15
    mov rsi, rdx
    mov r14, [rcx]
    mov r15, [rcx + 8]
    mov rbp, [rcx + 16]
    mov r10, [rcx + 24]
    mov r11, [rcx + 32]
    mov r12, r11
    shr r12, 2
    add r12, r11
1:  test r8, r8
    jz 2f
    add r14, [rsi]
    adc r15, [rsi + 8]
    adc rbp, r9
    mov rax, r14
    mul r10
    mov rbx, rax
    mov rdi, rdx
    mov rax, r15
    mul r12
    add rbx, rax
    adc rdi, rdx
    mov rax, r14
    mul r11
    mov r13, rax
    mov r14, rdx
    mov rax, r15
    mul r10
    add r13, rax
    adc r14, rdx
    mov rax, rbp
    imul rax, r12
    add r13, rax
    adc r14, 0
    imul rbp, r10
    add r13, rdi
    adc rbp, r14
    mov r15, r13
    mov r14, rbx
    mov rax, rbp
    shr rax, 2
    mov rdx, rbp
    and rdx, -4
    add rax, rdx
    and ebp, 3
    add r14, rax
    adc r15, 0
    adc rbp, 0
    add rsi, 16
    dec r8
    jmp 1b
2:  mov [rcx], r14
    mov [rcx + 8], r15
    mov [rcx + 16], rbp
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rdi
    pop rsi
    pop rbx
    ret
""")


def main():
    asm = [".text"]
    for n, t in S.items():
        # Labels 90 and up are data; the assembler reads 0f and 1b as binary digits otherwise.
        asm += [f".globl s_{n}", f".globl e_{n}", f"s_{n}:", t, f"e_{n}:", "nop"]
    decl = "".join(f"fn s_{n}(); fn e_{n}();" for n in S)
    dump = "".join(f'd("{n}", s_{n} as *const u8, e_{n} as *const u8);' for n in S)
    # {{ }} are not used in the text, so it can be a plain string for global_asm.
    prog = f'''core::arch::global_asm!(r#"{nl.join(asm)}"#);
extern "C" {{ {decl} }}
unsafe fn d(n: &str, s: *const u8, e: *const u8) {{
    let b = std::slice::from_raw_parts(s, e as usize - s as usize);
    println!("{{}} {{}}", n, b.iter().map(|x| format!("{{:02x}}", x)).collect::<String>());
}}
fn main() {{ unsafe {{ {dump} }} }}
'''
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "a.rs").write_text(prog, encoding="utf-8")
        exe = t / ("a.exe" if sys.platform == "win32" else "a")
        subprocess.run(["rustc", "-O", str(t / "a.rs"), "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    r = ["//! Written by src/stubs/gen.py; do not edit. Machine code of the crypto primitives, in hex.\n"]
    for line in out.splitlines():
        n, h = line.split()
        r.append(f"/// {DOC[n]}")
        r.append(f"pub const {n.upper()}: &str = concat!(")
        r += [f'    "{h[i:i + 128]}",' for i in range(0, len(h), 128)]
        r.append(");\n")
        print(n, len(h) // 2, "bytes")
    (HERE / "crypto.rs").write_text("\n".join(r), encoding="utf-8", newline="\n")


main()
