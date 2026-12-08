//! Native and portable specimens under the system glass and accessibility settings.
use crate::{Mode, Probe, activation::save, mac};
use gpui::{AsyncApp, WindowHandle};
use std::{
    path::Path,
    time::{Duration, Instant},
};

async fn settle(cx: &mut AsyncApp, millis: u64) {
    cx.background_executor()
        .timer(Duration::from_millis(millis))
        .await;
}

pub async fn capture(handle: WindowHandle<Probe>, cx: &mut AsyncApp, dir: &Path) {
    let study =
        std::env::var("GLASSLOOM_PREFERENCE_STUDY").expect("use scripts/compare-preferences");
    assert!(mac::has_native() && mac::check_contrast(false));
    assert!(matches!(
        study.as_str(),
        "tint" | "grid" | "reduced" | "idle" | "paired"
    ));
    if study == "idle" {
        handle
            .update(cx, |view, _, cx| {
                view.mode = Mode::Glass;
                view.percent = 50;
                cx.notify();
            })
            .unwrap();
        settle(cx, 800).await;
        for (name, reduced) in [("before", false), ("reduced", true), ("restored", false)] {
            let until = Instant::now() + Duration::from_secs(30);
            // Poll the OS only. Do not invalidate the scene to force a preference redraw.
            while mac::slider_preferences().1 != reduced {
                assert!(
                    Instant::now() < until,
                    "timed out waiting for Reduce Transparency"
                );
                settle(cx, 80).await;
            }
            settle(cx, 600).await;
            assert_eq!(
                handle
                    .update(cx, |_, w, _| w.reduced_transparency())
                    .unwrap(),
                reduced
            );
            save(handle, cx, &dir.join(format!("{name}.png")), true).await;
        }
        return;
    }
    let reduced = study == "reduced";
    for theme in ["light", "dark"] {
        let output = dir.join(theme);
        std::fs::create_dir_all(&output).unwrap();
        handle
            .update(cx, |_, w, _| {
                mac::set_capture_appearance(w, theme == "dark")
            })
            .unwrap();
        settle(cx, 400).await;
        for scene in ["chart", "steps"] {
            if study == "paired" {
                // Exercise the public app-local switch without changing the desktop.
                let mut cases = vec![("bare", 0), ("unpaired", 0), ("live", 0)];
                cases.extend((0..=100).step_by(5).map(|p| ("opaque", p)));
                cases.push(("restored", 0));
                for (label, percent) in cases {
                    handle
                        .update(cx, |view, w, cx| {
                            assert!(!w.reduced_transparency());
                            view.mode = if label == "bare" {
                                Mode::Bare
                            } else {
                                Mode::Glass
                            };
                            view.paired_opaque = (label != "unpaired").then_some(label == "opaque");
                            view.percent = percent;
                            view.neutral = scene == "steps";
                            cx.notify();
                        })
                        .unwrap();
                    settle(cx, 180).await;
                    save(
                        handle,
                        cx,
                        &output.join(format!("{scene}-{label}-{percent:03}.png")),
                        true,
                    )
                    .await;
                }
                continue;
            }
            let mut cases = vec![(Mode::Bare, 0)];
            if study != "grid" {
                cases.extend([0, 50, 100].map(|p| (Mode::SwiftUI, p)));
            }
            if study == "grid" {
                cases.extend((0..=100).step_by(5).map(|p| (Mode::Glass, p)));
            } else if reduced {
                cases.extend([0, 50, 100].map(|p| (Mode::Glass, p)));
            }
            for (mode, percent) in cases {
                let label = match mode {
                    Mode::Bare => "bare",
                    Mode::Glass => "gpui",
                    Mode::SwiftUI => "swiftui",
                    _ => unreachable!(),
                };
                handle
                    .update(cx, |view, w, cx| {
                        assert_eq!(w.reduced_transparency(), reduced);
                        view.mode = mode;
                        view.percent = percent;
                        view.neutral = scene == "steps";
                        cx.notify();
                    })
                    .unwrap();
                settle(cx, if mode == Mode::SwiftUI { 450 } else { 180 }).await;
                save(
                    handle,
                    cx,
                    &output.join(format!("{scene}-{label}-{percent:03}.png")),
                    true,
                )
                .await;
            }
        }
        println!("Captured {theme} {study}");
    }
}
