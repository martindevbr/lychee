"""Calls functions of a Lychee program as a hostile C caller would, and checks what has to survive.

    python tests/tools/callback_registers.py [target/release/lychee.exe]

Windows only. Machine code fills rbx, rbp, rdi, rsi, r12 to r15, xmm6 to xmm15 and the stack above the arguments
with known values, calls a function with 1 to 20 arguments, and looks at all of them afterwards, with the direction
flag and the rounding of both float units. The functions make objects, use many floats and call the system again.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VARIANTS = ["", "none", "inline", "reuse", "early", "borrow", "cycles", "parts"]
# In: rcx the function, r8 its arguments, rdx how many, r9 room for the result and for a mask of what changed.
CODE = (
    "4987D05355575641544155415641574889E54881EC000700004883E4C04889AC24000600004C898C24080600000FAE9C2410"
    "060000D9BC24180600000F29B424600400000F29BC2470040000440F29842480040000440F298C2490040000440F299424A0"
    "040000440F299C24B0040000440F29A424C0040000440F29AC24D0040000440F29B424E0040000440F29BC24F00400004989"
    "CA4989D34889E7B98000000048B85A5A5A5A5A5A5A5AFCF348AB48C7C1040000004C39C1730D498B04CB488904CC48FFC1EB"
    "EE4C898424200600004C899C2428060000C7842430060000803F00000FAE94243006000048B8001111111111111166480F6E"
    "C0660F70C04448B8011111111111111166480F6EC8660F70C94448B8021111111111111166480F6ED0660F70D24448B80311"
    "11111111111166480F6ED8660F70DB4448B8041111111111111166480F6EE0660F70E44448B8051111111111111166480F6E"
    "E8660F70ED4448B8061111111111111166480F6EF0660F70F64448B8071111111111111166480F6EF8660F70FF4448B80811"
    "111111111111664C0F6EC066450F70C04448B80911111111111111664C0F6EC866450F70C94448B80A11111111111111664C"
    "0F6ED066450F70D24448B80B11111111111111664C0F6ED866450F70DB4448B80C11111111111111664C0F6EE066450F70E4"
    "4448B80D11111111111111664C0F6EE866450F70ED4448B80E11111111111111664C0F6EF066450F70F64448B80F11111111"
    "111111664C0F6EF866450F70FF44498B0B498B53084D8B43104D8B4B184C89D048BBB0B0B0B0B0B0B0B048BDB1B1B1B1B1B1"
    "B1B148BFB2B2B2B2B2B2B2B248BEB3B3B3B3B3B3B3B349BCB4B4B4B4B4B4B4B449BDB5B5B5B5B5B5B5B549BEB6B6B6B6B6B6"
    "B6B649BFB7B7B7B7B7B7B7B749BAADDEADDEADDEADDE49BBADDEADDEADDEADDEFFD048898424380600009C5931C00FBAE10A"
    "73050FBAE81EFC48B9B0B0B0B0B0B0B0B04839CB74040FBAE80048B9B1B1B1B1B1B1B1B14839CD74040FBAE80148B9B2B2B2"
    "B2B2B2B2B24839CF74040FBAE80248B9B3B3B3B3B3B3B3B34839CE74040FBAE80348B9B4B4B4B4B4B4B4B44939CC74040FBA"
    "E80448B9B5B5B5B5B5B5B5B54939CD74040FBAE80548B9B6B6B6B6B6B6B6B64939CE74040FBAE80648B9B7B7B7B7B7B7B7B7"
    "4939CF74040FBAE80748B9061111111111111166480F7EF24839CA750E660F6DF666480F7EF24839CA74040FBAE80848B907"
    "1111111111111166480F7EFA4839CA750E660F6DFF66480F7EFA4839CA74040FBAE80948B90811111111111111664C0F7EC2"
    "4839CA750F66450F6DC0664C0F7EC24839CA74040FBAE80A48B90911111111111111664C0F7ECA4839CA750F66450F6DC966"
    "4C0F7ECA4839CA74040FBAE80B48B90A11111111111111664C0F7ED24839CA750F66450F6DD2664C0F7ED24839CA74040FBA"
    "E80C48B90B11111111111111664C0F7EDA4839CA750F66450F6DDB664C0F7EDA4839CA74040FBAE80D48B90C111111111111"
    "11664C0F7EE24839CA750F66450F6DE4664C0F7EE24839CA74040FBAE80E48B90D11111111111111664C0F7EEA4839CA750F"
    "66450F6DED664C0F7EEA4839CA74040FBAE80F48B90E11111111111111664C0F7EF24839CA750F66450F6DF6664C0F7EF248"
    "39CA74040FBAE81048B90F11111111111111664C0F7EFA4839CA750F66450F6DFF664C0F7EFA4839CA74040FBAE8110FAE9C"
    "24300600008B8C243006000081E1C0FF000081F9803F000074040FBAE812D9BC2430060000668B8C2430060000663B8C2418"
    "06000074040FBAE8134C8B8424200600004983F804730641B80400000048B95A5A5A5A5A5A5A5A4981F880000000730F4A39"
    "0CC474040FBAE81449FFC0EBE8488B942408060000488B8C243806000048890A488942080F28B424600400000F28BC247004"
    "0000440F28842480040000440F288C2490040000440F289424A0040000440F289C24B0040000440F28A424C0040000440F28"
    "AC24D0040000440F28B424E0040000440F28BC24F00400000FAE942410060000488BA42400060000415F415E415D415C5E5F"
    "5D5BC3"
)
TOP = '''
extern "user32.dll" "CallWindowProcW" fn call_at(address int, f int, n int, args ptr, res ptr) int
extern "kernel32.dll" "DecodePointer" fn decoded(p int) int
extern "kernel32.dll" "VirtualAlloc" fn pages(at int, n int, kind int, access int) int
extern "kernel32.dll" "RtlMoveMemory" fn poke(to int, from ptr, n int)
extern "kernel32.dll" "RtlMoveMemory" fn peek(to ptr, from int, n int)
extern "msvcrt.dll" "qsort" fn qsort(p ptr, n int, size int, f fn(int, int) int)

fn placed(text str) int {
	code := make([]byte, 0)
	i := 0
	while i < len(text) {
		append(code, byte(find("0123456789ABCDEF", text[i..i + 1]) * 16 + find("0123456789ABCDEF", text[i + 1..i + 2])))
		i += 2
	}
	p := pages(0, 4096, 12288, 64)
	poke(p, code, len(code))
	return p
}

fn at(p int) int {
	b := [0]
	peek(b, p, 8)
	return b[0]
}

fn sorted_sum(xs []int) int {
	qsort(xs, len(xs), 8, (a, b) => at(a) - at(b))
	if xs[0] > xs[1] || xs[1] > xs[2] { return 0 }
	return sum(xs)
}
'''


def program():
    out = [TOP]
    for n in range(1, 21):
        params = ", ".join(f"a{k} int" for k in range(n))
        types = ", ".join(["int"] * n)
        total = " + ".join(f"(a{k} ^ {7 * k + 3})" for k in range(n))
        out.append(f'extern "kernel32.dll" "EncodePointer" fn way{n}(f fn({types}) int) int')
        out.append(f"fn plain{n}({params}) int {{ return {total} }}")
        b = [f"fn hard{n}({params}) int {{", "\tm := make(map[str][]int)", f"\tfor i in 0..40 {{ m[\"k${{i}}\"] = [i, a{n - 1}] }}"]
        b += [f"\tg{k} := float(a0 & {k + 1})" for k in range(14)]
        b += ["\tfor i in 0..30 {"] + [f"\t\tg{k} = g{k} * 0.5 + g{(k + 1) % 14}" for k in range(14)] + ["\t}"]
        b += ["\tif " + " + ".join(f"g{k}" for k in range(14)) + " < -1.0 || len(m) != 40 || sorted_sum([3, 1, 2]) != 6 { return 0 }"]
        out += b + [f"\treturn {total}", "}"]
    out += ["fn main() {", f'\tcode := placed("{CODE}")', "\tbad := 0", "\tcalls := 0", "\tres := [0, 0]", "\tfor _ in 0..50 {"]
    out += ["\t\targs := map(make([]int, 24, 0), x => random(1000000000) * (random(3) - 1) * (1 + random(2) * 3))"]
    for n in range(1, 21):
        want = " + ".join(f"(args[{k}] ^ {7 * k + 3})" for k in range(n))
        for kind in ("plain", "hard"):
            out += [f"\t\tcall_at(code, decoded(way{n}({kind}{n})), {n}, args, res)", "\t\tcalls += 1",
                    f"\t\tif res[1] != 0 || res[0] != {want} {{", "\t\t\tbad += 1",
                    f'\t\t\tif bad < 10 {{ println("{kind}{n}: result ${{res[0]}}, changed ${{res[1]}}") }}', "\t\t}"]
    out += ["\t}", '\tprintln("${calls} calls, ${bad} bad")', "}"]
    return "\n".join(out) + "\n"


def main():
    if os.name != "nt":
        print("callback registers: Windows only")
        return 0
    lychee = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee.exe"))
    failed = 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "main.lych"), "w", newline="\n") as f:
            f.write(program())
        for v in VARIANTS:
            exe = os.path.join(d, f"main{v}.exe")
            subprocess.run([lychee, "build", "main.lych", "-o", exe], cwd=d, check=True, stdout=subprocess.DEVNULL, env={**os.environ, "LYCHEE_OPT": v})
            p = subprocess.run([exe], capture_output=True, text=True)
            if p.returncode != 0 or not p.stdout.endswith("2000 calls, 0 bad\n"):
                failed += 1
                print(f"FAIL with LYCHEE_OPT={v}: code {p.returncode}\n{p.stdout}{p.stderr}")
    print(f"callback registers: {len(VARIANTS)} variants, {failed} failed")
    return failed != 0


if __name__ == "__main__":
    sys.exit(main())
