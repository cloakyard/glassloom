//! The same cells and editing sequence as GridReference.swift.
use glassloom::{GlassGrid, GlassGridRow, GlassLayoutDirection, GlassTextField};
use gpui::{
    App, Application, Axis, Bounds, Context, Entity, MouseButton, Render, Window, WindowBounds,
    WindowOptions, div, point, prelude::*, px, rgb, size,
};
use std::{path::PathBuf, time::Duration};

#[derive(Default, Clone, Copy)]
struct Tiles {
    rtl: bool,
    inserted: bool,
    mode: usize,
    dark: bool,
}

impl Render for Tiles {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let tile = |i: u32| {
            div()
                .bg(rgb(((40 + 20 * i) << 16) + (120 << 8) + 230 - 20 * i))
                .on_mouse_down(MouseButton::Left, move |_, _, _| println!("hit {i}"))
        };
        let mut grid = GlassGrid::intrinsic("colors", 3)
            .spacing(px(12.), px(8.))
            .trailing_column(1)
            .when(self.rtl, |g| g.direction(GlassLayoutDirection::RightToLeft))
            .when(self.mode == 1, |g| g.bottom())
            .row(
                GlassGridRow::new()
                    .baseline(px(36.), tile(0).w(px(80.)).h(px(56.)))
                    .baseline(px(28.), tile(1).w(px(60.)).h(px(44.)))
                    .baseline(
                        px(if self.mode == 0 { 40. } else { 10. }),
                        tile(2).w(px(60.)).h(px(64.)),
                    ),
            )
            .row(
                GlassGridRow::new()
                    .cell(tile(3).w(px(66.)).h(px(60.)))
                    .cell(tile(4).w(px(100.)).h(px(48.)))
                    .unsized_axis(Axis::Vertical, 1, tile(5).w(px(88.)).h_full()),
            );
        if self.inserted {
            grid = grid.row(
                GlassGridRow::new()
                    .cell(tile(6).w(px(116.)).h(px(44.)))
                    .cell(tile(7).w(px(132.)).h(px(44.))),
            );
        }
        // Keep system window corners and the border outside the comparison.
        div().size_full().relative().child(
            div()
                .absolute()
                .left(px(40.))
                .top(px(34.))
                .w(px(440.))
                .h(px(312.))
                .bg(rgb(if self.dark { 0x1e1e1e } else { 0xffffff }))
                .child(
                    grid.row(GlassGridRow::new().unsized_axis(
                        Axis::Horizontal,
                        3,
                        tile(8).w_full().h(px(2.)),
                    ))
                    .row(
                        GlassGridRow::new()
                            .unsized_axis(Axis::Horizontal, 2, tile(9).w_full().h(px(44.)))
                            .cell(tile(10).w(px(56.)).h(px(44.))),
                    ),
                ),
        )
    }
}

struct Fields(Entity<GlassTextField>, Entity<GlassTextField>);
impl Fields {
    fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut field = |key| {
            let editor = cx.new(|cx| GlassTextField::new(key, w, cx).height(px(24.)));
            cx.observe(&editor, |_, _, cx| cx.notify()).detach();
            editor
        };
        Self(field("Enter name"), field("Enter city"))
    }
}

impl Render for Fields {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let row = |key: &'static str, field: &Entity<GlassTextField>| {
            GlassGridRow::new()
                .key(key)
                .cell(div().w(px(80.)).h(px(24.)).child(key))
                .cell(div().w(px(168.)).h(px(24.)).child(field.clone()))
        };
        let mut grid = GlassGrid::intrinsic("address", 2)
            .spacing(px(12.), px(8.))
            .row(row("Name", &self.0));
        if !self.0.read(cx).is_empty() && self.1.read(cx).is_empty() {
            grid = grid.row(
                GlassGridRow::new()
                    .key("hint")
                    .cell(div().w(px(120.)).h(px(40.)).child("Address")),
            );
        }
        div()
            .w(px(440.))
            .h(px(312.))
            .bg(rgb(0xffffff))
            .child(grid.row(row("City", &self.1)))
    }
}

pub fn run(dir: PathBuf, appearance: &str) {
    let fields = appearance == "fields";
    let dark = appearance == "dark";
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(
            None,
            if fields {
                size(px(440.), px(312.))
            } else {
                size(px(520.), px(380.))
            },
            cx,
        );
        let options = WindowOptions {
            titlebar: None,
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            ..Default::default()
        };
        if fields {
            cx.open_window(options, |w, cx| {
                crate::mac::set_capture_appearance(w, false);
                cx.new(|cx| Fields::new(w, cx))
            })
            .unwrap();
            cx.activate(true);
            return;
        }
        let handle = cx
            .open_window(options, |w, cx| {
                crate::mac::set_capture_appearance(w, dark);
                cx.new(|_| Tiles {
                    dark,
                    ..Default::default()
                })
            })
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for rtl in [false, true] {
                for (mode, label) in ["center", "overhang", "centered-overhang"]
                    .iter()
                    .enumerate()
                {
                    for step in ["initial", "inserted", "restored"] {
                        let name = format!("{}-{step}-{label}", if rtl { "rtl" } else { "ltr" });
                        handle
                            .update(cx, |view, _, cx| {
                                *view = Tiles {
                                    rtl,
                                    inserted: step == "inserted",
                                    mode,
                                    dark,
                                };
                                cx.notify();
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(250))
                            .await;
                        let capture = handle
                            .update(cx, |_, w, _| {
                                crate::mac::capture(w, &dir.join(format!("{name}.png")))
                            })
                            .unwrap();
                        assert!(capture.await.unwrap());
                        let hits =
                            std::fs::read_to_string(dir.join(format!("{name}.points"))).unwrap();
                        for line in hits.lines() {
                            let (x, y) = line.split_once(' ').unwrap();
                            let p = point(
                                px(40. + x.parse::<f32>().unwrap()),
                                px(34. + y.parse::<f32>().unwrap()),
                            );
                            println!("probe {name} {line}");
                            handle
                                .update(cx, |_, w, _| {
                                    for phase in [0, 2] {
                                        crate::mac::strength_pointer(w, phase, p);
                                    }
                                })
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(17))
                                .await;
                        }
                    }
                }
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
