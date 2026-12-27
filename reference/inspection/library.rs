// Compile the actual example into the disposable inspection binary. All edits
// go through GPUI input. Read the example state only to judge the result.
include!("../library/scene.rs");

use crate::{Frame, millis, read_frame, report, scenes::Input};
use gpui::{AnyWindowHandle, Keystroke};
use serde_json::{Value, json};
use std::time::{Duration, Instant};

fn key(cx: &mut App, window: AnyWindowHandle, key: &str) {
    window
        .update(cx, |_, w, cx| {
            w.dispatch_keystroke(Keystroke::parse(key).unwrap(), cx);
        })
        .unwrap();
}

fn click(cx: &mut App, window: AnyWindowHandle, x: u16, y: u16) {
    window
        .update(cx, |_, w, cx| {
            for input in [Input::Press(x, y), Input::Release(x, y)] {
                input.apply(w, cx, &Default::default(), Duration::ZERO);
            }
        })
        .unwrap();
}

fn observe(w: &Window, cx: &App, panel: bool) -> (&'static str, Value) {
    if panel {
        let view = w.root::<settings::SettingsView>().flatten().unwrap();
        let field = view.read(cx).field.read(cx);
        let focus = if field.focus_handle(cx).is_focused(w) {
            "profile"
        } else {
            "other"
        };
        return (focus, json!({"profile":field.text()}));
    }
    let entity = w.root::<Library>().flatten().unwrap();
    let view = entity.read(cx);
    let search = view.search.read(cx);
    let focus = if search.focus_handle(cx).is_focused(w) {
        "search"
    } else if view.list_focus.is_focused(w) {
        "list"
    } else if view.window_focus.is_focused(w) {
        "window"
    } else {
        "other"
    };
    let hits = view.matches(cx);
    let selected = view
        .list
        .selection
        .filter(|i| hits.contains(i))
        .map(|i| PLACES[i]);
    let prefs = view.settings.prefs.read(cx);
    let rows = hits.iter().map(|&i| PLACES[i]).collect::<Vec<_>>();
    (
        focus,
        json!({
            "query": search.text(), "rows": rows, "selected": selected,
            "profile": prefs.profile, "previews": prefs.previews, "label": settings::SIZES[prefs.label_size]
        }),
    )
}

struct Replay {
    started: Instant,
    frames: Vec<Frame>,
    reopen: bool,
}

impl Replay {
    fn record(
        &mut self,
        cx: &mut App,
        window: AnyWindowHandle,
        stage: &'static str,
        input: &str,
        (query, profile, focus, selected): (&str, &str, &str, Option<&str>),
    ) {
        let panel = window.downcast::<settings::SettingsView>().is_some();
        let (name, size) = if panel {
            ("settings", (440, 218))
        } else {
            ("library", (680, 400))
        };
        let mut frame = window
            .update(cx, |_, w, cx| {
                if matches!(
                    stage,
                    "initial" | "opened" | "reopened" | "returned" | "restored"
                ) {
                    w.inspect_activation(true, cx);
                }
                read_frame(stage, size, w, cx, |w, cx| {
                    let (focused, value) = observe(w, cx, panel);
                    let state = json!({
                        "window": name, "input": input, "value": value, "focused": focused,
                        "viewport": {"width": size.0, "height": size.1},
                        "windows": cx.windows().len(), "checked": 0
                    });
                    (state, Vec::new())
                })
                .0
            })
            .unwrap();

        frame.check(
            "active",
            json!(true),
            frame.state["simulatedActive"].clone(),
        );
        frame.check(
            "windows",
            json!(if panel { 2 } else { 1 }),
            frame.state["windows"].clone(),
        );
        frame.check("focus", json!(focus), frame.state["focused"].clone());
        let actual = frame.state["value"].clone();
        frame.check("profile", json!(profile), actual["profile"].clone());
        if !panel {
            frame.check("query", json!(query), actual["query"].clone());
            frame.check("selected", json!(selected), actual["selected"].clone());
            let rows = match query {
                "" => json!(PLACES),
                "p" | "i" => json!(["Pine"]),
                _ => unreachable!(),
            };
            frame.check("rows", rows, actual["rows"].clone());
            let changed = self.reopen && profile == "atlas";
            frame.check("previews", json!(!changed), actual["previews"].clone());
            frame.check(
                "label",
                json!(if changed { "Large" } else { "Medium" }),
                actual["label"].clone(),
            );
        }
        if let Some(first) = self.frames.first() {
            let mut display = first.settings.clone();
            display["viewport"] = frame.state["viewport"].clone();
            frame.check("settings", display, frame.settings.clone());
        }
        // Read the relevant pixels separately from the model. Ignore the
        // insertion point and any in-flight motion in the toolbar.
        let region = match stage {
            "edited" => Some(("opened", [23, 41, 48, 60], true)),
            "returned" => Some(("filter", [214, 148, 310, 164], true)),
            "guard" => Some(("returned", [0, 100, 189, 200], false)),
            "protected" => Some(("restored", [0, 100, 189, 200], false)),
            "final" => Some(("find", [13, 64, 30, 82], true)),
            _ => None,
        };
        if let Some((anchor, area, expected)) = region {
            let prior = self.frames.iter().find(|f| f.stage == anchor).unwrap();
            frame.check(
                "regionChanged",
                json!(expected),
                json!(frame.changed_in(prior, area)),
            );
        }
        frame.state["atMs"] = json!(millis(self.started));
        self.frames.push(frame);
    }
}

