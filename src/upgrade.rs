//! `lychee upgrade`: replaces the running compiler with the latest GitHub release.
//!
//! The compiler has no dependencies, so the download is left to the system: PowerShell's
//! Invoke-WebRequest on Windows, curl or wget on Linux. The archive is checked against the
//! release's SHA-256 sums before anything is replaced. On Windows a running exe cannot be
//! overwritten but can be renamed, so the old one is moved aside first.
//!
//! LYCHEE_RELEASE_URL replaces the download address (the tests point it at a local server).

use std::path::{Path, PathBuf};
use std::process::Command;

const RELEASES: &str = "https://github.com/martindevbr/lychee/releases/latest/download";

#[cfg(windows)]
const ASSET: &str = "lychee-windows-x86_64.zip";
#[cfg(not(windows))]
const ASSET: &str = "lychee-linux-x86_64.tar.gz";
#[cfg(windows)]
const EXE: &str = "lychee.exe";
#[cfg(not(windows))]
const EXE: &str = "lychee";

/// Runs the command with the words after `upgrade`; returns the exit code.
pub fn run(args: &[String], current: &str) -> i32 {
    let force = args.iter().any(|a| a == "--force");
    if let Some(a) = args.iter().find(|a| *a != "--force") {
        eprintln!("lychee: unknown option '{}' for upgrade; usage: lychee upgrade [--force]", a);
        return 1;
    }
    let dir = std::env::temp_dir().join(format!("lychee-upgrade-{}", std::process::id()));
    let result = upgrade(&dir, current, force);
    let _ = std::fs::remove_dir_all(&dir);
    match result {
        Ok(msg) => {
            println!("{}", msg);
            0
        }
        Err(e) => {
            eprintln!("lychee: upgrade failed: {}", e);
            1
        }
    }
}

fn upgrade(dir: &Path, current: &str, force: bool) -> Result<String, String> {
    let base = std::env::var("LYCHEE_RELEASE_URL").unwrap_or_else(|_| RELEASES.to_string());
    let base = base.trim_end_matches('/');
    std::fs::create_dir_all(dir).map_err(|e| format!("cannot create {}: {}", dir.display(), e))?;
    let latest = fetch_text(&format!("{}/VERSION", base), &dir.join("VERSION"))?.trim().to_string();
    let order = compare(&latest, current).ok_or_else(|| format!("{}/VERSION does not hold a version", base))?;
    if !force && order == std::cmp::Ordering::Equal {
        return Ok(format!("lychee {} is the latest release", current));
    }
    if !force && order == std::cmp::Ordering::Less {
        return Ok(format!("lychee {} is newer than the latest release, {}; nothing to do", current, latest));
    }
    let sums = fetch_text(&format!("{}/SHA256SUMS", base), &dir.join("SHA256SUMS"))?;
    let want = expected_sum(&sums, ASSET).ok_or_else(|| format!("SHA256SUMS has no line for {}", ASSET))?;
    let archive = dir.join(ASSET);
    download(&format!("{}/{}", base, ASSET), &archive)?;
    let data = std::fs::read(&archive).map_err(|e| format!("cannot read {}: {}", archive.display(), e))?;
    let got = hex(&sha256(&data));
    if got != want {
        return Err(format!("{} has SHA-256 {}, but the release lists {}", ASSET, got, want));
    }
    let unpacked = dir.join("unpacked");
    extract(&archive, &unpacked)?;
    let new = unpacked.join(EXE);
    let out = Command::new(&new).arg("version").output().map_err(|e| format!("cannot run the new {}: {}", EXE, e))?;
    let shown = String::from_utf8_lossy(&out.stdout).trim().to_string();
    if !out.status.success() || !shown.starts_with("lychee ") {
        return Err(format!("the new {} does not answer `version`", EXE));
    }
    let exe = std::env::current_exe().map_err(|e| format!("cannot find this executable: {}", e))?;
    replace(&exe, &new)?;
    Ok(format!("upgraded {} from {} to {}", exe.display(), current, shown.trim_start_matches("lychee ")))
}

/// Compares two versions such as `0.10.0` by their numbers; `None` if one does not parse.
fn compare(a: &str, b: &str) -> Option<std::cmp::Ordering> {
    let parse = |s: &str| s.trim_start_matches('v').split('.').map(|p| p.parse::<u64>().ok()).collect::<Option<Vec<u64>>>();
    Some(parse(a)?.cmp(&parse(b)?))
}

/// The sum listed for `name` in a file written by `sha256sum`.
fn expected_sum(sums: &str, name: &str) -> Option<String> {
    sums.lines().find_map(|l| {
        let mut parts = l.split_whitespace();
        let (sum, file) = (parts.next()?, parts.next()?);
        (file.trim_start_matches('*') == name && sum.len() == 64).then(|| sum.to_ascii_lowercase())
    })
}

fn fetch_text(url: &str, to: &Path) -> Result<String, String> {
    download(url, to)?;
    std::fs::read_to_string(to).map_err(|e| format!("cannot read {}: {}", to.display(), e))
}

/// Text for a PowerShell single-quoted string.
#[cfg(windows)]
fn ps_quote(s: &str) -> String {
    format!("'{}'", s.replace('\'', "''"))
}

