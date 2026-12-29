use glassloom::{
    GlassButton, GlassColor, GlassColorPicker, GlassGeometryReader, GlassLayoutDirection,
    GlassPopover, GlassPopoverEdge, GlassSlider,
    gpui::{
        Context, FocusHandle, FontWeight, KeyDownEvent, Render, Rgba, Window, div, prelude::*, px,
        rgb, size,
    },
};

const START: u32 = 0x227e92;

pub struct Palette {
    root: FocusHandle,
    trigger: FocusHandle,
    done: FocusHandle,
    details: GlassPopover,
    tint: GlassColorPicker,
    preview: Rgba,
    commits: usize,
    resets: usize,
    strength: f32,
    position: char,
    rtl: bool,
    rgb_only: bool,
    pub record: Option<fn(&Self)>,
}

impl Palette {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let root = cx.focus_handle();
        #[cfg(gpui_accesskit)]
        w.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&root);
        let owner = cx.weak_entity();
        let accept = owner.clone();
        let tint = GlassColorPicker::new("Tint", rgb(START), cx)
            .on_change(move |color, _, cx| {
                let _ = owner.update(cx, |s, cx| {
                    s.preview = color;
                    cx.notify();
                });
            })
            .on_commit(move |_, _, cx| {
                let _ = accept.update(cx, |s, cx| {
                    s.commits += 1;
                    cx.notify();
                });
            });
        Self {
            root,
            tint,
            trigger: cx.focus_handle().tab_stop(true),
            done: cx.focus_handle().tab_stop(true),
            details: GlassPopover::new(size(px(264.), px(216.))).label("Tint details"),
            preview: rgb(START),
            commits: 0,
            resets: 0,
            strength: 0.5,
            position: 'b',
            rtl: false,
            rgb_only: false,
            record: None,
        }
    }

    fn panel(&self, cx: &mut Context<Self>) -> impl IntoElement + use<> {
        let owner = cx.weak_entity();
        let strength = GlassSlider::new(
            "strength",
            "Glass strength",
            0.0..=1.0,
            f64::from(self.strength),
            move |n, _, cx| {
                let _ = owner.update(cx, |s, cx| {
                    s.strength = n as f32;
                    cx.notify();
                });
            },
        )
        .step(0.05)
        .strength(self.strength);
        let close = self.details.clone();
        div()
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .justify_between()
            .p(px(14.))
            .child(
                div()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Tint details"),
            )
            .child(
                div()
                    .w(px(208.))
                    .h(px(70.))
                    .rounded(px(9.))
                    .bg(self.preview),
            )
            .child(format!("Glass strength {:.0}%", self.strength * 100.))
            .child(strength)
            .child(
                GlassButton::new("done", "Done", move |w, cx| close.dismiss(w, cx))
                    .track_focus(&self.done)
                    .strength(self.strength),
            )
    }
}

impl Render for Palette {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        use GlassPopoverEdge::*;
        if let Some(record) = self.record {
            record(self);
        }
        let edge = match self.position {
            't' => Top,
            'l' => Leading,
            'r' => Trailing,
            _ => Bottom,
        };
        let details = self
            .details
            .clone()
            .edge(edge)
            .strength(self.strength)
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            });
        let show = details.clone();
        let trigger = self.trigger.clone();
        let done = self.done.clone();
        let button = GlassButton::new("details", "Details", move |w, cx| {
            show.present(&trigger, &done, w, cx)
        })
        .strength(self.strength)
        .track_focus(&self.trigger);
        let tint = self
            .tint
            .clone()
            .edge(Top)
            .strength(self.strength)
            .supports_opacity(!self.rgb_only);
        let owner = cx.weak_entity();
        let reset = GlassButton::new("reset", "Reset", move |w, cx| {
            let _ = owner.update(cx, |s, cx| {
                s.resets += 1;
                s.preview = rgb(START);
                s.tint.set_color(s.preview, w);
                cx.notify();
            });
        })
        .strength(self.strength);
        let position = self.position;
        let color = self.preview;
        let commits = self.commits;
        let resets = self.resets;
        let anchor = details.clone();
        let well = tint.clone();
        let canvas = GlassGeometryReader::new(move |geo| {
            let width = f32::from(geo.frame.size.width);
            let height = f32::from(geo.frame.size.height);
            let (x, y) = match position {
                't' | 'f' => (width / 2., height - 90.),
                'r' => (160., height / 2.),
                'l' => (width - 160., height / 2.),
                'm' => (width / 2. + 90., 90.),
                'c' => (52., 90.),
                _ => (width / 2., 90.),
            };
            let slot = |x: f32, y: f32| {
                div()
                    .absolute()
                    .w(px(88.))
                    .h(px(36.))
                    .left(px(x - 44.))
                    .top(px(y - 18.))
                    .flex()
                    .items_center()
                    .justify_center()
            };
            let preview = div()
                .relative()
                .flex()
                .w(px(280.))
                .h(px(140.))
                .rounded(px(16.))
                .overflow_hidden()
                .child(div().flex_1().h_full().bg(rgb(0xffffff)))
                .child(div().flex_1().h_full().bg(rgb(0x000000)))
                .child(div().absolute().inset_0().bg(color));
            div()
                .relative()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .child(preview)
                .when(position != 'x', |d| {
                    d.child(
                        anchor
                            .anchor(
                                div()
                                    .size_full()
                                    .flex()
                                    .items_center()
                                    .justify_center()
                                    .child(button),
                            )
                            .absolute()
                            .left(px(x - 44.))
                            .top(px(y - 18.))
                            .w(px(88.))
                            .h(px(36.)),
                    )
                })
                .child(slot(100., height - 90.).child(well.button("tint")))
                .child(slot(width - 100., height - 90.).child(reset))
                .child(
                    div()
                        .absolute()
                        .bottom(px(18.))
                        .text_size(px(12.))
                        .child(format!("Saved {commits}   ·   Reset {resets}")),
                )
        });
        div()
            .relative()
            .size_full()
            .track_focus(&self.root)
            .text_size(px(14.))
            .bg(GlassColor::adaptive(0xf2f3f5, 0x202124).resolve(w))
            .text_color(GlassColor::adaptive(0x1f2329, 0xf4f4f6).resolve(w))
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, w, cx| {
                if e.keystroke.modifiers != Default::default() {
                    return;
                }
                // Exercise a host update during an edit without dismissing the panel.
                if s.record.is_some() && e.keystroke.key == "f5" {
                    s.preview = rgb(0x0a5032);
                    s.preview.a = 120. / 255.;
                    s.tint.set_color(s.preview, w);
                    cx.notify();
                    return;
                }
                if s.tint.is_presented() {
                    return;
                }
                match e.keystroke.key.as_str() {
                    "b" | "m" | "t" | "l" | "r" | "c" | "f" | "x" => {
                        s.position = e.keystroke.key.chars().next().unwrap()
                    }
                    "d" => s.rtl = !s.rtl,
                    "a" => s.rgb_only = !s.rgb_only,
                    _ => return,
                }
                cx.notify();
            }))
            .child(canvas)
            .child(details.overlay("details-popover", || self.panel(cx)))
            .child(tint.overlay("tint-popover"))
    }
}
