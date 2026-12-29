//! Hidden Metal replay of StackReader.swift and LazyGridReference.swift.
use glassloom::{
    GlassLayoutDirection, GlassSafeAreaBar,
    GlassScrollAnchor::*,
    GlassScrollEdgeStyle, GlassScrollReader, GlassScrollView, GlassTextField, GlassTrackSizes,
    gpui::{
        App, Application, Bounds, Context, Entity, EntityInputHandler, Focusable, KeyDownEvent,
        KeyUpEvent, Keystroke, MouseButton, MouseDownEvent, MouseUpEvent, PlatformInput, Render,
        ScrollDelta, ScrollWheelEvent, Window, WindowBounds, WindowOptions, canvas, div, point,
        prelude::*, px, rgb, size,
    },
};
use serde_json::json;
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
    time::{Duration, Instant},
};

#[derive(Default)]
struct Scene {
    dark: bool,
    horizontal: bool,
    lanes: usize,
    rtl: bool,
    pinned: bool,
    readers: [GlassScrollReader; 2],
    hits: Rc<RefCell<Vec<String>>>,
    offsets: Rc<Cell<[f32; 2]>>,
    fields: Option<[Entity<GlassTextField>; 2]>,
}

impl Scene {
    fn strip(&self, horizontal: bool) -> impl IntoElement {
        let grid = self.lanes != 1;
        let length = match (grid, self.fields.is_some()) {
            (true, true) => 200.,
            (true, false) => 408.,
            _ => 240.,
        };
        let reader = &self.readers[horizontal as usize];
        let view = if horizontal {
            GlassScrollView::horizontal("horizontal", reader, px(length))
        } else {
            GlassScrollView::vertical("vertical", reader, px(length))
        };
        let view = view
            .lanes(self.lanes)
            .gap(px(8.))
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            });
        let pinned = self.pinned;
        let mirrored = horizontal && self.rtl;
        let bar = |length| {
            GlassSafeAreaBar::new(px(length), div()).edge_style(GlassScrollEdgeStyle::Hidden)
        };
        let view = if pinned {
            view.start_bar(bar(32.)).end_bar(bar(44.))
        } else {
            view
        };
        let count: usize = if grid { 15 } else { 16 };
        let lengths = GlassTrackSizes::new((0..count.div_ceil(self.lanes)).map(|i| {
            px(if grid {
                44.
            } else {
                [48., 72., 56., 80.][i % 4]
            })
        }));
        let offsets = self.offsets.clone();
        let fields = self.fields.clone();
        let two = fields.is_none();
        let hits = self.hits.clone();
        view.variable_items(
            count,
            px(if grid { 88. } else { 96. }),
            lengths,
            move |i, _, _| {
                let first = if grid { 12 } else { 1 };
                if let Some(fields) = &fields
                    && (first..first + 2).contains(&i)
                {
                    return div()
                        .size_full()
                        .flex()
                        .items_center()
                        .child(fields[i - first].clone())
                        .into_any_element();
                }
                let id = format!("{} {i}", if horizontal { "h" } else { "v" });
                let target = hits.clone();
                let offsets = offsets.clone();
                let red = if grid { 30 } else { 32 };
                div()
                    .size_full()
                    .id("cell")
                    .bg(rgb(
                        (((red + 12 * i) << 16) | (120 << 8) | (220 - 11 * i)) as u32
                    ))
                    .when(!grid, |row| {
                        row.child(
                            canvas(
                                move |r, _, _| {
                                    let start =
                                        (i / 4) as f32 * 288. + [0., 56., 136., 200.][i % 4];
                                    let pos = if horizontal {
                                        let x = if two { 104. } else { 0. };
                                        if mirrored {
                                            x + 240. - f32::from(r.right())
                                        } else {
                                            f32::from(r.left()) - x
                                        }
                                    } else {
                                        f32::from(r.top())
                                    };
                                    let mut pair = offsets.get();
                                    pair[horizontal as usize] =
                                        start - pos + if pinned { 32. } else { 0. };
                                    offsets.set(pair);
                                },
                                |_, _, _, _| (),
                            )
                            .size_full(),
                        )
                    })
                    .on_click(move |_, _, _| target.borrow_mut().push(id.clone()))
                    .into_any_element()
            },
        )
    }
}
impl Render for Scene {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let grid = self.lanes > 1;
        let color = if self.dark {
            0x1e1e1e
        } else if grid {
            0xffffff
        } else {
            0xf2f2f2
        };
        let row = div()
            .flex()
            .flex_row()
            .gap(px(8.))
            .size_full()
            .bg(rgb(color));
        if !grid && self.fields.is_none() {
            row.child(self.strip(false)).child(self.strip(true))
        } else {
            row.when(grid && !self.horizontal && self.rtl, |d| {
                d.w(px(376.)).justify_end()
            })
            .child(self.strip(self.horizontal))
        }
    }
}

