// measure.py supplies GPUI's queue methods and dispatch loop. The host records
// deliveries. Use distinct numbers above 100 for explicit callback markers.
use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct Counting;
static ALLOCS: AtomicUsize = AtomicUsize::new(0);
#[global_allocator]
static ALLOCATOR: Counting = Counting;

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        unsafe { System.dealloc(ptr, layout) }
    }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, size: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.realloc(ptr, layout, size) }
    }
}

type EntityId = u64;
#[derive(Default)]
struct Window {
    next_frame_callbacks: Rc<RefCell<Vec<FrameCallback>>>,
    view: EntityId,
}
#[derive(Default)]
struct App(Vec<EntityId>);
impl App {
    fn notify(&mut self, view: EntityId) {
        self.0.push(view);
    }
}

include!("methods.rs");

impl Window {
    fn current_view(&self) -> EntityId {
        self.view
    }

    fn request(&mut self, view: EntityId, count: usize) {
        self.view = view;
        for _ in 0..count {
            self.request_animation_frame();
        }
    }

    fn drain(&mut self) -> Vec<EntityId> {
        let mut cx = App::default();
        dispatch(self, &mut cx);
        cx.0
    }
}

fn boundaries() {
    let mut a = Window::default();
    let mut b = Window::default();
    a.request(1, 2);
    b.request(1, 2);
    a.request(2, 2);
    a.request(1, 1);
    // Re-entrant requests must land in the next batch even for the same view.
    a.on_next_frame(|w, cx| {
        cx.notify(101);
        w.request(1, 2);
        w.on_next_frame(|_, cx| cx.notify(103));
    });
    a.request(1, 2);
    a.on_next_frame(|w, cx| {
        cx.notify(102);
        w.request(1, 2);
    });
    a.request(1, 2);
    if cfg!(revised) {
        assert_eq!(a.drain(), [1, 2, 1, 101, 1, 102, 1]);
        assert_eq!(b.drain(), [1]);
        assert_eq!(a.drain(), [1, 103, 1]);
    } else {
        assert_eq!(a.drain(), [1, 1, 2, 2, 1, 101, 1, 1, 102, 1, 1]);
        assert_eq!(b.drain(), [1, 1]);
        assert_eq!(a.drain(), [1, 1, 103, 1, 1]);
    }
    assert!(a.drain().is_empty() && b.drain().is_empty());
}

fn main() {
    boundaries();
    let mut window = Window::default();
    for controls in [1, 2, 8, 32] {
        let mut allocations = 0;
        let mut deliveries = 0;
        for _ in 0..120 {
            let start = ALLOCS.load(Relaxed);
            window.request(7, controls);
            allocations += ALLOCS.load(Relaxed) - start;
            let got = window.drain();
            assert_eq!(got.len(), if cfg!(revised) { 1 } else { controls });
            assert!(got.iter().all(|&entity| entity == 7));
            deliveries += got.len();
        }
        println!("{controls} {deliveries} {allocations}");
    }
}
