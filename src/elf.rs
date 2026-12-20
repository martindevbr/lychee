//! Writes a static Linux x86-64 executable (ELF64) directly, without a linker.
//!
//! Layout: headers and code in one read+execute segment, then the data (literals and
//! globals) in a read+write segment. The file is packed: the data follows the code at
//! once, and its address is one page further so that both keep the same offset inside
//! a page, which is what the kernel requires to map them. There is no libc, no dynamic
//! section and no relocation: the code reaches the data relative to rip, and the words of
//! the data that point into the data (string literals) are written with their final address.

use crate::pe::Target;

const BASE: u64 = 0x40_0000;
const PAGE: usize = 0x1000;
const EHDR: usize = 64;
const PHDR: usize = 56;
const SEGMENTS: usize = 3;

fn put16(b: &mut [u8], at: usize, v: u16) {
    b[at..at + 2].copy_from_slice(&v.to_le_bytes());
}

fn put32(b: &mut [u8], at: usize, v: u32) {
    b[at..at + 4].copy_from_slice(&v.to_le_bytes());
}

fn put64(b: &mut [u8], at: usize, v: u64) {
    b[at..at + 8].copy_from_slice(&v.to_le_bytes());
}

/// One program header: type, flags, file offset, address, size and alignment.
fn segment(h: &mut [u8], n: usize, kind: u32, flags: u32, off: usize, addr: u64, size: usize, align: usize) {
    let p = EHDR + n * PHDR;
    put32(h, p, kind);
    put32(h, p + 4, flags);
    put64(h, p + 8, off as u64);
    put64(h, p + 16, addr);
    put64(h, p + 24, addr);
    put64(h, p + 32, size as u64);
    put64(h, p + 40, size as u64);
    put64(h, p + 48, align as u64);
}

pub fn build(mut code: Vec<u8>, mut data: Vec<u8>, fixups: &[(usize, Target)], data_ptrs: &[(usize, usize)], code_ptrs: &[(usize, usize)]) -> Vec<u8> {
    let text_off = EHDR + SEGMENTS * PHDR;
    while (text_off + code.len()) % 8 != 0 {
        code.push(0xCC);
    }
    let data_off = text_off + code.len();
    let text_addr = BASE + text_off as u64;
    let data_addr = BASE + (data_off + PAGE) as u64;
    // The file is not relocatable: a word of the data can hold the address of another place in it.
    for (at, to) in data_ptrs {
        put64(&mut data, *at, data_addr + *to as u64);
    }
    for (at, to) in code_ptrs {
        put64(&mut data, *at, text_addr + *to as u64);
    }

    for (at, t) in fixups {
        let target = match t {
            Target::Data(o) => data_addr + *o as u64,
            // The compiler rejects imported functions for this target before it gets here.
            Target::Iat(_) => unreachable!("import in a Linux executable"),
        };
        let rel = target as i64 - (text_addr as i64 + *at as i64 + 4);
        code[*at..*at + 4].copy_from_slice(&(rel as i32).to_le_bytes());
    }

    let mut h = vec![0u8; text_off];
    h[0..4].copy_from_slice(b"\x7FELF");
    // 64-bit, little endian, version 1, System V.
    h[4] = 2;
    h[5] = 1;
    h[6] = 1;
    // Executable for x86-64, entered at the first byte of the code.
    put16(&mut h, 16, 2);
    put16(&mut h, 18, 0x3E);
    put32(&mut h, 20, 1);
    put64(&mut h, 24, text_addr);
    put64(&mut h, 32, EHDR as u64);
    put16(&mut h, 52, EHDR as u16);
    put16(&mut h, 54, PHDR as u16);
    put16(&mut h, 56, SEGMENTS as u16);
    put16(&mut h, 58, 64);
    // Loaded segments: read+execute from the start of the file, then read+write data.
    segment(&mut h, 0, 1, 5, 0, BASE, data_off, PAGE);
    segment(&mut h, 1, 1, 6, data_off, data_addr, data.len(), PAGE);
    // PT_GNU_STACK: the stack is not executable.
    segment(&mut h, 2, 0x6474_E551, 6, 0, 0, 0, 16);

    h.extend(code);
    h.extend(data);
    h
}
