use glassloom::{
    GlassSegmentedPicker, GlassSettingsWindow, GlassSlider, GlassSwitch, GlassText, GlassTextField,
    gpui::{
        self, App, Bounds, Context, Entity, Focusable, KeyBinding, Render, Window,
        WindowAppearance, WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};

gpui::actions!(library, [OpenSettings, CloseWindow]);
#[cfg(target_os = "macos")]
gpui::actions!(library, [QuitLibrary]);

pub(super) const SIZES: [&str; 3] = ["Small", "Medium", "Large"];

pub(super) struct Preferences {
    pub profile: String,
    pub previews: bool,
    pub label_size: usize,
    pub strength: f64,
}

impl Preferences {
    pub fn summary(&self) -> String {
        format!(
            "{} · {} · {} · {:.0}%",
            self.profile,
            if self.previews {
                "Previews on"
            } else {
                "Previews off"
            },
            SIZES[self.label_size],
            100.0 * self.strength
        )
    }
}

#[derive(Clone)]
pub(super) struct Settings {
    pub family: Option<gpui::SharedString>,
    pub prefs: Entity<Preferences>,
    presenter: GlassSettingsWindow<SettingsView>,
    configure: fn(&Window),
}

impl Settings {
    pub fn install(cx: &mut App, configure: fn(&Window)) -> Self {
        let settings = Self {
            family: glassloom::GlassTextStyle::system_family(cx),
            prefs: cx.new(|_| Preferences {
                profile: "Home".into(),
                previews: true,
                label_size: 1,
                strength: 0.5,
            }),
            presenter: Default::default(),
            configure,
        };
        let command = settings.clone();
        cx.on_action(move |_: &OpenSettings, cx| command.show(cx));
        let (open, close) = if cfg!(target_os = "macos") {
            ("cmd-,", "cmd-w")
        } else {
            ("ctrl-,", "ctrl-w")
        };
        cx.bind_keys([
            KeyBinding::new(open, OpenSettings, None),
            KeyBinding::new(close, CloseWindow, Some("LibrarySettings")),
            KeyBinding::new(close, CloseWindow, Some("PlaceLibrary")),
        ]);
        #[cfg(target_os = "macos")]
        {
            cx.on_action(|_: &QuitLibrary, cx| cx.quit());
            cx.bind_keys([KeyBinding::new("cmd-q", QuitLibrary, None)]);
            cx.set_menus(vec![gpui::Menu {
                #[cfg(gpui_accesskit)]
                disabled: false,
                name: "Place Library".into(),
                items: vec![
                    gpui::MenuItem::action("Settings…", OpenSettings),
                    gpui::MenuItem::separator(),
                    gpui::MenuItem::action("Quit Place Library", QuitLibrary),
                ],
            }]);
        }
        settings
    }

    pub fn show(&self, cx: &mut App) {
        let prefs = self.prefs.clone();
        let configure = self.configure;
        let family = self.family.clone();
        self.presenter.show(
            cx,
            |cx| WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                    None,
                    size(px(440.), px(218.)),
                    cx,
                ))),
                is_resizable: false,
                is_minimizable: false,
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                window_background: gpui::WindowBackgroundAppearance::Transparent,
                ..Default::default()
            },
            move |w, cx| {
                configure(w);
                let system_background = glassloom::use_system_window_background(w);
                w.set_window_title("Library Settings");
                cx.new(|cx| {
                    let profile = prefs.read(cx).profile.clone();
                    let field = cx.new(|cx| {
                        let mut field = GlassTextField::new("Profile", w, cx);
                        field.set_text(&profile, cx);
                        field
                    });
                    let focus = field.read(cx).focus_handle(cx);
                    #[cfg(gpui_accesskit)]
                    w.focus(&focus, cx);
                    #[cfg(not(gpui_accesskit))]
                    w.focus(&focus);
                    cx.observe(&field, |view: &mut SettingsView, _, cx| {
                        view.save_profile(cx)
                    })
                    .detach();
                    cx.observe(&prefs, |_, _, cx| cx.notify()).detach();
                    SettingsView {
                        family,
                        prefs,
                        field,
                        system_background,
                    }
                })
            },
        );
    }
}

pub(super) struct SettingsView {
    family: Option<gpui::SharedString>,
    system_background: bool,
    prefs: Entity<Preferences>,
    pub(super) field: Entity<GlassTextField>,
}

impl SettingsView {
    fn save_profile(&self, cx: &mut App) {
        let text = self.field.read(cx).text();
        if self.prefs.read(cx).profile != text {
            let profile = text.to_owned();
            self.prefs.update(cx, |prefs, cx| {
                prefs.profile = profile;
                cx.notify();
            });
        }
    }
}

impl Render for SettingsView {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let p = self.prefs.read(cx);
        let switch = self.prefs.clone();
        let picker = self.prefs.clone();
        let slider = self.prefs.clone();
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        // AppKit draws the panel and any desktop tint. Metal sees only
        // its own drawable, so back the interactive rows before sampling.
        let backdrop = self
            .system_background
            .then(|| glassloom::window_backdrop(w))
            .flatten();
        let control_row = || div().when_some(backdrop, |row, color| row.bg(color));
        div()
            .when_some(self.family.clone(), |view, family| view.font_family(family))
            .size_full()
            .flex()
            .flex_col()
            .gap(px(8.))
            .text_size(px(13.))
            .line_height(px(16.))
            .p(px(16.))
            .when(!self.system_background, |view| {
                view.bg(rgb(if dark { 0x252424 } else { 0xffffff }))
            })
            .text_color(rgb(if dark { 0xf7f7f8 } else { 0x202124 }))
            .key_context("LibrarySettings")
            .on_action(cx.listener(|view, _: &CloseWindow, w, cx| {
                // A batched edit and close can retire the view before the
                // field observer runs. Persist the current text first.
                view.save_profile(cx);
                w.remove_window();
            }))
            .on_key_down(glassloom::GlassButton::handle_tab)
            .child(GlassText::new("profile-label", "Profile"))
            .child(self.field.clone())
            .child(
                control_row()
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .child(GlassText::new("previews-label", "Show previews"))
                    .child(GlassSwitch::new(
                        "previews",
                        "Show previews",
                        p.previews,
                        move |v, _, cx| {
                            switch.update(cx, |p, cx| {
                                p.previews = v;
                                cx.notify();
                            })
                        },
                    )),
            )
            .child(control_row().flex().child(GlassSegmentedPicker::new(
                "label-size",
                "Label size",
                SIZES,
                p.label_size,
                move |v, _, cx| {
                    picker.update(cx, |p, cx| {
                        p.label_size = v;
                        cx.notify();
                    })
                },
            )))
            // The ticked slider reserves four extra points on each side
            // for tracking. Keep the visible eight-point row spacing.
            .child(
                div()
                    .flex()
                    .flex_col()
                    .gap(px(4.))
                    .child(GlassText::new("strength-label", "Glass strength"))
                    .child(
                        control_row().child(
                            GlassSlider::new(
                                "strength",
                                "Glass strength",
                                0.0..=1.0,
                                p.strength,
                                move |v, _, cx| {
                                    slider.update(cx, |p, cx| {
                                        p.strength = v;
                                        cx.notify();
                                    })
                                },
                            )
                            .step(0.05)
                            .ticks(true),
                        ),
                    )
                    .child(GlassText::new("settings-summary", p.summary())),
            )
    }
}
