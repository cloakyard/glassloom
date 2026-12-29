// Separate executable so the atomic counters never affect the timing run.
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
struct Counting;
static BYTES: AtomicUsize = AtomicUsize::new(0);
static CALLS: AtomicUsize = AtomicUsize::new(0);
fn count(size: usize) {
    CALLS.fetch_add(1, Relaxed);
    BYTES.fetch_add(size, Relaxed);
}
// SAFETY: preserve the exact allocation arguments and the system allocator's
// pointer. The instrumentation only updates statically allocated counters.
unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        count(layout.size());
        unsafe { System.alloc(layout) }
    }
    unsafe fn realloc(&self, p: *mut u8, layout: Layout, n: usize) -> *mut u8 {
        count(n);
        unsafe { System.realloc(p, layout, n) }
    }
    unsafe fn dealloc(&self, p: *mut u8, layout: Layout) {
        unsafe { System.dealloc(p, layout) }
    }
    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        count(layout.size());
        unsafe { System.alloc_zeroed(layout) }
    }
}
#[global_allocator]
static COUNTER: Counting = Counting;

fn main() {
    for kind in ["fill", "stroke", "rim", "replay"] {
        gpui::path_study::run(kind, 240, || {
            CALLS.store(0, Relaxed);
            BYTES.store(0, Relaxed);
        });
        let calls = CALLS.load(Relaxed);
        let bytes = BYTES.load(Relaxed);
        println!("{kind} {calls} {bytes}");
    }
}
