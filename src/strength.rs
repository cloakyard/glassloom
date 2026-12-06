use std::{
    io::Write,
    path::{Path, PathBuf},
};

#[cfg(target_os = "macos")]
use gpui::point;
use gpui::{Context, IntoElement, Window, div, prelude::*, px, rgb};

use crate::{Mode, Probe};

pub fn preference_path() -> Option<PathBuf> {
    Some(
        dirs::config_dir()?
            .join("gpui-liquidglass")
            .join("probe-strength"),
    )
}

pub fn load(path: &Path) -> Option<u8> {
    std::fs::read_to_string(path)
        .ok()?
        .trim()
        .parse::<u8>()
        .ok()
        .filter(|p| *p <= 100)
}

fn save(path: &Path, percent: u8) -> std::io::Result<()> {
    let dir = path.parent().expect("probe preference has a parent");
    std::fs::create_dir_all(dir)?;
    let mut file = tempfile::NamedTempFile::new_in(dir)?;
    writeln!(file, "{percent}")?;
    file.persist(path)?;
    Ok(())
}

impl Probe {
    pub fn reference_percent(&self) -> u8 {
        if self.percent < 25 {
            0
        } else if self.mode == Mode::SwiftUI && self.percent >= 75 {
            100
        } else {
            50
        }
    }

    fn save_strength(&self) {
        if let Some(path) = &self.preference_path
            && let Err(error) = save(path, self.percent)
        {
            eprintln!("Could not save glass strength: {error}");
        }
    }

    pub fn strength_controls(
        &self,
        _window: &Window,
        cx: &Context<Self>,
    ) -> impl IntoElement + use<> {
        let native = matches!(self.mode, Mode::Native | Mode::SwiftUI);
        let selected = if native {
            self.reference_percent()
        } else {
            self.percent
        };
        let mut row = div()
            .flex()
            .items_center()
            .gap(px(6.))
            .px(px(18.))
            .h(px(32.))
            .w_full()
            .text_size(px(12.))
            .child(if native {
                "Reference"
            } else {
                "Glass strength"
            });
        let options = ["Clear", "Regular", "Frosted"];
        let count = if self.mode == Mode::Native { 2 } else { 3 };
        let view = cx.weak_entity();
        row = row.child(gpui_liquidglass::GlassSegmentedPicker::new(
            "glass-presets",
            "Glass material",
            options[..count].iter().copied(),
            match selected {
                0 => 0,
                50 => 1,
                100 => 2,
                _ => usize::MAX,
            },
            move |index, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.percent = (index * 50) as u8;
                    view.save_strength();
                    cx.notify();
                });
            },
        ));
        if native {
            return row;
        }
        let percent = self.percent;
        let view = cx.weak_entity();
        let editing = view.clone();
        let geometry = view.clone();
        #[cfg(target_os = "macos")]
        let (reduce_motion, reduce_transparency) = crate::mac::slider_preferences();
        #[cfg(not(target_os = "macos"))]
        let (reduce_motion, reduce_transparency) = (false, false);
        let slider = gpui_liquidglass::GlassSlider::new(
            "glass-strength",
            "Glass strength",
            0.0..=100.0,
            f64::from(percent),
            move |value, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.percent = value as u8;
                    if !view.slider_editing {
                        view.save_strength();
                    }
                    cx.notify();
                });
            },
        )
        .step(1.)
        .track_focus(&self.strength_focus)
        .opaque(reduce_transparency)
        .reduce_motion(reduce_motion)
        .accent(rgb(if self.slider_comparison {
            0x007aff
        } else {
            0x285d63
        }))
        .track_color(rgb(if self.slider_comparison {
            0x328093
        } else {
            0xb8c7c3
        }))
        .on_editing_change(move |active, _, cx| {
            let _ = editing.update(cx, |view, cx| {
                view.slider_editing = active;
                if !active {
                    view.save_strength();
                }
                cx.notify();
            });
        });
        row.child(
            div()
                .flex_1()
                .min_w(px(32.))
                .h(px(26.))
                .when(self.slider_comparison, |el| el.bg(rgb(0x388fa3)))
                .child(slider)
                .on_children_prepainted(move |bounds, _, cx| {
                    let _ = geometry
                        .update(cx, |view, _| view.strength_bounds = bounds.first().copied());
                }),
        )
        .child(div().w(px(38.)).child(format!("{percent}%")))
    }
}

/// Capture the preview through its keyboard input path, including the stops between presets.
#[cfg(target_os = "macos")]
pub fn adjust_for_capture(handle: gpui::WindowHandle<Probe>, cx: &mut gpui::AsyncApp, percent: u8) {
    use gpui::{AnyWindowHandle, Keystroke};
    let (focus, before) = handle
        .read_with(cx, |v, _| (v.strength_focus.clone(), v.percent))
        .unwrap();
    AnyWindowHandle::from(handle)
        .update(cx, |_, window, app| {
            window.focus(&focus);
            if percent == 0 || percent == 100 {
                let key = if percent == 0 { "home" } else { "end" };
                window.dispatch_keystroke(Keystroke::parse(key).unwrap(), app);
            } else {
                let key =
                    Keystroke::parse(if percent > before { "right" } else { "left" }).unwrap();
                for _ in 0..percent.abs_diff(before) {
                    window.dispatch_keystroke(key.clone(), app);
                }
            }
        })
        .unwrap();
    assert_eq!(
        handle.read_with(cx, |v, _| v.percent).unwrap(),
        percent,
        "keyboard strength"
    );
}

