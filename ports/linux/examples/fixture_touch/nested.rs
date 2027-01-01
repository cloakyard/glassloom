//! Measure rendered cells, not requested scroll offsets. The vertical child
//! can travel 88 points, its horizontal sibling 160 and the parent 64.
use super::Stream;
use glassloom::{GlassScrollReader, GlassScrollView, gpui::*};
use serde_json::json;
use std::{
    cell::Cell,
    rc::Rc,
    thread,
    time::{Duration, Instant},
};

#[derive(Clone, Default)]
struct Paint {
    row: Rc<Cell<i32>>,
    column: Rc<Cell<[i32; 2]>>,
    clicks: Rc<Cell<usize>>,
}

impl Paint {
    fn offsets(&self) -> [i32; 3] {
        let [x, y] = self.column.get();
        let page = 176 - y;
        [page, -self.row.get() - page, -x]
    }
}

#[derive(Default)]
struct Page {
    outer: GlassScrollReader,
    rows: GlassScrollReader,
    alternate: GlassScrollReader,
    dismissed: bool,
    columns: GlassScrollReader,
    paint: Paint,
}

impl Render for Page {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let row = self.paint.row.clone();
        let rows = GlassScrollView::vertical("rows", &self.rows, px(176.)).items(
            6,
            size(px(240.), px(44.)),
            move |index, _, _| {
                let row = row.clone();
                canvas(
                    |_, _, _| (),
                    move |bounds, (), _, _| {
                        row.set(f32::from(bounds.top()).round() as i32 - index as i32 * 44);
                    },
                )
                .size_full()
                .bg(rgb(if index % 2 == 0 { 0xdce9fe } else { 0xf3f7fe }))
            },
        );
        // Keep the original reader alive after dismissal, as a tab host
        // would. A replacement can even reuse the same element ID.
        let rows = if self.dismissed {
            let row = self.paint.row.clone();
            canvas(
                |_, _, _| (),
                move |bounds, (), _, _| {
                    row.set(f32::from(bounds.top()).round() as i32);
                },
            )
            .w(px(240.))
            .h(px(176.))
            .flex_none()
            .into_any_element()
        } else {
            rows.into_any_element()
        };
        let column = self.paint.column.clone();
        let columns = GlassScrollView::horizontal("columns", &self.columns, px(240.)).items(
            5,
            size(px(80.), px(88.)),
            move |index, _, _| {
                let column = column.clone();
                canvas(
                    |_, _, _| (),
                    move |bounds, (), _, _| {
                        column.set([
                            f32::from(bounds.left()).round() as i32 - index as i32 * 80,
                            f32::from(bounds.top()).round() as i32,
                        ]);
                    },
                )
                .size_full()
                .bg(rgb(if index % 2 == 0 { 0xf5c2b5 } else { 0xffe5dc }))
            },
        );
        let clicks = self.paint.clicks.clone();
        // This trace checks a hard stop, including the first tap on a
        // blocked fling. Keep the outer page at its logical edge.
        let page = GlassScrollView::vertical("page", &self.outer, px(200.)).scroll_bounce(false);
        page.content(
            px(240.),
            div()
                .id("cells")
                .flex_none()
                .flex()
                .flex_col()
                .child(rows)
                .child(columns)
                .on_click(move |_, _, _| clicks.set(clicks.get() + 1)),
        )
    }
}

struct Replay {
    page: Entity<Page>,
    paint: Paint,
    contacts: Stream,
    step: usize,
    trace: Vec<serde_json::Value>,
}

