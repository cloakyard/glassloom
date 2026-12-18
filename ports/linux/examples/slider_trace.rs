//! Mark each paint pass on the ordinary slider scene so compositor captures can identify it.
#[allow(dead_code)]
#[path = "../../../crates/glassloom/examples/slider.rs"]
mod example;

#[path = "../../../src/probe_profile.rs"]
mod probe_profile;

use glassloom::gpui::*;
use rustix::time::{ClockId, clock_gettime};
use std::{cell::Cell, rc::Rc};

fn monotonic_ns() -> u64 {
    let t = clock_gettime(ClockId::Monotonic);
    t.tv_sec as u64 * 1_000_000_000 + t.tv_nsec as u64
}

fn record(kind: &str, id: u32, value: f64) {
    eprintln!("slider-trace {} {kind} {id} {value}", monotonic_ns());
}

struct Trace {
    value: f64,
    root: FocusHandle,
    paints: Rc<Cell<u32>>,
}

impl Render for Trace {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let host = cx.weak_entity();
        let value = self.value;
        let paints = self.paints.clone();
        let scene = example::slider_scene(&self.root, value, move |value, _, cx| {
            let _ = host.update(cx, |view, cx| {
                record("value", 0, value);
                view.value = value;
                cx.notify();
            });
        });
        // Register the capture listener before the slider registers its drag handler.
        let observer = canvas(
            |_, _, _| (),
            |_, _, w, _| {
                w.on_mouse_event(|event: &MouseMoveEvent, phase, _, _| {
                    if phase.capture() && event.pressed_button == Some(MouseButton::Left) {
                        record("move", 0, f64::from(f32::from(event.position.x)));
                    }
                });
            },
        )
        .absolute()
        .size_0();
        let tag = canvas(
            |_, _, _| (),
            move |bounds, _, w, _| {
                let id = paints.get() + 1;
                assert!(id <= 0xffff, "trace tag overflow");
                paints.set(id);
                // Black and white bookends validate the sampling coordinates.
                for cell in 0..18 {
                    let white = cell == 17 || (cell > 0 && id & (1 << (cell - 1)) != 0);
                    let origin = bounds.origin + point(px(4. * cell as f32), px(0.));
                    w.paint_quad(fill(
                        Bounds::new(origin, size(px(4.), px(4.))),
                        rgb(if white { 0xffffff } else { 0 }),
                    ));
                }
                record("paint", id, value);
                #[cfg(feature = "presentation-probe")]
                gpui_linux::glass_presentation::mark_paint(
                    w.window_handle().window_id(),
                    id,
                    monotonic_ns,
                );
            },
        )
        .absolute()
        .top(px(2.))
        .left(px(2.))
        .w(px(72.))
        .h(px(4.));
        div()
            .relative()
            .size_full()
            .child(observer)
            .child(scene)
            .child(tag)
    }
}

fn main() {
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx| {
        probe_profile::install(cx);
        let bounds = Bounds::centered(None, size(px(360.), px(200.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Glass slider");
                let root = cx.focus_handle().tab_stop(false);
                w.focus(&root, cx);
                cx.new(|_| Trace {
                    value: 50.,
                    root,
                    paints: Default::default(),
                })
            },
        )
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}