fn click(x: f32, y: f32, w: &mut Window, cx: &mut App) {
    let position = point(px(x), px(y));
    w.dispatch_event(
        PlatformInput::MouseDown(MouseDownEvent {
            position,
            button: MouseButton::Left,
            click_count: 1,
            ..Default::default()
        }),
        cx,
    );
    w.draw(cx).clear();
    w.dispatch_event(
        PlatformInput::MouseUp(MouseUpEvent {
            position,
            button: MouseButton::Left,
            click_count: 1,
            ..Default::default()
        }),
        cx,
    );
    w.draw(cx).clear();
}

// Queue input while the last rendered viewport is still idle. The jump
// request and the event deliberately share one window update.
async fn before_first_draw(
    app: gpui::WindowHandle<Scene>,
    horizontal: bool,
    cx: &mut gpui::AsyncApp,
) -> Vec<f32> {
    let axis = horizontal as usize;
    let mut results = vec![];
    for event in ["mouse", "wheel", "key", "none"] {
        let (reader, offsets) = app
            .update(cx, |s, w, cx| {
                let reader = s.readers[axis].clone();
                reader.scroll_to(0, Start);
                w.focus(&s.fields.as_ref().unwrap()[0].focus_handle(cx));
                cx.notify();
                (reader, s.offsets.clone())
            })
            .unwrap();
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.refresh();
                w.draw(cx).clear();
                assert_eq!(offsets.get()[axis], 0.);
                reader.scroll_to_animated(5, Center, cx);
                match event {
                    "mouse" => click(24., 24., w, cx),
                    "wheel" => {
                        let delta = if horizontal {
                            point(px(-16.), px(0.))
                        } else {
                            point(px(0.), px(-16.))
                        };
                        w.dispatch_event(
                            PlatformInput::ScrollWheel(ScrollWheelEvent {
                                position: point(px(24.), px(24.)),
                                delta: ScrollDelta::Pixels(delta),
                                ..Default::default()
                            }),
                            cx,
                        );
                    }
                    "key" => left_arrow(w, cx),
                    _ => (),
                }
            })
            .unwrap()
        })
        .unwrap();
        cx.background_executor()
            .timer(Duration::from_millis(70))
            .await;
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.inspect_advance(cx);
                w.refresh();
                w.draw(cx).clear();
            })
            .unwrap()
        })
        .unwrap();
        results.push(offsets.get()[axis]);
    }
    results
}

fn left_arrow(w: &mut Window, cx: &mut App) {
    let keystroke = Keystroke::parse("left").unwrap();
    w.dispatch_event(
        PlatformInput::KeyDown(KeyDownEvent {
            keystroke: keystroke.clone(),
            is_held: false,
        }),
        cx,
    );
    w.dispatch_event(PlatformInput::KeyUp(KeyUpEvent { keystroke }), cx);
}

