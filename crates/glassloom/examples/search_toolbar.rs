//! Search for a palette, adjust one material and resize to move commands into More.
use glassloom::{
    GlassButton, GlassColor, GlassControlGroup, GlassGradient, GlassSearch, GlassSearchSubmit,
    GlassSlider, GlassSwitch, GlassToolbar, GlassToolbarAction,
    gpui::{
        App, Application, Bounds, Context, Entity, FocusHandle, FontWeight, Render, Window,
        WindowAppearance, WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, rgba, size,
    },
};

const PALETTES: [(&str, [u32; 4]); 5] = [
    ("Sea glass", [0x218a99, 0xabefdc, 0xf4deb7, 0xf09564]),
    ("Sunrise", [0xff955f, 0xffda95, 0xfa9a94, 0xb577b5]),
    ("Tidal pool", [0x4764a7, 0x829eea, 0x61c2bd, 0xb8efbc]),
    ("Orchard", [0x729356, 0xcede83, 0xffce75, 0xeb7173]),
    ("Violet sky", [0x9270c2, 0xcfabe1, 0x8fb5fa, 0xa8eced]),
];

struct Sampler {
    root: FocusHandle,
    search: Entity<GlassSearch>,
    palette: usize,
    strength: f64,
    opaque: bool,
}

// Correlate each render with captures from a separate compositor client.
// This hook does not request another frame or send input to the window.
fn trace_activation(event: &str, window: &Window) {
    let timestamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_micros();
    println!("sampler {timestamp} {event} {}", window.is_window_active());
}

impl Sampler {
    fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        if std::env::var_os("GLASS_TOOLBAR_ACTIVATION").is_some() {
            cx.observe_window_activation(w, |_, w, _| trace_activation("focus", w))
                .detach();
        }
        let search = cx.new(|cx| {
            GlassSearch::new("Find a palette", w, cx).suggestions(|query, _| {
                let filter = query.to_lowercase();
                PALETTES
                    .iter()
                    .filter(|(name, _)| name.to_lowercase().contains(&filter))
                    .map(|(name, _)| (*name).into())
                    .collect()
            })
        });
        cx.subscribe(&search, |view, _, event: &GlassSearchSubmit, cx| {
            let query = event.query.to_lowercase();
            if !query.is_empty()
                && let Some(index) = PALETTES
                    .iter()
                    .position(|(name, _)| name.to_lowercase().contains(&query))
            {
                view.palette = index;
                cx.notify();
            }
        })
        .detach();
        Self {
            root: cx.focus_handle().tab_stop(false),
            search,
            palette: 0,
            strength: 0.5,
            opaque: false,
        }
    }
}

impl Render for Sampler {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if std::env::var_os("GLASS_TOOLBAR_MATERIAL").is_some() {
            trace_activation("render", w);
        }
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let (name, colors) = PALETTES[self.palette];
        let strength = self.strength as f32;
        let background = GlassGradient::linear(
            point(0., 0.5),
            point(1., 0.5),
            colors
                .into_iter()
                .enumerate()
                .map(|(i, c)| (i as f32 / 3., GlassColor::rgb(c))),
        );
        let change = |delta: usize| {
            let owner = cx.weak_entity();
            move |_: &mut Window, cx: &mut App| {
                let _ = owner.update(cx, |view, cx| {
                    view.palette = (view.palette + delta) % PALETTES.len();
                    view.search.update(cx, |s, cx| s.set_query("", cx));
                    cx.notify();
                });
            }
        };
        let controls = GlassControlGroup::new("palettes")
            .action(GlassToolbarAction::new(
                "previous",
                "Previous",
                "←",
                change(PALETTES.len() - 1),
            ))
            .action(GlassToolbarAction::new("next", "Next", "→", change(1)));
        let toolbar = GlassToolbar::search("tools", &self.search, px(260.))
            .trailing()
            .group(controls)
            .strength(strength)
            .opaque(self.opaque);
        let owner = cx.weak_entity();
        let slider = GlassSlider::new(
            "strength",
            "Glass strength",
            0.0..=1.0,
            self.strength,
            move |value, _, cx| {
                let _ = owner.update(cx, |view, cx| {
                    view.strength = value;
                    cx.notify();
                });
            },
        )
        .step(0.05)
        .strength(strength)
        .opaque(self.opaque)
        .disabled(self.opaque);
        let owner = cx.weak_entity();
        let toggle = GlassSwitch::new(
            "opaque",
            "Opaque background",
            self.opaque,
            move |checked, _, cx| {
                let _ = owner.update(cx, |view, cx| {
                    view.opaque = checked;
                    cx.notify();
                });
            },
        )
        .strength(strength)
        .opaque(self.opaque);

        div()
            .size_full()
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .bg(rgb(if dark { 0x212225 } else { 0xf7f7f9 }))
            .text_color(rgb(if dark { 0xf5f5f7 } else { 0x242428 }))
            .text_size(px(14.))
            .child(
                div()
                    .relative()
                    .w_full()
                    .h(px(126.))
                    .child(div().absolute().inset_0().child(background))
                    // Sharp, regularly spaced edges make the refraction visible.
                    .child(
                        div().absolute().inset_0().flex().justify_around().children(
                            colors
                                .into_iter()
                                .cycle()
                                .take(12)
                                .map(|c| div().w(px(9.)).h_full().bg(rgb(c))),
                        ),
                    )
                    .when(dark, |el| {
                        el.child(div().absolute().inset_0().bg(rgba(0x00000066)))
                    })
                    .child(div().pt(px(37.)).child(toolbar)),
            )
            .child(
                div()
                    .p(px(20.))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(
                        div()
                            .flex()
                            .items_center()
                            .justify_between()
                            .child(
                                div()
                                    .text_size(px(22.))
                                    .font_weight(FontWeight::SEMIBOLD)
                                    .child(name),
                            )
                            .child(format!("{} / {}", self.palette + 1, PALETTES.len())),
                    )
                    .child(div().flex().gap(px(6.)).children(
                        colors.map(|c| div().flex_1().h(px(36.)).rounded(px(8.)).bg(rgb(c))),
                    ))
                    .child(
                        div()
                            .flex()
                            .justify_between()
                            .child("Glass strength")
                            .child(format!("{:.0}%", self.strength * 100.)),
                    )
                    .child(slider)
                    .child(
                        div()
                            .flex()
                            .justify_between()
                            .items_center()
                            .child("Opaque background")
                            .child(toggle),
                    ),
            )
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(380.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size(px(260.), px(380.))),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Glass sampler");
                cx.new(|cx| Sampler::new(w, cx))
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
