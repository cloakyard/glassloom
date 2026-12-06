//! Keep both presentations in the host. Only the visible one owns controls.
use gpui_liquidglass::{
    GlassButton, GlassButtonSize, GlassSheet, SheetAction,
    gpui::{Context, FocusHandle, KeyDownEvent, Render, Window, div, prelude::*, px, rgb},
};

pub struct NestedSheet {
    pub opener: FocusHandle,
    pub places: FocusHandle,
    pub layers: FocusHandle,
    pub route: FocusHandle,
    recovery: bool,
    pub parent: Option<GlassSheet>,
    pub child: Option<GlassSheet>,
    pub removed: bool,
    pub opens: i32,
    pub reviews: i32,
    pub applied: i32,
    pub declined: i32,
    pub cancelled: i32,
    pub visits: [i32; 3],
}

impl NestedSheet {
    pub fn new(cx: &mut Context<Self>) -> Self {
        Self {
            opener: cx.focus_handle(),
            places: cx.focus_handle(),
            layers: cx.focus_handle(),
            route: cx.focus_handle(),
            recovery: std::env::var("GLASS_SHEET_RECOVERY").as_deref() == Ok("1"),
            parent: None,
            child: None,
            removed: false,
            opens: 0,
            reviews: 0,
            applied: 0,
            declined: 0,
            cancelled: 0,
            visits: [0; 3],
        }
    }
}

impl Render for NestedSheet {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let root = div()
            .size_full()
            .relative()
            .bg(rgb(0x388fa3))
            .on_key_down(cx.listener(|v, key: &KeyDownEvent, w, cx| {
                if key.keystroke.modifiers != Default::default() {
                    return;
                }
                match key.keystroke.key.as_str() {
                    "tab" if v.parent.is_none() => {
                        #[cfg(gpui_accesskit)]
                        w.focus_next(cx);
                        #[cfg(not(gpui_accesskit))]
                        w.focus_next();
                    }
                    // Simulate the initiating control disappearing while a sheet is open.
                    "delete" if v.parent.is_some() && v.child.is_none() => {
                        v.removed = true;
                        cx.notify();
                    }
                    _ => return,
                }
                cx.stop_propagation();
                w.prevent_default();
            }));
        #[cfg(gpui_accesskit)]
        let root = {
            use gpui_liquidglass::gpui::Role;
            let mut status = format!(
                "Reset {} / Back {} / Close {} / Places {} / Layers {}",
                self.applied, self.declined, self.cancelled, self.visits[0], self.visits[1]
            );
            if self.recovery {
                status.push_str(&format!(" / Route {}", self.visits[2]));
            }
            root.child(
                div()
                    .id("status")
                    .role(Role::Label)
                    .aria_value(status.clone())
                    .child(status),
            )
        };
        let slot = |center: f32, button: GlassButton| {
            div()
                .absolute()
                .top(px(272.))
                .left(px(center - 55.))
                .w(px(110.))
                .flex()
                .justify_center()
                .child(button.control_size(GlassButtonSize::Regular))
        };
        let neighbor = |index: usize, label: &'static str, focus: &FocusHandle| {
            let view = view.clone();
            GlassButton::new(label, label, move |_, cx| {
                let _ = view.update(cx, |v, cx| {
                    v.visits[index] += 1;
                    cx.notify();
                });
            })
            .track_focus(focus)
            .disabled(self.parent.is_some())
        };
        let [places, opener, layers] = if self.recovery {
            [41., 139., 236.]
        } else {
            [66., 180., 294.]
        };
        let root = root
            .child(slot(places, neighbor(0, "Places", &self.places)))
            .when(!self.removed, |root| {
                let view = view.clone();
                root.child(slot(
                    opener,
                    GlassButton::new("options", "Map options", move |w, cx| {
                        let _ = view.update(cx, |v, cx| {
                            if v.parent.is_none() {
                                v.opens += 1;
                                v.parent =
                                    Some(GlassSheet::present(&v.opener, w, cx).strength(0.5));
                                cx.notify();
                            }
                        });
                    })
                    .track_focus(&self.opener)
                    .presenting_sheet(self.parent.as_ref()),
                ))
            })
            .when(!(self.recovery && self.removed), |root| {
                root.child(slot(layers, neighbor(1, "Layers", &self.layers)))
            })
            .when(self.recovery, |root| {
                root.child(slot(318., neighbor(2, "Route", &self.route)))
            });
        if let Some(child) = &self.child {
            root.child(child.confirmation(
                "Reset map?",
                "This will clear the current zoom.",
                "Reset",
                move |choice, _, cx| {
                    let _ = view.update(cx, |v, cx| {
                        match choice {
                            SheetAction::Confirm => v.applied += 1,
                            SheetAction::Cancel => v.declined += 1,
                        }
                        v.child = None;
                        cx.notify();
                    });
                },
            ))
        } else if let Some(parent) = &self.parent {
            let present = view.clone();
            root.child(parent.review(
                "Reset view?",
                "Restore the original map position.",
                "Review",
                move |child, _, cx| {
                    let _ = present.update(cx, |v, cx| {
                        v.reviews += 1;
                        v.child = Some(child);
                        cx.notify();
                    });
                },
                move |_, cx| {
                    let _ = view.update(cx, |v, cx| {
                        v.cancelled += 1;
                        v.parent = None;
                        cx.notify();
                    });
                },
            ))
        } else {
            root
        }
    }
}