async fn run(app: gpui::WindowHandle<Scene>, dark: bool, cx: &mut gpui::AsyncApp) {
    let mode = if dark { "dark" } else { "light" };
    let mut grid_hits = vec![];
    let mut settings = None;
    let offsets = app.update(cx, |s, _, _| s.offsets.clone()).unwrap();
    let mut motion = vec![];
    for step in [
        "first", "animated", "end", "start", "nearest", "missing", "restored",
    ] {
        let started = Instant::now();
        app.update(cx, |s, _, cx| {
            for reader in &s.readers {
                match step {
                    "animated" => reader.scroll_to_animated(5, Center, cx),
                    "end" => reader.scroll_to(15, End),
                    "start" => reader.scroll_to(10, Start),
                    "nearest" => reader.scroll_to(8, Nearest),
                    "missing" => (), // The host could not resolve this key.
                    _ => reader.scroll_to(0, Start),
                }
            }
            cx.notify();
        })
        .unwrap();
        if step == "animated" {
            for _ in 0..44 {
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_advance(cx);
                        let elapsed = started.elapsed().as_secs_f64() * 1000.;
                        w.draw(cx).clear();
                        motion.push((elapsed, offsets.get()));
                    })
                    .unwrap()
                })
                .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(14))
                    .await;
            }
        }
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.inspect_activation(true, cx);
                let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                let frame = image::RgbaImage::from_vec(width, height, rgba).unwrap();
                image::imageops::crop_imm(&frame, 0, 0, 688, 480)
                    .to_image()
                    .save(format!("{mode}-{step}.png"))
                    .unwrap();
                settings = Some(json!({
                    "device": device, "scale": w.scale_factor(),
                    "appearance": format!("{:?}",w.appearance()),
                    "reduceTransparency": w.reduced_transparency(),
                    "increaseContrast": w.inspect_contrast()
                }));
                click(48., 116., w, cx);
                click(220., 48., w, cx);
            })
            .unwrap()
        })
        .unwrap();
    }
    let hits = app.update(cx, |s, _, _| s.hits.take()).unwrap();
    let mut interruptions = vec![];
    for event in ["mouse", "wheel", "replace", "stop"] {
        app.update(cx, |s, _, cx| {
            for reader in &s.readers {
                reader.scroll_to(0, Start);
            }
            cx.notify();
        })
        .unwrap();
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| w.draw(cx).clear())
                .unwrap()
        })
        .unwrap();
        app.update(cx, |s, _, cx| {
            for reader in &s.readers {
                reader.scroll_to_animated(5, Center, cx);
            }
            cx.notify();
        })
        .unwrap();
        cx.background_executor()
            .timer(Duration::from_millis(50))
            .await;
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.refresh();
                w.draw(cx).clear();
            })
            .unwrap()
        })
        .unwrap();
        let before = offsets.get();
        if event == "mouse" || event == "wheel" {
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    for (x, y) in [(48., 116.), (220., 48.)] {
                        if event == "mouse" {
                            click(x, y, w, cx);
                        } else {
                            w.dispatch_event(
                                PlatformInput::ScrollWheel(ScrollWheelEvent {
                                    position: point(px(x), px(y)),
                                    delta: ScrollDelta::Pixels(if x == 48. {
                                        point(px(0.), px(-16.))
                                    } else {
                                        point(px(-16.), px(0.))
                                    }),
                                    ..Default::default()
                                }),
                                cx,
                            );
                        }
                    }
                })
                .unwrap()
            })
            .unwrap();
        } else {
            app.update(cx, |s, _, cx| {
                for reader in &s.readers {
                    if event == "replace" {
                        reader.scroll_to(10, Start);
                    } else {
                        reader.stop();
                    }
                }
                cx.notify();
            })
            .unwrap();
        }
        let mut trace = vec![];
        for _ in 0..2 {
            cx.background_executor()
                .timer(Duration::from_millis(80))
                .await;
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    w.inspect_advance(cx);
                    w.refresh();
                    w.draw(cx).clear();
                })
                .unwrap()
            })
            .unwrap();
            trace.push(offsets.get());
        }
        interruptions.push(json!({"event":event,"before":before,"after":trace}));
    }
    let mut pinned = vec![];
    for rtl in [false, true] {
        for (index, anchor) in [
            (0, Start),
            (5, Center),
            (15, End),
            (10, Start),
            (8, Nearest),
            (0, Nearest),
        ] {
            app.update(cx, |s, _, cx| {
                s.rtl = rtl;
                s.pinned = true;
                for reader in &s.readers {
                    reader.scroll_to(index, anchor);
                }
                cx.notify();
            })
            .unwrap();
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| w.draw(cx).clear())
                    .unwrap()
            })
            .unwrap();
            pinned.push(offsets.get());
        }
    }
    let mut key_stops = vec![];
    let mut early = vec![];
    let mut edits = vec![];
    for horizontal in [false, true] {
        let axis = if horizontal { "horizontal" } else { "vertical" };
        for rtl in [false, true] {
            for lanes in [4, 2, 3, 4] {
                app.update(cx, |s, _, cx| {
                    *s = Scene {
                        dark,
                        horizontal,
                        lanes,
                        rtl,
                        ..Default::default()
                    };
                    cx.notify();
                })
                .unwrap();
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        let (rgba, _, _, width, height, _, _) = w.inspect_frame(cx);
                        let frame = image::RgbaImage::from_vec(width, height, rgba).unwrap();
                        let (a, b) = if horizontal { (816, 752) } else { (752, 816) };
                        let dir = if rtl { "rtl" } else { "ltr" };
                        image::imageops::crop_imm(&frame, 0, 0, a, b)
                            .to_image()
                            .save(format!("{axis}-{lanes}-{dir}-{mode}.png"))
                            .unwrap();
                        for i in [0, 14] {
                            let along = (i / lanes) as f32 * 52. + 22.;
                            let across = (i % lanes) as f32 * 96. + 44.;
                            let (x, y) = if horizontal {
                                (along, across)
                            } else {
                                (across, along)
                            };
                            click(if rtl { a as f32 / 2. - x } else { x }, y, w, cx);
                        }
                    })
                    .unwrap()
                })
                .unwrap();
                grid_hits.push(app.update(cx, |s, _, _| s.hits.take()).unwrap());
            }
        }
        for grid in [false, true] {
            let fields = app
                .update(cx, |s, w, cx| {
                    let fields =
                        ["Name", "City"].map(|name| cx.new(|cx| GlassTextField::new(name, w, cx)));
                    *s = Scene {
                        dark,
                        horizontal,
                        lanes: if grid { 4 } else { 1 },
                        fields: Some(fields.clone()),
                        ..Default::default()
                    };
                    cx.notify();
                    fields
                })
                .unwrap();
            let mut states = vec![];
            for step in [
                "initial",
                "focus-first",
                "type-first",
                "tab",
                "type-second",
                "backtab",
            ] {
                app.update(cx, |s, w, cx| {
                    match step {
                        "focus-first" => w.focus(&fields[0].focus_handle(cx)),
                        "type-first" => {
                            fields[0].update(cx, |f, cx| f.replace_text_in_range(None, "a", w, cx));
                            if grid {
                                s.lanes = 2;
                                s.readers[horizontal as usize].scroll_to(12, Nearest);
                            }
                        }
                        "tab" => w.focus_next(),
                        "type-second" => {
                            fields[1].update(cx, |f, cx| f.replace_text_in_range(None, "b", w, cx))
                        }
                        "backtab" => w.focus_prev(),
                        _ => (),
                    }
                    cx.notify();
                })
                .unwrap();
                let controls = cx
                    .update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.inspect_frame(cx);
                            let tree = w.inspect_component_tree().unwrap();
                            let mut nodes = tree["nodes"]
                                .as_array()
                                .unwrap()
                                .iter()
                                .filter(|n| n["tracksFocus"] == true);
                            fields
                                .iter()
                                .map(|field| {
                                    let node = nodes.next().unwrap();
                                    let focus = field.focus_handle(cx).is_focused(w);
                                    let text = field.read(cx).text();
                                    json!({"bounds": node["boundsPt"], "focus":focus,"value":text})
                                })
                                .collect::<Vec<_>>()
                        })
                        .unwrap()
                    })
                    .unwrap();
                states.push(json!({"step":step,"controls":controls}));
            }
            if !grid {
                let axis_index = horizontal as usize;
                let marker = app
                    .update(cx, |s, _, cx| {
                        s.readers[axis_index].scroll_to_animated(5, Center, cx);
                        cx.notify();
                        s.offsets.clone()
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(38))
                    .await;
                let before = cx
                    .update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.refresh();
                            w.draw(cx).clear();
                            let before = marker.get()[axis_index];
                            left_arrow(w, cx);
                            before
                        })
                        .unwrap()
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(100))
                    .await;
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_advance(cx);
                        w.refresh();
                        w.draw(cx).clear();
                    })
                    .unwrap()
                })
                .unwrap();
                key_stops.push([before, marker.get()[axis_index]]);
                early.push(before_first_draw(app, horizontal, cx).await);
            }
            edits.push(json!({"axis":axis,"grid":grid,"states":states}));
        }
    }
    println!(
        "{}",
        json!({"settings":settings,"hits":hits,"gridHits":grid_hits,"edits":edits,"motion":motion,"interruptions":interruptions,"keys":key_stops,"pinned":pinned,"beforeDraw":early})
    );
    cx.update(|cx| cx.quit()).unwrap();
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    Application::new().run(move |cx| {
        unsafe extern "C" {
            fn glassloom_edge_appearance(dark: bool);
        }
        unsafe {
            glassloom_edge_appearance(dark);
        }
        Window::enable_inspection_tree();
        let app = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                        None,
                        size(px(408.), px(408.)),
                        cx,
                    ))),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|_| Scene {
                        dark,
                        lanes: 1,
                        ..Default::default()
                    })
                },
            )
            .unwrap();
        cx.spawn(async move |cx| run(app, dark, cx).await).detach();
    });
}
