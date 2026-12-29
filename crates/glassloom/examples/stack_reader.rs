//! Space steps through variable tracks, pinned anchors and grid reflow.
//! --focus-study horizontal-grid opens two editable cells. Typing narrows the grid.
use glassloom::{
    GlassButton, GlassControlPresentation as Profile, GlassLayoutDirection, GlassSafeAreaBar,
    GlassScrollAnchor::*, GlassScrollEdgeStyle, GlassScrollReader, GlassScrollView, GlassTextField,
    GlassTrackSizes,
};
use gpui::{
    App, Application, Bounds, Context, Entity, FocusHandle, KeyDownEvent, Render, Window,
    WindowBounds, WindowOptions, canvas, div, prelude::*, px, rgb, size,
};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};

include!("stack_reader/scene.rs");

const LEFT: f32 = 40.;
const TOP: f32 = 34.;
const COUNT: usize = 36;
struct Study {
    focus: FocusHandle,
    pose: usize,
    scene: Entity<Scene>,
}

impl Study {
    fn advance(&mut self, cx: &mut Context<Self>) {
        let i = self.pose;
        self.pose = (i + 1) % (2 * COUNT);
        let next = self.pose;
        self.scene.update(cx, |s, cx| {
            let motion = s.trace.take().map(|(_, samples)| samples.take());
            println!(
                "{}",
                serde_json::json!({"pose":i,"hits":s.hits.take(),"offsets":s.offsets.get(),"motion":motion})
            );
            let slot = next % COUNT;
            if slot == 0 || (7..=23).contains(&slot) {
                *s = Scene {
                    origin: [LEFT, TOP],
                    dark: next >= COUNT,
                    lanes: 1,
                    ..Default::default()
                };
            }
            if (7..23).contains(&slot) {
                let grid = slot - 7;
                s.horizontal = grid >= 8;
                s.rtl = grid % 8 >= 4;
                s.lanes = [4, 2, 3, 4][grid % 4];
            } else {
                s.pinned = (23..35).contains(&slot);
                s.rtl = s.pinned && slot >= 29;
                if slot == 1 || slot == 35 {
                    s.trace = Some((std::time::Instant::now(), Trace::default()));
                }
                for reader in &s.readers {
                    match slot {
                        1 | 35 => reader.scroll_to_animated(5, Center, cx),
                        2 => reader.scroll_to(15, End),
                        3 => reader.scroll_to(10, Start),
                        4 => reader.scroll_to(8, Nearest),
                        5 => (), // Unresolved item key retains the current viewport.
                        23..=34 => {
                            let (index, anchor) = [
                                (0, Start),
                                (5, Center),
                                (15, End),
                                (10, Start),
                                (8, Nearest),
                                (0, Nearest),
                            ][(slot - 23) % 6];
                            reader.scroll_to(index, anchor);
                        }
                        _ => reader.scroll_to(0, Start),
                    }
                }
            }
            cx.notify();
        });
    }
}
impl Render for Study {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        div()
            .relative()
            .size_full()
            .track_focus(&self.focus)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(
                |study, e: &KeyDownEvent, _, cx| match e.keystroke.key.as_str() {
                    "space" if study.scene.read(cx).fields.is_none() => study.advance(cx),
                    "f3" => {
                        let s = study.scene.read(cx);
                        for reader in &s.readers {
                            reader.stop();
                        }
                        println!("{}", serde_json::json!({"stop":s.offsets.get()}));
                    }
                    "f2" => {
                        let next = match Profile::current(cx) {
                            Profile::Touch => Profile::Desktop,
                            Profile::Desktop => Profile::Touch,
                        };
                        next.apply(cx);
                    }
                    _ => {}
                },
            ))
            .child(
                div()
                    .absolute()
                    .left(px(LEFT))
                    .top(px(TOP))
                    .size(px(408.))
                    .child(self.scene.clone()),
            )
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(480.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Glassloom variable tracks");
                let focus = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                w.focus(&focus, cx);
                #[cfg(not(gpui_accesskit))]
                w.focus(&focus);
                let case = std::env::args().nth(2).unwrap_or_default();
                let grid = case.ends_with("-grid");
                let horizontal = case.starts_with("horizontal");
                let fields = std::env::args().any(|s| s == "--focus-study").then(|| {
                    ["Name", "City"].map(|name| cx.new(|cx| GlassTextField::new(name, w, cx)))
                });
                let scene = cx.new(|cx: &mut Context<Scene>| {
                    if grid && let Some(fields) = &fields {
                        cx.observe(&fields[0], move |s, field, cx| {
                            if s.lanes == 4 && !field.read(cx).text().is_empty() {
                                s.lanes = 2;
                                s.readers[horizontal as usize].scroll_to(12, Nearest);
                                cx.notify();
                            }
                        })
                        .detach();
                    }
                    Scene {
                        origin: [LEFT, TOP],
                        lanes: if grid { 4 } else { 1 },
                        horizontal,
                        fields,
                        ..Default::default()
                    }
                });
                cx.new(|_| Study {
                    focus,
                    pose: 0,
                    scene,
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
