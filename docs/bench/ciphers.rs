// The same as ciphers.c for Windows, where the library is loaded from a path:
//   rustc -C opt-level=3 docs/bench/ciphers.rs -o ciphers.exe
//   ciphers.exe chacha|aes "C:\Program Files\Git\mingw64\bin\libcrypto-3-x64.dll"
use std::ffi::c_void;
use std::mem::transmute;
use std::ptr::{null, null_mut};
use std::time::Instant;

type Ptr = *mut c_void;

#[link(name = "kernel32")]
extern "system" {
    fn LoadLibraryA(name: *const u8) -> Ptr;
    fn GetProcAddress(module: Ptr, name: *const u8) -> Ptr;
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    unsafe {
        let lib = LoadLibraryA(format!("{}\0", a[2]).as_ptr());
        assert!(!lib.is_null(), "cannot load {}", a[2]);
        let get = |name: &str| GetProcAddress(lib, format!("{}\0", name).as_ptr());
        let new: unsafe extern "C" fn() -> Ptr = transmute(get("EVP_CIPHER_CTX_new"));
        let init: unsafe extern "C" fn(Ptr, Ptr, Ptr, *const u8, *const u8) -> i32 = transmute(get("EVP_EncryptInit_ex"));
        let update: unsafe extern "C" fn(Ptr, *mut u8, *mut i32, *const u8, i32) -> i32 = transmute(get("EVP_EncryptUpdate"));
        let end: unsafe extern "C" fn(Ptr, *mut u8, *mut i32) -> i32 = transmute(get("EVP_EncryptFinal_ex"));
        let ctrl: unsafe extern "C" fn(Ptr, i32, i32, *mut u8) -> i32 = transmute(get("EVP_CIPHER_CTX_ctrl"));
        let cipher: unsafe extern "C" fn() -> Ptr = transmute(get(if a[1] == "aes" { "EVP_aes_128_gcm" } else { "EVP_chacha20_poly1305" }));
        let (key, iv, aad, mut tag) = ([1u8; 32], [2u8; 12], [3u8; 13], [0u8; 16]);
        let (input, mut out, mut len) = (vec![4u8; 16384], vec![0u8; 16400], 0i32);
        let x = new();
        init(x, cipher(), null_mut(), key.as_ptr(), iv.as_ptr());
        for _ in 0..8 {
            let t = Instant::now();
            let mut n = 0;
            while t.elapsed().as_millis() < 25 {
                for _ in 0..50 {
                    init(x, null_mut(), null_mut(), null(), iv.as_ptr());
                    update(x, null_mut(), &mut len, aad.as_ptr(), 13);
                    update(x, out.as_mut_ptr(), &mut len, input.as_ptr(), 16384);
                    end(x, out.as_mut_ptr().add(16384), &mut len);
                    ctrl(x, 16, 16, tag.as_mut_ptr());
                }
                n += 50;
            }
            println!("{:.0}", n as f64 * 16.384 / (t.elapsed().as_secs_f64() * 1000.0));
        }
    }
}
