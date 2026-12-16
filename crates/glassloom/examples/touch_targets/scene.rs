//! Keep the same layout as input switches between touch, pointer and keyboard.
use glassloom::{
    CheckState, GlassButton, GlassCheckbox, GlassSegmentedPicker, GlassStepper, GlassSwitch,
    gpui::*,
};

pub struct Playback {
    pub normalize: CheckState,
    pub autoplay: bool,
    pub quality: usize,
    pub repeats: u8,
    pub changes: usize,
    study: bool,
}

impl Playback {
    pub fn new(study: bool) -> Self {
        Self {
            normalize: CheckState::Mixed,
            autoplay: false,
            quality: 0,
            repeats: 1,
            changes: 0,
            study,
        }
    }

    fn changed(&mut self, name: &str, cx: &mut Context<Self>) {
        self.changes += 1;
        if self.study {
            println!(
                "playback {name} {:?} {} {} {}",
                self.normalize, self.autoplay, self.quality, self.repeats
            );
        }
        cx.notify();
    }
}

impl Render for Playback {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let row = || {
            div()
                .flex_none()
                .flex()
                .items_center()
                .justify_between()
                .w(px(340.))
        };
        let target = |width| size(px(width), px(44.));
        let view = cx.weak_entity();
        let normalize = GlassCheckbox::new(
            "normalize",
            "Normalize audio",
            self.normalize,
            move |value, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.normalize = value.into();
                    s.changed("normalize", cx);
                });
            },
        )
        .in_touch_target(target(170.));
        let lossless = GlassCheckbox::new("lossless", "Lossless", false, |_, _, _| {})
            .disabled(true)
            .in_touch_target(target(170.));
        let view = cx.weak_entity();
        let autoplay = GlassSwitch::new(
            "autoplay",
            "Autoplay",
            self.autoplay,
            move |value, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.autoplay = value;
                    s.changed("autoplay", cx);
                });
            },
        )
        .in_touch_target(target(80.));
        let view = cx.weak_entity();
        let quality = GlassSegmentedPicker::new(
            "quality",
            "Quality",
            ["Low", "Auto", "High"],
            self.quality,
            move |index, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.quality = index;
                    s.changed("quality", cx);
                });
            },
        )
        .disabled_option(1, true)
        .touch_targets(target(80.));
        let view = cx.weak_entity();
        let repeats = GlassStepper::new(
            "repeat",
            "Repeats",
            0.0..=3.,
            self.repeats as f64,
            move |value, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.repeats = value as u8;
                    s.changed("repeat", cx);
                });
            },
        )
        .in_touch_target(size(px(44.), px(88.)));
        let view = cx.weak_entity();
        let reset = GlassButton::new("reset", "Reset", move |_, cx| {
            let _ = view.update(cx, |s, cx| {
                s.normalize = CheckState::Mixed;
                s.autoplay = false;
                s.quality = 0;
                s.repeats = 1;
                s.changed("reset", cx);
            });
        })
        .in_touch_target(target(120.));

        div()
            .size_full()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x192739))
            .text_size(px(14.))
            .flex()
            .flex_col()
            .pl(px(16.))
            .child(
                div()
                    .flex_none()
                    .h(px(56.))
                    .flex()
                    .items_center()
                    .pl(px(16.))
                    .text_size(px(21.))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Playback"),
            )
            .child(
                div()
                    .flex_none()
                    .flex()
                    .flex_col()
                    .w(px(372.))
                    .px(px(16.))
                    .py(px(8.))
                    .rounded(px(14.))
                    .bg(rgb(0xffffff))
                    .child(row().child(normalize).child(lossless))
                    .child(row().child("Autoplay").child(autoplay))
                    .child(row().child("Quality").child(quality))
                    .child(
                        row().child("Repeats").child(
                            div()
                                .flex()
                                .items_center()
                                .gap(px(8.))
                                .child(self.repeats.to_string())
                                .child(repeats),
                        ),
                    ),
            )
            .child(
                div()
                    .w(px(372.))
                    .px(px(16.))
                    .flex()
                    .items_center()
                    .justify_between()
                    .child(
                        div()
                            .text_size(px(12.))
                            .text_color(rgb(0x526071))
                            .child("Changes apply to all tracks"),
                    )
                    .child(reset),
            )
    }
}
