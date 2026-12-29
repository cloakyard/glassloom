//! Toolbar placement and More actions shared with the hidden Metal replay.
use glassloom::{
    GlassButton, GlassControlGroup, GlassLayoutDirection, GlassToolbar, GlassToolbarAction,
    GlassToolbarSpacer::{Fixed, Flexible},
    gpui::{Context, FocusHandle, KeyDownEvent, Window, div, prelude::*, px, rgb},
};
use std::{cell::RefCell, rc::Rc};

pub struct Scene {
    host: Option<Host>,
    dark: bool,
    pub mode: String,
    rtl: bool,
    pub width: f32,
    pub pin: FocusHandle,
    pub save: FocusHandle,
    pub more: FocusHandle,
    pub custom: bool,
    pub calls: Rc<RefCell<Vec<&'static str>>>,
}

// The guest uses real keyboard, pointer and accessibility input. F5
// changes the toolbar pane while the top-level window stays stationary.
struct Host {
    root: FocusHandle,
    widths: std::vec::IntoIter<f32>,
}

impl Scene {
    pub fn new(mode: String, dark: bool, rtl: bool, cx: &mut Context<Self>) -> Self {
        Self {
            mode,
            dark,
            rtl,
            width: 640.,
            host: None,
            custom: true,
            pin: cx.focus_handle(),
            save: cx.focus_handle(),
            more: cx.focus_handle(),
            calls: Rc::default(),
        }
    }

    pub fn guest(args: &[String], w: &mut Window, cx: &mut Context<Self>) -> Self {
        let [mode, direction, sizes] = args else {
            panic!("--overflow-study native|fixed|flex|custom|inline ltr|rtl widths");
        };
        let widths = sizes
            .split(',')
            .map(|s| {
                let width: f32 = s.parse().expect("expected a toolbar width");
                assert!((1.0..=640.).contains(&width));
                width
            })
            .collect::<Vec<_>>()
            .into_iter();
        let mut scene = Self::new(mode.clone(), false, direction == "rtl", cx);
        let root = cx.focus_handle().tab_stop(false);
        #[cfg(gpui_accesskit)]
        w.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&root);
        scene.host = Some(Host { root, widths });
        scene
    }

    fn command(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        let handle = match event.keystroke.key.as_str() {
            "f2" => Some(&self.pin),
            "f3" => Some(&self.save),
            "f4" => Some(&self.more),
            "f5" => {
                let Some(width) = self.host.as_mut().and_then(|h| h.widths.next()) else {
                    return;
                };
                self.width = width;
                None
            }
            "f6" => {
                self.custom = false;
                None
            }
            _ => return,
        };
        if let Some(handle) = handle {
            #[cfg(gpui_accesskit)]
            w.focus(handle, cx);
            #[cfg(not(gpui_accesskit))]
            w.focus(handle);
        }
        cx.stop_propagation();
        cx.notify();
    }

    fn group(&self, id: &'static str, labels: &[&'static str]) -> GlassControlGroup {
        let mut group = GlassControlGroup::new(id);
        for &label in labels {
            let calls = self.calls.clone();
            let trace = self.host.is_some();
            // A uniform painted marker makes the center measurable across glyphs.
            let marker = div()
                .size(px(10.))
                .bg(rgb(if self.dark { 0xffffff } else { 0x101010 }));
            let action = GlassToolbarAction::new(label, label, marker, move |_, _| {
                calls.borrow_mut().push(label);
                if trace {
                    println!("toolbar action {label}");
                }
            })
            .disabled(label == "Copy");
            group = group.action(match label {
                "Pin" => action.track_focus(&self.pin),
                "Save" => action.track_focus(&self.save),
                _ => action,
            });
        }
        group
    }
}

impl Render for Scene {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let direction = if self.rtl {
            GlassLayoutDirection::RightToLeft
        } else {
            GlassLayoutDirection::LeftToRight
        };
        let host = div().size_full().when_some(self.host.as_ref(), |el, host| {
            println!("toolbar pane {}", self.width);
            el.track_focus(&host.root)
                .capture_key_down(cx.listener(Self::command))
                .on_key_down(GlassButton::handle_tab)
        });
        if self.mode == "inline" || self.mode == "inline-touch" {
            // The very same actions can render inline as labels or as toolbar icons.
            let mut group = GlassControlGroup::new("actions").layout_direction(direction);
            for label in ["Save", "Edit", "Send"] {
                let trace = self.host.is_some();
                let calls = self.calls.clone();
                let action = GlassToolbarAction::new(label, label, label, move |_, _| {
                    calls.borrow_mut().push(label);
                    if trace {
                        println!("toolbar action {label}");
                    }
                })
                .disabled(label == "Edit" && self.custom);
                group = group.action(if label == "Save" {
                    action.track_focus(&self.save)
                } else {
                    action
                });
            }
            return host
                .bg(rgb(if self.dark { 0x202020 } else { 0xf6f6f6 }))
                .p(px(24.))
                .child(
                    div()
                        .flex()
                        .when(self.rtl, |el| el.justify_end())
                        .w(px(self.width))
                        .child(group.inline_labels()),
                )
                .into_any_element();
        }
        let bar = match self.mode.as_str() {
            "native" => GlassToolbar::titled("tools", "Places")
                .trailing()
                .group(self.group("nav", &["Previous", "Next"]))
                .spacer(Flexible)
                .group(self.group("organize", &["Pin", "Copy", "Share"]))
                .spacer(Fixed(px(16.)))
                .group(self.group("create", &["Add"])),
            "custom" | "touch" => {
                let bar = GlassToolbar::adaptive("tools", div(), px(120.))
                    .trailing()
                    .group(self.group("write", &["Save"]));
                if self.custom {
                    bar.overflow_group(self.group("trip", &["Duplicate trip"]))
                        .overflow_group(
                            self.group("items", &["Pin", "Copy", "Share"])
                                .overflow_label("Organize"),
                        )
                } else {
                    bar
                }
            }
            "flex" => GlassToolbar::adaptive("tools", div(), px(80.))
                .group(self.group("nav", &["Previous"]))
                .spacer(Flexible)
                .group(self.group("center", &["Pin"]).priority(-1))
                .spacer(Flexible)
                .group(self.group("end", &["Next"])),
            "fixed" => GlassToolbar::adaptive("tools", div(), px(80.))
                .group(self.group("nav", &["Previous"]).priority(-1))
                .spacer(Fixed(px(10.5)))
                .group(self.group("center", &["Pin", "Copy", "Share"])),
            _ => unreachable!(),
        }
        .layout_direction(direction)
        .track_overflow_focus(&self.more);
        host.when(self.mode == "flex", |el| el.pt(px(228.)))
            .bg(rgb(if self.dark { 0x222226 } else { 0xffffff }))
            .child(div().w(px(self.width)).child(bar))
            .into_any_element()
    }
}
