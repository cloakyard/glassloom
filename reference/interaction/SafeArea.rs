//! Hidden desktop replay of reference/interaction/SafeArea.swift.
//! Use scripts/compare-safe-area.py to compare the measured frames with SwiftUI.
use glassloom::{
    GlassButton, GlassLayoutDirection, GlassSafeAreaBar, GlassScrollAnchor, GlassScrollEdgeStyle,
    GlassScrollReader, GlassScrollView,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, KeyUpEvent, Keystroke,
        MouseButton, MouseDownEvent, MouseUpEvent, PlatformInput, Render, ScrollDelta,
        ScrollWheelEvent, Window, WindowBounds, WindowOptions, canvas, div, point, prelude::*, px,
        rgb, size,
    },
};
use serde_json::json;
use std::{cell::RefCell, collections::BTreeMap, rc::Rc};

type Frames = Rc<RefCell<BTreeMap<String, [f32; 2]>>>;

struct Strip {
    reader: GlassScrollReader,
    rtl: bool,
    eager: bool,
    step: &'static str,
    frames: Frames,
    hits: Rc<RefCell<Vec<&'static str>>>,
    focus: [FocusHandle; 2],
}

fn mark(frames: &Frames, name: String) -> impl IntoElement {
    let frames = frames.clone();
    canvas(
        move |r, _, _| {
            frames
                .borrow_mut()
                .insert(name.clone(), [r.left().into(), r.size.width.into()]);
        },
        |_, _, _, _| (),
    )
    .size_full()
}

impl Render for Strip {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let leading = if matches!(
            self.step,
            "wide" | "expanded" | "moved" | "center" | "end" | "grow"
        ) {
            76.
        } else {
            44.
        };
        let trailing = if matches!(
            self.step,
            "wide" | "expanded" | "end" | "collapsed" | "grow"
        ) {
            68.
        } else {
            44.
        };
        let style = match self.step {
            "soft" | "return" => GlassScrollEdgeStyle::Soft,
            "hard" => GlassScrollEdgeStyle::Hard,
            _ => GlassScrollEdgeStyle::Hidden,
        };
        let bar = |name: &'static str, width, i: usize| {
            let hits = self.hits.clone();
            let action = GlassButton::new(name, name, move |_, _| hits.borrow_mut().push(name))
                .track_focus(&self.focus[i])
                .on_shared_surface(size(px(width), px(96.)));
            GlassSafeAreaBar::new(
                px(width),
                div()
                    .relative()
                    .when(style == GlassScrollEdgeStyle::Hidden, |d| {
                        d.bg(rgb(0x6b6b6b))
                    })
                    .size_full()
                    .child(
                        div()
                            .absolute()
                            .inset_0()
                            .child(mark(&self.frames, name.into())),
                    )
                    .child(action),
            )
            .edge_style(style)
        };
        let view = GlassScrollView::horizontal("samples", &self.reader, px(320.))
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            })
            .start_bar(bar("Start", leading, 0))
            .end_bar(bar("End", trailing, 1));
        let frames = self.frames.clone();
        let row = move |i: usize| {
            let color = (24 + 9 * i) << 16 | 120 << 8 | (220 - 8 * i);
            div()
                .flex_none()
                .w(px(48.))
                .h(px(96.))
                .bg(rgb(color as u32))
                .child(mark(&frames, i.to_string()))
        };
        if self.eager {
            let stack = div()
                .flex()
                .flex_none()
                .when_else(self.rtl, |d| d.flex_row_reverse(), |d| d.flex_row())
                .children((0..24).map(row));
            view.content(px(96.), stack).into_any_element()
        } else {
            view.items(24, size(px(48.), px(96.)), move |i, _, _| row(i))
                .into_any_element()
        }
    }
}

