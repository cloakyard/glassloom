//! Exercise the two adjacent splitters through the platform contact mapper.
//! Each canvas reports a pane's leading edge after GPUI has laid it out.
use super::Stream;
use glassloom::{
    GlassLayoutDirection, GlassNavigationColumn as Column, GlassNavigationSplitView, gpui::*,
};
use serde_json::json;
use std::{cell::Cell, rc::Rc};

struct Page {
    width: i32,
    widths: [i32; 2],
    rtl: bool,
    painted: Rc<Cell<[Option<i32>; 3]>>,
    commits: Vec<(&'static str, i32)>,
}

impl Render for Page {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let rtl = self.rtl;
        self.painted.set([None; 3]);
        let pane = |index: usize| {
            let painted = self.painted.clone();
            canvas(
                |_, _, _| (),
                move |bounds, (), _, _| {
                    let mut edges = painted.get();
                    let x = if rtl { bounds.right() } else { bounds.left() };
                    edges[index] = Some(f32::from(x).round() as i32);
                    painted.set(edges);
                },
            )
            .size_full()
        };
        let owner = cx.weak_entity();
        let view = GlassNavigationSplitView::new(pane(0), pane(2))
            .content(pane(1))
            .adaptive(px(self.width as f32), Column::Detail)
            .sidebar_width(px(self.widths[0] as f32))
            .content_width(px(self.widths[1] as f32))
            .layout_direction(if rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            })
            .resizable("chapters", move |column, value, _, cx| {
                let (index, name) = match column {
                    Column::Sidebar => (0, "sidebar"),
                    Column::Content => (1, "content"),
                    Column::Detail => unreachable!(),
                };
                owner
                    .update(cx, |page, cx| {
                        let width = f32::from(value).round() as i32;
                        page.widths[index] = width;
                        page.commits.push((name, width));
                        cx.notify();
                    })
                    .unwrap();
            });
        div().w(px(self.width as f32)).h(px(240.)).child(view)
    }
}

enum Action {
    Start(f64, f64),
    Lift,
    Cancel,
    SecondContact,
    Resize(i32),
    Mirror,
    Reset,
    Finish,
}

use Action::*;

// Edges are measured from the left of the window even in RTL. A missing
// pane must not have painted. Include the expected cumulative callback count.
type Step = (&'static str, [Option<i32>; 3], usize, Action);

const fn wide(content: i32, detail: i32) -> [Option<i32>; 3] {
    [Some(0), Some(content), Some(detail)]
}

const fn mirrored(content: i32, detail: i32) -> [Option<i32>; 3] {
    [Some(720), Some(content), Some(detail)]
}

const PAIR: [Option<i32>; 3] = [None, Some(0), Some(240)];
const STEPS: &[Step] = &[
    // Both starts are inside the extended touch grips, outside the mouse strips.
    ("initial", wide(180, 420), 0, Start(198., 222.)),
    ("sidebar preview", wide(204, 444), 0, Lift),
    ("sidebar committed", wide(204, 444), 1, Start(426., 458.)),
    ("content preview", wide(204, 476), 1, SecondContact),
    (
        "second contact cancelled",
        wide(204, 444),
        1,
        Start(444., 476.),
    ),
    ("retry", wide(204, 476), 1, Lift),
    ("content committed", wide(204, 476), 2, Start(204., 248.)),
    ("sidebar in motion", wide(248, 480), 2, Resize(480)),
    ("collapsed to pair", PAIR, 2, Lift),
    ("stale release", PAIR, 2, Start(240., 192.)),
    ("pair preview", [None, Some(0), Some(192)], 2, Resize(320)),
    ("compact detail", [None, None, Some(0)], 2, Resize(720)),
    ("restored before lift", wide(204, 476), 2, Lift),
    ("remounted release", wide(204, 476), 2, Mirror),
    ("mirrored", mirrored(516, 244), 2, Start(244., 284.)),
    ("mirrored content preview", mirrored(516, 284), 2, Cancel),
    (
        "mirrored rollback",
        mirrored(516, 244),
        2,
        Start(516., 492.),
    ),
    ("before host reset", mirrored(492, 240), 2, Reset),
    ("host reset", mirrored(540, 300), 2, Lift),
    (
        "release after reset",
        mirrored(540, 300),
        2,
        Start(300., 268.),
    ),
    ("fresh mirrored edit", mirrored(540, 268), 2, Lift),
    ("finished", mirrored(540, 268), 3, Finish),
];

struct Replay {
    page: Entity<Page>,
    contacts: Stream,
    trace: Vec<serde_json::Value>,
}

impl Replay {
    fn advance(mut self, w: &mut Window, cx: &mut App) {
        let (label, expected, count, action) = &STEPS[self.trace.len()];
        let page = self.page.read(cx);
        let actual = page.painted.get();
        assert_eq!(actual, *expected, "{label}");
        assert_eq!(page.commits.len(), *count, "{label}");
        self.trace.push(json!([label, actual, page.commits.len()]));
        let c = &mut self.contacts;
        let mut send = |delivery: Option<(u32, TouchEvent)>| {
            let (surface, event) = delivery.unwrap();
            assert_eq!(surface, 1);
            w.dispatch_event(PlatformInput::Touch(event), cx);
        };
        match action {
            Start(x, end) => {
                send(c.down(1, 1, *x, 120.));
                send(c.motion(1, *end, 120.));
            }
            Lift => send(c.up(1)),
            Cancel => send(c.cancel()),
            SecondContact => {
                send(c.down(2, 1, 60., 120.));
                assert!(c.up(1).is_none() && c.up(2).is_none());
            }
            Resize(_) | Mirror | Reset => self.page.update(cx, |page, cx| {
                match action {
                    Resize(width) => page.width = *width,
                    Mirror => page.rtl = true,
                    Reset => page.widths = [180, 240],
                    _ => unreachable!(),
                }
                cx.notify();
            }),
            Finish => {
                let commits = &self.page.read(cx).commits;
                assert_eq!(
                    commits,
                    &[("sidebar", 204), ("content", 272), ("content", 272)]
                );
                println!(
                    "{}",
                    json!({"scale": w.scale_factor(), "fields": ["action", "leadingEdges", "commits"],
                    "samples":self.trace, "commits":commits})
                );
                cx.quit();
                return;
            }
        }
        w.refresh();
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx)));
    }
}

pub fn open(cx: &mut App) {
    cx.open_window(WindowOptions::default(), |w, cx| {
        let page = cx.new(|_| Page {
            width: 720,
            widths: [180, 240],
            rtl: false,
            painted: Default::default(),
            commits: Vec::new(),
        });
        let replay = Replay {
            page: page.clone(),
            contacts: Stream::new(w),
            trace: Vec::new(),
        };
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| replay.advance(w, cx)));
        page
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}
