//! Run the public drawing surfaces in the offscreen Metal recorder.
mod control_replay;
#[path = "paths/scene.rs"]
mod scene;
#[path = "paths/stamps.rs"]
mod stamps;
use glassloom::gpui::{Context, FocusHandle, KeyDownEvent, Render, Window, prelude::*};
use serde_json::json;

struct Paths {
    state: usize,
    root: FocusHandle,
}

impl Render for Paths {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        scene::study(w, self.state)
            .track_focus(&self.root)
            .on_key_down(cx.listener(|s, event: &KeyDownEvent, _, cx| {
                if event.keystroke.key == "c" && !event.is_held {
                    s.state = (s.state + 1) % scene::STATES.len();
                    cx.notify();
                }
            }))
    }
}

fn main() {
    if std::env::args().nth(3).as_deref() == Some("paths") {
        control_replay::replay(
            560.,
            360.,
            |w, cx| {
                let root = cx.focus_handle().tab_stop(false);
                w.focus(&root);
                Paths { state: 0, root }
            },
            |s| json!(scene::STATES[s.state]),
        );
    } else {
        control_replay::replay(
            560.,
            360.,
            |w, cx| stamps::Stamps::new(w, cx, false),
            |s| json!({"index":s.index,"hit":s.hit}),
        );
    }
}
