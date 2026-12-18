use glassloom::{
    GlassButton, GlassForm, GlassFormSection, GlassLabeledContent, GlassMaterialSurface,
    GlassMaterialThickness, GlassScrollReader, GlassSegmentedPicker, GlassSlider, GlassStepper,
    GlassSwitch, GlassWindow,
    gpui::{
        App, Bounds, Context, FocusHandle, FontWeight, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Preferences {
    root: FocusHandle,
    controls: [FocusHandle; 4],
    reader: GlassScrollReader,
    scroll: bool,
    short: bool,
    compact: bool,
    mirrored: bool,
    large: bool,
    material: bool,
    markers: bool,
    previews: bool,
    previews_locked: bool,
    alerts_locked: bool,
    sound_locked: bool,
    drop_unavailable: bool,
    repeats: f64,
    tone: usize,
    volume: f64,
}

impl Preferences {
    fn key(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        if event.is_held || event.keystroke.modifiers != Default::default() {
            return;
        }
        match event.keystroke.key.as_str() {
            "s" => self.scroll = !self.scroll,
            "d" => self.drop_unavailable = !self.drop_unavailable,
            "a" => self.sound_locked = !self.sound_locked,
            "v" => self.previews_locked = !self.previews_locked,
            "b" => self.alerts_locked = !self.alerts_locked,
            "h" if self.scroll => self.short = !self.short,
            "n" => self.compact = !self.compact,
            "r" => self.mirrored = !self.mirrored,
            "l" => self.large = !self.large,
            "m" => self.material = !self.material,
            "g" => {
                // Keep the window's shortcuts reachable after removing a focused row.
                #[cfg(gpui_accesskit)]
                w.focus(&self.root, cx);
                #[cfg(not(gpui_accesskit))]
                w.focus(&self.root);
                self.markers = !self.markers;
            }
            key => {
                let target = match key {
                    "1" if !self.previews_locked && !self.alerts_locked => &self.controls[0],
                    "2" if !self.alerts_locked => &self.controls[1],
                    "3" if !self.sound_locked => &self.controls[2],
                    "4" => &self.controls[3],
                    _ => return,
                };
                if self.markers {
                    return;
                }
                #[cfg(gpui_accesskit)]
                w.focus(target, cx);
                #[cfg(not(gpui_accesskit))]
                w.focus(target);
            }
        }
        cx.notify();
    }

    fn update<T>(
        cx: &Context<Self>,
        edit: fn(&mut Self, T),
    ) -> impl Fn(T, &mut Window, &mut App) + use<T> {
        let owner = cx.weak_entity();
        move |value, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                edit(view, value);
                cx.notify();
            });
        }
    }

    fn sections(&self, cx: &mut Context<Self>) -> [GlassFormSection; 2] {
        let previews = GlassSwitch::new(
            "previews",
            "Show notification previews on the lock screen",
            self.previews,
            Self::update(cx, |view, value| view.previews = value),
        )
        .disabled(self.previews_locked || self.alerts_locked)
        .track_focus(&self.controls[0]);
        let repeats = GlassStepper::new(
            "repeats",
            "Repeat alerts",
            0.0..=5.0,
            self.repeats,
            Self::update(cx, |view, value| view.repeats = value),
        )
        .disabled(self.alerts_locked)
        .track_focus(&self.controls[1]);
        let tone = GlassSegmentedPicker::new(
            "tone",
            "Notification sound",
            ["Bell", "Drop", "Ping"],
            self.tone,
            Self::update(cx, |view, value| view.tone = value),
        )
        .disabled_option(1, self.drop_unavailable)
        .disabled(self.sound_locked)
        .track_focus(&self.controls[2]);
        let volume = GlassSlider::new(
            "volume",
            "Alert volume",
            0.0..=1.0,
            self.volume,
            Self::update(cx, |view, value| view.volume = value),
        )
        .step(0.1)
        .ticks(true)
        .track_focus(&self.controls[3]);
        let note = match self.repeats as usize {
            0 => "Alerts play once.".to_owned(),
            1 => "Unread alerts repeat once.".to_owned(),
            n => format!("Unread alerts repeat {n} times."),
        };
        [
            GlassFormSection::new("Notifications")
                .inline(previews.labeled())
                .inline(repeats.labeled())
                .footer(note),
            GlassFormSection::new("Sound")
                .row(tone.labeled())
                .stacked(volume.labeled())
                .footer(format!("Volume {:.0}%", self.volume * 100.)),
        ]
    }
}

