//! Writes a Windows x86-64 executable (PE32+) directly, without a linker.
//!
//! Layout: headers, `.text` (code), `.data` (literals, globals and the import tables).

pub enum Target {
    /// Offset inside the data section.
    Data(usize),
    /// Import address table slot of the n-th imported function.
    Iat(usize),
}

const TEXT_RVA: u32 = 0x1000;
const FILE_ALIGN: usize = 0x200;
const IMAGE_BASE: u64 = 0x1_4000_0000;

fn align(v: usize, a: usize) -> usize {
    (v + a - 1) / a * a
}

fn put32(b: &mut [u8], at: usize, v: u32) {
    b[at..at + 4].copy_from_slice(&v.to_le_bytes());
}

fn put64(b: &mut [u8], at: usize, v: u64) {
    b[at..at + 8].copy_from_slice(&v.to_le_bytes());
}

/// Asks Windows (10 since version 1903, and 11) to take and give UTF-8 in the functions whose
/// names end in A, which the library calls: file names, arguments, environment variables and
/// command lines. Older versions ignore it and use the code page of the system.
const MANIFEST: &str = concat!(
    r#"<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><application><windowsSettings>"#,
    r#"<activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage>"#,
    "</windowsSettings></application></assembly>"
);

/// The resource tree with the manifest alone (type 24, name 1, language 1033), to be placed
/// at the given address.
fn resources(at: u32) -> Vec<u8> {
    let mut r = Vec::new();
    for (level, id) in [24u32, 1, 1033].into_iter().enumerate() {
        // A directory with one numbered entry.
        r.extend([0u8; 14]);
        r.extend(1u16.to_le_bytes());
        r.extend(id.to_le_bytes());
        let next = 24 * (level as u32 + 1);
        r.extend((if level < 2 { next | 1 << 31 } else { next }).to_le_bytes());
    }
    r.extend((at + 88).to_le_bytes());
    r.extend((MANIFEST.len() as u32).to_le_bytes());
    r.extend([0u8; 8]);
    r.extend(MANIFEST.bytes());
    r
}

/// The base relocations: per page of 4 KB, its address, the size of the block and a 16-bit
/// entry (type 10, a 64-bit address) for each word to correct, padded to 4 bytes.
fn relocations(mut at: Vec<u32>) -> Vec<u8> {
    at.sort_unstable();
    let mut r = Vec::new();
    // Without any, one block that corrects nothing: an image without relocations stays put.
    let pages: Vec<&[u32]> = if at.is_empty() { vec![&[]] } else { at.chunk_by(|a, b| a >> 12 == b >> 12).collect() };
    for words in pages {
        let n = (words.len() + 1) / 2 * 2;
        r.extend(words.first().map_or(TEXT_RVA, |w| w & !0xFFF).to_le_bytes());
        r.extend((8 + 2 * n.max(2) as u32).to_le_bytes());
        for w in words {
            r.extend((10u16 << 12 | (w & 0xFFF) as u16).to_le_bytes());
        }
        for _ in words.len()..n.max(2) {
            r.extend([0u8; 2]);
        }
    }
    r
}