impl Replay {
    fn advance(mut self, w: &mut Window, cx: &mut App) {
        let c = &mut self.contacts;
        let mut send = |delivery: Option<(u32, TouchEvent)>| {
            let (surface, event) = delivery.expect("missing contact");
            assert_eq!(surface, 1);
            w.dispatch_event(PlatformInput::Touch(event), cx);
        };
        // Each expectation is checked after drawing the preceding input.
        let observed = self.paint.offsets();
        let clicks = self.paint.clicks.get();
        let (label, expected) = match self.step {
            0 => {
                send(c.down(1, 1, 100., 140.));
                ("initial", [0, 0, 0])
            }
            1 => {
                send(c.motion(1, 100., 92.));
                ("down", [0, 0, 0])
            }
            2 => {
                send(c.motion(1, 100., 32.));
                ("child", [0, 48, 0])
            }
            3 => {
                send(c.motion(1, 100., 8.));
                ("child limit", [0, 88, 0])
            }
            4 => {
                send(c.motion(1, 100., 40.));
                ("parent", [24, 88, 0])
            }
            5 => {
                send(c.motion(1, 100., 116.));
                ("reverse", [24, 56, 0])
            }
            6 => {
                send(c.motion(1, 100., 140.));
                ("child start", [24, 0, 0])
            }
            7 => {
                send(c.cancel());
                ("parent start", [0, 0, 0])
            }
            8 => {
                send(c.down(1, 1, 180., 84.));
                send(c.motion(1, 120., 84.));
                send(c.motion(1, 120., 20.));
                send(c.cancel());
                ("cancel", [0, 0, 0])
            }
            9 => {
                send(c.down(1, 1, 200., 188.));
                send(c.motion(1, 152., 188.));
                ("off axis", [0, 0, 0])
            }
            10 => {
                send(c.motion(1, 80., 80.));
                ("horizontal", [0, 0, 48])
            }
            11 => {
                send(c.cancel());
                send(c.down(1, 1, 160., 188.));
                send(c.motion(1, 160., 108.));
                ("axis lock", [0, 0, 120])
            }
            12 => {
                send(c.motion(1, 160., 172.));
                thread::sleep(Duration::from_millis(60));
                send(c.up(1));
                ("perpendicular handoff", [64, 0, 120])
            }
            13 | 14 => {
                let d = if self.step == 13 { -12. } else { 12. };
                w.dispatch_event(
                    PlatformInput::Scroll(ScrollEvent {
                        position: point(px(100.), px(188.)),
                        delta: ScrollDelta::Pixels(point(px(5.), px(d))),
                        ..Default::default()
                    }),
                    cx,
                );
                if d < 0. {
                    ("rested release", [0, 0, 120])
                } else {
                    ("diagonal wheel", [24, 0, 120])
                }
            }
            15 => {
                // Forty points of contact travel cannot reach even the first
                // edge. Momentum must carry the page through both limits.
                send(c.down(1, 1, 100., 80.));
                for y in [60., 40.] {
                    thread::sleep(Duration::from_millis(16));
                    send(c.motion(1, 100., y));
                }
                send(c.up(1));
                ("wheel reverse", [0, 0, 120])
            }
            16 => {
                send(c.down(1, 1, 100., 80.));
                send(c.up(1));
                ("momentum", [64, 88, 120])
            }
            17 => {
                // After a hard stop the page is visibly still. Its first
                // tap must click. Now catch a new fling before the next tick.
                send(c.down(1, 1, 100., 68.));
                for y in [88., 108.] {
                    thread::sleep(Duration::from_millis(16));
                    send(c.motion(1, 100., y));
                }
                send(c.up(1));
                send(c.down(1, 1, 100., 80.));
                send(c.up(1));
                ("edge tap", [64, 88, 120])
            }
            18 => {
                send(c.down(1, 1, 100., 80.));
                send(c.up(1));
                ("catch", [64, 48, 120])
            }
            19 => {
                send(c.down(1, 1, 120., 160.));
                for x in [140., 160.] {
                    thread::sleep(Duration::from_millis(16));
                    send(c.motion(1, x, 160.));
                }
                send(c.up(1));
                w.dispatch_event(
                    PlatformInput::KeyDown(KeyDownEvent {
                        keystroke: Keystroke::parse("escape").unwrap(),
                        is_held: false,
                        prefer_character_input: false,
                    }),
                    cx,
                );
                ("fresh tap", [64, 48, 120])
            }
            20 => {
                // Try another vertical fling into the already blocked parent.
                send(c.down(1, 1, 160., 180.));
                for y in [160., 140.] {
                    thread::sleep(Duration::from_millis(16));
                    send(c.motion(1, 160., y));
                }
                send(c.up(1));
                send(c.down(1, 1, 100., 80.));
                send(c.up(1));
                ("escape", [64, 48, 80])
            }
            21 => {
                // Replace the child between the lift and the first frame
                // of momentum. Neither the saved reader nor its replacement
                // may receive the old fling.
                send(c.down(1, 1, 100., 80.));
                for y in [60., 40.] {
                    thread::sleep(Duration::from_millis(16));
                    send(c.motion(1, 100., y));
                }
                send(c.up(1));
                self.page.update(cx, |page, cx| {
                    std::mem::swap(&mut page.rows, &mut page.alternate);
                    cx.notify();
                });
                ("blocked fling and tap", [64, 48, 80])
            }
            22 => {
                send(c.down(1, 1, 100., 64.));
                self.page.update(cx, |page, cx| {
                    std::mem::swap(&mut page.rows, &mut page.alternate);
                    cx.notify();
                });
                ("replaced during momentum", [64, 0, 80])
            }
            23 => {
                send(c.motion(1, 100., 100.));
                send(c.up(1));
                ("restored before slop", [64, 88, 80])
            }
            24 => {
                send(c.down(1, 1, 100., 60.));
                for y in [80., 100.] {
                    thread::sleep(Duration::from_millis(16));
                    send(c.motion(1, 100., y));
                }
                send(c.up(1));
                self.page.update(cx, |page, cx| {
                    page.dismissed = true;
                    cx.notify();
                });
                ("old contact rejected", [64, 88, 80])
            }
            25 => {
                send(c.down(1, 1, 100., 80.));
                send(c.up(1));
                ("dismissed during momentum", [64, 0, 80])
            }
            26 => {
                send(c.down(1, 1, 100., 80.));
                send(c.motion(1, 100., 112.));
                send(c.cancel());
                ("tap after dismissal", [64, 0, 80])
            }
            27 => ("new parent gesture", [32, 0, 80]),
            _ => unreachable!(),
        };
        assert_eq!(observed, expected, "{label}");
        let expected_clicks = match self.step {
            0..=16 => 0,
            17 | 18 => 1,
            19 | 20 => 2,
            21..=25 => 3,
            _ => 4,
        };
        assert_eq!(clicks, expected_clicks, "{label}");
        self.trace.push(json!([label, observed, clicks]));
        if self.step == 27 {
            println!(
                "{}",
                json!({"scale": w.scale_factor(), "fields":["page_y","child_y","child_x"],
                "samples":self.trace})
            );
            cx.quit();
            return;
        }
        self.step += 1;
        if matches!(self.step, 16 | 22 | 25) {
            self.wait_for_fling(Instant::now() + Duration::from_millis(600), w, cx);
        } else {
            w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx)));
        }
    }

    fn wait_for_fling(self, until: Instant, w: &mut Window, cx: &mut App) {
        if Instant::now() >= until {
            self.advance(w, cx);
        } else {
            w.on_next_frame(move |w, cx| self.wait_for_fling(until, w, cx));
        }
    }
}

pub fn open(cx: &mut App) {
    cx.open_window(WindowOptions::default(), |w, cx| {
        let page = cx.new(|_| Page::default());
        let replay = Replay {
            page: page.clone(),
            paint: page.read(cx).paint.clone(),
            contacts: Stream::new(w),
            step: 0,
            trace: Vec::new(),
        };
        super::start(w, move |w, _| {
            w.on_next_frame(move |w, cx| replay.advance(w, cx))
        });
        page
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}
