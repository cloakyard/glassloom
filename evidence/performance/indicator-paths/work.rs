#![allow(dead_code)]
use gpui::{
    Bounds, ContentMask, ElementId, Hsla, PaintQuad, Path, PathBuilder, Pixels, fill, outline,
    point, px, rgb, size,
};
use std::{
    alloc::{GlobalAlloc, Layout, System},
    any::Any,
    f32::consts::{PI, TAU},
    sync::{
        LazyLock,
        atomic::{AtomicUsize, Ordering::Relaxed},
    },
};
mod after;
mod before;

struct Counter;
#[global_allocator]
static COUNTER: Counter = Counter;
static ALLOCS: AtomicUsize = AtomicUsize::new(0);
static FREED: AtomicUsize = AtomicUsize::new(0);
static BUILDS: AtomicUsize = AtomicUsize::new(0);
unsafe impl GlobalAlloc for Counter {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        FREED.fetch_add(layout.size(), Relaxed);
        unsafe { System.dealloc(ptr, layout) }
    }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, size: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.realloc(ptr, layout, size) }
    }
}

// Stand in for a single element instance. Reuse the same boxed slot as
// GPUI does, excluding the window state map and the renderer from the count.
struct Window {
    state: Option<Box<dyn Any>>,
    accessed: bool,
    ops: Vec<Op>,
    scale: f32,
    clip: ContentMask<Pixels>,
}
enum Op {
    Path(Path<Pixels>, Hsla),
    Quad(PaintQuad, Bounds<Pixels>),
}
impl Window {
    fn with_global_id<R>(
        &mut self,
        id: ElementId,
        f: impl FnOnce(&ElementId, &mut Self) -> R,
    ) -> R {
        f(&id, self)
    }
    fn with_element_state<S: 'static, R>(
        &mut self,
        _: &ElementId,
        f: impl FnOnce(Option<S>, &mut Self) -> (R, S),
    ) -> R {
        self.accessed = true;
        let mut slot = self
            .state
            .take()
            .map(|b| b.downcast::<Option<S>>().unwrap())
            .unwrap_or_default();
        let (out, state) = f(slot.take(), self);
        slot.replace(state);
        self.state = Some(slot);
        out
    }
    fn scale_factor(&self) -> f32 {
        self.scale
    }
    fn content_mask(&self) -> ContentMask<Pixels> {
        self.clip.clone()
    }
    fn with_content_mask(&mut self, mask: Option<ContentMask<Pixels>>, f: impl FnOnce(&mut Self)) {
        let saved = self.clip.clone();
        if let Some(clip) = mask {
            self.clip.bounds = self.clip.bounds.intersect(&clip.bounds);
        }
        f(self);
        self.clip = saved;
    }
    fn paint_path(&mut self, p: Path<Pixels>, ink: Hsla) {
        self.ops.push(Op::Path(p, ink));
    }
    fn paint_quad(&mut self, q: PaintQuad) {
        self.ops.push(Op::Quad(q, self.clip.bounds));
    }
}
fn compare(left: &Op, right: &Op) {
    match (left, right) {
        (Op::Path(a, x), Op::Path(b, y)) => {
            assert_eq!(x, y);
            // GPUI vertices are private. Debug includes all logical vertices.
            assert!(format!("{a:?}") == format!("{b:?}"));
        }
        (Op::Quad(a, x), Op::Quad(b, y)) => {
            assert_eq!(x, y);
            assert_eq!(a.bounds, b.bounds);
            assert_eq!(a.corner_radii, b.corner_radii);
            assert!(a.background == b.background);
            assert_eq!(a.border_color, b.border_color);
            assert_eq!(a.border_widths, b.border_widths);
            assert_eq!(a.border_style, b.border_style);
        }
        _ => panic!("paint order changed"),
    }
}
fn run(case: &str) {
    let hidden = case.starts_with("hidden");
    let clip = ContentMask {
        bounds: Bounds::new(
            point(px(0.), px(if hidden { 500. } else { 0. })),
            size(px(360.), px(340.)),
        ),
    };
    let mut windows: [Window; 2] = std::array::from_fn(|_| Window {
        state: None,
        accessed: false,
        ops: Vec::with_capacity(10),
        scale: 2.,
        clip: clip.clone(),
    });
    let mut builds = [0; 2];
    let mut allocs = [0; 2];
    let mut paints = 0;
    let mut skipped = 0;
    for i in 0..120 {
        let hidden = hidden || (case == "occlusion" && (30..60).contains(&i));
        let offset = if case.ends_with("scroll") {
            i as f32 * 0.25
        } else {
            0.
        };
        let (x, y, w, h) = match case {
            "spinner" | "spinner_scroll" | "progress" => (164., 114., 32., 32.),
            "hidden_bar" => (60., 182., 240., 16.),
            _ => (151., 241., 58., 58.),
        };
        let bounds = Bounds::new(point(px(x), px(y + offset)), size(px(w), px(h)));
        let fraction = match case {
            "changing" => i as f32 / 119.,
            "progress" => [0., 0.25, 0.73, 1.][i / 30],
            _ => 0.5,
        };
        for (j, draw) in [before::draw, after::draw].into_iter().enumerate() {
            let window = &mut windows[j];
            window.ops.clear();
            window.accessed = false;
            window.clip.bounds.origin.y = px(if hidden {
                500.
            } else if case == "occlusion" && (60..90).contains(&i) {
                260.
            } else {
                0.
            });
            window.scale = if i < 90 { 2. } else { 1. };
            let start = ALLOCS.load(Relaxed);
            draw(window, bounds, case, fraction, i);
            if !window.accessed {
                window.state = None;
            }
            allocs[j] += ALLOCS.load(Relaxed) - start;
            builds[j] += BUILDS.swap(0, Relaxed);
        }
        let [left, right] = &windows;
        if hidden {
            skipped += left.ops.len();
            assert!(!left.ops.is_empty() && right.ops.is_empty());
        } else {
            assert_eq!(left.ops.len(), right.ops.len());
            for (a, b) in left.ops.iter().zip(&right.ops) {
                compare(a, b);
                paints += 1;
            }
        }
    }
    let start = FREED.load(Relaxed);
    drop(windows[1].state.take());
    let retained = FREED.load(Relaxed) - start;
    println!(
        "{case} {} {} {} {} {paints} {skipped} {retained}",
        builds[0], builds[1], allocs[0], allocs[1]
    );
}
fn main() {
    for case in [
        "spinner",
        "gauge",
        "progress",
        "spinner_scroll",
        "gauge_scroll",
        "changing",
        "occlusion",
        "hidden_bar",
        "hidden_ring",
    ] {
        run(case);
    }
}
