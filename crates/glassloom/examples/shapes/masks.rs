//! Run shapes with --shapes-study. Press C to advance four live mask pages,
//! four solid pages, two moving-backdrop phases and return to the first page.
//! The buttons provide keyboard and accessibility alternatives to direct hits.
#[path = "masks/layout.rs"]
mod layout;
use glassloom::{
    GlassButton, GlassCalibration, GlassMaterial, GlassParameter, GlassWindow,
    gpui::{
        App, Bounds, Context, FocusHandle, KeyDownEvent, MouseButton, MouseDownEvent, MouseUpEvent,
        Pixels, Point, Render, Window, WindowBounds, WindowOptions, canvas, div, fill, point,
        prelude::*, px, rgb, size,
    },
};
use layout::row;
const NAMES: [&str; 3] = ["Ellipse", "Uneven", "Concentric"];
struct Masks {
    page: usize,
    focus: [FocusHandle; 3],
    counts: [usize; 3],
    armed: Option<usize>,
}

fn board(page: usize, origin: Point<Pixels>, window: &mut Window, cx: &App) {
    let stripe = page >= 8;
    let mut profile = GlassCalibration::default();
    if stripe {
        for i in 0..15 {
            let x = 32 * i + 8 * (page - 8);
            window.paint_quad(fill(
                Bounds::new(
                    origin + point(px(x as f32), px(0.)),
                    size(px(16.), px(640.)),
                ),
                rgb(0xd79341),
            ));
        }
    } else {
        for (key, v) in [
            (GlassParameter::Brightness, 64.),
            (GlassParameter::HaloScale, 0.),
            (GlassParameter::HighlightScale, 0.),
        ] {
            profile.set(key, v).unwrap();
        }
    }
    for i in 0..if stripe { 3 } else { 4 } {
        let sample = if stripe { 0 } else { page % 4 * 4 + i };
        for (shape, mut frame) in row(sample, 160. * i as f32) {
            frame.origin += origin;
            if (4..8).contains(&page) {
                shape.paint_fill(frame, rgb(0xffffff), window);
            } else {
                let material = if stripe {
                    [
                        GlassMaterial::Clear,
                        GlassMaterial::Regular,
                        GlassMaterial::Frosted,
                    ][i]
                } else {
                    GlassMaterial::Frosted
                };
                let calibration = if stripe {
                    GlassCalibration::for_window(window, cx)
                } else {
                    &profile
                };
                shape.paint_glass(frame, material, window, calibration);
            }
        }
    }
}

impl Masks {
    fn hit(&self, p: Point<Pixels>) -> Option<usize> {
        let i = (f32::from(p.y) / 160.) as usize;
        if i >= 4 || (self.page >= 8 && i == 3) {
            return None;
        }
        let sample = if self.page >= 8 {
            0
        } else {
            self.page % 4 * 4 + i
        };
        row(sample, 160. * i as f32)
            .into_iter()
            .position(|(shape, frame)| shape.contains(frame, p))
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

impl Render for Masks {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let page = self.page;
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
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, w, cx| {
                GlassButton::handle_tab(e, w, cx);
                if e.keystroke.key == "c" && !e.is_held {
                    s.armed = None;
                    s.page = (s.page + 1) % 10;
                    cx.notify()
                }
            }))
            .child(
                div()
                    .w_full()
                    .h(px(640.))
                    .flex_none()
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
                                s.activate(i, w, cx)
                            }
                        }),
                    )
                    .child(
                        canvas(
                            |_, _, _| (),
                            move |b, _, w, cx| board(page, b.origin, w, cx),
                        )
                        .size_full(),
                    ),
            )
            .child(actions)
    }
}

pub fn install(cx: &mut App) {
    let extent = size(px(480.), px(704.));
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
            cx.new(|_| Masks {
                page: 0,
                armed: None,
                counts: [0; 3],
                focus,
            })
        },
    )
    .show(cx);
    cx.activate(true);
}