#[cfg(target_os = "macos")]
pub async fn check_drag_for_capture(handle: gpui::WindowHandle<Probe>, cx: &mut gpui::AsyncApp) {
    // Check an in-between value while the mouse is still held, then release.
    for (phase, percent) in [(0, 100), (1, 37), (2, 37)] {
        handle
            .update(cx, |view, window, _| {
                let bounds = view.strength_bounds.expect("strength track geometry");
                let x = bounds.left()
                    + px(15.)
                    + (bounds.size.width - px(30.)) * (f32::from(percent) / 100.);
                crate::mac::strength_pointer(window, phase, point(x, bounds.center().y));
            })
            .unwrap();
        let expected = (percent, phase != 2);
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(2);
        loop {
            let actual = handle
                .read_with(cx, |v, _| (v.percent, v.slider_editing))
                .unwrap();
            if actual == expected {
                break;
            }
            assert!(
                std::time::Instant::now() < deadline,
                "pointer phase {phase}: expected {expected:?}, observed {actual:?}"
            );
            cx.background_executor()
                .timer(std::time::Duration::from_millis(20))
                .await;
        }
    }
    println!("Pointer drag updated glass to 37% before release");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn preference_round_trip_and_invalid_input() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("probe").join("strength");
        assert_eq!(load(&path), None);
        save(&path, 37).unwrap();
        assert_eq!(load(&path), Some(37));
        save(&path, 100).unwrap();
        assert_eq!(load(&path), Some(100));
        for invalid in ["", "-10", "101", "nan"] {
            std::fs::write(&path, invalid).unwrap();
            assert_eq!(load(&path), None);
        }
    }
}

/// Drive the same host and thumb used in the probe, including a pause before pointer up.
#[cfg(target_os = "macos")]
pub async fn capture_slider(
    handle: gpui::WindowHandle<Probe>,
    cx: &mut gpui::AsyncApp,
    dir: &Path,
) {
    use std::time::Duration;
    let delay = |ms| Duration::from_millis(ms);
    cx.background_executor().timer(delay(600)).await;
    adjust_for_capture(handle, cx, 25);
    for (name, phase, percent, wait) in [
        ("rest", None, 25, 180),
        ("held", Some(0), 25, 180),
        ("mid", Some(1), 50, 20),
        ("dragged", Some(1), 75, 180),
        ("released", Some(2), 75, 550),
    ] {
        let (center, top) = handle
            .update(cx, |view, window, _| {
                let bounds = view.strength_bounds.unwrap();
                let x = bounds.left()
                    + px(15.)
                    + (bounds.size.width - px(30.)) * (percent as f32 / 100.);
                if let Some(phase) = phase {
                    crate::mac::strength_pointer(window, phase, point(x, bounds.center().y));
                }
                (
                    f32::from(x),
                    f32::from(window.viewport_size().height - bounds.center().y),
                )
            })
            .unwrap();
        cx.background_executor().timer(delay(wait)).await;
        assert_eq!(
            handle
                .read_with(cx, |v, _| (v.percent, v.slider_editing))
                .unwrap(),
            (percent, matches!(phase, Some(0 | 1)))
        );
        let path = dir.join(format!("slider-{name}.png"));
        let captured = handle
            .update(cx, |_, window, _| crate::mac::capture(window, &path))
            .unwrap();
        assert!(captured.await.unwrap());
        std::fs::write(
            dir.join(format!("{name}.center")),
            format!("{center} {top}\n"),
        )
        .unwrap();
    }
    // A fresh gesture reverses direction, crosses both track endpoints,
    // then stops on Escape. A late move and release must stay inert.
    let mut observed = String::from("event,percent,editing\n");
    for (name, phase, target, expected, editing) in [
        ("press", 0, 75, 75, true),
        ("reverse", 1, 30, 30, true),
        ("past-right", 1, 115, 100, true),
        ("past-left", 1, -15, 0, true),
        ("return", 1, 37, 37, true),
        ("escape", 3, 37, 37, false),
        ("late-move", 1, 80, 37, false),
        ("late-up", 2, 90, 37, false),
    ] {
        if phase == 3 {
            gpui::AnyWindowHandle::from(handle)
                .update(cx, |_, w, app| {
                    w.dispatch_keystroke(gpui::Keystroke::parse("escape").unwrap(), app);
                })
                .unwrap();
        } else {
            handle
                .update(cx, |view, window, _| {
                    let b = view.strength_bounds.unwrap();
                    let x = b.left() + px(15.) + (b.size.width - px(30.)) * (target as f32 / 100.);
                    crate::mac::strength_pointer(window, phase, point(x, b.center().y));
                })
                .unwrap();
        }
        cx.background_executor().timer(delay(100)).await;
        let (value, active) = handle
            .read_with(cx, |v, _| (v.percent, v.slider_editing))
            .unwrap();
        assert_eq!((value, active), (expected, editing), "{name}");
        observed.push_str(&format!("{name},{value},{active}\n"));
    }
    std::fs::write(dir.join("interruption.csv"), observed).unwrap();
}