fn actions(
    frames: &BTreeMap<String, [f32; 2]>,
    focus: &[FocusHandle; 2],
    w: &mut Window,
    cx: &mut App,
) {
    for name in ["End", "Start"] {
        let [x, width] = frames[name];
        let position = point(px(x + width / 2.), px(48.));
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
    GlassButton::focus_for_navigation(&focus[0], w, cx);
    for (i, handle) in focus.iter().enumerate() {
        if i == 1 {
            w.focus_next();
        }
        w.draw(cx).clear();
        assert!(handle.is_focused(w), "lost keyboard focus {i}");
        let keystroke = Keystroke::parse("space").unwrap();
        w.dispatch_event(
            PlatformInput::KeyDown(KeyDownEvent {
                keystroke: keystroke.clone(),
                is_held: false,
            }),
            cx,
        );
        w.dispatch_event(PlatformInput::KeyUp(KeyUpEvent { keystroke }), cx);
        w.draw(cx).clear();
    }
}

// Eager contents own their rows and have no jump API. Scroll at the four
// anchor changes and leave the position untouched on inset-only changes.
fn wheel(step: &str, rtl: bool, w: &mut Window, cx: &mut App) {
    let delta = match step {
        "middle" => 292.,
        "center" if rtl => -16.,
        "center" => 16.,
        "end" | "last" => 2000.,
        "restored" => -2000.,
        _ => return,
    };
    w.dispatch_event(
        PlatformInput::ScrollWheel(ScrollWheelEvent {
            position: point(px(16.), px(48.)),
            delta: ScrollDelta::Pixels(point(px(if rtl { delta } else { -delta }), px(0.))),
            ..Default::default()
        }),
        cx,
    );
}

impl Strip {
    fn advance(&mut self, step: &'static str, rtl: bool, eager: bool) {
        if step == "first" {
            self.reader = GlassScrollReader::new();
        }
        self.frames.borrow_mut().clear();
        self.hits.borrow_mut().clear();
        self.rtl = rtl;
        self.eager = eager;
        self.step = step;
        if !eager {
            use GlassScrollAnchor::*;
            match step {
                "middle" | "center" => self.reader.scroll_to(8, Center),
                "end" | "last" => self.reader.scroll_to(23, End),
                "restored" => self.reader.scroll_to(0, Start),
                _ => (),
            }
        }
    }
}

const STEPS: [&str; 16] = [
    "first",
    "wide",
    "normal",
    "middle",
    "bare",
    "soft",
    "hard",
    "return",
    "expanded",
    "moved",
    "center",
    "end",
    "collapsed",
    "last",
    "grow",
    "restored",
];

async fn replay(app: gpui::WindowHandle<Strip>, cx: &mut gpui::AsyncApp) {
    let mut result = vec![];
    for rtl in [false, true] {
        for eager in [false, true] {
            for step in STEPS {
                app.update(cx, |strip, _, cx| {
                    strip.advance(step, rtl, eager);
                    cx.notify();
                })
                .unwrap();
                let name = format!(
                    "{}-{}-{step}.png",
                    if rtl { "rtl" } else { "ltr" },
                    if eager { "content" } else { "items" }
                );
                let settings=cx.update(|cx| cx.update_window(app.into(),|_,w,cx| {
                    w.inspect_activation(true,cx);
                    w.draw(cx).clear();
                    if eager { wheel(step,rtl,w,cx); }
                    let (rgba,device,_,width,height,_,_)=w.inspect_frame(cx);
                    image::save_buffer(&name,&rgba,width,height,image::ColorType::Rgba8).unwrap();
                    json!({"adapter":device,"scale":w.scale_factor(),"appearance":format!("{:?}",w.appearance()),
                        "reduceTransparency":w.reduced_transparency(),"increaseContrast":w.inspect_contrast()})
                }).unwrap()).unwrap();
                let (frames, focus) = app
                    .update(cx, |strip, _, _| {
                        (strip.frames.borrow().clone(), strip.focus.clone())
                    })
                    .unwrap();
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| actions(&frames, &focus, w, cx))
                        .unwrap()
                })
                .unwrap();
                app.update(cx,|strip,_,_|{
                    result.push(json!({"rtl":rtl,"eager":eager,"step":step,"frames":frames,"hits":strip.hits.borrow().clone(),"settings":settings}));
                }).unwrap();
            }
        }
    }
    println!("{}", serde_json::to_string(&result).unwrap());
    cx.update(|cx| cx.quit()).unwrap();
}

fn main() {
    Application::new().run(|cx| {
        let app = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                        None,
                        size(px(320.), px(96.)),
                        cx,
                    ))),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|cx| Strip {
                        reader: GlassScrollReader::new(),
                        rtl: false,
                        eager: false,
                        step: "first",
                        frames: Default::default(),
                        hits: Default::default(),
                        focus: [cx.focus_handle(), cx.focus_handle()],
                    })
                },
            )
            .unwrap();
        cx.spawn(async move |cx| replay(app, cx).await).detach();
    });
}
