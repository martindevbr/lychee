//! The checking mode of the interpreter (`LYCHEE_INTERP=check`): what each byte of the
//! program's memory may be used for.
//!
//! The standard library reaches memory through raw intrinsics (`__ld`, `__st`, `__copy` and
//! others), and nothing in a native program checks those. Here every access is looked up in a
//! map with one state per byte before it happens. The allocator of the prelude is replaced:
//! a block has exactly the bytes that were asked for, unusable bytes around it, and once
//! freed it stays unusable for a long time. So an access one byte outside a block, or into a
//! block that was given back, stops the program with a report instead of reading a neighbour.

use std::cell::Cell;
use std::collections::{HashMap, VecDeque};

/// States of a byte.
pub const NONE: u8 = 0;
/// Read and write.
pub const RW: u8 = 1;
/// Read only: literals, type tables, arguments.
pub const RO: u8 = 2;
/// Part of a block that was freed.
pub const FREED: u8 = 3;
/// The count and the type id in front of a block: single words only.
pub const HEAD: u8 = 4;
/// The last byte of that word, the size class, which may also be read alone.
pub const CLASS: u8 = 5;
/// The low byte of the type id, which may also be written alone (`__settid`).
pub const TYPE: u8 = 6;

/// Set on a byte that holds a secret, next to its state (see `taint` in src/interp.rs).
pub const SECRET: u8 = 0x80;

/// Bytes of freed blocks kept unusable before the oldest one is used again.
const QUARANTINE: usize = 64 << 20;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind {
    /// `__alloc`, freed by `__release`.
    Object,
    /// `__raw`, freed by `__rawfree`.
    Raw,
    /// `__salloc`, freed by `__sfree`.
    Shared,
    /// `__chunk`, which lives as long as its thread.
    Chunk,
}

impl Kind {
    pub fn maker(self) -> &'static str {
        match self {
            Kind::Object => "__alloc",
            Kind::Raw => "__raw",
            Kind::Shared => "__salloc",
            Kind::Chunk => "__chunk",
        }
    }

    pub fn freer(self) -> &'static str {
        match self {
            Kind::Object => "__release",
            Kind::Raw => "__rawfree",
            Kind::Shared => "__sfree",
            Kind::Chunk => "the end of a thread",
        }
    }
}

/// The innermost functions of a stack, for the report.
pub type Who = [u32; 6];

pub struct Block {
    pub n: usize,
    pub kind: Kind,
    /// Address of the globals block of the thread that made it, 0 for shared memory.
    pub owner: i64,
    pub live: bool,
    pub made: Who,
    pub freed: Who,
}

#[derive(Clone, Copy, PartialEq)]
pub enum Use {
    Read,
    Write,
    Byte,
    PutByte,
    /// Any number of bytes: never a header.
    ReadMany,
    WriteMany,
}

impl Use {
    fn writes(self) -> bool {
        matches!(self, Use::Write | Use::PutByte | Use::WriteMany)
    }
}

pub struct Shadow {
    pub map: Vec<u8>,
    /// Every block by the address of its first byte, freed ones until their memory is reused.
    pub blocks: HashMap<i64, Block>,
    /// Freed blocks, oldest first, with their total size.
    waiting: VecDeque<(i64, usize)>,
    held: usize,
    /// Memory ready to be used again, by total size.
    bins: HashMap<usize, Vec<i64>>,
    /// Rest of the region that new blocks are cut from.
    pub next: i64,
    pub end: i64,
    /// The access that was refused: address, bytes, use.
    pub bad: Cell<Option<(i64, usize, Use)>>,
}

impl Shadow {
    pub fn new() -> Shadow {
        Shadow { map: Vec::new(), blocks: HashMap::new(), waiting: VecDeque::new(), held: 0, bins: HashMap::new(), next: 0, end: 0, bad: Cell::new(None) }
    }

    /// The header of the block at index i: one word, whose last byte is the size class.
    pub fn head(&mut self, i: usize) {
        self.mark(i - 8, 7, HEAD);
        self.mark(i - 4, 1, TYPE);
        self.mark(i - 1, 1, CLASS);
    }

    pub fn mark(&mut self, i: usize, n: usize, state: u8) {
        if self.map.len() < i + n {
            self.map.resize(i + n, NONE);
        }
        self.map[i..i + n].fill(state);
    }

    /// True when the n bytes from index i on may be used this way.
    #[inline]
    pub fn allows(&self, i: usize, n: usize, how: Use) -> bool {
        let Some(s) = self.map.get(i..i + n) else { return n == 0 };
        s.iter().all(|b| match *b & !SECRET {
            RW => true,
            RO => !how.writes(),
            HEAD => matches!(how, Use::Read | Use::Write),
            CLASS => matches!(how, Use::Read | Use::Write | Use::Byte),
            TYPE => matches!(how, Use::Read | Use::Write | Use::PutByte),
            _ => false,
        })
    }

    /// Whether one of the n bytes from index i on holds a secret.
    pub fn secret(&self, i: usize, n: usize) -> bool {
        self.map.get(i..i.saturating_add(n)).map_or(false, |s| s.iter().any(|b| *b & SECRET != 0))
    }

    pub fn set_secret(&mut self, i: usize, n: usize, on: bool) {
        if let Some(s) = self.map.get_mut(i..i.saturating_add(n)) {
            for b in s {
                *b = if on { *b | SECRET } else { *b & !SECRET };
            }
        }
    }

    /// Bytes a block of n takes: 16 with the header at their end, the block, and at least 16 unusable bytes.
    pub fn total(n: usize) -> usize {
        (16 + n + 15) / 16 * 16 + 16
    }

    /// Memory of a freed block of the same total size, once it has waited long enough.
    pub fn reuse(&mut self, total: usize) -> Option<i64> {
        self.bins.get_mut(&total)?.pop()
    }

    pub fn retire(&mut self, p: i64, n: usize) {
        self.waiting.push_back((p, n));
        self.held += n + 32;
        while self.held > QUARANTINE {
            let Some((q, m)) = self.waiting.pop_front() else { break };
            self.held -= m + 32;
            self.blocks.remove(&q);
            self.bins.entry(Self::total(m)).or_default().push(q);
        }
    }

    /// What lies at an address, in words.
    pub fn describe(&self, a: i64) -> (String, Option<&Block>) {
        let mut best: Option<(i64, i64, &Block)> = None;
        for (p, b) in &self.blocks {
            let end = p + b.n as i64;
            let d = if a < *p { p - a } else if a >= end { a - end } else { -1 };
            let better = match best {
                None => true,
                Some((bd, _, bb)) => d < bd || (d == bd && b.live && !bb.live),
            };
            if d <= 256 && better {
                best = Some((d, *p, b));
            }
        }
        let Some((d, p, b)) = best else { return ("no block is near that address".to_string(), None) };
        let state = if b.live { "a block" } else { "a freed block" };
        let place = if d < 0 {
            format!("at byte {} of {} of {} bytes", a - p, state, b.n)
        } else if a < p {
            format!("{} bytes before {} of {} bytes", d, state, b.n)
        } else {
            format!("{} bytes after the end of {} of {} bytes", d, state, b.n)
        };
        (format!("{} from {}", place, b.kind.maker()), Some(b))
    }
}
