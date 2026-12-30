// Compile against the real public API. Counts include requested bytes. Timings include
// the counting allocator, with one thread and no window or event loop.
use glassloom::GlassMenu;
use std::{
    alloc::{GlobalAlloc, Layout, System},
    hint::black_box,
    sync::atomic::{AtomicUsize, Ordering::Relaxed},
    time::Instant,
};

static ALLOCS: AtomicUsize = AtomicUsize::new(0);
static BYTES: AtomicUsize = AtomicUsize::new(0);
struct Counting;
#[global_allocator]
static HEAP: Counting = Counting;

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        BYTES.fetch_add(layout.size(), Relaxed);
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        unsafe { System.dealloc(ptr, layout) }
    }
}

fn menu(groups: usize, rows: usize) -> GlassMenu {
    let mut root = GlassMenu::new("library", "Library");
    if groups == 0 {
        for _ in 0..rows {
            root = root.item("Open", |_, _| {});
        }
    }
    for _ in 0..groups {
        root = root.submenu("Folder", |mut child| {
            for _ in 0..rows {
                child = child.item("Open", |_, _| {});
            }
            child
        });
    }
    root
}

fn record(groups: usize, rows: usize, name: &str, repeats: usize, f: impl Fn() -> GlassMenu) {
    for _ in 0..64 {
        drop(black_box(f()));
    }
    ALLOCS.store(0, Relaxed);
    BYTES.store(0, Relaxed);
    drop(black_box(f()));
    let allocations = ALLOCS.load(Relaxed);
    let bytes = BYTES.load(Relaxed);
    let mut samples = [0; 11];
    for ns in &mut samples {
        let start = Instant::now();
        for _ in 0..repeats {
            drop(black_box(f()));
        }
        *ns = start.elapsed().as_nanos();
    }
    samples.sort_unstable();
    println!(
        "{groups},{rows},{name},{allocations},{bytes},{repeats},{:.2}",
        samples[5] as f64 / repeats as f64
    );
}

fn main() {
    println!("groups,rows,case,allocations,bytes,iterations,median_ns");
    for (groups, rows) in [(0, 3), (0, 64), (8, 8), (16, 32)] {
        let original = menu(groups, rows);
        let count = 400_000 / (1 + groups.max(1) * rows);
        record(groups, rows, "clone", count, || {
            black_box(&original).clone()
        });
        record(groups, rows, "append", count, || {
            black_box(&original)
                .clone()
                .separator()
                .disabled_item("More")
        });
        record(groups, rows, "construct", count, || {
            menu(black_box(groups), black_box(rows))
        });
    }
}