#[cfg(windows)]
fn download(url: &str, to: &Path) -> Result<(), String> {
    let script = format!(
        "$ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072; Invoke-WebRequest -UseBasicParsing -Uri {} -OutFile {}",
        ps_quote(url),
        ps_quote(&to.to_string_lossy())
    );
    powershell(&script).map_err(|e| format!("cannot download {}: {}", url, e))
}

#[cfg(windows)]
fn powershell(script: &str) -> Result<(), String> {
    let out = Command::new("powershell.exe")
        .args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script])
        .output()
        .map_err(|e| format!("cannot start PowerShell: {}", e))?;
    if out.status.success() {
        return Ok(());
    }
    Err(String::from_utf8_lossy(&out.stderr).lines().find(|l| !l.trim().is_empty()).unwrap_or("PowerShell failed").trim().to_string())
}

#[cfg(not(windows))]
fn download(url: &str, to: &Path) -> Result<(), String> {
    let to_s = to.to_string_lossy().to_string();
    let tries: [(&str, Vec<&str>); 2] = [("curl", vec!["-fsSL", "-o", &to_s, url]), ("wget", vec!["-q", "-O", &to_s, url])];
    for (tool, args) in tries.iter() {
        match Command::new(tool).args(args).status() {
            Ok(s) if s.success() => return Ok(()),
            Ok(_) => return Err(format!("{} could not download {}", tool, url)),
            Err(_) => continue,
        }
    }
    Err("neither curl nor wget is installed".to_string())
}

#[cfg(windows)]
fn extract(archive: &Path, to: &Path) -> Result<(), String> {
    let script = format!("Expand-Archive -LiteralPath {} -DestinationPath {} -Force", ps_quote(&archive.to_string_lossy()), ps_quote(&to.to_string_lossy()));
    powershell(&script).map_err(|e| format!("cannot unpack {}: {}", archive.display(), e))
}

#[cfg(not(windows))]
fn extract(archive: &Path, to: &Path) -> Result<(), String> {
    std::fs::create_dir_all(to).map_err(|e| format!("cannot create {}: {}", to.display(), e))?;
    let ok = Command::new("tar").arg("-xzf").arg(archive).arg("-C").arg(to).status().map_or(false, |s| s.success());
    if ok {
        Ok(())
    } else {
        Err(format!("cannot unpack {}", archive.display()))
    }
}

/// Windows: the running exe is renamed to `lychee.old.exe` (removed by the next upgrade),
/// and the new one copied to its place. If the copy fails, the old one is put back.
#[cfg(windows)]
fn replace(exe: &Path, new: &Path) -> Result<(), String> {
    let old: PathBuf = exe.with_extension("old.exe");
    let _ = std::fs::remove_file(&old);
    std::fs::rename(exe, &old).map_err(|e| format!("cannot move {} aside: {}", exe.display(), e))?;
    if let Err(e) = std::fs::copy(new, exe) {
        let _ = std::fs::rename(&old, exe);
        return Err(format!("cannot write {}: {}", exe.display(), e));
    }
    Ok(())
}

/// Linux: the new file is written next to the old one and renamed over it, which replaces
/// it in one step; the running process keeps the old file until it exits.
#[cfg(not(windows))]
fn replace(exe: &Path, new: &Path) -> Result<(), String> {
    let tmp: PathBuf = exe.with_file_name(format!(".lychee-new-{}", std::process::id()));
    std::fs::copy(new, &tmp).map_err(|e| format!("cannot write {}: {}", tmp.display(), e))?;
    // The WebAssembly build of the playground has no permission bits.
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o755));
    }
    std::fs::rename(&tmp, exe).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("cannot replace {}: {}", exe.display(), e)
    })
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{:02x}", x)).collect()
}

/// SHA-256 (FIPS 180-4).
fn sha256(data: &[u8]) -> [u8; 32] {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];
    let mut h: [u32; 8] = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    let mut msg = data.to_vec();
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&((data.len() as u64) * 8).to_be_bytes());
    for block in msg.chunks(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([block[4 * i], block[4 * i + 1], block[4 * i + 2], block[4 * i + 3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ (!e & g);
            let t1 = hh.wrapping_add(s1).wrapping_add(ch).wrapping_add(K[i]).wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        for (x, y) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) {
            *x = x.wrapping_add(y);
        }
    }
    let mut out = [0u8; 32];
    for (i, v) in h.iter().enumerate() {
        out[4 * i..4 * i + 4].copy_from_slice(&v.to_be_bytes());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sha256_vectors() {
        assert_eq!(hex(&sha256(b"")), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(hex(&sha256(b"abc")), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        let long = b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
        assert_eq!(hex(&sha256(long)), "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
        assert_eq!(hex(&sha256(&vec![b'a'; 1_000_000])), "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
    }

    #[test]
    fn sums_and_versions() {
        let sums = "aa  other.zip\n0123456789abcdef0123456789abcdef0123456789ABCDEF0123456789abcdef *lychee-windows-x86_64.zip\n";
        assert_eq!(expected_sum(sums, "lychee-windows-x86_64.zip").as_deref(), Some("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"));
        assert_eq!(expected_sum(sums, "other.zip"), None);
        assert_eq!(compare("0.10.0", "0.9.1"), Some(std::cmp::Ordering::Greater));
        assert_eq!(compare("v0.10.0", "0.10.0"), Some(std::cmp::Ordering::Equal));
        assert_eq!(compare("0.10", "0.10.1"), Some(std::cmp::Ordering::Less));
        assert_eq!(compare("<html>", "0.10.0"), None);
    }
}