// Fixed-size markers let the recorder compare edge insets independently of fonts.
fn markers() -> [GlassFormSection; 2] {
    let tile = |color, width, height| div().flex_none().w(px(width)).h(px(height)).bg(rgb(color));
    let row = |width, height, value| {
        GlassLabeledContent::new(tile(0xff4040, width, height), tile(0x2673ff, value, 24.))
    };
    [
        GlassFormSection::new("Notifications")
            .rows([row(72., 12., 54.), row(186., 16., 96.)])
            .footer("Unread alerts repeat once."),
        GlassFormSection::new("Sound").row(row(92., 14., 120.)),
    ]
}

impl Render for Preferences {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        use glassloom::gpui::WindowAppearance::{Dark, VibrantDark};
        let dark = matches!(w.appearance(), Dark | VibrantDark);
        let [alerts, sound] = if self.markers {
            markers()
        } else {
            self.sections(cx)
        };
        let mut form = GlassForm::grouped().section(alerts).section(sound);
        if self.material {
            form = form.material(GlassMaterialSurface::new(
                GlassMaterialThickness::Thin,
                px(11.),
            ));
        }
        if self.mirrored {
            form = form.mirrored();
        }
        let width = px(if self.compact { 274. } else { 500. }).min(w.viewport_size().width);
        // Resize a single mounted pane. Replacing its subtree would give
        // a focused control a new accessibility identity on every toggle.
        let height = if !self.scroll {
            px(472.)
        } else if self.short {
            px(108.)
        } else {
            px(192.)
        };
        let content = form.scrollable("settings", &self.reader, size(width, height));
        let (font, line) = if self.large { (17., 21.) } else { (13., 16.) };
        div()
            .relative()
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .bg(rgb(if dark { 0x1c1d21 } else { 0xf2f4f5 }))
            .text_color(rgb(if dark { 0xf6f6f7 } else { 0x20262e }))
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(Self::key))
            .child(
                div()
                    .flex()
                    .flex_col()
                    .w(width)
                    .max_w_full()
                    .pt(px(20.))
                    .gap(px(16.))
                    .child(
                        div()
                            .w_full()
                            .when(self.mirrored, |d| d.text_right())
                            .text_size(px(22.))
                            .line_height(px(28.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .child("Preferences"),
                    )
                    .child(
                        div()
                            .w_full()
                            .text_size(px(font))
                            .line_height(px(line))
                            .child(content),
                    )
                    .when(self.scroll, |d| d.child(
                        div().w_full().flex().flex_col().gap(px(4.))
                            .text_size(px(12.)).line_height(px(16.))
                            .when(self.mirrored, |d| d.text_right())
                            .child("1–4   Focus a setting")
                            .child("H   Change pane height"),
                    )),
            )
            .child(
                div()
                    .absolute()
                    .bottom(px(0.))
                    .pb(px(12.))
                    .text_size(px(11.))
                    .text_color(rgb(if dark { 0xc2c5ca } else { 0x485460 }))
                    .child(if self.drop_unavailable || self.sound_locked || self.previews_locked || self.alerts_locked {
                        "D   Drop     A   Sound     V   Previews     B   Both alerts"
                    } else {
                        "S   Scroll      N   Width      R   Mirror      L   Text size      M   Material"
                    }),
            )
    }
}
pub fn install(cx: &mut App, configure: fn(&Window)) {
    let extent = size(px(640.), px(536.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(size(px(360.), extent.height)),
            app_id: Some("com.cloakyard.glassloom.Preferences".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Preferences");
            cx.new(|cx| {
                let focus = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                w.focus(&focus, cx);
                #[cfg(not(gpui_accesskit))]
                w.focus(&focus);
                Preferences {
                    root: focus,
                    controls: std::array::from_fn(|_| cx.focus_handle().tab_stop(true)),
                    reader: GlassScrollReader::new(),
                    scroll: false,
                    short: false,
                    compact: false,
                    mirrored: false,
                    large: false,
                    material: false,
                    markers: false,
                    previews: true,
                    previews_locked: false,
                    alerts_locked: false,
                    sound_locked: false,
                    drop_unavailable: false,
                    repeats: 1.,
                    tone: 0,
                    volume: 0.5,
                }
            })
        },
    )
    .show(cx);
    cx.activate(true);
}
