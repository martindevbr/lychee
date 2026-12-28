"""Writes compiler/x64/crypto_code.lych: the machine code of the primitives of std/crypto and
std/linalg, and of the sum of a list.

    python tools/gen_stubs.py             write them
    python tools/gen_stubs.py --check     only say whether the code written there is this one
    options: --cc COMMAND   another assembler than the clang of the PATH or, on Windows without
                            one, of the WSL distribution named by LYCHEE_WSL_DISTRO (default:
                            parrot). gcc works, but writes a few instructions in other bytes

Only this script needs an assembler, and only when the machine code changes. The
assembly is below, in Intel syntax. The bytes between two labels of each routine are read from
the object file, so the compiler needs no assembler. The code is
position independent and carries its constants after the final `ret`.

Convention of Lychee calls: arguments in rcx, rdx, r8, r9, result in rax; rbx, rsi, rdi, rbp
and r12 to r15 are kept. Generated code holds no value in an xmm register across a call.
"""
import argparse
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
S = {}
DOC = {}


def routine(name, doc, text):
    S[name] = text
    DOC[name] = doc


routine("cpu_crypto", "() -> 1 AES and PCLMULQDQ, 2 SHA, 4 AVX2 (enabled by the system), 8 always, 32 AVX2 and FMA, 64 VAES and VPCLMULQDQ with AVX2, 128 BMI2 with AVX2, 256 ADX with those", """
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
    mov r11d, 4
    bt r10d, 12
    jnc 2f
    mov r11d, 36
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
    or r8d, r11d
    test r11d, r11d
    jz 4f
    bt ebx, 8
    jnc 5f
    or r8d, 128
    bt ebx, 19
    jnc 5f
    or r8d, 256
5:  and ecx, 0x600
    cmp ecx, 0x600
    jne 4f
    or r8d, 64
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

# ---- the key of AES-GCM: round keys, the powers of H for ghash, and those for gcm_wide
def key128(i, rcon):
    return f"""    aeskeygenassist xmm2, xmm1, {rcon}
    pshufd xmm2, xmm2, 0xff
    movdqa xmm3, xmm1
    pslldq xmm3, 4
    pxor xmm1, xmm3
    pslldq xmm3, 4
    pxor xmm1, xmm3
    pslldq xmm3, 4
    pxor xmm1, xmm3
    pxor xmm1, xmm2
    movdqu [r8 + {16 * i}], xmm1"""


def key256(i, rcon):
    """Round keys i (from those two and one before) and, but for the last, i + 1."""
    def half(a, b, assist, pick, at):
        return f"""    aeskeygenassist xmm2, {b}, {assist}
    pshufd xmm2, xmm2, {pick}
    movdqa xmm3, {a}
    pslldq xmm3, 4
    pxor {a}, xmm3
    pslldq xmm3, 4
    pxor {a}, xmm3
    pslldq xmm3, 4
    pxor {a}, xmm3
    pxor {a}, xmm2
    movdqu [r8 + {16 * at}], {a}"""
    return half("xmm1", "xmm4", rcon, "0xff", i) + ("\n" + half("xmm4", "xmm1", 0, "0xaa", i + 1) if i < 14 else "")


routine("gcm_key", "(key, rounds 10 or 14, 304 bytes: round keys and H*x to H^4*x; 512 bytes: H^16*x down to H*x, and the sums of the halves of each)", f"""
    movdqu xmm15, [rip + 90f]
    movdqu xmm14, [rip + 91f]
    movdqu xmm1, [rcx]
    movdqu [r8], xmm1
    cmp rdx, 10
    jne 1f
{chr(10).join(key128(i, r) for i, r in zip(range(1, 11), (1, 2, 4, 8, 16, 32, 64, 128, 27, 54)))}
    jmp 2f
1:  movdqu xmm4, [rcx + 16]
    movdqu [r8 + 16], xmm4
{chr(10).join(key256(i, r) for i, r in zip(range(2, 15, 2), (1, 2, 4, 8, 16, 32, 64)))}
2:  movdqu xmm0, [r8]
    mov eax, 1
3:  mov ecx, eax
    shl ecx, 4
    movdqu xmm1, [r8 + rcx]
    inc eax
    cmp eax, edx
    ja 4f
    aesenc xmm0, xmm1
    jmp 3b
4:  aesenclast xmm0, xmm1
    pshufb xmm0, xmm15
    # H*x: one bit to the left, and the bit that falls out folded in by a mask.
    movdqa xmm1, xmm0
    psrad xmm1, 31
    pshufd xmm1, xmm1, 0xff
    pand xmm1, xmm14
    movdqa xmm2, xmm0
    psllq xmm0, 1
    psrlq xmm2, 63
    pslldq xmm2, 8
    por xmm0, xmm2
    pxor xmm0, xmm1
    lea rdx, [r8 + 240]
    mov eax, 15
    movdqu [rdx], xmm0
5:  mov ecx, eax
    shl ecx, 4
    movdqu [r9 + rcx], xmm0
    pshufd xmm1, xmm0, 78
    pxor xmm1, xmm0
    movdqu [r9 + rcx + 256], xmm1
    mov ecx, 15
    sub ecx, eax
    cmp ecx, 4
    jae 6f
    shl ecx, 4
    movdqu [rdx + rcx], xmm0
6:  dec eax
    js 7f
    movdqa xmm8, xmm0
{zero}
{clmul("xmm8", 1)}
{reduce_}
    jmp 5b
7:
{chr(10).join(f"    pxor xmm{i}, xmm{i}" for i in range(9))}
    ret
90: .byte 15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0
91: .quad 1, 0xC200000000000000
""")


# ---- AES-GCM with instructions that do two blocks at once (VAES and VPCLMULQDQ on 256 bits):
# 16 blocks per turn. The rounds of the cipher and the products of GHASH use different parts of
# the processor, so they are mixed. When encrypting, a turn hashes the blocks that the one
# before it wrote. A product is three multiplications (Karatsuba), and the 16 share a reduction.
def hash_step(i):
    """ymm8, ymm9, ymm10 (low, high, middle) += blocks 2i and 2i + 1 at rax, times their powers."""
    o = [f"    vmovdqu ymm11, [rax + {32 * i}]", "    vpshufb ymm11, ymm11, ymm13"]
    if i == 0:
        o += ["    vpxor ymm11, ymm11, ymm8"]
    o += ["    vpshufd ymm12, ymm11, 78", "    vpxor ymm12, ymm12, ymm11"]
    for acc, x, at, imm in (("ymm8", "ymm11", 0, "0x00"), ("ymm9", "ymm11", 0, "0x11"), ("ymm10", "ymm12", 256, "0x00")):
        if i == 0:
            o += [f"    vpclmulqdq {acc}, {x}, [rcx + {at}], {imm}"]
        else:
            o += [f"    vpclmulqdq ymm14, {x}, [rcx + {at + 32 * i}], {imm}", f"    vpxor {acc}, {acc}, ymm14"]
    return o


# The two halves of ymm8..10 added, then as `reduce_`; xmm8 = the new value of the hash.
hash_end = [["    vpxor ymm10, ymm10, ymm8", "    vpxor ymm10, ymm10, ymm9", "    vpslldq ymm11, ymm10, 8", "    vpsrldq ymm10, ymm10, 8", "    vpxor ymm8, ymm8, ymm11", "    vpxor ymm9, ymm9, ymm10",
             "    vextracti128 xmm11, ymm8, 1", "    vpxor xmm8, xmm8, xmm11", "    vextracti128 xmm12, ymm9, 1", "    vpxor xmm9, xmm9, xmm12"]] + [
            ["    vpclmulqdq xmm11, xmm8, [rip + 91f], 0x10", "    vpshufd xmm8, xmm8, 78", "    vpxor xmm8, xmm8, xmm11"]] * 2 + [["    vpxor xmm8, xmm8, xmm9"]]


def wide(hashing):
    """Encrypts 16 blocks from r10 to r11, mixed with the hash of the 16 at rax."""
    o = []
    for i in range(8):
        o += [f"    vpshufb ymm{i}, ymm15, ymm13", "    vpaddd ymm15, ymm15, [rip + 92f]"]
    # Registers 11, 12 and 14 belong to the steps of the hash; a round key is in 12 between them.
    for k in range(10):
        o += [f"    vbroadcasti128 ymm12, [r8 + {16 * k}]"]
        o += [f"    {'vaesenc' if k else 'vpxor'} ymm{i}, ymm{i}, ymm12" for i in range(8)]
        if hashing:
            o += hash_step(k) if k < 8 else hash_end[0] if k == 8 else sum(hash_end[1:], [])
    o += ["    cmp r9d, 160", "    je 7f"]
    for k in range(10, 14):
        o += [f"    vbroadcasti128 ymm12, [r8 + {16 * k}]"] + [f"    vaesenc ymm{i}, ymm{i}, ymm12" for i in range(8)]
    o += ["7:", "    vbroadcasti128 ymm12, [r8 + r9]"]
    for i in range(8):
        o += [f"    vpxor ymm11, ymm12, [r10 + {32 * i}]", f"    vaesenclast ymm{i}, ymm{i}, ymm11"]
    return nl.join(o + [f"    vmovdqu [r11 + {32 * i}], ymm{i}" for i in range(8)])


nl = "\n"
routine("gcm_wide", "(args): args = [round keys, rounds, first counter block, src, dst, groups of 16 blocks, value of GHASH, table of gcm_key, 1 to encrypt]", f"""
    mov r8, [rcx]
    mov r9, [rcx + 8]
    shl r9, 4
    mov r10, [rcx + 24]
    mov r11, [rcx + 32]
    mov rdx, [rcx + 40]
    test rdx, rdx
    jz 6f
    vbroadcasti128 ymm13, [rip + 90f]
    mov rax, [rcx + 16]
    vbroadcasti128 ymm15, [rax]
    vpshufb ymm15, ymm15, ymm13
    vpaddd ymm15, ymm15, [rip + 93f]
    mov rax, [rcx + 48]
    vmovdqu xmm8, [rax]
    vpshufb xmm8, xmm8, xmm13
    push rcx
    cmp qword ptr [rcx + 64], 0
    mov rcx, [rcx + 56]
    mov rax, r10
    je 1f
{wide(False)}
    mov rax, r11
    add r10, 256
    add r11, 256
    dec rdx
    jz 2f
1:
{wide(True)}
    add rax, 256
    add r10, 256
    add r11, 256
    dec rdx
    jnz 1b
    mov r10, [rsp]
    cmp qword ptr [r10 + 64], 0
    je 3f
2:
{nl.join(sum([hash_step(i) for i in range(8)] + hash_end, []))}
3:  pop rcx
    vpshufb xmm8, xmm8, xmm13
    mov rax, [rcx + 48]
    vmovdqu [rax], xmm8
    vzeroall
6:  ret
90: .byte 15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0
91: .quad 1, 0xC200000000000000
92: .long 2,0,0,0, 2,0,0,0
93: .long 0,0,0,0, 1,0,0,0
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


PUSH = nl.join(f"    push {r}" for r in ("rbx", "rsi", "rdi", "rbp", "r12", "r13", "r14", "r15"))
POP = nl.join(f"    pop {r}" for r in ("r15", "r14", "r13", "r12", "rbp", "rdi", "rsi", "rbx"))

# ---- Poly1305 with AVX2: four blocks side by side in limbs of 26 bits, eight per turn:
# h = (h * r^8 + four blocks * r^4) + four blocks, and at the end the lanes times r^4, r^2, r^3
# and r (the order in which vpunpck leaves the blocks).
def poly_split(out, at, t):
    """The limbs of the four blocks at rdx + at in the registers `out`; t is one more, ymm15 the mask."""
    a, b, c, d, e = out
    return [f"    vmovdqu ymm{a}, [rdx + {at}]", f"    vmovdqu ymm{b}, [rdx + {at + 32}]", f"    vpunpcklqdq ymm{t}, ymm{a}, ymm{b}", f"    vpunpckhqdq ymm{e}, ymm{a}, ymm{b}",
            f"    vpand ymm{a}, ymm{t}, ymm15", f"    vpsrlq ymm{b}, ymm{t}, 26", f"    vpand ymm{b}, ymm{b}, ymm15", f"    vpsrlq ymm{t}, ymm{t}, 52", f"    vpsllq ymm{c}, ymm{e}, 12",
            f"    vpor ymm{c}, ymm{c}, ymm{t}", f"    vpand ymm{c}, ymm{c}, ymm15", f"    vpsrlq ymm{d}, ymm{e}, 14", f"    vpand ymm{d}, ymm{d}, ymm15", f"    vpsrlq ymm{e}, ymm{e}, 40",
            f"    vpor ymm{e}, ymm{e}, [rip + 91f]"]


def poly_mul(at, add):
    """ymm5..9 = (or +=) the limbs in ymm0..4 times the table at rsp + at: r0..r4, 5r1..5r4."""
    o = []
    for d in range(5):
        for a in range(5):
            k = 32 * (d - a if a <= d else 4 + 5 + d - a)
            if a == 0 and not add:
                o += [f"    vpmuludq ymm{5 + d}, ymm0, [rsp + {at + k}]"]
            else:
                o += [f"    vpmuludq ymm14, ymm{a}, [rsp + {at + k}]", f"    vpaddq ymm{5 + d}, ymm{5 + d}, ymm14"]
    return o


def poly_carry():
    o = []
    for a, b in ((5, 6), (8, 9), (6, 7), (9, 5), (7, 8), (5, 6), (8, 9)):
        o += [f"    vpsrlq ymm14, ymm{a}, 26", f"    vpand ymm{a}, ymm{a}, ymm15", f"    vpaddq ymm{b}, ymm{b}, ymm14"]
        if a == 9:
            o += ["    vpsllq ymm14, ymm14, 2", "    vpaddq ymm5, ymm5, ymm14"]
    return o


# (r14, r15, rbp) *= (r10, r11), partly reduced. r12 = r11 * 5 / 4: r11 is a multiple of 4.
poly_scalar = S["poly1305"][S["poly1305"].index("    mov rax, r14\n    mul r10"):S["poly1305"].index("    add rsi, 16")]
RN, R4, R8 = 0, 288, 576


def poly_power(at, lanes):
    """The limbs of (r14, r15, rbp) to the given lanes of the table at rsp + at."""
    o = []
    for i, code in enumerate((["mov rax, r14"], ["mov rax, r14", "shr rax, 26"], ["mov rax, r14", "shr rax, 52", "mov rdx, r15", "shl rdx, 12", "or rax, rdx"], ["mov rax, r15", "shr rax, 14"], ["mov rax, r15", "shr rax, 40", "mov rdx, rbp", "shl rdx, 24", "or rax, rdx"])):
        o += ["    " + c for c in code] + (["    and eax, 0x3ffffff"] if i < 4 else [])
        o += [f"    mov [rsp + {at + 32 * i + 8 * j}], rax" for j in lanes]
        if i:
            o += ["    lea rax, [rax + rax * 4]"] + [f"    mov [rsp + {at + 128 + 32 * i + 8 * j}], rax" for j in lanes]
    return nl.join(o)


routine("poly1305_wide", "(state [h0, h1, h2, r0, r1], data, n): adds 4 + 8n whole blocks", f"""
{PUSH}
    mov rsi, rdx
    mov r9, rsp
    sub rsp, 928
    and rsp, -32
    mov [rsp + 864], r9
    mov r10, [rcx + 24]
    mov r11, [rcx + 32]
    mov r12, r11
    shr r12, 2
    add r12, r11
    mov r14, r10
    mov r15, r11
    xor ebp, ebp
    xor r9d, r9d
{poly_power(RN, [3])}
{poly_scalar}
{poly_power(RN, [1])}
{poly_scalar}
{poly_power(RN, [2])}
{poly_scalar}
{poly_power(RN, [0])}
{poly_power(R4, range(4))}
{(nl + poly_scalar).join([""] * 5)}
{poly_power(R8, range(4))}
    mov rdx, rsi
    vpbroadcastq ymm15, [rip + 90f]
{nl.join(poly_split(range(5), 0, 5))}
    # The value so far goes to the lane of the first block.
    mov r14, [rcx]
    mov r15, [rcx + 8]
    mov rbp, [rcx + 16]
    mov rax, r14
    and eax, 0x3ffffff
    vmovq xmm5, rax
    vpaddq ymm0, ymm0, ymm5
    mov rax, r14
    shr rax, 26
    and eax, 0x3ffffff
    vmovq xmm5, rax
    vpaddq ymm1, ymm1, ymm5
    mov rax, r14
    shr rax, 52
    mov r9, r15
    shl r9, 12
    or rax, r9
    and eax, 0x3ffffff
    vmovq xmm5, rax
    vpaddq ymm2, ymm2, ymm5
    mov rax, r15
    shr rax, 14
    and eax, 0x3ffffff
    vmovq xmm5, rax
    vpaddq ymm3, ymm3, ymm5
    mov rax, r15
    shr rax, 40
    mov r9, rbp
    shl r9, 24
    or rax, r9
    vmovq xmm5, rax
    vpaddq ymm4, ymm4, ymm5
    add rdx, 64
    test r8, r8
    jz 2f
1:
{nl.join(poly_mul(R8, False))}
{nl.join(poly_split(range(5), 0, 14))}
{nl.join(poly_mul(R4, True))}
{nl.join(poly_carry())}
{nl.join(poly_split(range(5), 64, 14))}
{nl.join(f"    vpaddq ymm{i}, ymm{i}, ymm{5 + i}" for i in range(5))}
    add rdx, 128
    dec r8
    jnz 1b
2:
{nl.join(poly_mul(RN, False))}
{nl.join(poly_carry())}
{nl.join(f"    vextracti128 xmm14, ymm{i}, 1{nl}    vpaddq xmm{i}, xmm{i}, xmm14{nl}    vpshufd xmm14, xmm{i}, 78{nl}    vpaddq xmm{i}, xmm{i}, xmm14" for i in range(5, 10))}
    # Five limbs of up to 28 bits, as three words again.
    vmovq r14, xmm5
    vmovq rax, xmm6
    mov rdx, rax
    shl rax, 26
    shr rdx, 38
    add r14, rax
    adc rdx, 0
    mov r15, rdx
    vmovq rax, xmm7
    mov rdx, rax
    shl rax, 52
    shr rdx, 12
    xor ebp, ebp
    add r14, rax
    adc r15, rdx
    vmovq rax, xmm8
    mov rdx, rax
    shl rax, 14
    shr rdx, 50
    add r15, rax
    adc rbp, rdx
    vmovq rax, xmm9
    mov rdx, rax
    shl rax, 40
    shr rdx, 24
    add r15, rax
    adc rbp, rdx
    mov rax, rbp
    shr rax, 2
    lea rax, [rax + rax * 4]
    and ebp, 3
    add r14, rax
    adc r15, 0
    adc rbp, 0
    mov [rcx], r14
    mov [rcx + 8], r15
    mov [rcx + 16], rbp
    vpxor ymm0, ymm0, ymm0
{nl.join(f"    vmovdqa [rsp + {32 * i}], ymm0" for i in range(27))}
    vzeroall
    mov rsp, [rsp + 864]
{POP}
    ret
90: .quad 0x3ffffff
91: .quad 0x1000000, 0x1000000, 0x1000000, 0x1000000
""")


# ---- ChaCha20 and Poly1305 at once: the cipher keeps the vector part of the processor busy, and
# meanwhile the integer part hashes 32 blocks, with the 64-bit limbs of poly1305 and mulx.
POLY_BLOCK = """    add r14, [rsi]
    adc r15, [rsi + 8]
    adc rbp, 1
    mov rdx, r14
    mulx rdi, rbx, r10
    mulx r14, r13, r11
    mov rdx, r15
    mulx rax, r15, r12
    add rbx, r15
    adc rdi, rax
    mulx rax, r15, r10
    add r13, r15
    adc r14, rax
    mov rax, rbp
    imul rax, r12
    add r13, rax
    adc r14, 0
    imul rbp, r10
    add r13, rdi
    adc rbp, r14
    mov rax, rbp
    mov rdx, rbp
    shr rax, 2
    and rdx, -4
    add rax, rdx
    and ebp, 3
    mov r14, rbx
    mov r15, r13
    add r14, rax
    adc r15, 0
    adc rbp, 0
    add rsi, 16""".split(nl)


def mixed(vector, blocks):
    """The vector code with the hash of some blocks spread over it. Neither uses what the other does: vector instructions leave the flags alone."""
    a, b = vector.split(nl), POLY_BLOCK * blocks
    out, k = [], 0
    for i, line in enumerate(a):
        out.append(line)
        while k < len(b) and k * len(a) < (i + 1) * len(b):
            out.append(b[k])
            k += 1
    return nl.join(out + b[k:])


rounds2 = nl.join(quarter(q) for q in ([(0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15)], [(0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)]))
move = lambda text: text.replace("[rdx + ", "[rcx + ")
KEEP = OUT + 256  # below the old stack pointer: the state of the hash, the loop
routine("chacha20_poly1305", "(args): args = [state of ChaCha20, src, dst, groups of 512 bytes, state of Poly1305 as in poly1305, address of as many groups to hash]; the caller advances the counter", f"""
{PUSH}
    mov rax, rsp
    sub rsp, {SIZE + 32}
    and rsp, -32
    mov [rsp + {SIZE}], rax
    mov rax, [rcx + 32]
    mov [rsp + {KEEP}], rax
    mov r14, [rax]
    mov r15, [rax + 8]
    mov rbp, [rax + 16]
    mov r10, [rax + 24]
    mov r11, [rax + 32]
    mov r12, r11
    shr r12, 2
    add r12, r11
    mov r8, [rcx + 16]
    mov r9, [rcx + 24]
    mov rsi, [rcx + 40]
    mov rax, [rcx]
    mov rcx, [rcx + 8]
    vbroadcasti128 ymm0, [rip + 90f]
    vmovdqa [rsp], ymm0
    vbroadcasti128 ymm0, [rip + 91f]
    vmovdqa [rsp + 32], ymm0
{nl.join(f"    vpbroadcastd ymm0, [rax + {4 * i}]{nl}    vmovdqa [rsp + {ST + 32 * i}], ymm0" for i in range(16))}
    vmovdqa ymm0, [rsp + {ST + 32 * 12}]
    vpaddd ymm0, ymm0, [rip + 92f]
    vmovdqa [rsp + {ST + 32 * 12}], ymm0
1:  test r9, r9
    jz 3f
{nl.join(f"    vmovdqa ymm{i}, [rsp + {ST + 32 * i}]" for i in range(16))}
    mov dword ptr [rsp + {KEEP + 8}], 10
    .p2align 4
2:
{mixed(rounds2, 3)}
    dec dword ptr [rsp + {KEEP + 8}]
    jnz 2b
    # Everything is hashed before the first byte is written: dst may be what is hashed.
{mixed(nl.join([f"    vpaddd ymm{i}, ymm{i}, [rsp + {ST + 32 * i}]" for i in range(16)] + [f"    vmovdqa [rsp + {OUT + 32 * i}], ymm{8 + i}" for i in range(8)]), 2)}
{move(transpose8(0))}
{nl.join(f"    vmovdqa ymm{i}, [rsp + {OUT + 32 * i}]" for i in range(8))}
{move(transpose8(1))}
    vpbroadcastd ymm0, [rip + 93f]
    vpaddd ymm0, ymm0, [rsp + {ST + 32 * 12}]
    vmovdqa [rsp + {ST + 32 * 12}], ymm0
    add rcx, 512
    add r8, 512
    dec r9
    jmp 1b
3:  mov rax, [rsp + {KEEP}]
    mov [rax], r14
    mov [rax + 8], r15
    mov [rax + 16], rbp
    vpxor ymm0, ymm0, ymm0
{nl.join(f"    vmovdqa [rsp + {ST + 32 * i}], ymm0" for i in range(24))}
    vzeroall
    mov rsp, [rsp + {SIZE}]
{POP}
    ret
90: .byte 2,3,0,1,6,7,4,5,10,11,8,9,14,15,12,13
91: .byte 3,0,1,2,7,4,5,6,11,8,9,10,15,12,13,14
92: .long 0,1,2,3,4,5,6,7
93: .long 8
""")


# ---- modular arithmetic on numbers of k 64-bit limbs, for the signature checks. m points to
# [-1/n mod 2^64, k, 1 when n is the prime of P-256 + 2 when the processor has mulx, adcx and
# adox, scratch of 2k + 2 words, 0, n...].
# The results are below n when the operands are. No branch and no address depends on the value of
# a number: the last subtraction, whether it is needed or not, is always done and chosen from
# with conditional moves. The primes of RSA keys go through the general product.
N = 40  # offset of n in m


def muladd(row, last, a, factor, carry="rbp"):
    """(carry, row) = row + a * factor + carry, over the registers of row; then the two on top."""
    o = [f"    xor {carry}, {carry}"]
    for j, t in enumerate(row):
        o += [f"    mov rax, {a(j)}", f"    mul {factor}", f"    add rax, {carry}", "    adc rdx, 0", f"    add {t}, rax", "    adc rdx, 0", f"    mov {carry}, rdx"]
    return o + [f"    add {last[0]}, {carry}", f"    adc {last[1]}, 0"]


def mont(k, p256=False):
    """The product by rows, k + 2 registers holding the sum: rsi = a, rdi = b, rcx = m."""
    t = [f"r{8 + i}" for i in range(k + 2)]
    o = [f"    xor {r}d, {r}d" for r in t]
    for i in range(k):
        o += muladd(t[:k], t[k:], lambda j: f"[rsi + {8 * j}]", f"qword ptr [rdi + {8 * i}]")
        if p256:
            # -1/p is 1, and p = 2^256 - 2^224 + 2^192 + 2^96 - 1: one product and shifts.
            o += [f"    mov rax, {t[0]}", f"    mov rbp, {t[0]}", f"    shl {t[0]}, 32", "    shr rbp, 32", f"    mul qword ptr [rcx + {N + 24}]",
                  f"    add {t[1]}, {t[0]}", f"    adc {t[2]}, rbp", f"    adc {t[3]}, rax", f"    adc {t[4]}, rdx", f"    adc {t[5]}, 0", f"    xor {t[0]}d, {t[0]}d"]
        else:
            o += [f"    mov rbx, [rcx]", f"    imul rbx, {t[0]}"] + muladd(t[:k], t[k:], lambda j: f"[rcx + {N + 8 * j}]", "rbx")
        t = t[1:] + t[:1]
    o += ["    mov rdx, [rsp]"]
    o += reduce_once(t[:k], t[k], "rdx", "rcx")
    return nl.join(o)


def adx_row(t, a, zero):
    """t[0..k+1] += rdx * the k words at a(j): the low halves of the products along one chain of
    carries (adox), the high ones along the other (adcx). t[k + 1] is 0 before."""
    k = len(t) - 2
    o = [f"    xor {zero}d, {zero}d" if zero[1].isdigit() else f"    xor e{zero[1:]}, e{zero[1:]}"]
    for j in range(k):
        o += [f"    mulx rbx, rax, {a(j)}", f"    adox {t[j]}, rax", f"    adcx {t[j + 1]}, rbx"]
    return o + [f"    adox {t[k]}, {zero}", f"    adcx {t[k + 1]}, {zero}", f"    adox {t[k + 1]}, {zero}"]


def p256_step(t, top=f"[rcx + {N + 24}]"):
    """t[0..3] and what comes out above them: t += t[0] p, for the prime of P-256."""
    return [f"    mov rdx, {t[0]}", f"    mov rax, {t[0]}", f"    mov rbx, {t[0]}", "    shl rax, 32", "    shr rbx, 32", f"    mulx rbp, rdx, {top}",
            f"    add {t[1]}, rax", f"    adc {t[2]}, rbx", f"    adc {t[3]}, rdx"]


def mont_adx(p256):
    """As mont(4), with mulx, adcx and adox."""
    t = [f"r{8 + i}" for i in range(6)]
    o = [f"    xor {r}d, {r}d" for r in t]
    for i in range(4):
        o += [f"    mov rdx, [rdi + {8 * i}]"] + adx_row(t, lambda j: f"[rsi + {8 * j}]", "r14")
        if p256:
            o += p256_step(t) + [f"    adc {t[4]}, rbp", f"    adc {t[5]}, 0", f"    xor {t[0]}d, {t[0]}d"]
        else:
            o += [f"    mov rdx, {t[0]}", "    imul rdx, [rcx]"] + adx_row(t, lambda j: f"[rcx + {N + 8 * j}]", "r14")
        t = t[1:] + t[:1]
    return nl.join(o + ["    mov rdx, [rsp]"] + reduce_once(t[:4], t[4], "rdx", "rcx"))


# The square of the 4 words at rsi in r8 to r15: each product of two different words once, doubled.
square4 = """    mov rdx, [rsi]
    mulx r10, r9, [rsi + 8]
    mulx r11, rax, [rsi + 16]
    add r10, rax
    mulx r12, rax, [rsi + 24]
    adc r11, rax
    adc r12, 0
    mov rdx, [rsi + 8]
    xor r13d, r13d
    mulx rbx, rax, [rsi + 16]
    add r11, rax
    adc r12, rbx
    adc r13, 0
    mulx rbx, rax, [rsi + 24]
    add r12, rax
    adc r13, rbx
    mov rdx, [rsi + 16]
    mov r14d, 0
    adc r14, 0
    mulx rbx, rax, [rsi + 24]
    add r13, rax
    adc r14, rbx
    xor r15d, r15d
    add r9, r9
    adc r10, r10
    adc r11, r11
    adc r12, r12
    adc r13, r13
    adc r14, r14
    adc r15, r15
    mov rdx, [rsi]
    mulx rbx, r8, rdx
    add r9, rbx
    mov rdx, [rsi + 8]
    mulx rbx, rax, rdx
    adc r10, rax
    adc r11, rbx
    mov rdx, [rsi + 16]
    mulx rbx, rax, rdx
    adc r12, rax
    adc r13, rbx
    mov rdx, [rsi + 24]
    mulx rbx, rax, rdx
    adc r14, rax
    adc r15, rbx"""


def p256_square():
    """a^2 / 2^256 mod the prime of P-256: the lower half reduced word by word, then the upper one added."""
    t = ["r8", "r9", "r10", "r11"]
    o = [square4]
    for i in range(4):
        o += p256_step(t) + ["    adc rbp, 0", f"    mov {t[0]}, rbp"]
        t = t[1:] + t[:1]
    o += [f"    {'adc' if j else 'add'} r{8 + j}, r{12 + j}" for j in range(4)] + ["    mov r12d, 0", "    adc r12, 0", "    mov rdx, [rsp]"]
    return nl.join(o + reduce_once(["r8", "r9", "r10", "r11"], "r12", "rdx", "rcx"))


def reduce_once(t, top, out, m):
    """out = t - n when that is not negative, else t; top is the word above t."""
    o = [f"    mov [{out} + {8 * j}], {r}" for j, r in enumerate(t)]
    o += [f"    {'sbb' if j else 'sub'} {r}, [{m} + {N + 8 * j}]" for j, r in enumerate(t)] + [f"    sbb {top}, 0"]
    o += [f"    cmovc {r}, [{out} + {8 * j}]" for j, r in enumerate(t)]
    return o + [f"    mov [{out} + {8 * j}], {r}" for j, r in enumerate(t)]


routine("mont_mul", "(o, a, b, m): o = a * b / 2^(64k) mod n, for k of 2 and more; o may be a or b", f"""
{PUSH}
    push rcx
    mov rsi, rdx
    mov rdi, r8
    mov rcx, r9
    mov rax, [rcx + 8]
    cmp rax, 4
    jne 2f
    # Which of the shapes it is depends on the modulus and the processor, and whether a is b on
    # the addresses, not on the numbers.
    mov eax, [rcx + 16]
    test eax, 2
    jz 10f
    test eax, 1
    jz 11f
    cmp rsi, rdi
    je 12f
{mont_adx(True)}
    jmp 9f
12:
{p256_square()}
    jmp 9f
11:
{mont_adx(False)}
    jmp 9f
10: test eax, 1
    jz 1f
{mont(4, True)}
    jmp 9f
1:
{mont(4)}
    jmp 9f
2:  cmp rax, 6
    jne 3f
{mont(6)}
    jmp 9f
3:  mov r12, rax
    mov r13, [rcx + 24]
    lea r14, [rcx + {N}]
    mov r15, [rcx]
    lea rcx, [r12 + 2]
    xor eax, eax
4:  mov [r13 + rcx * 8 - 8], rax
    dec rcx
    jnz 4b
    mov r11, r12
5:  mov rbx, [rdi]
    add rdi, 8
    xor ebp, ebp
    xor ecx, ecx
6:  mov rax, [rsi + rcx * 8]
    mul rbx
    add rax, rbp
    adc rdx, 0
    add [r13 + rcx * 8], rax
    adc rdx, 0
    mov rbp, rdx
    inc rcx
    cmp rcx, r12
    jb 6b
    xor eax, eax
    add [r13 + r12 * 8], rbp
    adc rax, 0
    mov [r13 + r12 * 8 + 8], rax
    mov rbx, [r13]
    imul rbx, r15
    mov rax, [r14]
    mul rbx
    add rax, [r13]
    adc rdx, 0
    mov rbp, rdx
    mov ecx, 1
7:  mov rax, [r14 + rcx * 8]
    mul rbx
    add rax, rbp
    adc rdx, 0
    add rax, [r13 + rcx * 8]
    adc rdx, 0
    mov [r13 + rcx * 8 - 8], rax
    mov rbp, rdx
    inc rcx
    cmp rcx, r12
    jb 7b
    mov rax, [r13 + r12 * 8 + 8]
    add rbp, [r13 + r12 * 8]
    adc rax, 0
    mov [r13 + r12 * 8 - 8], rbp
    mov [r13 + r12 * 8], rax
    dec r11
    jnz 5b
    mov rdi, [rsp]
    mov r11, r12
    xor ecx, ecx
8:  mov rax, [r13 + rcx * 8]
    sbb rax, [r14 + rcx * 8]
    mov [rdi + rcx * 8], rax
    inc rcx
    dec r11
    jnz 8b
    mov rax, [r13 + r12 * 8]
    sbb rax, 0
    # All ones when the product was below n already: it is taken back, with the same steps.
    sbb r11, r11
    xor ecx, ecx
8:  mov rax, [rdi + rcx * 8]
    mov rdx, [r13 + rcx * 8]
    test r11, r11
    cmovnz rax, rdx
    mov [rdi + rcx * 8], rax
    inc rcx
    cmp rcx, r12
    jb 8b
9:  pop rcx
{POP}
    ret
""")

# ---- the products of RSA, with mulx, adcx and adox, for k a multiple of 8. The numbers are cut
# into blocks of 8 words, and K = k / 8. A block of a product waits in r8 to r15 (the window) and
# turns by a register with each word that is done. The branches count blocks: none depends on a
# number, nor does any address, so the same code serves checks and signatures.
def block_row(w, words, first=None):
    """The window w += rdx * the words, with two chains of carries that start at zero. The lowest
    register, once done, is stored by `first` and then becomes the highest of the next window."""
    o = []
    for j, a in enumerate(words[:-1]):
        o += [f"    mulx rbx, rax, {a}", f"    adox {w[j]}, rax", f"    adcx {w[j + 1]}, rbx"]
    o += [first] if first else []
    return o + [f"    mulx {w[0]}, rax, {words[-1]}", f"    adox {w[7]}, rax", "    mov eax, 0", f"    adcx {w[0]}, rax", f"    adox {w[0]}, rax"]


def rsa_blocks():
    """80: the window and the 8 words at rdi, plus the block at rsi times the one at rbp; the lower
    half goes to rdi, the upper one stays in the window. With B = 2^512 it fits: (B - 1)^2 +
    2 (B - 1) = B^2 - 1.
    81: writes to rbp the 8 factors of n that make the window end in zeros, and adds them times
    the block of n at rsi; what is above the zeros stays in the window. -1/n is at rbp + 64.
    82: the 8 words at rdi plus the products of two different words of the block at rsi, each once;
    the lower half goes to rdi, the upper one stays in the window.
    They change rax, rbx and rdx."""
    a = [f"[rsi + {8 * j}]" for j in range(8)]
    r = lambda c: f"r{8 + c % 8}"
    o = ["80:"]
    for i in range(8):
        w = [r(i + j) for j in range(8)]
        o += [f"    mov rdx, [rbp + {8 * i}]", "    xor eax, eax", f"    adcx {w[0]}, [rdi + {8 * i}]"] + block_row(w, a, f"    mov [rdi + {8 * i}], {w[0]}")
    o += ["    ret", "81:"]
    for i in range(8):
        w = [r(i + j) for j in range(8)]
        o += [f"    mov rdx, {w[0]}", "    imul rdx, [rbp + 64]", f"    mov [rbp + {8 * i}], rdx", "    xor eax, eax"] + block_row(w, a)
    o += ["    ret", "82:"] + [f"    mov {r(j)}, [rdi + {8 * j}]" for j in range(8)]
    # Word u times the words above it: column c is in r(c), and column u is done.
    for u in range(7):
        o += [f"    mov [rdi + {8 * u}], {r(u)}", f"    mov rdx, {a[u]}", "    xor eax, eax"]
        for v in range(u + 1, 7):
            o += [f"    mulx rbx, rax, {a[v]}", f"    adox {r(u + v)}, rax", f"    adcx {r(u + v + 1)}, rbx"]
        o += [f"    mulx {r(u)}, rax, {a[7]}", f"    adox {r(u + 7)}, rax", "    mov eax, 0", f"    adcx {r(u)}, rax", f"    adox {r(u)}, rax"]
    return nl.join(o + ["    mov [rdi + 56], r15", "    xor r15d, r15d", "    ret"])


def each_word(*lines, n=8):
    return nl.join("    " + x.format(at=8 * j, r=f"r{8 + j}", two=16 * j) for j in range(n) for x in lines)


routine("rsa_mul", "(o, a, b, m): as mont_mul, for k a multiple of 8 and a processor with mulx, adcx and adox; b at the address of a makes a square", f"""
{PUSH}
    # 0 the factors of n for a block, 64 -1/n, 72 the carry, 80 o, 88 K, 96 n, 104 where the 2k
    # words of the product are, 112 a, 120 b, 128 a count of blocks
    sub rsp, 136
    mov [rsp + 80], rcx
    mov [rsp + 112], rdx
    mov [rsp + 120], r8
    mov rax, [r9]
    mov [rsp + 64], rax
    mov rcx, [r9 + 8]
    shr rcx, 3
    mov [rsp + 88], rcx
    lea rax, [r9 + {N}]
    mov [rsp + 96], rax
    mov rdi, [r9 + 24]
    mov [rsp + 104], rdi
    xor eax, eax
    mov [rsp + 72], rax
    mov [rsp + 128], rax
20:
{each_word("mov [rdi + {at}], rax")}
    add rdi, 64
    dec rcx
    jnz 20b
    cmp rdx, r8
    je 24f
    # The product: every block of a times every block of b.
22:
{each_word("xor {r}, {r}")}
    mov rbp, [rsp + 128]
    shl rbp, 6
    mov rdi, [rsp + 104]
    add rdi, rbp
    add rbp, [rsp + 120]
    mov rsi, [rsp + 112]
    mov rcx, [rsp + 88]
23: call 80f
    add rsi, 64
    add rdi, 64
    dec rcx
    jnz 23b
{each_word("mov [rdi + {at}], {r}")}
    mov rax, [rsp + 128]
    inc rax
    mov [rsp + 128], rax
    cmp rax, [rsp + 88]
    jb 22b
    jmp 28f
    # The square: the products of two different words, each once,
24: mov rbp, [rsp + 128]
    mov rcx, [rsp + 88]
    sub rcx, rbp
    shl rbp, 6
    mov rdi, [rsp + 104]
    lea rdi, [rdi + rbp * 2]
    add rbp, [rsp + 112]
    mov rsi, rbp
    call 82f
    jmp 26f
25: add rsi, 64
    call 80f
26: add rdi, 64
    dec rcx
    jnz 25b
{each_word("mov [rdi + {at}], {r}")}
    mov rax, [rsp + 128]
    inc rax
    mov [rsp + 128], rax
    cmp rax, [rsp + 88]
    jb 24b
    # then twice that (one chain of carries) plus the square of each word (the other).
    mov rsi, [rsp + 112]
    mov rdi, [rsp + 104]
    mov rcx, [rsp + 88]
    xor eax, eax
27:
{each_word("mov rdx, [rsi + {at}]", "mulx rbx, rax, rdx", "mov r8, [rdi + {two}]", "mov r9, [rdi + {two} + 8]", "adcx r8, r8", "adox r8, rax", "adcx r9, r9", "adox r9, rbx", "mov [rdi + {two}], r8", "mov [rdi + {two} + 8], r9")}
    lea rsi, [rsi + 64]
    lea rdi, [rdi + 128]
    lea rcx, [rcx - 1]
    jrcxz 28f
    jmp 27b
    # Montgomery's reduction: a multiple of n makes each block of the lower half zero.
28: mov rax, [rsp + 88]
    mov [rsp + 128], rax
    mov rdi, [rsp + 104]
    mov rbp, rsp
29:
{each_word("mov {r}, [rdi + {at}]")}
    mov rsi, [rsp + 96]
    mov rcx, [rsp + 88]
    call 81f
    jmp 32f
31: add rsi, 64
    call 80f
32: add rdi, 64
    dec rcx
    jnz 31b
    # The window goes on top, with the carry from there of the block before.
    mov rax, [rsp + 72]
    neg rax
{each_word("adc {r}, [rdi + {at}]", "mov [rdi + {at}], {r}")}
    setc al
    movzx eax, al
    mov [rsp + 72], rax
    mov rdi, [rsp + 104]
    add rdi, 64
    mov [rsp + 104], rdi
    dec qword ptr [rsp + 128]
    jnz 29b
    # The upper half less n goes to o, and is taken back when that is negative.
    mov rsi, rdi
    mov rdx, [rsp + 96]
    mov rdi, [rsp + 80]
    mov rcx, [rsp + 88]
    xor ebx, ebx
33: neg rbx
{each_word("mov {r}, [rsi + {at}]", "sbb {r}, [rdx + {at}]", "mov [rdi + {at}], {r}")}
    sbb rbx, rbx
    neg rbx
    add rsi, 64
    add rdx, 64
    add rdi, 64
    dec rcx
    jnz 33b
    mov rcx, [rsp + 88]
    # All ones when it was below n already: a borrow and no carry.
    cmp [rsp + 72], rbx
    sbb rbx, rbx
34: sub rsi, 64
    sub rdi, 64
    test rbx, rbx
{each_word("mov {r}, [rdi + {at}]", "cmovnz {r}, [rsi + {at}]", "mov [rdi + {at}], {r}")}
    dec rcx
    jnz 34b
    xor eax, eax
{each_word("mov [rsp + {at}], rax", n=10)}
    add rsp, 136
{POP}
    ret
{rsa_blocks()}
""")

# Long division, for public numbers only: its branches and the time of `div` depend on them. A step
# makes the highest word of t zero. A digit is the quotient of the two highest words by the
# highest one of n, which the next word of n corrects (Knuth, volume 2, 4.3.1, algorithm D). It is
# never too low, and at most one too high: then n is added back. (When the highest word equals that
# of n, d >= 2^63, the digit is above d 2^64 / (d + 1) - 1, so 2^64 - 1 is one too high at most as well.)
# To take q n away, q (2^(64k) - n) is added and q is taken from the word above.
routine("rsa_enter", "(t, c, n, k): the lower k words at t = the 2k words there mod n, when the upper k are below n, k is a multiple of 8, the highest bit of n is set and c = 2^(64k) - n. Not for secrets", f"""
{PUSH}
    mov rsi, rdx
    lea rdi, [rcx + r9 * 8]
    lea rdi, [rdi + r9 * 8 - 8]
    mov r10, r9
    shr r10, 3
    mov r11, [r8 + r9 * 8 - 8]
    mov r12, [r8 + r9 * 8 - 16]
    push r9
    # rdi is the highest word, which is to become zero; the k words below it change.
20: mov r13, [rdi]
    mov r15, -1
    cmp r13, r11
    jae 22f
    mov rdx, r13
    mov rax, [rdi - 8]
    div r11
    mov r15, rax
    mov r14, rdx
    mul r12
    cmp [rdi - 16], rax
    sbb r14, rdx
    sbb r15, 0
22: mov rax, r9
    neg rax
    lea rbx, [rdi + rax * 8]
    mov rbp, rsi
    mov rcx, r10
    mov rdx, r15
    xor r14d, r14d
23:
{nl.join(f"    mulx {h}, rax, [rbp + {8 * j}]{nl}    adcx rax, [rbx + {8 * j}]{nl}    adox rax, {g}{nl}    mov [rbx + {8 * j}], rax" for j, (h, g) in enumerate([("r15", "r14"), ("r14", "r15")] * 4))}
    lea rbp, [rbp + 64]
    lea rbx, [rbx + 64]
    lea rcx, [rcx - 1]
    jrcxz 24f
    jmp 23b
24: mov eax, 0
    adcx r14, rax
    adox r14, rax
    add r13, r14
    sub r13, rdx
    jz 27f
    # Too much was taken away.
    mov rbx, r9
    neg rbx
    xor ecx, ecx
    xor ebp, ebp
26: mov rax, [r8 + rcx * 8]
    neg rbp
    adc [rdi + rbx * 8], rax
    sbb rbp, rbp
    neg rbp
    inc rcx
    inc rbx
    jnz 26b
27: sub rdi, 8
    dec qword ptr [rsp]
    jnz 20b
    pop r9
{POP}
    ret
""")


# ---- whole steps on P-256, with mulx, adcx and adox. The numbers are in Montgomery form, below
# the prime, in the stack frame; 80 multiplies those at rsi and rdi and 81 squares the one at
# rsi, with the result in rax, rbx, rdx and rbp.
def pf(names):
    """The places of numbers in the frame, and the size of all."""
    return {n: 32 * i for i, n in enumerate(names.split())}, 32 * len(names.split())


def pf_out(o):
    return "".join(f"{nl}    mov [rsp + {PF[o] + 8 * j}], {r}" for j, r in enumerate(("rax", "rbx", "rdx", "rbp")))


def pf_mul(o, a, b):
    if a == b:
        return f"    lea rsi, [rsp + {PF[a]}]{nl}    call 81f" + pf_out(o)
    return f"    lea rsi, [rsp + {PF[a]}]{nl}    lea rdi, [rsp + {PF[b]}]{nl}    call 80f" + pf_out(o)


# r8 to r11 with r12 above them, less p when that is not negative.
pf_cut = ["    mov rax, r8", "    mov rbx, r9", "    mov rdx, r10", "    mov rbp, r11", "    sub rax, -1", "    sbb rbx, [rip + 92f]", "    sbb rdx, 0", "    sbb rbp, [rip + 93f]", "    sbb r12, 0",
          "    cmovc rax, r8", "    cmovc rbx, r9", "    cmovc rdx, r10", "    cmovc rbp, r11"]


def pf_add(o, a, b):
    return nl.join([f"    mov r{8 + j}, [rsp + {PF[a] + 8 * j}]" for j in range(4)] + [f"    {'adc' if j else 'add'} r{8 + j}, [rsp + {PF[b] + 8 * j}]" for j in range(4)] + ["    mov r12d, 0", "    adc r12, 0"] + pf_cut) + pf_out(o)


def pf_sub(o, a, b):
    t = [f"    mov r{8 + j}, [rsp + {PF[a] + 8 * j}]" for j in range(4)] + [f"    {'sbb' if j else 'sub'} r{8 + j}, [rsp + {PF[b] + 8 * j}]" for j in range(4)]
    t += ["    sbb rax, rax", "    mov ebx, eax", "    mov rdx, [rip + 93f]", "    and rdx, rax", "    add r8, rax", "    adc r9, rbx", "    adc r10, 0", "    adc r11, rdx"]
    return nl.join(t + [f"    mov [rsp + {PF[o] + 8 * j}], r{8 + j}" for j in range(4)])


def pf_steps(text):
    """One operation in each line: o = a * b, o = a + b or o = a - b."""
    out = []
    for line in text.strip().split("\n"):
        o, _, a, op, b = line.split()
        out.append({"*": pf_mul, "+": pf_add, "-": pf_sub}[op](o, a, b))
    return nl.join(out)


def pf_copy(to, at, n):
    return nl.join(f"    vmovdqu ymm0, [{at} + {32 * j}]{nl}    vmovdqu [{to} + {32 * j}], ymm0" for j in range(n))


def pf_calls():
    t = [f"r{8 + i}" for i in range(6)]
    o = ["80:"] + [f"    xor {r}d, {r}d" for r in t]
    for i in range(4):
        o += [f"    mov rdx, [rdi + {8 * i}]"] + adx_row(t, lambda j: f"[rsi + {8 * j}]", "r14") + p256_step(t, "[rip + 93f]") + [f"    adc {t[4]}, rbp", f"    adc {t[5]}, 0", f"    xor {t[0]}d, {t[0]}d"]
        t = t[1:] + t[:1]
    # The number is in r12, r13, r8 and r9 now, with r10 above it.
    move = dict(r8="r12", r9="r13", r10="r8", r11="r9", r12="r10")
    o += [re.sub(r"\br(8|9|10|11|12)\b", lambda m: move[m.group(0)], x) for x in pf_cut] + ["    ret", "81:", square4]
    t = ["r8", "r9", "r10", "r11"]
    for i in range(4):
        o += p256_step(t, "[rip + 93f]") + ["    adc rbp, 0", f"    mov {t[0]}, rbp"]
        t = t[1:] + t[:1]
    o += [f"    {'adc' if j else 'add'} r{8 + j}, r{12 + j}" for j in range(4)] + ["    mov r12d, 0", "    adc r12, 0"] + pf_cut + ["    ret"]
    return nl.join(o + [".balign 8", "92: .quad 0xffffffff", "93: .quad 0xffffffff00000001"])


def pf_leave(size):
    """Clears the frame."""
    return f"""    mov rdi, rsp
    mov ecx, {size // 8}
    xor eax, eax
    rep stosq
    vzeroall
    add rsp, {size}
{POP}
    ret"""


# As __ec_double and __ec_add of std/crypto_ecdsa, which say what the letters are.
PF, SIZE = pf("x y z delta gamma beta alpha u")
routine("p256_double", "(o, a, n): o = 2^n a for a point of P-256 as X, Y and Z (Jacobian), n of 1 and more; o may be a", f"""
{PUSH}
    sub rsp, {SIZE + 16}
    mov [rsp + {SIZE}], rcx
    mov [rsp + {SIZE + 8}], r8
{pf_copy("rsp", "rdx", 3)}
1:
{pf_steps("""
delta = z * z
gamma = y * y
beta = x * gamma
u = x - delta
alpha = x + delta
u = u * alpha
alpha = u + u
alpha = alpha + u
u = y + z
u = u * u
u = u - gamma
z = u - delta
beta = beta + beta
beta = beta + beta
u = alpha * alpha
u = u - beta
x = u - beta
u = beta - x
u = u * alpha
gamma = gamma + gamma
gamma = gamma * gamma
gamma = gamma + gamma
y = u - gamma
""")}
    dec qword ptr [rsp + {SIZE + 8}]
    jnz 1b
    mov rcx, [rsp + {SIZE}]
{pf_copy("rcx", "rsp", 3)}
{pf_leave(SIZE + 16)}
{pf_calls()}
""")

PF, SIZE = pf("x1 y1 z1 x2 y2 z2 aa bb u1 h s1 r hh v w zero")
routine("p256_add", "(o, a, b, 1 for a - b) -> 1: o = a + b for points as above, neither at infinity, or 0 and nothing when their x is the same; o may be a. For public points", f"""
{PUSH}
    sub rsp, {SIZE + 16}
    mov [rsp + {SIZE}], rcx
{pf_copy("rsp", "rdx", 3)}
{pf_copy("rsp + 96", "r8", 3)}
    test r9, r9
    jz 1f
    vpxor ymm0, ymm0, ymm0
    vmovdqu [rsp + {PF["zero"]}], ymm0
{pf_sub("y2", "zero", "y2")}
1:
{pf_steps("""
aa = z1 * z1
bb = z2 * z2
u1 = x1 * bb
h = x2 * aa
bb = bb * z2
s1 = y1 * bb
aa = aa * z1
r = y2 * aa
h = h - u1
r = r - s1
""")}
    mov rax, [rsp + {PF["h"]}]
    or rax, [rsp + {PF["h"] + 8}]
    or rax, [rsp + {PF["h"] + 16}]
    or rax, [rsp + {PF["h"] + 24}]
    jz 2f
{pf_steps("""
w = z1 * z2
z1 = w * h
hh = h * h
v = u1 * hh
h = h * hh
w = r * r
w = w - h
w = w - v
x1 = w - v
v = v - x1
v = v * r
s1 = s1 * h
y1 = v - s1
""")}
    mov rcx, [rsp + {SIZE}]
{pf_copy("rcx", "rsp", 3)}
    mov eax, 1
2:  vzeroupper
    add rsp, {SIZE + 16}
{POP}
    ret
{pf_calls()}
""")

# The scalar times the base point, as __ec_base of std/crypto_sign: complete formulas, and every
# entry of a row is read. ymm15 holds the digit.
PF, SIZE = pf("x1 y1 z1 x2 y2 x3 y3 z3 t0 t1 t2 t3 t4 b")
pick = ["    vpxor ymm0, ymm0, ymm0", "    vpxor ymm1, ymm1, ymm1", "    vpcmpeqd ymm4, ymm4, ymm4", "    vpsrld ymm4, ymm4, 31", "    vmovdqa ymm5, ymm4"]
for j in range(15):
    pick += ["    vpcmpeqd ymm3, ymm15, ymm5", "    vpaddd ymm5, ymm5, ymm4", f"    vpand ymm2, ymm3, [rax + {64 * j}]", "    vpor ymm0, ymm0, ymm2", f"    vpand ymm2, ymm3, [rax + {64 * j + 32}]", "    vpor ymm1, ymm1, ymm2"]
routine("p256_base", "(o, scalar of 32 bytes, table of __comb, b of the curve): o = the scalar times the base point, as X, Y and Z with x = X/Z", f"""
{PUSH}
    sub rsp, {SIZE + 32}
    mov [rsp + {SIZE}], rcx
    mov [rsp + {SIZE + 8}], rdx
    mov [rsp + {SIZE + 16}], r8
    mov qword ptr [rsp + {SIZE + 24}], 0
    vpxor ymm0, ymm0, ymm0
    vmovdqu [rsp + {PF["x1"]}], ymm0
    vmovdqu [rsp + {PF["z1"]}], ymm0
    vmovdqu ymm0, [rip + 91f]
    vmovdqu [rsp + {PF["y1"]}], ymm0
{pf_copy(f"rsp + {PF['b']}", "r9", 1)}
1:  mov rcx, [rsp + {SIZE + 24}]
    mov rdx, [rsp + {SIZE + 8}]
    mov eax, ecx
    shr eax, 1
    movzx edx, byte ptr [rdx + rax]
    and ecx, 1
    shl ecx, 2
    shr edx, cl
    and edx, 15
    vmovd xmm15, edx
    vpbroadcastd ymm15, xmm15
    imul rax, [rsp + {SIZE + 24}], 960
    add rax, [rsp + {SIZE + 16}]
{nl.join(pick)}
    vmovdqu [rsp + {PF["x2"]}], ymm0
    vmovdqu [rsp + {PF["y2"]}], ymm1
{pf_steps("""
t0 = x1 * x2
t1 = y1 * y2
t3 = x2 + y2
t4 = x1 + y1
t3 = t3 * t4
t4 = t0 + t1
t3 = t3 - t4
t4 = y2 * z1
t4 = t4 + y1
y3 = x2 * z1
y3 = y3 + x1
z3 = b * z1
x3 = y3 - z3
z3 = x3 + x3
x3 = x3 + z3
z3 = t1 - x3
x3 = t1 + x3
y3 = b * y3
t1 = z1 + z1
t2 = t1 + z1
y3 = y3 - t2
y3 = y3 - t0
t1 = y3 + y3
y3 = t1 + y3
t1 = t0 + t0
t0 = t1 + t0
t0 = t0 - t2
t1 = t4 * y3
t2 = t0 * y3
y3 = x3 * z3
y3 = y3 + t2
x3 = t3 * x3
x3 = x3 - t1
z3 = t4 * z3
t1 = t3 * t0
z3 = z3 + t1
""")}
    # What came out for a digit of 0, which is no point, is dropped.
    vpxor ymm3, ymm3, ymm3
    vpcmpeqd ymm3, ymm3, ymm15
{nl.join(f"    vmovdqu ymm0, [rsp + {PF[n + '3']}]{nl}    vpblendvb ymm0, ymm0, [rsp + {PF[n + '1']}], ymm3{nl}    vmovdqu [rsp + {PF[n + '1']}], ymm0" for n in "xyz")}
    inc qword ptr [rsp + {SIZE + 24}]
    test qword ptr [rsp + {SIZE + 24}], 64
    jz 1b
    mov rcx, [rsp + {SIZE}]
{pf_copy("rcx", "rsp", 3)}
{pf_leave(SIZE + 32)}
{pf_calls()}
91: .quad 1, 0xffffffff00000000, 0xffffffffffffffff, 0xfffffffe
""")


def add_or_sub(k, sub):
    r = ["r10", "r11", "rax", "rbx", "rsi", "rdx"] if k == 6 else ["r10", "r11", "rax", "rdx"]
    o = [f"    push {x}" for x in r if x in ("rbx", "rsi")]
    o += [f"    mov {x}, [rdx + {8 * j}]" for j, x in enumerate(r)]
    if sub:
        o += [f"    {'sbb' if j else 'sub'} {x}, [r8 + {8 * j}]" for j, x in enumerate(r)] + ["    sbb r8, r8"]
        o += [f"    mov [rcx + {8 * j}], {x}" for j, x in enumerate(r)]
        o += [f"    {'adc' if j else 'add'} {x}, [r9 + {N + 8 * j}]" for j, x in enumerate(r)] + ["    test r8, r8"]
        o += [f"    cmovz {x}, [rcx + {8 * j}]" for j, x in enumerate(r)] + [f"    mov [rcx + {8 * j}], {x}" for j, x in enumerate(r)]
    else:
        o += [f"    {'adc' if j else 'add'} {x}, [r8 + {8 * j}]" for j, x in enumerate(r)] + ["    mov r8d, 0", "    adc r8, 0"]
        o += reduce_once(r, "r8", "rcx", "r9")
    return nl.join(o + [f"    pop {x}" for x in reversed(r) if x in ("rbx", "rsi")] + ["    ret"])


routine("mod_add", "(o, a, b, m): o = a + b mod n, for k of 4 or 6; o may be a or b", f"""
    cmp qword ptr [r9 + 8], 4
    jne 1f
{add_or_sub(4, False)}
1:
{add_or_sub(6, False)}
""")
routine("mod_sub", "(o, a, b, m): o = a - b mod n, for k of 4 or 6; o may be a or b", f"""
    cmp qword ptr [r9 + 8], 4
    jne 1f
{add_or_sub(4, True)}
1:
{add_or_sub(6, True)}
""")

# ---- X25519 (RFC 7748), constant time: no branch or address depends on the scalar. Field
# elements are 4 limbs, any value below 2^256, reduced with 2^256 = 38. Elements live in the
# stack frame, 32 bytes each; the routine at 80 multiplies and the one at 81 has the ladder's
# constant as its factor. Both write to rdi and change everything but rsi, rdi, rcx and rsp.
FE = {n: 32 * i for i, n in enumerate(("x2", "z2", "x3", "z3", "x1", "a", "b", "c", "d", "e", "f"))}
FE_END = 32 * len(FE)  # then the scalar's address, the bit number, the last swap, the result
FRAME = FE_END + 40


# Whether the routine being written has mulx, adcx and adox, and a square at 83.
FE_ADX = False


def fe_mul(o, a, b=None):
    r = [f"    lea rdi, [rsp + {FE[o]}]", f"    lea rsi, [rsp + {FE[a]}]"]
    if FE_ADX and a == b:
        return nl.join(r + ["    call 83f"])
    return nl.join(r + ([f"    lea rcx, [rsp + {FE[b]}]", "    call 80f"] if b else ["    call 81f"]))


def fe_sum(o, a, b, op):
    """o = a + b or a - b; what falls out at the top is 38 per unit, and can fall out twice."""
    add, adc = ("add", "adc") if op == "+" else ("sub", "sbb")
    r = ["r8", "r9", "r10", "r11"]
    t = [f"    mov {x}, [rsp + {FE[a] + 8 * j}]" for j, x in enumerate(r)]
    t += [f"    {adc if j else add} {x}, [rsp + {FE[b] + 8 * j}]" for j, x in enumerate(r)]
    t += ["    sbb rax, rax", "    and eax, 38", f"    {add} r8, rax"] + [f"    {adc} {x}, 0" for x in r[1:]]
    t += ["    sbb rax, rax", "    and eax, 38", f"    {add} r8, rax"]
    return nl.join(t + [f"    mov [rsp + {FE[o] + 8 * j}], {x}" for j, x in enumerate(r)])


def fe_sqr_n(o, a, n):
    """o = a^(2^n)"""
    if n == 1:
        return fe_mul(o, a, a)
    return f"""{fe_mul(o, a, a)}
    mov qword ptr [rsp + {FE_END + 8}], {n - 1}
2:
{fe_mul(o, o, o)}
    dec qword ptr [rsp + {FE_END + 8}]
    jnz 2b"""


# Swaps (x2, z2) with (x3, z3) when eax is 1.
fe_swap = nl.join(["    neg eax", "    movd xmm0, eax", "    pshufd xmm0, xmm0, 0"] + [f"""    movdqu xmm1, [rsp + {at}]
    movdqu xmm2, [rsp + {64 + at}]
    movdqa xmm3, xmm1
    pxor xmm3, xmm2
    pand xmm3, xmm0
    pxor xmm1, xmm3
    pxor xmm2, xmm3
    movdqu [rsp + {at}], xmm1
    movdqu [rsp + {64 + at}], xmm2""" for at in (0, 16, 32, 48)])


def fe_rows():
    o = []
    for i in range(4):
        o += [f"    mov rbx, [rcx + {8 * i}]", "    xor ebp, ebp"]
        for j in range(4):
            o += [f"    mov rax, [rsi + {8 * j}]", "    mul rbx", "    add rax, rbp", "    adc rdx, 0"]
            if i and j < 4:
                o += [f"    add r{8 + i + j}, rax", "    adc rdx, 0"]
            else:
                o += [f"    mov r{8 + i + j}, rax"]
            o += ["    mov rbp, rdx"]
        o += [f"    mov r{12 + i}, rbp"]
    o += ["    mov ebx, 38", "    xor ebp, ebp"]
    for j in range(4):
        o += [f"    mov rax, r{12 + j}", "    mul rbx", "    add rax, rbp", "    adc rdx, 0", f"    add r{8 + j}, rax", "    adc rdx, 0", "    mov rbp, rdx"]
    return nl.join(o)


fe_small = nl.join(["    mov ebx, 121666", "    xor ebp, ebp"] + [f"    mov rax, [rsi + {8 * j}]\n    mul rbx\n    add rax, rbp\n    adc rdx, 0\n    mov r{8 + j}, rax\n    mov rbp, rdx" for j in range(4)])
# rbp units of 2^256 come back as 38 each; if that carries out, what is left is tiny.
fe_fold = nl.join(["    imul rbp, rbp, 38", "    add r8, rbp", "    adc r9, 0", "    adc r10, 0", "    adc r11, 0", "    sbb rax, rax", "    and eax, 38", "    add r8, rax"]
                  + [f"    mov [rdi + {8 * j}], r{8 + j}" for j in range(4)] + ["    ret"])
def fe_rows_adx():
    """r8 to r11 = the product of the numbers at rsi and rcx, with units of 2^256 in rbp."""
    o = ["    mov rdx, [rcx]", "    mulx r9, r8, [rsi]", "    mulx r10, rax, [rsi + 8]", "    add r9, rax", "    mulx r11, rax, [rsi + 16]", "    adc r10, rax", "    mulx r12, rax, [rsi + 24]", "    adc r11, rax", "    adc r12, 0"]
    for i in range(1, 4):
        o += ["    xor ebp, ebp", f"    mov rdx, [rcx + {8 * i}]"]
        for j in range(4):
            hi = f"r{9 + i + j}" if j == 3 else "rbx"
            o += [f"    mulx {hi}, rax, [rsi + {8 * j}]", f"    adox r{8 + i + j}, rax"] + ([] if j == 3 else [f"    adcx r{9 + i + j}, rbx"])
        o += [f"    adcx r{12 + i}, rbp", f"    adox r{12 + i}, rbp"]
    return nl.join(o)


# r8 to r15, a number of 512 bits, with 38 for 2^256.
fe_wrap_adx = nl.join(["    mov edx, 38", "    xor ebp, ebp"] + [x for j in range(4) for x in (f"    mulx rbx, rax, r{12 + j}", f"    adox r{8 + j}, rax") + ((f"    adcx r{9 + j}, rbx",) if j < 3 else ())]
                      + ["    adcx rbx, rbp", "    adox rbx, rbp", "    mov rbp, rbx"])


def fe_calls():
    """What the calls of fe_mul go to."""
    if not FE_ADX:
        return f"""80:
{fe_rows()}
82:
{fe_fold}
81:
{fe_small}
    jmp 82b"""
    return f"""80:
{fe_rows_adx()}
84:
{fe_wrap_adx}
82:
{fe_fold}
83:
{square4}
    jmp 84b
81:
{fe_small}
    jmp 82b"""


def fe_end(frame):
    """(z2)^(p - 2) * x2 in its smallest form to the address at rsp + FE_END + 24, and out."""
    return f"""{fe_mul("a", "z2", "z2")}
{fe_sqr_n("b", "a", 2)}
{fe_mul("b", "b", "z2")}
{fe_mul("a", "a", "b")}
{fe_mul("c", "a", "a")}
{fe_mul("b", "b", "c")}
{fe_sqr_n("c", "b", 5)}
{fe_mul("b", "b", "c")}
{fe_sqr_n("c", "b", 10)}
{fe_mul("c", "c", "b")}
{fe_sqr_n("d", "c", 20)}
{fe_mul("c", "c", "d")}
{fe_sqr_n("c", "c", 10)}
{fe_mul("b", "b", "c")}
{fe_sqr_n("c", "b", 50)}
{fe_mul("c", "c", "b")}
{fe_sqr_n("d", "c", 100)}
{fe_mul("c", "c", "d")}
{fe_sqr_n("c", "c", 50)}
{fe_mul("b", "b", "c")}
{fe_sqr_n("b", "b", 5)}
{fe_mul("a", "a", "b")}
{fe_mul("a", "a", "x2")}
    mov r12, 0x7FFFFFFFFFFFFFFF
    mov rax, r11
    shr rax, 63
    and r11, r12
    imul eax, eax, 19
    add r8, rax
    adc r9, 0
    adc r10, 0
    adc r11, 0
    mov rax, r8
    mov rbx, r9
    mov rcx, r10
    mov rdx, r11
    add rax, 19
    adc rbx, 0
    adc rcx, 0
    adc rdx, 0
    bt rdx, 63
    cmovc r8, rax
    cmovc r9, rbx
    cmovc r10, rcx
    cmovc r11, rdx
    and r11, r12
    mov rdi, [rsp + {FE_END + 24}]
{nl.join(f"    mov [rdi + {8 * j}], r{8 + j}" for j in range(4))}
    mov rdi, rsp
    mov ecx, {frame // 8}
    xor eax, eax
    rep stosq
    pxor xmm1, xmm1
    pxor xmm2, xmm2
    pxor xmm3, xmm3
    add rsp, {frame}
{POP}
    ret
{fe_calls()}
"""


def ladder():
    return f"""
{PUSH}
    sub rsp, {FRAME}
    mov [rsp + {FE_END + 24}], rcx
    mov [rsp + {FE_END}], rdx
    xor eax, eax
    mov [rsp + {FE_END + 16}], rax
    mov qword ptr [rsp + {FE_END + 8}], 254
{nl.join(f"    mov [rsp + {FE[n] + 8 * j}], rax" for n in ("x2", "z2", "z3") for j in range(4))}
    inc eax
    mov [rsp + {FE["x2"]}], rax
    mov [rsp + {FE["z3"]}], rax
{nl.join(f"    mov rax, [r8 + {8 * j}]{nl}    mov [rsp + {FE['x1'] + 8 * j}], rax{nl}    mov [rsp + {FE['x3'] + 8 * j}], rax" for j in range(4))}
1:  mov rcx, [rsp + {FE_END + 8}]
    mov rdx, [rsp + {FE_END}]
    mov eax, ecx
    shr eax, 3
    movzx edx, byte ptr [rdx + rax]
    and ecx, 7
    shr edx, cl
    and edx, 1
    mov eax, edx
    xor eax, [rsp + {FE_END + 16}]
    mov [rsp + {FE_END + 16}], rdx
{fe_swap}
{fe_sum("a", "x2", "z2", "+")}
{fe_sum("b", "x2", "z2", "-")}
{fe_sum("c", "x3", "z3", "+")}
{fe_sum("d", "x3", "z3", "-")}
{fe_mul("d", "d", "a")}
{fe_mul("c", "c", "b")}
{fe_mul("a", "a", "a")}
{fe_mul("b", "b", "b")}
{fe_mul("x2", "a", "b")}
{fe_sum("e", "a", "b", "-")}
{fe_mul("f", "e")}
{fe_sum("f", "f", "b", "+")}
{fe_mul("z2", "e", "f")}
{fe_sum("x3", "d", "c", "+")}
{fe_mul("x3", "x3", "x3")}
{fe_sum("z3", "d", "c", "-")}
{fe_mul("z3", "z3", "z3")}
{fe_mul("z3", "z3", "x1")}
    dec qword ptr [rsp + {FE_END + 8}]
    jns 1b
    mov eax, [rsp + {FE_END + 16}]
{fe_swap}
{fe_end(FRAME)}"""


routine("x25519", "(out, scalar, u): the clamped scalar times the point u, 32 bytes each, the top bit of u clear", ladder())
FE_ADX = True
routine("x25519_adx", "the same with mulx, adcx and adox", ladder())

# The scalar times the base point, on the Edwards form of the curve, where the table of
# std/crypto_x25519 has the multiples 1 to 8 of 256^i times the point for i below 32. With
# digits of four bits from -8 to 8, the ones at odd places are added up first, the sum is
# multiplied by 16, and the others are added. The addition formulas (Hisil, Wong, Carter and
# Dawson, 2008, for a = -1, with y + x, y - x and 2dxy of the second point ready) hold for every
# pair of points. Each digit reads all 8 entries of its row, and its sign works by masks.
FE = {n: 32 * i for i, n in enumerate(("x2", "z2", "X", "Y", "Z", "T", "a", "b", "c", "d", "e", "f", "g", "h", "yp", "ym", "td", "mask"))}
FE_END = 32 * len(FE)  # then the digit, the counter of fe_sqr_n, the digits, the result, the table
BASE_FRAME = FE_END + 48


def base_add():
    """(X, Y, Z, T) += the entry of the digit rax."""
    o = ["    mov rcx, [rsp + %d]" % (FE_END + 16), "    movsx ecx, byte ptr [rcx + rax]", "    mov ebx, ecx", "    sar ebx, 31", "    xor ecx, ebx", "    sub ecx, ebx",
         "    shr eax, 1", "    imul eax, eax, 768", "    add rax, [rsp + %d]" % (FE_END + 32),
         "    vmovd xmm8, ecx", "    vpbroadcastd ymm8, xmm8", "    vmovd xmm9, ebx", "    vpbroadcastd ymm9, xmm9",
         "    vpcmpeqd ymm10, ymm10, ymm10", "    vpsrld ymm10, ymm10, 31", "    vmovdqa ymm11, ymm10",
         # 0 is the neutral point: y + x = y - x = 1 and 2dxy = 0.
         "    vpxor ymm2, ymm2, ymm2", "    vpcmpeqd ymm3, ymm8, ymm2", "    vpand ymm0, ymm3, [rip + 90f]", "    vmovdqa ymm1, ymm0"]
    for j in range(8):
        o += ["    vpcmpeqd ymm3, ymm8, ymm11", "    vpaddd ymm11, ymm11, ymm10"]
        o += [f"    vpand ymm{4 + i}, ymm3, [rax + {96 * j + 32 * i}]{nl}    vpor ymm{i}, ymm{i}, ymm{4 + i}" for i in range(3)]
    # The negative of a point has y + x and y - x changed over, and the other sign of 2dxy.
    o += ["    vpxor ymm3, ymm0, ymm1", "    vpand ymm3, ymm3, ymm9", "    vpxor ymm0, ymm0, ymm3", "    vpxor ymm1, ymm1, ymm3"]
    o += [f"    vmovdqu [rsp + {FE[n]}], ymm{r}" for n, r in (("yp", 0), ("ym", 1), ("td", 2), ("mask", 9))]
    o += [fe_sum("a", "Y", "X", "-"), fe_mul("a", "a", "ym"), fe_sum("b", "Y", "X", "+"), fe_mul("b", "b", "yp"), fe_mul("c", "T", "td"), fe_sum("d", "Z", "Z", "+"),
          fe_sum("e", "b", "a", "-"), fe_sum("f", "d", "c", "-"), fe_sum("g", "d", "c", "+"), fe_sum("h", "b", "a", "+"),
          # That sign changes f and g over.
          f"    vmovdqu ymm0, [rsp + {FE['f']}]", f"    vmovdqu ymm1, [rsp + {FE['g']}]", "    vpxor ymm2, ymm0, ymm1", f"    vpand ymm2, ymm2, [rsp + {FE['mask']}]", "    vpxor ymm0, ymm0, ymm2", "    vpxor ymm1, ymm1, ymm2",
          f"    vmovdqu [rsp + {FE['f']}], ymm0", f"    vmovdqu [rsp + {FE['g']}], ymm1",
          fe_mul("X", "e", "f"), fe_mul("Y", "g", "h"), fe_mul("Z", "f", "g"), fe_mul("T", "e", "h")]
    return nl.join(o)


routine("x25519_base", "(out, digits, table): the scalar with 64 digits of a byte each, from -8 to 8, times the base point, 32 bytes", f"""
{PUSH}
    sub rsp, {BASE_FRAME}
    mov [rsp + {FE_END + 24}], rcx
    mov [rsp + {FE_END + 16}], rdx
    mov [rsp + {FE_END + 32}], r8
    xor eax, eax
{nl.join(f"    mov [rsp + {FE[n] + 8 * j}], rax" for n in ("X", "Y", "Z", "T") for j in range(4))}
    inc eax
    mov [rsp + {FE["Y"]}], rax
    mov [rsp + {FE["Z"]}], rax
    mov qword ptr [rsp + {FE_END}], 1
1:  mov rax, [rsp + {FE_END}]
{base_add()}
    add qword ptr [rsp + {FE_END}], 2
    test qword ptr [rsp + {FE_END}], 64
    jz 1b
    test qword ptr [rsp + {FE_END}], 1
    jz 4f
    mov qword ptr [rsp + {FE_END}], 4
3:
{fe_mul("a", "X", "X")}
{fe_mul("b", "Y", "Y")}
{fe_mul("c", "Z", "Z")}
{fe_sum("c", "c", "c", "+")}
{fe_sum("e", "X", "Y", "+")}
{fe_mul("e", "e", "e")}
{fe_sum("h", "a", "b", "+")}
{fe_sum("e", "h", "e", "-")}
{fe_sum("g", "a", "b", "-")}
{fe_sum("f", "c", "g", "+")}
{fe_mul("X", "e", "f")}
{fe_mul("Y", "g", "h")}
{fe_mul("Z", "f", "g")}
{fe_mul("T", "e", "h")}
    dec qword ptr [rsp + {FE_END}]
    jnz 3b
    jmp 1b
4:
{fe_sum("x2", "Z", "Y", "+")}
{fe_sum("z2", "Z", "Y", "-")}
    vzeroall
{fe_end(BASE_FRAME)}90: .quad 1, 0, 0, 0
""")

# The three operations alone, for making that table.
FE = {"o": 0, "a": 32, "b": 64}
FE_END = 96
for name, doc, op in (("fe_mul", "a * b", fe_mul("o", "a", "b")), ("fe_add", "a + b", fe_sum("o", "a", "b", "+")), ("fe_sub", "a - b", fe_sum("o", "a", "b", "-"))):
    routine(name, f"(o, a, b): o = {doc} modulo 2^255 - 19, each any number of 32 bytes", f"""
{PUSH}
    sub rsp, 104
    mov [rsp + 96], rcx
{nl.join(f"    mov rax, [{r} + {8 * j}]{nl}    mov [rsp + {at + 8 * j}], rax" for r, at in (("rdx", 32), ("r8", 64)) for j in range(4))}
{op}
    mov rcx, [rsp + 96]
{nl.join(f"    mov rax, [rsp + {8 * j}]{nl}    mov [rcx + {8 * j}], rax" for j in range(4))}
    add rsp, 104
{POP}
    ret
{fe_calls() if name == "fe_mul" else ""}
""")

# ---- SHA-512
K512 = """428a2f98d728ae22 7137449123ef65cd b5c0fbcfec4d3b2f e9b5dba58189dbbc 3956c25bf348b538 59f111f1b605d019 923f82a4af194f9b ab1c5ed5da6d8118
d807aa98a3030242 12835b0145706fbe 243185be4ee4b28c 550c7dc3d5ffb4e2 72be5d74f27b896f 80deb1fe3b1696b1 9bdc06a725c71235 c19bf174cf692694
e49b69c19ef14ad2 efbe4786384f25e3 0fc19dc68b8cd5b5 240ca1cc77ac9c65 2de92c6f592b0275 4a7484aa6ea6e483 5cb0a9dcbd41fbd4 76f988da831153b5
983e5152ee66dfab a831c66d2db43210 b00327c898fb213f bf597fc7beef0ee4 c6e00bf33da88fc2 d5a79147930aa725 06ca6351e003826f 142929670a0e6e70
27b70a8546d22ffc 2e1b21385c26c926 4d2c6dfc5ac42aed 53380d139d95b3df 650a73548baf63de 766a0abb3c77b2a8 81c2c92e47edaee6 92722c851482353b
a2bfe8a14cf10364 a81a664bbc423001 c24b8b70d0f89791 c76c51a30654be30 d192e819d6ef5218 d69906245565a910 f40e35855771202a 106aa07032bbd1b8
19a4c116b8d2d0c8 1e376c085141ab53 2748774cdf8eeb99 34b0bcb5e19b48a8 391c0cb3c5c95a63 4ed8aa4ae3418acb 5b9cca4f7763e373 682e6ff3d6b2b8a3
748f82ee5defb2fc 78a5636f43172f60 84c87814a1f0ab72 8cc702081a6439ec 90befffa23631e28 a4506cebde82bde9 bef9a3f7b2c67915 c67178f2e372532b
ca273eceea26619c d186b8c721c0c207 eada7dd6cde0eb1e f57d4f7fee6ed178 06f067aa72176fba 0a637dc5a2c898a6 113f9804bef90dae 1b710b35131c471b
28db77f523047d84 32caab7b40c72493 3c9ebe0a15c9bebc 431d67c49c100d4c 4cc5d4becb3e42b6 597f299cfc657e2a 5fcb6fab3ad6faec 6c44198c4a475817""".split()
S8 = [f"r{8 + i}" for i in range(8)]


def round512(t, first):
    a, b, c, d, e, f, g, hh = (S8[(i - t) % 8] for i in range(8))
    # rdi and rdx take turns: b ^ c of this round is a ^ b of the last one.
    bc, ab = ("rdi", "rdx") if t % 2 == 0 else ("rdx", "rdi")
    w = lambda i: f"[rsp + {8 * ((t + i) % 16)}]"
    if first:
        o = [f"    mov rax, [rsi + {8 * t}]", "    bswap rax"]
    else:
        o = [f"    mov rcx, {w(1)}", "    mov rax, rcx", "    ror rax, 7", "    xor rax, rcx", "    ror rax, 1", "    shr rcx, 7", "    xor rax, rcx",
             f"    mov rcx, {w(14)}", "    mov rbx, rcx", "    ror rbx, 42", "    xor rbx, rcx", "    ror rbx, 19", "    shr rcx, 6", "    xor rbx, rcx",
             "    add rax, rbx", f"    add rax, {w(9)}", f"    add rax, {w(0)}"]
    return nl.join(o + [
        f"    mov {w(0)}, rax", f"    add {hh}, rax", f"    add {hh}, [rbp + {8 * t}]",
        f"    mov rbx, {e}", "    ror rbx, 23", f"    xor rbx, {e}", "    ror rbx, 4", f"    xor rbx, {e}", "    ror rbx, 14",
        f"    mov rcx, {f}", f"    xor rcx, {g}", f"    and rcx, {e}", f"    xor rcx, {g}",
        f"    add {hh}, rbx", f"    add {hh}, rcx", f"    add {d}, {hh}",
        f"    mov rbx, {a}", "    ror rbx, 5", f"    xor rbx, {a}", "    ror rbx, 6", f"    xor rbx, {a}", "    ror rbx, 28",
        f"    mov {ab}, {a}", f"    xor {ab}, {b}", f"    and {bc}, {ab}", f"    xor {bc}, {b}", f"    add {hh}, rbx", f"    add {hh}, {bc}"])


routine("sha512", "(state of 8 words of 64 bits, data, number of blocks)", f"""
{PUSH}
    sub rsp, 152
    mov [rsp + 128], rcx
    mov [rsp + 136], r8
    mov rsi, rdx
{nl.join(f"    mov {S8[7 - i]}, [rcx + {8 * (7 - i)}]" for i in range(8))}
1:  cmp qword ptr [rsp + 136], 0
    je 3f
    lea rbp, [rip + 90f]
    mov rdi, r9
    xor rdi, r10
{nl.join(round512(t, True) for t in range(16))}
    mov dword ptr [rsp + 144], 4
2:  add rbp, 128
{nl.join(round512(t, False) for t in range(16))}
    dec dword ptr [rsp + 144]
    jnz 2b
    mov rcx, [rsp + 128]
{nl.join(f"    add {S8[i]}, [rcx + {8 * i}]{nl}    mov [rcx + {8 * i}], {S8[i]}" for i in range(8))}
    add rsi, 128
    dec qword ptr [rsp + 136]
    jmp 1b
3:  mov rdi, rsp
    mov ecx, 16
    xor eax, eax
    rep stosq
    add rsp, 152
{POP}
    ret
90: .quad {", ".join("0x" + k for k in K512)}
""")

# ---- std/linalg: doubles with AVX2 and FMA
def gemm_row(i, body):
    return nl.join(body.format(a=3 * i + j, j=j, at=32 * j, m=12 + j) for j in range(3))


gemm_mem = ["", " + r8", " + 2*r8", " + r9"]
gemm_c = ["", " + r11", " + 2*r11", " + rbp"]
routine("gemm", """(args): C += A B, or C -= A B when sign is the bit pattern of -0.0, a block of four rows of A at a
/// time. args = [k, A, bytes between rows of A, B in panels of 12 columns, bytes between panels,
/// bytes between the rows of a panel, C, bytes between rows of C, panels, blocks, sign]""", f"""
{PUSH}
    mov r8, [rcx + 16]
    lea r9, [r8 + 2*r8]
    mov r10, [rcx + 40]
    mov r11, [rcx + 56]
    lea rbp, [r11 + 2*r11]
    mov rbx, [rcx + 24]
    mov r12, [rcx + 48]
    mov r13, [rcx + 64]
1:  test r13, r13
    jz 9f
    mov r14, [rcx + 72]
    mov r15, [rcx + 8]
    mov rdi, r12
2:  test r14, r14
    jz 8f
    mov rax, r15
    mov rsi, rbx
    mov rdx, [rcx]
{nl.join(f"    vxorpd xmm{i}, xmm{i}, xmm{i}" for i in range(12))}
{nl.join(f"    prefetcht0 [rdi{c} + {o}]" for c in gemm_c for o in (0, 88))}
    test rdx, rdx
    jz 5f
    .p2align 4
4:  vmovupd ymm12, [rsi]
    vmovupd ymm13, [rsi + 32]
    vmovupd ymm14, [rsi + 64]
{nl.join(f"    vbroadcastsd ymm15, qword ptr [rax{gemm_mem[i]}]{nl}" + gemm_row(i, "    vfmadd231pd ymm{a}, ymm15, ymm{m}") for i in range(4))}
    add rax, 8
    add rsi, r10
    dec rdx
    jnz 4b
5:  vbroadcastsd ymm15, qword ptr [rcx + 80]
{nl.join(gemm_row(i, "    vxorpd ymm{a}, ymm{a}, ymm15" + nl + "    vaddpd ymm{a}, ymm{a}, [rdi" + gemm_c[i] + " + {at}]" + nl + "    vmovupd [rdi" + gemm_c[i] + " + {at}], ymm{a}") for i in range(4))}
    lea r15, [r15 + 4*r8]
    lea rdi, [rdi + 4*r11]
    dec r14
    jmp 2b
8:  add rbx, [rcx + 32]
    add r12, 96
    dec r13
    jmp 1b
9:  vzeroupper
{POP}
    ret
""")
routine("dot", "(x, y, n) -> the sum of x[i] * y[i], as the bits of a double", f"""
    vxorpd xmm0, xmm0, xmm0
    vxorpd xmm1, xmm1, xmm1
    vxorpd xmm2, xmm2, xmm2
    vxorpd xmm3, xmm3, xmm3
    sub r8, 16
    jl 2f
1:  vmovupd ymm4, [rcx]
    vmovupd ymm5, [rcx + 32]
    vfmadd231pd ymm0, ymm4, [rdx]
    vfmadd231pd ymm1, ymm5, [rdx + 32]
    vmovupd ymm4, [rcx + 64]
    vmovupd ymm5, [rcx + 96]
    vfmadd231pd ymm2, ymm4, [rdx + 64]
    vfmadd231pd ymm3, ymm5, [rdx + 96]
    add rcx, 128
    add rdx, 128
    sub r8, 16
    jge 1b
2:  vaddpd ymm0, ymm0, ymm1
    vaddpd ymm2, ymm2, ymm3
    vaddpd ymm0, ymm0, ymm2
    add r8, 12
    jl 4f
3:  vmovupd ymm4, [rcx]
    vfmadd231pd ymm0, ymm4, [rdx]
    add rcx, 32
    add rdx, 32
    sub r8, 4
    jge 3b
4:  vextractf128 xmm1, ymm0, 1
    vaddpd xmm0, xmm0, xmm1
    vhaddpd xmm0, xmm0, xmm0
    add r8, 4
    jz 6f
5:  vmovsd xmm4, qword ptr [rcx]
    vfmadd231sd xmm0, xmm4, qword ptr [rdx]
    add rcx, 8
    add rdx, 8
    dec r8
    jnz 5b
6:  vmovq rax, xmm0
    vzeroupper
    ret
""")
routine("axpy", "(y, x, n, s): y[i] += s * x[i], s as the bits of a double", f"""
    vmovq xmm0, r9
    vbroadcastsd ymm0, xmm0
    sub r8, 8
    jl 2f
1:  vmovupd ymm1, [rcx]
    vmovupd ymm2, [rcx + 32]
    vfmadd231pd ymm1, ymm0, [rdx]
    vfmadd231pd ymm2, ymm0, [rdx + 32]
    vmovupd [rcx], ymm1
    vmovupd [rcx + 32], ymm2
    add rcx, 64
    add rdx, 64
    sub r8, 8
    jge 1b
2:  add r8, 8
    jz 4f
3:  vmovsd xmm1, qword ptr [rcx]
    vfmadd231sd xmm1, xmm0, qword ptr [rdx]
    vmovsd qword ptr [rcx], xmm1
    add rcx, 8
    add rdx, 8
    dec r8
    jnz 3b
4:  vzeroupper
    ret
""")
routine("rot", "(x, y, n, cs): the pair x[i], y[i] becomes c x - s y, s x + c y, for cs = [c, s]", f"""
    vbroadcastsd ymm0, qword ptr [r9]
    vbroadcastsd ymm1, qword ptr [r9 + 8]
    sub r8, 4
    jl 2f
1:  vmovupd ymm2, [rcx]
    vmovupd ymm3, [rdx]
    vmulpd ymm4, ymm1, ymm3
    vmulpd ymm5, ymm0, ymm3
    vfmsub231pd ymm4, ymm0, ymm2
    vfmadd231pd ymm5, ymm1, ymm2
    vmovupd [rcx], ymm4
    vmovupd [rdx], ymm5
    add rcx, 32
    add rdx, 32
    sub r8, 4
    jge 1b
2:  add r8, 4
    jz 4f
3:  vmovsd xmm2, qword ptr [rcx]
    vmovsd xmm3, qword ptr [rdx]
    vmulsd xmm4, xmm1, xmm3
    vmulsd xmm5, xmm0, xmm3
    vfmsub231sd xmm4, xmm0, xmm2
    vfmadd231sd xmm5, xmm1, xmm2
    vmovsd qword ptr [rcx], xmm4
    vmovsd qword ptr [rdx], xmm5
    add rcx, 8
    add rdx, 8
    dec r8
    jnz 3b
4:  vzeroupper
    ret
""")
routine("rots", """(p, stride, ab, count): rotations of neighbors in a column of blocks of 16 doubles, stride
/// bytes apart: block 0 with 1, then 1 with 2, and so on. The pair x, y becomes x - a y, y + b x;
/// ab has a and b of each""", f"""
    test r9, r9
    jle 9f
{nl.join(f"    vmovupd ymm{j}, [rcx + {32 * j}]" for j in range(4))}
    .p2align 4
1:  vbroadcastsd ymm4, qword ptr [r8]
    vbroadcastsd ymm5, qword ptr [r8 + 8]
{nl.join(f"    vmovupd ymm{8 + j}, [rcx + rdx + {32 * j}]{nl}    vmovapd ymm{12 + j}, ymm{j}{nl}    vmovapd ymm{j}, ymm{8 + j}{nl}    vfmadd231pd ymm{j}, ymm5, ymm{12 + j}{nl}    vfnmadd231pd ymm{12 + j}, ymm4, ymm{8 + j}{nl}    vmovupd [rcx + {32 * j}], ymm{12 + j}" for j in range(4))}
    add rcx, rdx
    add r8, 16
    dec r9
    jnz 1b
{nl.join(f"    vmovupd [rcx + {32 * j}], ymm{j}" for j in range(4))}
9:  vzeroupper
    ret
""")


routine("amax", "(x, n) -> the first i where |x[i]| is the largest; 0 for n = 0. No nan", f"""
    vpcmpeqd ymm5, ymm5, ymm5
    vpsrlq ymm5, ymm5, 1
    vxorpd xmm0, xmm0, xmm0
    vxorpd xmm1, xmm1, xmm1
    mov r8, rcx
    mov r9, rdx
    sub r9, 8
    jl 2f
1:  vandpd ymm2, ymm5, [r8]
    vandpd ymm3, ymm5, [r8 + 32]
    vmaxpd ymm0, ymm0, ymm2
    vmaxpd ymm1, ymm1, ymm3
    add r8, 64
    sub r9, 8
    jge 1b
2:  add r9, 8
    jz 4f
3:  vmovsd xmm2, qword ptr [r8]
    vandpd xmm2, xmm2, xmm5
    vmaxpd ymm0, ymm0, ymm2
    add r8, 8
    dec r9
    jnz 3b
4:  vmaxpd ymm0, ymm0, ymm1
    vextractf128 xmm1, ymm0, 1
    vmaxpd xmm0, xmm0, xmm1
    vunpckhpd xmm1, xmm0, xmm0
    vmaxsd xmm0, xmm0, xmm1
    vbroadcastsd ymm0, xmm0
    xor eax, eax
    sub rdx, 4
    jl 6f
5:  vandpd ymm2, ymm5, [rcx + 8*rax]
    vcmpeqpd ymm2, ymm2, ymm0
    vmovmskpd r8d, ymm2
    test r8d, r8d
    jnz 8f
    add rax, 4
    cmp rax, rdx
    jle 5b
6:  add rdx, 4
7:  cmp rax, rdx
    jge 9f
    vmovsd xmm2, qword ptr [rcx + 8*rax]
    vandpd xmm2, xmm2, xmm5
    vucomisd xmm2, xmm0
    je 12f
    inc rax
    jmp 7b
8:  bsf r8d, r8d
    add rax, r8
    jmp 12f
9:  xor eax, eax
12: vzeroupper
    ret
""")
routine("peak", "(y, x, n, s): y[i] becomes |x[i]| * s where that is larger, s as the bits of a double", f"""
    vpcmpeqd ymm5, ymm5, ymm5
    vpsrlq ymm5, ymm5, 1
    vmovq xmm4, r9
    vbroadcastsd ymm4, xmm4
    sub r8, 4
    jl 2f
1:  vandpd ymm0, ymm5, [rdx]
    vmulpd ymm0, ymm0, ymm4
    vmaxpd ymm0, ymm0, [rcx]
    vmovupd [rcx], ymm0
    add rcx, 32
    add rdx, 32
    sub r8, 4
    jge 1b
2:  add r8, 4
    jz 4f
3:  vmovsd xmm0, qword ptr [rdx]
    vandpd xmm0, xmm0, xmm5
    vmulsd xmm0, xmm0, xmm4
    vmaxsd xmm0, xmm0, qword ptr [rcx]
    vmovsd qword ptr [rcx], xmm0
    add rcx, 8
    add rdx, 8
    dec r8
    jnz 3b
4:  vzeroupper
    ret
""")


routine("over", "(x, n, d): x[i] /= d, d as the bits of a double", f"""
    vmovq xmm1, r8
    vbroadcastsd ymm1, xmm1
    sub rdx, 4
    jl 2f
1:  vmovupd ymm0, [rcx]
    vdivpd ymm0, ymm0, ymm1
    vmovupd [rcx], ymm0
    add rcx, 32
    sub rdx, 4
    jge 1b
2:  add rdx, 4
    jz 4f
3:  vmovsd xmm0, qword ptr [rcx]
    vdivsd xmm0, xmm0, xmm1
    vmovsd qword ptr [rcx], xmm0
    add rcx, 8
    dec rdx
    jnz 3b
4:  vzeroupper
    ret
""")


routine("flip", """(args): writes the transpose of a block of doubles. args = [from, bytes between its rows, to,
/// bytes between its rows, rows, columns]; rows and columns are multiples of 4, above 0""", f"""
{PUSH}
    mov rdx, [rcx + 8]
    mov r9, [rcx + 24]
    lea r10, [rdx + 2*rdx]
    lea r11, [r9 + 2*r9]
    mov rsi, [rcx]
    mov rdi, [rcx + 16]
    mov rbx, [rcx + 32]
1:  mov r12, rsi
    mov r13, rdi
    mov rbp, [rcx + 40]
2:  vmovupd ymm0, [r12]
    vmovupd ymm1, [r12 + rdx]
    vmovupd ymm2, [r12 + 2*rdx]
    vmovupd ymm3, [r12 + r10]
    vunpcklpd ymm4, ymm0, ymm1
    vunpckhpd ymm5, ymm0, ymm1
    vunpcklpd ymm0, ymm2, ymm3
    vunpckhpd ymm1, ymm2, ymm3
    vperm2f128 ymm2, ymm4, ymm0, 0x20
    vperm2f128 ymm3, ymm5, ymm1, 0x20
    vperm2f128 ymm4, ymm4, ymm0, 0x31
    vperm2f128 ymm5, ymm5, ymm1, 0x31
    vmovupd [r13], ymm2
    vmovupd [r13 + r9], ymm3
    vmovupd [r13 + 2*r9], ymm4
    vmovupd [r13 + r11], ymm5
    add r12, 32
    lea r13, [r13 + 4*r9]
    sub rbp, 4
    jg 2b
    lea rsi, [rsi + 4*rdx]
    add rdi, 32
    sub rbx, 4
    jg 1b
    vzeroupper
{POP}
    ret
""")


both_row = ["r8", "r8 + r9", "r8 + 2*r9", "r8 + rbx"]
routine("both", """(args): four rows of a matrix times a vector, and their sum with four factors, in one pass.
/// args = [a, bytes between its rows, columns, u, y, v, x]: x[i] += the sum of a[i][j] * u[j], and
/// y[j] += the sum of v[i] * a[i][j], for i below 4""", f"""
    push rbx
    mov r8, [rcx]
    mov r9, [rcx + 8]
    mov rdx, [rcx + 16]
    mov r10, [rcx + 24]
    mov r11, [rcx + 32]
    mov rax, [rcx + 40]
    lea rbx, [r9 + 2*r9]
{nl.join(f"    vbroadcastsd ymm{4 + i}, qword ptr [rax + {8 * i}]{nl}    vxorpd xmm{i}, xmm{i}, xmm{i}" for i in range(4))}
    sub rdx, 4
    jl 2f
    .p2align 4
1:  vmovupd ymm8, [r10]
    vmovupd ymm9, [r11]
{nl.join(f"    vmovupd ymm10, [{both_row[i]}]{nl}    vfmadd231pd ymm{i}, ymm8, ymm10{nl}    vfmadd231pd ymm9, ymm{4 + i}, ymm10" for i in range(4))}
    vmovupd [r11], ymm9
    add r8, 32
    add r10, 32
    add r11, 32
    sub rdx, 4
    jge 1b
2:  vhaddpd ymm0, ymm0, ymm1
    vhaddpd ymm2, ymm2, ymm3
    vperm2f128 ymm1, ymm0, ymm2, 0x21
    vblendpd ymm0, ymm0, ymm2, 12
    vaddpd ymm0, ymm0, ymm1
    mov rax, [rcx + 48]
    vaddpd ymm0, ymm0, [rax]
    vmovupd [rax], ymm0
    add rdx, 4
    jz 4f
3:  vmovsd xmm8, qword ptr [r10]
    vmovsd xmm9, qword ptr [r11]
{nl.join(f"    vmovsd xmm10, qword ptr [{both_row[i]}]{nl}    vmovsd xmm0, qword ptr [rax + {8 * i}]{nl}    vfmadd231sd xmm0, xmm8, xmm10{nl}    vmovsd qword ptr [rax + {8 * i}], xmm0{nl}    vfmadd231sd xmm9, xmm{4 + i}, xmm10" for i in range(4))}
    vmovsd qword ptr [r11], xmm9
    add r8, 8
    add r10, 8
    add r11, 8
    dec rdx
    jnz 3b
4:  vzeroupper
    pop rbx
    ret
""")


def careful(x):
    """s and c of four sums, ymm0 and ymm1, += x: Knuth's sum, whose rounding errors go to c."""
    return f"""    vaddpd ymm4, ymm0, {x}
    vsubpd ymm5, ymm4, ymm0
    vsubpd ymm6, ymm4, ymm5
    vsubpd ymm6, ymm0, ymm6
    vsubpd {x}, {x}, ymm5
    vaddpd ymm6, ymm6, {x}
    vaddpd ymm1, ymm1, ymm6
    vmovapd ymm0, ymm4"""


routine("total", """(x, n, m, out): the sums of x[i] - m in four lanes, i mod 4, and their rounding errors. m is
/// the bits of a double, n a multiple of 4; out has 4 sums and 4 errors, which it goes on with""", f"""
    vmovq xmm2, r8
    vbroadcastsd ymm2, xmm2
    vmovupd ymm0, [r9]
    vmovupd ymm1, [r9 + 32]
    sub rdx, 4
    jl 2f
    .p2align 4
1:  vmovupd ymm3, [rcx]
    vsubpd ymm3, ymm3, ymm2
{careful("ymm3")}
    add rcx, 32
    sub rdx, 4
    jge 1b
2:  vmovupd [r9], ymm0
    vmovupd [r9 + 32], ymm1
    vzeroupper
    ret
""")
routine("moment", """(args): the same for (x[i] - mx) * (y[i] - my), and the sums of x[i] - mx after them.
/// args = [x, y, n, mx, my, out]; out has 4 sums, 4 errors and 4 plain sums""", f"""
    mov r8, [rcx]
    mov r9, [rcx + 8]
    mov rdx, [rcx + 16]
    vbroadcastsd ymm2, qword ptr [rcx + 24]
    vbroadcastsd ymm7, qword ptr [rcx + 32]
    mov rax, [rcx + 40]
    vmovupd ymm0, [rax]
    vmovupd ymm1, [rax + 32]
    vmovupd ymm8, [rax + 64]
    sub rdx, 4
    jl 2f
    .p2align 4
1:  vmovupd ymm3, [r8]
    vsubpd ymm3, ymm3, ymm2
    vaddpd ymm8, ymm8, ymm3
    vmovupd ymm9, [r9]
    vsubpd ymm9, ymm9, ymm7
    vmulpd ymm3, ymm3, ymm9
{careful("ymm3")}
    add r8, 32
    add r9, 32
    sub rdx, 4
    jge 1b
2:  vmovupd [rax], ymm0
    vmovupd [rax + 32], ymm1
    vmovupd [rax + 64], ymm8
    vzeroupper
    ret
""")


# ---- std/fourier: the same operations as in __fo_pass4, for two numbers at once
def root(out, x, at, tmp=("ymm12", "ymm13", "ymm14")):
    """[out] = x times the roots at [rax + at] and [rax + rbp + at]."""
    c, s, t = tmp
    return f"""    vmovupd xmm{c[3:]}, [rax + {at}]
    vinsertf128 {c}, {c}, [rax + rbp + {at}], 1
    vpermilpd {s}, {c}, 15
    vmovddup {c}, {c}
    vpermilpd {t}, {x}, 5
    vmulpd {c}, {x}, {c}
    vmulpd {t}, {t}, {s}
    vaddsubpd {c}, {c}, {t}
    vmovupd [{out}], {c}"""


def pairs(reg, at):
    return f"""    vmovupd xmm{reg}, [rcx + {at}]
    vinsertf128 ymm{reg}, ymm{reg}, [r8 + {at}], 1"""


routine("fft4", """(args): count groups of four of the pass of a Fourier transform, two at a time.
/// args = [from, bytes to the next group there, bytes between the four, to, bytes between the
/// four there, roots, bytes to the next three, count]; count is even and above 0""", f"""
{PUSH}
    mov r14, rcx
    mov rcx, [r14]
    mov r10, [r14 + 8]
    mov r11, [r14 + 16]
    mov rdi, [r14 + 24]
    mov rbx, [r14 + 32]
    mov rax, [r14 + 40]
    mov rbp, [r14 + 48]
    mov r15, [r14 + 56]
    lea r9, [r11 + 2*r11]
    lea rsi, [rbx + 2*rbx]
    .p2align 4
1:  lea r8, [rcx + r10]
{pairs(0, "0")}
{pairs(1, "r11")}
{pairs(2, "2*r11")}
{pairs(3, "r9")}
    vaddpd ymm4, ymm0, ymm2
    vsubpd ymm5, ymm0, ymm2
    vaddpd ymm6, ymm1, ymm3
    vsubpd ymm7, ymm1, ymm3
    vsubpd ymm8, ymm3, ymm1
    vpermilpd ymm7, ymm7, 5
    vpermilpd ymm8, ymm8, 5
    vblendpd ymm7, ymm7, ymm8, 10
    vaddpd ymm0, ymm4, ymm6
    vmovupd [rdi], ymm0
    vsubpd ymm1, ymm4, ymm6
    vaddpd ymm2, ymm5, ymm7
    vsubpd ymm3, ymm5, ymm7
{root("rdi + rbx", "ymm2", 0)}
{root("rdi + 2*rbx", "ymm1", 16)}
{root("rdi + rsi", "ymm3", 32)}
    lea rcx, [rcx + 2*r10]
    lea rax, [rax + 2*rbp]
    add rdi, 32
    sub r15, 2
    jg 1b
    vzeroupper
{POP}
    ret
""")


routine("pair_run", "(p, n, off, pair) -> the first k below n & -16 where byte p + k is the low one of pair and byte p + off + k the high one, or n & -16; SSE2", """
    movzx eax, r9b
    imul eax, eax, 0x01010101
    movd xmm0, eax
    pshufd xmm0, xmm0, 0
    shr r9d, 8
    imul r9d, r9d, 0x01010101
    movd xmm1, r9d
    pshufd xmm1, xmm1, 0
    xor eax, eax
    add r8, rcx
    and rdx, -16
    jle 2f
1: movdqu xmm2, [rcx+rax]
    movdqu xmm3, [r8+rax]
    pcmpeqb xmm2, xmm0
    pcmpeqb xmm3, xmm1
    pand xmm2, xmm3
    pmovmskb r9d, xmm2
    test r9d, r9d
    jne 3f
    add rax, 16
    cmp rax, rdx
    jne 1b
2: ret
3: bsf r9d, r9d
    add rax, r9
    ret
""")

routine("case_run", "(out, in, n, first) -> n & -16 bytes copied, with bit 32 of the 26 letters from first on changed: how many, plus 1 when one is 128 or more; SSE2", """
    mov eax, 0x80
    sub eax, r9d
    imul eax, eax, 0x01010101
    movd xmm0, eax
    pshufd xmm0, xmm0, 0
    mov eax, 0x99999999
    movd xmm1, eax
    pshufd xmm1, xmm1, 0
    mov eax, 0x20202020
    movd xmm4, eax
    pshufd xmm4, xmm4, 0
    pxor xmm5, xmm5
    xor eax, eax
    and r8, -16
    jle 2f
1: movdqu xmm2, [rdx+rax]
    por xmm5, xmm2
    movdqa xmm3, xmm2
    paddb xmm3, xmm0
    pcmpgtb xmm3, xmm1
    pandn xmm3, xmm4
    pxor xmm2, xmm3
    movdqu [rcx+rax], xmm2
    add rax, 16
    cmp rax, r8
    jne 1b
2: pmovmskb edx, xmm5
    neg edx
    sbb rdx, rdx
    and edx, 1
    or rax, rdx
    ret
""")

routine("pack_singles", "(out, in, n) -> 0: n floats of 64 bits as ones of 32; SSE2", """
    sub r8, 4
    jl 2f
1:  movupd xmm0, [rdx]
    movupd xmm1, [rdx+16]
    cvtpd2ps xmm0, xmm0
    cvtpd2ps xmm1, xmm1
    unpcklpd xmm0, xmm1
    movupd [rcx], xmm0
    add rdx, 32
    add rcx, 16
    sub r8, 4
    jge 1b
2:  add r8, 4
    jle 4f
3:  movsd xmm0, [rdx]
    cvtsd2ss xmm0, xmm0
    movss [rcx], xmm0
    add rdx, 8
    add rcx, 4
    sub r8, 1
    jg 3b
4:  xor eax, eax
    ret
""")

# A sum of ints that stops nowhere: see "Sums" in docs/BACKEND.md. 2^55 is added to each number, so
# that one of 2^55 or more, or less than -2^55, shows in the bits from 56 up. The numbers further on
# are asked for early: what the processor fetches ahead by itself ends with each page.
routine("sum_run", "(r10 = numbers, rdx = count, rax = sum so far, r11 = __cpu) -> rax the sum with the numbers taken, rdx how many are left; keeps all but r10 and r11", """
    push rcx
    mov ecx, 1
    shl rcx, 55
    test r11d, 4
    jz 4f
    sub rdx, 64
    jl 3f
    vmovq xmm5, rcx
    vpbroadcastq ymm5, xmm5
1:  mov r11, rcx
    shl r11, 7
    add r11, rax
    js 2f
    vpxor xmm0, xmm0, xmm0
    vpxor xmm1, xmm1, xmm1
    vpxor xmm2, xmm2, xmm2
    vpxor xmm3, xmm3, xmm3
    vpaddq ymm4, ymm5, [r10 + 0]
    vpaddq ymm6, ymm5, [r10 + 32]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1024]
    vpaddq ymm4, ymm5, [r10 + 64]
    vpaddq ymm6, ymm5, [r10 + 96]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1088]
    vpaddq ymm4, ymm5, [r10 + 128]
    vpaddq ymm6, ymm5, [r10 + 160]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1152]
    vpaddq ymm4, ymm5, [r10 + 192]
    vpaddq ymm6, ymm5, [r10 + 224]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1216]
    vpaddq ymm4, ymm5, [r10 + 256]
    vpaddq ymm6, ymm5, [r10 + 288]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1280]
    vpaddq ymm4, ymm5, [r10 + 320]
    vpaddq ymm6, ymm5, [r10 + 352]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1344]
    vpaddq ymm4, ymm5, [r10 + 384]
    vpaddq ymm6, ymm5, [r10 + 416]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1408]
    vpaddq ymm4, ymm5, [r10 + 448]
    vpaddq ymm6, ymm5, [r10 + 480]
    vpor ymm2, ymm2, ymm4
    vpaddq ymm0, ymm0, ymm4
    vpor ymm3, ymm3, ymm6
    vpaddq ymm1, ymm1, ymm6
    prefetcht0 [r10 + 1472]
    vpor ymm2, ymm2, ymm3
    vextracti128 xmm3, ymm2, 1
    vpor xmm2, xmm2, xmm3
    vpunpckhqdq xmm3, xmm2, xmm2
    vpor xmm2, xmm2, xmm3
    vmovq r11, xmm2
    shr r11, 56
    jne 2f
    vpaddq ymm0, ymm0, ymm1
    vextracti128 xmm1, ymm0, 1
    vpaddq xmm0, xmm0, xmm1
    vpunpckhqdq xmm1, xmm0, xmm0
    vpaddq xmm0, xmm0, xmm1
    vmovq r11, xmm0
    add rax, r11
    mov r11, rcx
    shl r11, 6
    sub rax, r11
    add r10, 512
    sub rdx, 64
    jge 1b
2:  vzeroupper
3:  add rdx, 64
4:  movq xmm5, rcx
    punpcklqdq xmm5, xmm5
5:  mov r11, rcx
    shl r11, 7
    add r11, rax
    js 7f
    sub rdx, 32
    jl 6f
    pxor xmm0, xmm0
    pxor xmm1, xmm1
    pxor xmm2, xmm2
    pxor xmm3, xmm3
    movdqu xmm4, [r10 + 0]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 16]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    movdqu xmm4, [r10 + 32]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 48]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    prefetcht0 [r10 + 1024]
    movdqu xmm4, [r10 + 64]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 80]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    movdqu xmm4, [r10 + 96]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 112]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    prefetcht0 [r10 + 1088]
    movdqu xmm4, [r10 + 128]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 144]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    movdqu xmm4, [r10 + 160]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 176]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    prefetcht0 [r10 + 1152]
    movdqu xmm4, [r10 + 192]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 208]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    movdqu xmm4, [r10 + 224]
    paddq xmm4, xmm5
    por xmm2, xmm4
    paddq xmm0, xmm4
    movdqu xmm4, [r10 + 240]
    paddq xmm4, xmm5
    por xmm3, xmm4
    paddq xmm1, xmm4
    prefetcht0 [r10 + 1216]
    por xmm2, xmm3
    movdqa xmm3, xmm2
    punpckhqdq xmm3, xmm3
    por xmm2, xmm3
    movq r11, xmm2
    shr r11, 56
    jne 6f
    paddq xmm0, xmm1
    movdqa xmm1, xmm0
    punpckhqdq xmm1, xmm1
    paddq xmm0, xmm1
    movq r11, xmm0
    add rax, r11
    mov r11, rcx
    shl r11, 5
    sub rax, r11
    add r10, 256
    jmp 5b
6:  add rdx, 32
7:  pop rcx
    ret
""")


def assemblers(given):
    """Commands that assemble, in the order they are tried."""
    if given:
        yield given.split()
        return
    if shutil.which("clang"):
        yield ["clang"]
    if sys.platform == "win32" and shutil.which("wsl.exe"):
        yield ["wsl.exe", "-d", os.environ.get("LYCHEE_WSL_DISTRO", "parrot"), "--exec", "clang"]


def assemble(cc, text):
    """The object file (ELF) of an assembly text."""
    # Read from standard input and written to the directory it runs in: no path has to mean the
    # same to a program of Windows and to one of WSL.
    args = ["-c", "-x", "assembler", "-", "-o", "stubs.o"]
    if "clang" in pathlib.PurePath(cc[-1]).name:
        args = ["--target=x86_64-unknown-linux-gnu"] + args
    made = ROOT / "target" / "stubs.o"
    made.unlink(missing_ok=True)
    r = subprocess.run(cc + args, input=text.encode(), cwd=made.parent, capture_output=True)
    if r.returncode != 0 or not made.exists():
        return None, r.stderr.decode("utf-8", "replace")
    obj = made.read_bytes()
    made.unlink()
    return obj, ""


def symbols(obj):
    """The code of the object and the place in it of every global label."""
    if obj[:5] != b"\x7fELF\x02":
        sys.exit("the assembler does not write ELF files of 64 bits: give one for Linux with --cc")
    at, size, count = struct.unpack_from("<Q", obj, 0x28)[0], *struct.unpack_from("<HH", obj, 0x3A)
    # Of each section: name, kind, flags, address, offset, size, link.
    parts = [struct.unpack_from("<IIQQQQI", obj, at + k * size) for k in range(count)]
    names = {}
    text = next(k for k, p in enumerate(parts) if p[1] == 1 and p[2] & 4 and p[5] > 0)
    if any(p[1] in (4, 9) and struct.unpack_from("<I", obj, at + k * size + 44)[0] == text for k, p in enumerate(parts)):
        sys.exit("the assembler left addresses in the code for a linker")
    for p in parts:
        if p[1] != 2:
            continue
        strings = parts[p[6]][4]
        for k in range(p[4], p[4] + p[5], 24):
            name, _, _, _, value, _ = struct.unpack_from("<IBBHQQ", obj, k)
            names[obj[strings + name : obj.index(b"\0", strings + name)].decode()] = value
    return obj[parts[text][4] : parts[text][4] + parts[text][5]], names


def written():
    """The code in compiler/x64/crypto_code.lych, by routine."""
    text = (ROOT / "compiler/x64/crypto_code.lych").read_text(encoding="utf-8")
    return {n.lower(): h.replace("\n", "") for n, h in re.findall(r'^const XC_(\w+) = "([0-9a-f\n]+)"', text, re.M)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--cc")
    a = ap.parse_args()
    asm = [".intel_syntax noprefix", ".text"]
    for n, t in S.items():
        # Labels 90 and up are data; the assembler reads 0f and 1b as binary digits otherwise.
        asm += [".p2align 4", f".globl s_{n}", f".globl e_{n}", f"s_{n}:", t, f"e_{n}:", "nop"]
    (ROOT / "target").mkdir(exist_ok=True)
    obj, why = None, "there is no clang here; name an assembler with --cc"
    for cc in assemblers(a.cc):
        obj, why = assemble(cc, nl.join(asm) + nl)
        if obj:
            print("assembled by", " ".join(cc))
            break
    if not obj:
        sys.exit(why)
    code, at = symbols(obj)
    out = {n: code[at["s_" + n] : at["e_" + n]].hex() for n in S}
    before = written()
    changed = [n for n in {**before, **out} if before.get(n) != out.get(n)]
    print("%d routines, %d bytes; %s" % (len(out), sum(map(len, out.values())) // 2, "different from compiler/x64/crypto_code.lych: " + ", ".join(changed) if changed else "the same as in compiler/x64/crypto_code.lych"))
    if a.check or not changed:
        return 1 if changed else 0
    note = "Written by tools/gen_stubs.py; do not edit. Machine code of the crypto and linear algebra primitives, in hex."
    # A Lychee const is one literal, which may span lines; `xm_hex` skips the line breaks.
    ly = [f"// {note}"]
    for n, h in out.items():
        ly += ["", f"// {DOC[n]}", f'const XC_{n.upper()} = "' + "\n".join(h[i:i + 128] for i in range(0, len(h), 128)) + '"']
    (ROOT / "compiler/x64/crypto_code.lych").write_text("\n".join(ly) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
