use std::{
    io::Write,
    path::{Path, PathBuf},
};

use gpui::{
    Bounds, Context, IntoElement, MouseButton, Pixels, Window, canvas, div, fill, point,
    prelude::*, px, rgb, size,
};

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

    fn track_at(&mut self, x: Pixels, cx: &mut Context<Self>) {
        if let Some(bounds) = self.strength_bounds {
            let start = bounds.origin.x + px(7.);
            let travel = (bounds.size.width - px(14.)).max(px(1.));
            let percent = (((x - start) / travel).clamp(0., 1.) * 100.).round() as u8;
            if percent != self.percent {
                self.percent = percent;
                cx.notify();
            }
        }
    }

    pub fn drag_strength(
        &mut self,
        event: &gpui::MouseMoveEvent,
        _: &mut Window,
        cx: &mut Context<Self>,
    ) {
        if self.dragging_strength {
            if event.pressed_button == Some(MouseButton::Left) {
                self.track_at(event.position.x, cx);
            } else {
                self.dragging_strength = false;
                self.save_strength();
            }
        }
    }

    fn finish_drag(&mut self, event: &gpui::MouseUpEvent, _: &mut Window, cx: &mut Context<Self>) {
        if self.dragging_strength {
            self.track_at(event.position.x, cx);
            self.dragging_strength = false;
            self.save_strength();
        }
    }

    pub fn strength_controls(
        &self,
        window: &Window,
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
        for (name, percent) in [("Clear", 0), ("Regular", 50), ("Frosted", 100)] {
            if self.mode == Mode::Native && percent == 100 {
                continue;
            }
            let select = move |view: &mut Probe, cx: &mut Context<Probe>| {
                view.percent = percent;
                view.save_strength();
                cx.notify();
            };
            row = row.child(
                div()
                    .id(name)
                    .tab_stop(true)
                    .focusable()
                    .cursor_pointer()
                    .rounded_full()
                    .px(px(7.))
                    .py(px(2.))
                    .when(percent == selected, |el| {
                        el.bg(rgb(0x194c53)).text_color(rgb(0xffffff))
                    })
                    .on_click(cx.listener(move |view, _, _, cx| select(view, cx)))
                    .on_key_down(cx.listener(move |view, event: &gpui::KeyDownEvent, _, cx| {
                        if matches!(event.keystroke.key.as_str(), "enter" | "space") {
                            select(view, cx);
                            cx.stop_propagation();
                        }
                    }))
                    .child(name),
            );
        }
        if native {
            return row;
        }
        let percent = self.percent;
        let focused = self.strength_focus.is_focused(window);
        let track = canvas(
            |_, _, _| (),
            move |bounds, _, window, _| {
                let start = bounds.origin.x + px(7.);
                let length = (bounds.size.width - px(14.)).max(px(1.));
                let mid = bounds.center().y;
                let offset = length * (f32::from(percent) / 100.);
                for (width, color) in [(length, 0xb8c7c3), (offset, 0x285d63)] {
                    let bar = Bounds::new(point(start, mid - px(2.)), size(width, px(4.)));
                    window.paint_quad(fill(bar, rgb(color)).corner_radii(px(2.)));
                }
                let thumb = Bounds::new(
                    point(start + offset - px(6.), mid - px(6.)),
                    size(px(12.), px(12.)),
                );
                window.paint_quad(fill(thumb, rgb(0x194c53)).corner_radii(px(6.)));
            },
        )
        .size_full();
        row.child(
            div()
                .flex_1()
                .h(px(26.))
                .min_w(px(30.))
                .child(track)
                .on_children_prepainted({
                    let view = cx.entity().downgrade();
                    move |bounds, _, cx| {
                        let _ = view
                            .update(cx, |view, _| view.strength_bounds = bounds.first().copied());
                    }
                })
                .id("glass-strength")
                .track_focus(&self.strength_focus)
                .tab_stop(true)
                .border_1()
                .border_color(rgb(if focused { 0x416ec4 } else { 0xf3f7f2 }))
                .rounded_md()
                .cursor_pointer()
                .on_mouse_down(
                    MouseButton::Left,
                    cx.listener(|view, event: &gpui::MouseDownEvent, window, cx| {
                        window.focus(&view.strength_focus);
                        view.dragging_strength = true;
                        view.track_at(event.position.x, cx);
                    }),
                )
                .on_mouse_up(MouseButton::Left, cx.listener(Self::finish_drag))
                .on_mouse_up_out(MouseButton::Left, cx.listener(Self::finish_drag))
                .on_key_down(cx.listener(|view, event: &gpui::KeyDownEvent, _, cx| {
                    view.percent = match event.keystroke.key.as_str() {
                        "home" => 0,
                        "end" => 100,
                        "left" | "down" => view.percent.saturating_sub(1),
                        "right" | "up" => (view.percent + 1).min(100),
                        "pageup" => (view.percent + 10).min(100),
                        "pagedown" => view.percent.saturating_sub(10),
                        _ => return,
                    };
                    view.save_strength();
                    cx.notify();
                    cx.stop_propagation();
                })),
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
                    + px(7.)
                    + (bounds.size.width - px(14.)) * (f32::from(percent) / 100.);
                crate::mac::strength_pointer(window, phase, point(x, bounds.center().y));
            })
            .unwrap();
        let expected = (percent, phase != 2);
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(2);
        loop {
            let actual = handle
                .read_with(cx, |v, _| (v.percent, v.dragging_strength))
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
