// The least that an HTTP server can do on Windows: receive, and send an answer that is ready.
// It does not even read the request. ceiling.py measures how far any server could get.
//
//   rustc -C opt-level=3 bare.rs
//   bare threads PORT    a blocking thread for each connection
//   bare iocp N PORT     N threads on one completion port
//   bare rio N PORT      registered I/O: N threads that ask for results without ever sleeping
//
// It listens on 127.0.0.1 and has no error handling to speak of.
use std::ffi::c_void;
use std::io::{Read, Write};
use std::mem::{size_of, transmute, zeroed};
use std::net::TcpListener;
use std::os::windows::io::IntoRawSocket;
use std::ptr::null_mut;
use std::sync::atomic::{AtomicUsize, Ordering};

type Ptr = *mut c_void;

const ANSWER: &[u8] = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5\r\n\r\nhello";

#[repr(C)]
struct Overlapped {
    internal: [usize; 2],
    offset: u64,
    event: Ptr,
}

#[repr(C)]
struct WsaBuf {
    len: u32,
    buf: *mut u8,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct Entry {
    key: usize,
    overlapped: *mut Overlapped,
    internal: usize,
    bytes: u32,
}

#[link(name = "kernel32")]
extern "system" {
    fn CreateIoCompletionPort(file: Ptr, port: Ptr, key: usize, threads: u32) -> Ptr;
    fn GetQueuedCompletionStatusEx(port: Ptr, entries: *mut Entry, count: u32, got: *mut u32, ms: u32, alertable: i32) -> i32;
}

#[link(name = "ws2_32")]
extern "system" {
    fn WSARecv(s: usize, bufs: *const WsaBuf, count: u32, got: *mut u32, flags: *mut u32, o: *mut Overlapped, done: Ptr) -> i32;
    fn WSAGetLastError() -> i32;
    fn WSAIoctl(s: usize, code: u32, input: *const c_void, n: u32, out: *mut c_void, m: u32, got: *mut u32, o: Ptr, done: Ptr) -> i32;
    fn WSASocketW(family: i32, kind: i32, protocol: i32, info: Ptr, group: u32, flags: u32) -> usize;
    fn accept(s: usize, addr: Ptr, len: Ptr) -> usize;
    fn bind(s: usize, addr: *const u8, len: i32) -> i32;
    fn listen(s: usize, backlog: i32) -> i32;
    fn setsockopt(s: usize, level: i32, name: i32, value: *const i32, len: i32) -> i32;
    fn send(s: usize, buf: *const u8, len: i32, flags: i32) -> i32;
}

fn threads(listener: TcpListener) {
    for s in listener.incoming() {
        let mut s = s.unwrap();
        s.set_nodelay(true).unwrap();
        std::thread::spawn(move || {
            let mut buf = [0u8; 2048];
            while let Ok(n) = s.read(&mut buf) {
                if n == 0 || s.write_all(ANSWER).is_err() {
                    break;
                }
            }
        });
    }
}

#[repr(C)]
struct Conn {
    overlapped: Overlapped,
    socket: usize,
    buf: [u8; 2048],
}

unsafe fn receive(c: *mut Conn) {
    let buf = WsaBuf { len: 2048, buf: (*c).buf.as_mut_ptr() };
    let (mut got, mut flags) = (0, 0);
    let r = WSARecv((*c).socket, &buf, 1, &mut got, &mut flags, &mut (*c).overlapped, null_mut());
    assert!(r == 0 || WSAGetLastError() == 997 || WSAGetLastError() == 10054);
}

fn iocp(listener: TcpListener, workers: usize) {
    unsafe {
        let port = CreateIoCompletionPort(usize::MAX as Ptr, null_mut(), 0, workers as u32) as usize;
        for _ in 0..workers {
            std::thread::spawn(move || {
                let mut entries = [Entry { key: 0, overlapped: null_mut(), internal: 0, bytes: 0 }; 64];
                loop {
                    let mut got = 0;
                    if GetQueuedCompletionStatusEx(port as Ptr, entries.as_mut_ptr(), 64, &mut got, u32::MAX, 0) == 0 {
                        continue;
                    }
                    for e in &entries[..got as usize] {
                        let c = e.key as *mut Conn;
                        if e.bytes > 0 && send((*c).socket, ANSWER.as_ptr(), ANSWER.len() as i32, 0) > 0 {
                            receive(c);
                        }
                    }
                }
            });
        }
        for s in listener.incoming() {
            let s = s.unwrap();
            s.set_nodelay(true).unwrap();
            let socket = s.into_raw_socket() as usize;
            let c = Box::into_raw(Box::new(Conn { overlapped: zeroed(), socket, buf: [0; 2048] }));
            CreateIoCompletionPort(socket as Ptr, port as Ptr, c as usize, 0);
            receive(c);
        }
    }
}

// The functions of registered I/O, as the system hands them out.
#[repr(C)]
struct Rio {
    size: u32,
    receive: usize,
    receive_ex: usize,
    send: usize,
    send_ex: usize,
    close_queue: usize,
    create_queue: usize,
    create_requests: usize,
    take: usize,
    deregister: usize,
    notify: usize,
    register: usize,
    resize_queue: usize,
    resize_requests: usize,
}

#[repr(C)]
struct RioBuf {
    id: usize,
    offset: u32,
    len: u32,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct RioResult {
    status: i32,
    bytes: u32,
    socket: u64,
    request: u64,
}

#[repr(C)]
struct Guid(u32, u16, u16, [u8; 8]);

type Request = extern "system" fn(usize, *const RioBuf, u32, u32, u64) -> i32;
type Take = extern "system" fn(usize, *mut RioResult, u32) -> u32;

const MOST: usize = 1024;

fn rio(port: u16, workers: usize) {
    // The standard library starts the sockets of the system with its first one.
    let _started = TcpListener::bind("127.0.0.1:0");
    unsafe {
        let listener = WSASocketW(2, 1, 6, null_mut(), 0, 0x101);
        let mut addr = [0u8; 16];
        addr[0] = 2;
        addr[2..4].copy_from_slice(&port.to_be_bytes());
        addr[4..8].copy_from_slice(&[127, 0, 0, 1]);
        assert!(bind(listener, addr.as_ptr(), 16) == 0 && listen(listener, 512) == 0);
        let id = Guid(0x8509e081, 0x96dd, 0x4005, [0xb1, 0x65, 0x9e, 0x2e, 0xe8, 0xc7, 0x9e, 0x3f]);
        let mut f: Rio = zeroed();
        let mut got = 0;
        f.size = size_of::<Rio>() as u32;
        let size = f.size;
        let r = WSAIoctl(listener, 0xC8000024, &id as *const _ as _, 16, &mut f as *mut _ as _, size, &mut got, null_mut(), null_mut());
        assert!(r == 0, "no registered I/O: {}", WSAGetLastError());
        let create_queue: extern "system" fn(u32, Ptr) -> usize = transmute(f.create_queue);
        let create_requests: extern "system" fn(usize, u32, u32, u32, u32, usize, usize, usize) -> usize = transmute(f.create_requests);
        let register: extern "system" fn(*mut u8, u32) -> usize = transmute(f.register);
        let receive: Request = transmute(f.receive);
        let send: Request = transmute(f.send);
        let take: Take = transmute(f.take);

        // 2 KB for each connection, and the answer behind them.
        let memory = Box::leak(vec![0u8; MOST * 2048 + ANSWER.len()].into_boxed_slice());
        memory[MOST * 2048..].copy_from_slice(ANSWER);
        let id = register(memory.as_mut_ptr(), memory.len() as u32);
        let room = move |i: usize| RioBuf { id, offset: (i * 2048) as u32, len: 2048 };
        let requests: &'static Vec<AtomicUsize> = Box::leak(Box::new((0..MOST).map(|_| AtomicUsize::new(0)).collect()));
        let queues: Vec<usize> = (0..workers).map(|_| create_queue(4096, null_mut())).collect();
        for &queue in &queues {
            std::thread::spawn(move || {
                let mut results = [RioResult { status: 0, bytes: 0, socket: 0, request: 0 }; 64];
                loop {
                    let n = take(queue, results.as_mut_ptr(), 64);
                    if n == 0 {
                        std::hint::spin_loop();
                    }
                    for r in &results[..n as usize] {
                        // Odd numbers are answers that have gone out.
                        if r.request & 1 == 1 || r.status != 0 || r.bytes == 0 {
                            continue;
                        }
                        let i = (r.request >> 1) as usize;
                        let q = requests[i].load(Ordering::Acquire);
                        let answer = RioBuf { id, offset: (MOST * 2048) as u32, len: ANSWER.len() as u32 };
                        send(q, &answer, 1, 0, r.request | 1);
                        receive(q, &room(i), 1, 0, r.request);
                    }
                }
            });
        }
        for i in 0..MOST {
            let s = accept(listener, null_mut(), null_mut());
            setsockopt(s, 6, 1, &1, 4);
            let queue = queues[i % workers];
            let q = create_requests(s, 2, 1, 2, 1, queue, queue, 0);
            assert!(q != 0, "no request queue: {}", WSAGetLastError());
            requests[i].store(q, Ordering::Release);
            receive(q, &room(i), 1, 0, (i as u64) << 1);
        }
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let port: u16 = a.last().unwrap().parse().unwrap();
    let workers = a.get(2).and_then(|x| x.parse().ok()).unwrap_or(4);
    if a[1] == "rio" {
        return rio(port, workers);
    }
    let listener = TcpListener::bind(("127.0.0.1", port)).unwrap();
    if a[1] == "iocp" {
        iocp(listener, workers)
    } else {
        threads(listener)
    }
}
