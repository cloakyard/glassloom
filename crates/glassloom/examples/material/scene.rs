use glassloom::{
    GlassMaterialSurface, GlassMaterialThickness, GlassParameter, GlassProfiles, GlassWindow,
    gpui::{
        App, Bounds, Context, FocusHandle, FontWeight, KeyDownEvent, Render, Window,
        WindowAppearance, WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};

pub struct Chart {
    focus: FocusHandle,
    shifted: bool,
    bare: bool,
    pub dark: bool,
    follow_system: bool,
    opaque: bool,
    contrast: bool,
    protect_text: bool,
    trace: bool,
}

impl Chart {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let focus = cx.focus_handle();
        #[cfg(gpui_accesskit)]
        w.focus(&focus, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&focus);
        Self {
            focus,
            shifted: false,
            bare: false,
            dark: false,
            follow_system: false,
            opaque: false,
            contrast: false,
            protect_text: false,
            trace: std::env::var_os("GLASS_TRACE_FIXTURE").is_some(),
        }
    }

    pub fn snapshot(&self) -> serde_json::Value {
        let mut state = serde_json::json!({"shifted": self.shifted, "bare": self.bare, "dark": self.dark,
            "opaque": self.opaque, "contrast": self.contrast});
        if self.follow_system {
            state["followSystem"] = true.into();
        }
        if self.protect_text {
            state["protectText"] = true.into();
        }
        state
    }

    fn input(&mut self, e: &KeyDownEvent, _: &mut Window, cx: &mut Context<Self>) {
        if e.is_held || e.keystroke.modifiers != Default::default() {
            return;
        }
        match e.keystroke.key.as_str() {
            "s" => self.shifted = !self.shifted,
            "h" => self.contrast = !self.contrast,
            "g" => self.protect_text = !self.protect_text,
            "b" => self.bare = !self.bare,
            "a" => self.follow_system = !self.follow_system,
            "d" => {
                self.follow_system = false;
                self.dark = !self.dark;
            }
            "o" => self.opaque = !self.opaque,
            "r" => GlassProfiles::default().apply(cx),
            key => {
                let (parameter, value) = match key {
                    "p" => (
                        GlassParameter::MaterialBrightness,
                        if self.dark { 24. } else { -24. },
                    ),
                    "c" => (GlassParameter::MaterialSaturation, 0.),
                    "t" => (GlassParameter::MaterialTintScale, 0.5),
                    "u" => (GlassParameter::MaterialBlurScale, 0.),
                    _ => return,
                };
                let mut profiles = *GlassProfiles::current(cx);
                let profile = if self.dark {
                    &mut profiles.dark
                } else {
                    &mut profiles.light
                };
                profile.set(parameter, value).unwrap();
                profiles.apply(cx);
            }
        }
        cx.notify();
    }
}

impl Render for Chart {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        // Keep the displayed profile available for the calibration keys.
        // The surface itself reads the live window when the override is off.
        if self.follow_system {
            self.dark = matches!(
                w.appearance(),
                WindowAppearance::Dark | WindowAppearance::VibrantDark
            );
        }
        if self.trace {
            println!("material state {}", self.snapshot());
        }
        let mut chart = div()
            .relative()
            .size_full()
            .track_focus(&self.focus)
            .on_key_down(cx.listener(Self::input));
        let mut colors = [0x183650, 0xf3ebe0, 0x038566, 0xe85142, 0x101010, 0xffffff];
        if self.shifted {
            for pair in colors.chunks_exact_mut(2) {
                pair.swap(0, 1);
            }
        }
        let mut x = 0.;
        for (i, width) in [160., 128., 112., 112.]
            .into_iter()
            .chain([8.; 16])
            .enumerate()
        {
            let tint = colors[if i < 4 { i } else { 4 + i % 2 }];
            chart = chart.child(
                div()
                    .absolute()
                    .left(px(x))
                    .w(px(width))
                    .h_full()
                    .bg(rgb(tint)),
            );
            x += width;
        }
        if self.bare {
            return chart;
        }
        let appearance = if self.dark {
            WindowAppearance::Dark
        } else {
            WindowAppearance::Light
        };
        let names = ["Ultra thin", "Thin", "Regular", "Thick", "Ultra thick"];
        for (i, thickness) in GlassMaterialThickness::ALL.into_iter().enumerate() {
            let surface = GlassMaterialSurface::new(thickness, px(16.))
                .protect_text(self.protect_text)
                .increased_contrast(self.contrast)
                .opaque(self.opaque);
            let surface = if self.follow_system {
                surface
            } else {
                surface.appearance(appearance)
            };
            let ink = surface.foreground(w);
            let swatch = |top, color| {
                div()
                    .absolute()
                    .left(px(188.))
                    .top(px(top))
                    .w(px(24.))
                    .h(px(12.))
                    .bg(color)
            };
            chart = chart.child(
                div()
                    .absolute()
                    .left(px(16.))
                    .top(px(8. + i as f32 * 96.))
                    .w(px(608.))
                    .h(px(80.))
                    .child(surface)
                    .child(
                        div()
                            .absolute()
                            .left(px(24.))
                            .top(px(15.))
                            .text_size(px(17.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .text_color(ink.primary)
                            .child(names[i]),
                    )
                    .child(
                        div()
                            .absolute()
                            .left(px(24.))
                            .top(px(41.))
                            .text_size(px(13.))
                            .text_color(ink.secondary)
                            .child("Material"),
                    )
                    .child(swatch(20., ink.primary))
                    .child(swatch(48., ink.secondary)),
            );
        }
        chart
    }
}

pub fn install(cx: &mut App, configure: fn(&Window)) {
    let study = std::env::args().any(|arg| arg == "--material-study");
    let extent = size(px(640.), px(480.));
    GlassWindow::new(
        move |cx| WindowOptions {
            titlebar: if study {
                None
            } else {
                WindowOptions::default().titlebar
            },
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            app_id: Some("com.cloakyard.glassloom.Material".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Materials");
            cx.new(|cx| Chart::new(w, cx))
        },
    )
    .show(cx);
    cx.activate(true);
}