pub(crate) fn run(cx: &mut App, scenario: String, mode: String, started: Instant) {
    open_library(cx, |_| {});
    let library = cx.windows()[0];
    let reopen = scenario == "settings-reopen";
    let fast = scenario == "settings-fast-close";
    let selected = (reopen || fast).then_some("Pine");
    cx.spawn(async move |cx| {
        let mut replay = Replay {
            frames: vec![],
            started,
            reopen,
        };
        cx.update(|cx| {
            replay.record(
                cx,
                library,
                "initial",
                "initial",
                ("", "Home", "search", Some("Lake")),
            );
            key(cx, library, "p");
            replay.record(cx, library, "filter", "p", ("p", "Home", "search", None));
            if selected.is_some() {
                click(cx, library, 40, 140);
                replay.record(
                    cx,
                    library,
                    "select",
                    "click Pine",
                    ("p", "Home", "list", selected),
                );
            }
        })
        .unwrap();

        let mut previous = None;
        for retry in [false, true] {
            if retry && !reopen {
                break;
            }
            cx.update(|cx| {
                if retry {
                    click(cx, library, 320, 182);
                } else {
                    key(cx, library, "cmd-,");
                }
                library
                    .update(cx, |_, w, cx| w.inspect_activation(false, cx))
                    .unwrap();
            })
            .unwrap();
            // The real presenter opens asynchronously on the foreground executor.
            let deadline = Instant::now() + Duration::from_secs(2);
            let panel = loop {
                let panel = cx
                    .update(|cx| {
                        cx.windows()
                            .into_iter()
                            .find(|h| h.downcast::<settings::SettingsView>().is_some())
                    })
                    .unwrap();
                if let Some(panel) = panel {
                    break panel;
                }
                assert!(Instant::now() < deadline, "Settings did not open");
                cx.background_executor()
                    .timer(Duration::from_millis(1))
                    .await;
            };
            cx.update(|cx| {
                let profile = if retry { "atlas" } else { "Home" };
                replay.record(
                    cx,
                    panel,
                    if retry { "reopened" } else { "opened" },
                    if retry {
                        "click Open Settings"
                    } else {
                        "cmd-,"
                    },
                    ("p", profile, "profile", None),
                );
                if let Some(old) = previous {
                    replay.frames.last_mut().unwrap().check(
                        "newPresenter",
                        json!(true),
                        json!(panel.window_id() != old),
                    );
                }
                previous = Some(panel.window_id());
                if !retry {
                    for k in ["cmd-a", "a", "t", "l", "a", "s"] {
                        key(cx, panel, k);
                    }
                    replay.record(
                        cx,
                        panel,
                        "edited",
                        "cmd-a atlas",
                        ("p", "atlas", "profile", None),
                    );
                    if fast {
                        // Deliberately close before GPUI delivers outstanding field observers.
                        key(cx, panel, "cmd-w");
                    }
                    if reopen {
                        click(cx, panel, 143, 80);
                        replay.record(
                            cx,
                            panel,
                            "toggle",
                            "click Show previews",
                            ("p", "atlas", "profile", None),
                        );
                        click(cx, panel, 196, 110);
                        replay.record(
                            cx,
                            panel,
                            "large",
                            "click Large",
                            ("p", "atlas", "profile", None),
                        );
                    }
                }
            })
            .unwrap();
            cx.update(|cx| {
                if !fast {
                    key(cx, panel, "cmd-w");
                }
            })
            .unwrap();
            cx.update(|cx| {
                replay.record(
                    cx,
                    library,
                    if retry { "restored" } else { "returned" },
                    "cmd-w",
                    ("p", "atlas", "window", selected),
                );
                key(cx, library, "z");
                replay.record(
                    cx,
                    library,
                    if retry { "protected" } else { "guard" },
                    "z",
                    ("p", "atlas", "window", selected),
                );
            })
            .unwrap();
        }
        cx.update(|cx| {
            key(cx, library, "cmd-f");
            replay.record(
                cx,
                library,
                "find",
                "cmd-f",
                ("p", "atlas", "search", selected),
            );
            key(cx, library, "i");
            replay.record(
                cx,
                library,
                "final",
                "i",
                ("i", "atlas", "search", selected),
            );
            report(replay.frames, &mode);
            cx.quit();
        })
        .unwrap();
    })
    .detach();
}