pub fn build(mut code: Vec<u8>, mut data: Vec<u8>, fixups: &[(usize, Target)], data_ptrs: &[(usize, usize)], code_ptrs: &[(usize, usize)], imports: &[(String, String)]) -> Vec<u8> {
    let data_rva = TEXT_RVA + align(code.len().max(1), 0x1000) as u32;
    // A word of the data section can hold the address of another place in it, or of code. It
    // is written for IMAGE_BASE, and listed in the relocations: Windows loads the image at a
    // random address and corrects these words. Everything else is relative to rip.
    for (at, to) in data_ptrs {
        put64(&mut data, *at, IMAGE_BASE + data_rva as u64 + *to as u64);
    }
    for (at, to) in code_ptrs {
        put64(&mut data, *at, IMAGE_BASE + TEXT_RVA as u64 + *to as u64);
    }
    while data.len() % 8 != 0 {
        data.push(0);
    }

    // Group imported functions by DLL, keeping first-use order.
    let mut dlls: Vec<(String, Vec<usize>)> = Vec::new();
    for (i, (dll, _)) in imports.iter().enumerate() {
        match dlls.iter_mut().find(|d| d.0.eq_ignore_ascii_case(dll)) {
            Some(d) => d.1.push(i),
            None => dlls.push((dll.clone(), vec![i])),
        }
    }
    let dir_off = data.len();
    let dir_size = (dlls.len() + 1) * 20;
    let mut off = dir_off + dir_size;
    let mut ilt_off = Vec::new();
    for (_, fs) in &dlls {
        ilt_off.push(off);
        off += (fs.len() + 1) * 8;
    }
    let iat_start = off;
    let mut iat_off = Vec::new();
    for (_, fs) in &dlls {
        iat_off.push(off);
        off += (fs.len() + 1) * 8;
    }
    let iat_end = off;
    let names_base = off;
    let mut names: Vec<u8> = Vec::new();
    let mut hint_off = vec![0usize; imports.len()];
    for (i, (_, f)) in imports.iter().enumerate() {
        hint_off[i] = names_base + names.len();
        names.extend([0u8, 0]);
        names.extend(f.bytes());
        names.push(0);
        if names.len() % 2 == 1 {
            names.push(0);
        }
    }
    let mut dllname_off = Vec::new();
    for (d, _) in &dlls {
        dllname_off.push(names_base + names.len());
        names.extend(d.bytes());
        names.push(0);
    }
    data.resize(names_base, 0);
    data.extend(names);
    while data.len() % 8 != 0 {
        data.push(0);
    }
    let res_off = data.len();
    let res = resources(data_rva + res_off as u32);
    let res_size = res.len();
    data.extend(res);
    while data.len() % 8 != 0 {
        data.push(0);
    }
    let reloc_off = data.len();
    let reloc = relocations(data_ptrs.iter().chain(code_ptrs).map(|(at, _)| data_rva + *at as u32).collect());
    let reloc_size = reloc.len();
    data.extend(reloc);

    let rva = |o: usize| data_rva + o as u32;
    let mut iat_slot = vec![0usize; imports.len()];
    for (k, (_, fs)) in dlls.iter().enumerate() {
        let d = dir_off + k * 20;
        put32(&mut data, d, rva(ilt_off[k]));
        put32(&mut data, d + 12, rva(dllname_off[k]));
        put32(&mut data, d + 16, rva(iat_off[k]));
        for (j, &fi) in fs.iter().enumerate() {
            put64(&mut data, ilt_off[k] + j * 8, rva(hint_off[fi]) as u64);
            put64(&mut data, iat_off[k] + j * 8, rva(hint_off[fi]) as u64);
            iat_slot[fi] = iat_off[k] + j * 8;
        }
    }

    for (at, t) in fixups {
        let target = match t {
            Target::Data(o) => rva(*o),
            Target::Iat(i) => rva(iat_slot[*i]),
        };
        let rel = target as i64 - (TEXT_RVA as i64 + *at as i64 + 4);
        code[*at..*at + 4].copy_from_slice(&(rel as i32).to_le_bytes());
    }

    let code_raw = align(code.len(), FILE_ALIGN);
    let data_raw = align(data.len(), FILE_ALIGN);
    let image_size = align(data_rva as usize + data.len(), 0x1000);

    let mut h = vec![0u8; FILE_ALIGN];
    h[0] = b'M';
    h[1] = b'Z';
    put32(&mut h, 0x3C, 0x40);
    h[0x40..0x44].copy_from_slice(b"PE\0\0");
    let c = 0x44;
    h[c..c + 2].copy_from_slice(&0x8664u16.to_le_bytes());
    h[c + 2..c + 4].copy_from_slice(&2u16.to_le_bytes());
    h[c + 16..c + 18].copy_from_slice(&240u16.to_le_bytes());
    // Executable, large address aware.
    h[c + 18..c + 20].copy_from_slice(&0x0022u16.to_le_bytes());
    let o = c + 20;
    h[o..o + 2].copy_from_slice(&0x20Bu16.to_le_bytes());
    h[o + 2] = 1;
    put32(&mut h, o + 4, code_raw as u32);
    put32(&mut h, o + 8, data_raw as u32);
    put32(&mut h, o + 16, TEXT_RVA);
    put32(&mut h, o + 20, TEXT_RVA);
    put64(&mut h, o + 24, IMAGE_BASE);
    put32(&mut h, o + 32, 0x1000);
    put32(&mut h, o + 36, FILE_ALIGN as u32);
    h[o + 40..o + 42].copy_from_slice(&6u16.to_le_bytes());
    h[o + 48..o + 50].copy_from_slice(&6u16.to_le_bytes());
    put32(&mut h, o + 56, image_size as u32);
    put32(&mut h, o + 60, FILE_ALIGN as u32);
    // Console subsystem; random base over the whole address space, NX compatible, terminal
    // server aware.
    h[o + 68..o + 70].copy_from_slice(&3u16.to_le_bytes());
    h[o + 70..o + 72].copy_from_slice(&0x8160u16.to_le_bytes());
    put64(&mut h, o + 72, 0x80_0000);
    put64(&mut h, o + 80, 0x1_0000);
    put64(&mut h, o + 88, 0x10_0000);
    put64(&mut h, o + 96, 0x1000);
    put32(&mut h, o + 108, 16);
    let dirs = o + 112;
    put32(&mut h, dirs + 8, rva(dir_off));
    put32(&mut h, dirs + 12, dir_size as u32);
    put32(&mut h, dirs + 16, rva(res_off));
    put32(&mut h, dirs + 20, res_size as u32);
    put32(&mut h, dirs + 40, rva(reloc_off));
    put32(&mut h, dirs + 44, reloc_size as u32);
    put32(&mut h, dirs + 12 * 8, rva(iat_start));
    put32(&mut h, dirs + 12 * 8 + 4, (iat_end - iat_start) as u32);

    let s = o + 240;
    h[s..s + 5].copy_from_slice(b".text");
    put32(&mut h, s + 8, code.len() as u32);
    put32(&mut h, s + 12, TEXT_RVA);
    put32(&mut h, s + 16, code_raw as u32);
    put32(&mut h, s + 20, FILE_ALIGN as u32);
    put32(&mut h, s + 36, 0x6000_0020);
    let s = s + 40;
    h[s..s + 5].copy_from_slice(b".data");
    put32(&mut h, s + 8, data.len() as u32);
    put32(&mut h, s + 12, data_rva);
    put32(&mut h, s + 16, data_raw as u32);
    put32(&mut h, s + 20, (FILE_ALIGN + code_raw) as u32);
    put32(&mut h, s + 36, 0xC000_0040);

    code.resize(code_raw, 0);
    data.resize(data_raw, 0);
    h.extend(code);
    h.extend(data);
    h
}
