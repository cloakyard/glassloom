//! The playback study followed by mouse and keyboard input on the same controls.
#[path = "../../../../crates/glassloom/examples/touch_targets/scene.rs"]
mod scene;

use super::Stream;
use glassloom::gpui::*;
use scene::Playback;
use serde_json::{Value, json};
use std::time::{Duration, Instant};

struct Replay {
    view: Entity<Playback>,
    contacts: Stream,
    sequence: Vec<Value>,
    trace: Vec<Value>,
}

impl Replay {
    fn hold(self, until: Instant, w: &mut Window, cx: &mut App) {
        if Instant::now() >= until {
            self.advance(w, cx);
        } else {
            w.refresh();
            w.on_next_frame(move |w, cx| self.hold(until, w, cx));
        }
    }

    fn wait_for_scale(self, until: Instant, w: &mut Window) {
        assert!(Instant::now() < until, "missing Wayland scale transition");
        w.refresh();
        if w.scale_factor() == 2. {
            // Let the rescaled layout paint before delivering the lift.
            w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx)));
        } else {
            w.on_next_frame(move |w, _| self.wait_for_scale(until, w));
        }
    }

    fn advance(mut self, w: &mut Window, cx: &mut App) {
        let step = self.trace.len();
        let expected = if step < self.sequence.len() {
            if let Some((surface, event)) = self.contacts.sample(&self.sequence, step) {
                assert_eq!(surface, 1);
                w.dispatch_event(PlatformInput::Touch(event), cx);
            }
            Value::Array(self.sequence[step].as_array().unwrap()[1..].to_vec())
        } else {
            let clicks = [
                (36., 68.),
                (296., 112.),
                (296., 156.),
                (332., 200.),
                (110., 86.),
            ];
            let index = step - self.sequence.len();
            let count = self.sequence.last().unwrap()[5].as_u64().unwrap();
            if let Some(&(x, y)) = clicks.get(index) {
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
                w.dispatch_event(
                    PlatformInput::MouseUp(MouseUpEvent {
                        position,
                        button: MouseButton::Left,
                        click_count: 1,
                        ..Default::default()
                    }),
                    cx,
                );
                if index + 1 == clicks.len() {
                    json!(["On", false, 0, 1, count + 1])
                } else {
                    json!(["Mixed", false, 0, 1, count])
                }
            } else if index == clicks.len() {
                // Start keyboard traversal from outside the controls even
                // when the platform has focused the last click.
                w.blur(cx);
                w.focus_next(cx);
                assert!(w.focused(cx).is_some(), "missing first tab stop");
                json!(["On", false, 0, 1, count + 1])
            } else if index == clicks.len() + 1 {
                w.dispatch_event(
                    PlatformInput::KeyDown(KeyDownEvent {
                        keystroke: Keystroke::parse("space").unwrap(),
                        is_held: false,
                        prefer_character_input: false,
                    }),
                    cx,
                );
                json!(["Off", false, 0, 1, count + 2])
            } else {
                println!(
                    "{}",
                    json!({"scale":w.scale_factor(),"frames":step,
                    "shared_samples":self.sequence.len(),
                    "fields":["normalize","autoplay","quality","repeats","callbacks"],
                    "changes": self.trace.iter().enumerate()
                    .filter(|(i,state)| *i == 0 || self.trace[*i-1] != **state)
                    .map(|(i,state)| json!([i,state])).collect::<Vec<_>>() })
                );
                cx.quit();
                return;
            }
        };
        let s = self.view.read(cx);
        let actual = json!([
            format!("{:?}", s.normalize),
            s.autoplay,
            s.quality,
            s.repeats,
            s.changes
        ]);
        assert_eq!(
            actual,
            expected,
            "step {step}: {:?}",
            self.sequence.get(step)
        );
        self.trace.push(actual);
        if step == 1
            && let Some(socket) = std::env::var_os("GLASS_TARGET_RESCALE")
        {
            assert_eq!(self.sequence[step][0][0], "down");
            assert_eq!(w.scale_factor(), 1.);
            let status = std::process::Command::new("swaymsg")
                .arg("-s")
                .arg(socket)
                .args(["-q", "output", "*", "scale", "2"])
                .status()
                .unwrap();
            assert!(status.success());
            return self.wait_for_scale(Instant::now() + Duration::from_secs(5), w);
        }
        w.refresh();
        if self
            .sequence
            .get(step + 1)
            .is_some_and(|s| s[0][0] == "hold")
        {
            return self.hold(Instant::now() + Duration::from_millis(650), w, cx);
        }
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx)));
    }
}

pub fn open(cx: &mut App, steps: &str) {
    let sequence = serde_json::from_str(steps).unwrap();
    cx.open_window(WindowOptions::default(), |w, cx| {
        let view = cx.new(|_| Playback::new(false));
        let replay = Replay {
            view: view.clone(),
            contacts: Stream::new(w),
            sequence,
            trace: Vec::new(),
        };
        super::start(w, move |w, _| {
            w.on_next_frame(move |w, cx| replay.advance(w, cx))
        });
        view
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}
