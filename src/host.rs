//! System calls of an interpreted program that go to the real system: the checking mode of
//! the interpreter (`LYCHEE_INTERP=check`) on Linux x86-64, so that the test suites which use
//! files, sockets and other programs run under it too.
//!
//! The threads of the program take turns on one thread of the interpreter, so a call that
//! would wait must not: `ready` says whether it can go ahead, and when it cannot the
//! interpreter runs the other threads and tries again.

use std::arch::asm;
use std::sync::atomic::{AtomicBool, Ordering};

pub fn sys(n: i64, a: [i64; 6]) -> i64 {
    let r;
    unsafe {
        asm!("syscall", inlateout("rax") n => r, in("rdi") a[0], in("rsi") a[1], in("rdx") a[2], in("r10") a[3], in("r8") a[4], in("r9") a[5], lateout("rcx") _, lateout("r11") _);
    }
    r
}

/// Whether the descriptor can be read (or written) without waiting. True for one that does not wait.
pub fn ready(fd: i64, write: bool) -> bool {
    // F_GETFL, O_NONBLOCK
    let flags = sys(72, [fd, 3, 0, 0, 0, 0]);
    if flags < 0 || flags & 2048 != 0 {
        return true;
    }
    let events: u64 = if write { 4 } else { 1 };
    let mut p: u64 = (fd as u32 as u64) | events << 32;
    sys(7, [&mut p as *mut u64 as i64, 1, 0, 0, 0, 0]) != 0
}

static ASKED: AtomicBool = AtomicBool::new(false);

extern "C" fn on_signal(_: i32) {
    ASKED.store(true, Ordering::SeqCst);
}

extern "C" {
    fn signal(n: i32, f: usize) -> usize;
}

/// Takes over a stop signal, as the program asked.
pub fn catch(n: i64) {
    unsafe {
        signal(n as i32, on_signal as extern "C" fn(i32) as usize);
    }
}

/// True once after a stop signal arrived.
pub fn asked_to_stop() -> bool {
    ASKED.load(Ordering::Relaxed) && ASKED.swap(false, Ordering::SeqCst)
}
