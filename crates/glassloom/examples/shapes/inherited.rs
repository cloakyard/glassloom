//! Run Shapes with --inherited-study. C visits the SwiftUI layouts. M starts
//! an 840 ms parent-radius reversal and then stops requesting frames.
use glassloom::{
    GlassButton, GlassCalibration, GlassCornerScope, GlassLayoutDirection, GlassMaterial,
    GlassParameter, GlassShape, GlassWindow,
    gpui::{
        App, Bounds, Context, FocusHandle, KeyDownEvent, MouseButton, MouseDownEvent, MouseUpEvent,
        Pixels, Point, Render, Window, WindowBounds, WindowOptions, canvas, div, prelude::*, px,
        rgb, size,
    },
};
use std::{cell::Cell, rc::Rc, time::Instant};

const STEPS: [f32; 12] = [0., 4., 12., 22., 28., 24., 16., 8., 4., 0., 0., 0.];
const NAMES: [&str; 3] = ["Outer", "Inset", "RTL"];
type Hit = Rc<Cell<Option<(GlassShape, Bounds<Pixels>)>>>;

struct Inherited {
    page: usize,
    clock: Option<Instant>,
    focus: [FocusHandle; 3],
    counts: [usize; 3],
    armed: Option<usize>,
    hits: [Hit; 6],
}

fn tile(index: usize, hit: Hit, page: usize, elapsed: Option<u64>) -> impl IntoElement {
    let column = index % 3;
    let live = index >= 3;
    let d = elapsed.map_or(STEPS[page], |micros| {
        28. * (std::f32::consts::PI * micros as f32 / 840000.)
            .sin()
            .powi(2)
    });
    let parent = 30. + d;
    let minimum = px(if column == 0 { 0. } else { 12. });
    let lens = canvas(
        move |bounds, w, _| {
            let shape = GlassShape::concentric(bounds, minimum, w);
            hit.set(Some((shape, bounds)));
            shape
        },
        move |bounds, shape, w, _| {
            // The hit region and paint must agree even as a scope disappears.
            assert_eq!(shape, GlassShape::concentric(bounds, minimum, w));
            if live {
                let mut profile = GlassCalibration::default();
                for (key, v) in [
                    (GlassParameter::Brightness, 64.),
                    (GlassParameter::HaloScale, 0.),
                    (GlassParameter::HighlightScale, 0.),
                ] {
                    profile.set(key, v).unwrap();
                }
                assert!(shape.paint_glass(bounds, GlassMaterial::Frosted, w, &profile));
            } else {
                shape.paint_fill(bounds, rgb(0xffffff), w);
            }
            if let Some(micros) = elapsed {
                let GlassShape::ContinuousRoundedRectangle([tl, tr, br, bl]) = shape else {
                    unreachable!()
                };
                println!(
                    "inherit {micros} {index} {} {} {} {} {} {} {} {}",
                    f32::from(bounds.left()),
                    f32::from(bounds.top()),
                    f32::from(bounds.size.width),
                    f32::from(bounds.size.height),
                    f32::from(tl),
                    f32::from(tr),
                    f32::from(br),
                    f32::from(bl)
                );
            }
        },
    )
    .size_full();
    let base = div().w(px(160.)).h(px(160.)).flex_none();
    let content = match column {
        0 => base.p(px(8.)).child(lens),
        1 if (1..=8).contains(&page) => base.p(px(4.)).child(GlassCornerScope::new(
            px(48. - d),
            div().size_full().p(px(8.)).child(lens),
        )),
        1 => base.p(px(12.)).child(lens),
        _ => base
            .pt(px(10.))
            .pl(px(6. + d / 2.))
            .pb(px(18.))
            .pr(px(22.))
            .child(lens),
    };
    GlassCornerScope::new(px(parent), content).direction(if column == 2 {
        GlassLayoutDirection::RightToLeft
    } else {
        GlassLayoutDirection::LeftToRight
    })
}

impl Inherited {
    fn hit(&self, p: Point<Pixels>) -> Option<usize> {
        self.hits
            .iter()
            .position(|hit| hit.get().is_some_and(|(shape, b)| shape.contains(b, p)))
    }
    fn activate(&mut self, i: usize, w: &mut Window, cx: &mut Context<Self>) {
        self.counts[i] += 1;
        #[cfg(gpui_accesskit)]
        w.focus(&self.focus[i], cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&self.focus[i]);
        cx.notify();
    }
}

impl Render for Inherited {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let elapsed = self
            .clock
            .map(|start| start.elapsed().as_micros().min(840000) as u64);
        if let Some(t) = elapsed {
            if t < 840000 {
                w.request_animation_frame();
            } else {
                self.clock = None;
            }
        }
        let mut board = div()
            .w_full()
            .h(px(320.))
            .flex_none()
            .flex()
            .flex_wrap()
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(|s, e: &MouseDownEvent, _, _| s.armed = s.hit(e.position)),
            )
            .on_mouse_up(
                MouseButton::Left,
                cx.listener(|s, e: &MouseUpEvent, w, cx| {
                    if let Some(i) = s.armed.take()
                        && s.hit(e.position) == Some(i)
                    {
                        s.activate(i % 3, w, cx)
                    }
                }),
            );
        for (i, hit) in self.hits.iter().enumerate() {
            board = board.child(tile(i, hit.clone(), self.page, elapsed));
        }
        let mut actions = div()
            .flex()
            .h(px(64.))
            .items_center()
            .justify_center()
            .gap(px(16.));
        for (i, name) in NAMES.into_iter().enumerate() {
            let view = cx.weak_entity();
            actions = actions.child(
                GlassButton::new(
                    name,
                    format!("{} {}", name, self.counts[i]),
                    move |w, cx| {
                        let _ = view.update(cx, |this, cx| this.activate(i, w, cx));
                    },
                )
                .track_focus(&self.focus[i]),
            );
        }
        div()
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(0x000000))
            .child(board)
            .child(actions)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, w, cx| {
                GlassButton::handle_tab(e, w, cx);
                if e.is_held {
                    return;
                }
                match e.keystroke.key.as_str() {
                    "c" => {
                        s.page = (s.page + 1) % STEPS.len();
                        s.clock = None;
                    }
                    "m" => {
                        s.page = 0;
                        s.clock = Some(Instant::now());
                    }
                    _ => return,
                }
                s.armed = None;
                cx.notify();
            }))
    }
}

pub fn install(cx: &mut App) {
    let extent = size(px(480.), px(384.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            ..Default::default()
        },
        move |w, cx| {
            w.set_window_title("Shapes");
            let focus = std::array::from_fn(|_| cx.focus_handle().tab_stop(true));
            #[cfg(gpui_accesskit)]
            w.focus(&focus[0], cx);
            #[cfg(not(gpui_accesskit))]
            w.focus(&focus[0]);
            cx.new(|_| Inherited {
                page: 0,
                clock: None,
                focus,
                counts: [0; 3],
                armed: None,
                hits: std::array::from_fn(|_| Rc::new(Cell::new(None))),
            })
        },
    )
    .show(cx);
    cx.activate(true);
}
