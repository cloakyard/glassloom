//! Compare the app profile with recorded 2× SwiftUI samples. An optional
//! first argument selects the text profile used for Save and Reload.
#[path = "calibration/atlas.rs"]
mod atlas;
#[path = "calibration/layer_pair.rs"]
mod layer_pair;
#[path = "calibration/layers.rs"]
mod layers;
#[path = "calibration/menu_texture.rs"]
mod menu_texture;
#[path = "calibration/menus.rs"]
mod menus;
#[path = "calibration/motion.rs"]
mod motion;
#[path = "toolbar/pair.rs"]
mod pair;
#[path = "calibration/stripes.rs"]
mod stripes;
#[path = "calibration/timeline.rs"]
mod timeline;
#[path = "calibration/tracks.rs"]
mod tracks;
use glassloom::{
    GlassButton, GlassButtonSize, GlassCalibration, GlassImage, GlassMaterial, GlassMenu,
    GlassParameter, GlassProfiles, GlassSegmentedPicker, GlassSlider, GlassSurface, GlassSwitch,
    gpui::{
        App, Application, Bounds, Context, Div, FocusHandle, FontWeight, KeyDownEvent, Render,
        Window, WindowAppearance, WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};
use motion::{Motion, Transport};
use std::{
    fs,
    path::{Path, PathBuf},
};
use tracks::Track;

const ROOT: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../..");
const MATERIALS: [GlassMaterial; 3] = [
    GlassMaterial::Clear,
    GlassMaterial::Regular,
    GlassMaterial::Frosted,
];

#[derive(Clone)]
struct Samples {
    backdrop: GlassImage,
    native: [GlassImage; 3],
}

impl Samples {
    fn load(dark: bool, steps: bool, cx: &mut App) -> Self {
        let mut root = Path::new(ROOT).join("reference/fixtures/macos");
        if dark {
            root.push("dark");
        }
        let prefix = if steps { "steps-" } else { "" };
        let mut crop = |base: &str, name: &str| {
            let path = root.join(base).join(format!("{prefix}{name}.png"));
            let image = image::open(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
            // The checked-in 1400 × 794 probes center the 248 × 76 pt
            // capsule at (700, 365) device pixels in both appearances.
            assert_eq!((image.width(), image.height()), (1400, 794));
            let rgba = image.crop_imm(200, 215, 1000, 300).into_rgba8();
            GlassImage::from_rgba8(1000, 300, 2., rgba.into_raw(), cx).unwrap()
        };
        Self {
            backdrop: crop("", "backdrop"),
            native: [
                crop("", "swiftui-clear"),
                crop("", "swiftui-regular"),
                crop("strength", "swiftui-frosted"),
            ],
        }
    }
}

#[derive(Clone, Copy)]
enum Action {
    Compare,
    Save,
    Reload,
    Reset(WindowAppearance),
    Backdrop,
    Playback(Transport),
    Layers(layers::Command),
}

// A sweep, a recorded track and the live layer study are mutually exclusive.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Study {
    Surface,
    Playback(Track),
    Sweep,
    Layers,
    Menus,
}

impl Study {
    fn segment(self) -> usize {
        match self {
            Self::Surface => 0,
            Self::Playback(Track::Slider) => 1,
            Self::Playback(Track::Switch | Track::ReducedSwitch) => 2,
            Self::Playback(Track::Stripes) | Self::Sweep => 3,
            Self::Layers => 4,
            Self::Menus => 5,
        }
    }
}

struct Workbench {
    focus: FocusHandle,
    path: PathBuf,
    profiles: GlassProfiles,
    edit_current: bool,
    baseline: bool,
    status: String,
    material: usize,
    steps: bool,
    samples: [[Option<Samples>; 2]; 2],
    enabled: bool,
    amount: f64,
    study: Study,
    layers: layers::Layers,
    menus: menus::Menus,
    motion: Motion,
}

impl Workbench {
    fn select_study(&mut self, study: Study, window: &mut Window, cx: &mut Context<Self>) {
        if self.study == study {
            return;
        }
        // The focused control may be part of the outgoing study. Keep shortcuts
        // and the next Tab press connected to the workbench after it disappears.
        #[cfg(gpui_accesskit)]
        window.focus(&self.focus, cx);
        #[cfg(not(gpui_accesskit))]
        window.focus(&self.focus);
        self.motion.pause();
        self.layers.pause();
        self.study = study;
        self.status.clear();
        cx.notify();
    }

    fn update_profile(&mut self, cx: &mut Context<Self>) {
        let applied = if self.baseline {
            GlassProfiles::default()
        } else {
            self.profiles
        };
        applied.apply(cx);
        cx.notify();
    }

    fn perform(&mut self, action: Action, cx: &mut Context<Self>) {
        self.status = match action {
            Action::Compare => {
                self.baseline = !self.baseline;
                String::new()
            }
            Action::Save => match fs::write(&self.path, self.profiles.to_string()) {
                Ok(()) => "Saved profile".into(),
                Err(e) => format!("Save failed · {e}"),
            },
            Action::Reload => {
                let result = fs::read_to_string(&self.path)
                    .map_err(|e| e.to_string())
                    .and_then(|s| s.parse::<GlassProfiles>());
                match result {
                    Ok(profiles) => {
                        self.edit_current = profiles.light != profiles.dark;
                        self.profiles = profiles;
                        self.baseline = false;
                        "Loaded profile".into()
                    }
                    Err(e) => format!("Reload failed · {e}"),
                }
            }
            Action::Reset(appearance) => {
                self.baseline = false;
                if self.edit_current {
                    *self.profiles.for_appearance_mut(appearance) = GlassCalibration::default();
                    "Reset this appearance".into()
                } else {
                    self.profiles = GlassProfiles::default();
                    "Reset both appearances".into()
                }
            }
            Action::Layers(command) => {
                self.layers.control(command);
                cx.notify();
                return;
            }
            Action::Playback(action) => {
                self.motion.control(action);
                cx.notify();
                return;
            }
            Action::Backdrop => {
                self.steps = !self.steps;
                String::new()
            }
        };
        self.update_profile(cx);
    }

    fn controls(&self, sample: &Samples, cx: &Context<Self>) -> Div {
        let switch = cx.weak_entity();
        let slider = cx.weak_entity();
        let button = cx.weak_entity();
        let chart = cx.weak_entity();
        let steps = cx.weak_entity();
        div()
            .relative()
            .w(px(500.))
            .h(px(84.))
            .flex_none()
            .overflow_hidden()
            .flex()
            .items_center()
            .justify_center()
            .gap(px(20.))
            .child(
                div()
                    .absolute()
                    .top(px(-66.))
                    .child(sample.backdrop.clone()),
            )
            .child(GlassButton::new("cycle", "Next material", move |_, cx| {
                let _ = button.update(cx, |this, cx| {
                    this.material = (this.material + 1) % 3;
                    cx.notify();
                });
            }))
            .child(
                GlassMenu::new("backdrop", "Backdrop")
                    .item("Contours", move |_, cx| {
                        let _ = chart.update(cx, |this, cx| {
                            this.steps = false;
                            cx.notify();
                        });
                    })
                    .item("Tonal steps", move |_, cx| {
                        let _ = steps.update(cx, |this, cx| {
                            this.steps = true;
                            cx.notify();
                        });
                    }),
            )
            .child(div().w(px(125.)).child(GlassSlider::new(
                "sample",
                "Sample value",
                0.0..=1.,
                self.amount,
                move |value, _, cx| {
                    let _ = slider.update(cx, |this, cx| {
                        this.amount = value;
                        cx.notify();
                    });
                },
            )))
            .child(GlassSwitch::new(
                "switch",
                "Sample switch",
                self.enabled,
                move |value, _, cx| {
                    let _ = switch.update(cx, |this, cx| {
                        this.enabled = value;
                        cx.notify();
                    });
                },
            ))
    }

    fn material_menu(&self, cx: &Context<Self>) -> GlassMenu {
        let labels = ["Clear", "Regular", "Frosted"];
        let mut presets = GlassMenu::new("material", labels[self.material]);
        for (index, name) in labels.into_iter().enumerate() {
            let view = cx.weak_entity();
            presets = presets.item(name, move |_, cx| {
                let _ = view.update(cx, |this, cx| {
                    this.material = index;
                    cx.notify();
                });
            });
        }
        presets
    }

    fn surface(&mut self, column: Div, dark: bool, w: &Window, cx: &mut Context<Self>) -> Div {
        // Decode each set only when first selected. The clones share GPU images.
        let samples = self.samples[dark as usize][self.steps as usize]
            .get_or_insert_with(|| Samples::load(dark, self.steps, cx))
            .clone();
        let label = |title: &'static str| {
            div()
                .text_size(px(13.))
                .font_weight(FontWeight::SEMIBOLD)
                .child(title)
        };
        let (glass, ink) =
            GlassSurface::new(MATERIALS[self.material], px(38.)).with_adaptive_foreground(w);
        let live = div()
            .relative()
            .flex_none()
            .w(px(500.))
            .h(px(150.))
            .flex()
            .items_center()
            .justify_center()
            .child(div().absolute().inset_0().child(samples.backdrop.clone()))
            .child(
                div()
                    .relative()
                    .w(px(248.))
                    .h(px(76.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(glass)
                    .child(
                        div()
                            .text_size(px(20.))
                            .text_color(ink)
                            .font_weight(FontWeight::SEMIBOLD)
                            .child("Soundings"),
                    ),
            );
        column
            .child(label(if self.material == 2 {
                "SwiftUI  /  Thick material over Regular  ·  2×"
            } else {
                "SwiftUI  /  Recorded on macOS  ·  2×"
            }))
            .child(samples.native[self.material].clone())
            .child(label(if self.baseline {
                "Glassloom  /  Built-in defaults"
            } else {
                "Glassloom  /  Live profile"
            }))
            .child(live)
            .child(label("Controls  /  Press, hold or drag"))
            .child(self.controls(&samples, cx))
            .child(format!(
                "{}   ·   {}×   ·   T  Backdrop     B  Compare defaults",
                if dark { "Dark" } else { "Light" },
                w.scale_factor()
            ))
    }

    fn inspector(&self, dark: bool, cx: &Context<Self>) -> impl IntoElement {
        let (id, parameters) = if self.study == Study::Menus {
            self.menus.controls(dark)
        } else {
            ("parameters", GlassParameter::ALL)
        };
        let mut list = div().id(id).flex_1().min_h_0().overflow_y_scroll();
        for &key in parameters {
            let (min, max) = key.range().into_inner();
            let light = self.profiles.light.value(key);
            let night = self.profiles.dark.value(key);
            let value = if dark { night } else { light };
            let packed = matches!(
                key,
                GlassParameter::GroupEdgeFalloff
                    | GlassParameter::GroupEdgeFilter
                    | GlassParameter::GroupEdgeDiffusion
                    | GlassParameter::GroupShadow
                    | GlassParameter::MenuOpaqueClosed
                    | GlassParameter::MenuOpaqueOpen
                    | GlassParameter::MenuShadowOpacity
            );
            let edited = value != GlassCalibration::default().value(key);
            let view = cx.weak_entity();
            let mut label = key.key().replace('.', " ");
            label[..1].make_ascii_uppercase();
            if light != night {
                label.push_str(if dark { "  ·  Dark" } else { "  ·  Light" });
            }
            use GlassParameter::*;
            let display = match key {
                FrostScale
                | RefractionScale
                | InactiveRefractionScale
                | MaterialBlurScale
                | MaterialTintScale
                | MaterialSaturation
                | GroupRefractionScale
                | GroupFrostScale
                | GroupSaturationScale
                | GroupHaloScale
                | GroupHighlightScale
                | GroupRimWidthScale
                | RimWidthScale
                | HighlightScale
                | HaloScale
                | Saturation
                | SliderGrowth
                | SwitchGrowth
                | ThumbStretch
                | MenuFrostScale
                | MenuRefractionScale
                | MenuSaturationScale => {
                    format!("{value:.3}×")
                }
                GroupEdgeFalloff | GroupEdgeFilter | GroupEdgeDiffusion | GroupShadow
                | MenuOpaqueClosed | MenuOpaqueOpen | MenuShadowOpacity => {
                    format!("{:.0} / 255", value * 255.)
                }
                ButtonLightStrength | ButtonDarkStrength | MenuOpaqueTint | MenuOpaqueRim => {
                    format!("{value:.3}")
                }
                Brightness
                | MaterialBrightness
                | ButtonLightPress
                | ButtonDarkPress
                | ButtonInactive
                | MenuLightBrightness
                | MenuDarkBrightness
                | SliderClearBrightness => format!("{value:+.2} / 255"),
                _ => format!("{value:.2} pt"),
            };
            let slider = GlassSlider::new(
                key.key(),
                label.clone(),
                f64::from(min)..=f64::from(max),
                f64::from(value),
                move |value, window, cx| {
                    let _ = view.update(cx, |this, cx| {
                        let value = value as f32;
                        let result = if this.edit_current {
                            this.profiles
                                .for_appearance_mut(window.appearance())
                                .set(key, value)
                        } else {
                            this.profiles.set(key, value)
                        };
                        if result.is_ok() {
                            this.baseline = false;
                            this.status.clear();
                            this.update_profile(cx);
                        }
                    });
                },
            )
            .step(if packed {
                1. / 255.
            } else if max <= 2. {
                0.001
            } else {
                0.01
            });
            list = list.child(
                div()
                    .pb(px(10.))
                    .child(
                        div().flex().justify_between().child(label).child(
                            div()
                                .font_weight(FontWeight::SEMIBOLD)
                                .when(edited, |d| {
                                    d.text_color(rgb(if dark { 0x76e1ce } else { 0x006859 }))
                                })
                                .child(display),
                        ),
                    )
                    .child(slider),
            );
        }
        list
    }
}

impl Render for Workbench {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let view = cx.weak_entity();
        let mode = GlassSegmentedPicker::new(
            "mode",
            "Calibration study",
            ["Surface", "Slider", "Switch", "Stripes", "Layers", "Menus"],
            self.study.segment(),
            move |index, window, cx| {
                let study = match index {
                    1 => Study::Playback(Track::Slider),
                    2 => Study::Playback(Track::Switch),
                    3 => Study::Playback(Track::Stripes),
                    4 => Study::Layers,
                    5 => Study::Menus,
                    _ => Study::Surface,
                };
                let _ = view.update(cx, |this, cx| this.select_study(study, window, cx));
            },
        )
        .strength(0.5);
        let column = div()
            .w(px(548.))
            .flex_none()
            .h_full()
            .p(px(24.))
            .flex()
            .flex_col()
            .justify_between()
            .child(mode);
        let variants = match self.study {
            Study::Playback(Track::Switch | Track::ReducedSwitch) => Some([
                ("Standard", Study::Playback(Track::Switch)),
                ("Reduced", Study::Playback(Track::ReducedSwitch)),
            ]),
            Study::Playback(Track::Stripes) | Study::Sweep => Some([
                ("Playback", Study::Playback(Track::Stripes)),
                ("Sweep", Study::Sweep),
            ]),
            _ => None,
        };
        let option = if let Some(options) = variants {
            let selected = usize::from(options[1].1 == self.study);
            let mut menu = GlassMenu::new("variation", options[selected].0).opaque(true);
            for (name, study) in options {
                let view = cx.weak_entity();
                menu = menu.item(name, move |window, cx| {
                    let _ = view.update(cx, |this, cx| this.select_study(study, window, cx));
                });
            }
            Some(("Variation", menu))
        } else if self.study == Study::Surface {
            Some(("Material", self.material_menu(cx)))
        } else {
            None
        };
        let study = match self.study {
            Study::Menus => self.menus.render(column, dark, self.baseline, w, cx),
            Study::Layers => self.layers.render(column, dark, self.baseline, w, cx),
            Study::Surface => self.surface(column, dark, w, cx),
            Study::Sweep => stripes::sweep(column, self.baseline, w.scale_factor()),
            Study::Playback(track) => self
                .motion
                .render(column, dark, track, self.baseline, w, cx),
        };
        let command = |id: &'static str, title: &'static str, action| {
            let view = cx.weak_entity();
            GlassButton::new(id, title, move |_, cx| {
                let _ = view.update(cx, |this, cx| this.perform(action, cx));
            })
            .control_size(GlassButtonSize::Regular)
        };
        let heading = |title: &'static str| {
            div()
                .text_size(px(19.))
                .font_weight(FontWeight::SEMIBOLD)
                .child(title)
        };
        let scope = GlassSegmentedPicker::new(
            "scope",
            "Apply parameter edits to",
            ["Both", if dark { "Dark" } else { "Light" }],
            usize::from(self.edit_current),
            {
                let view = cx.weak_entity();
                move |i, _, cx| {
                    let _ = view.update(cx, |this, cx| {
                        this.edit_current = i == 1;
                        this.status.clear();
                        cx.notify();
                    });
                }
            },
        )
        .strength(0.5);
        let editor = div()
            .flex_1()
            .h_full()
            .p(px(24.))
            .flex()
            .flex_col()
            .gap(px(14.))
            .bg(rgb(if dark { 0x25282e } else { 0xe4eaf0 }))
            .child(
                div()
                    .flex()
                    .items_center()
                    .justify_between()
                    .child(heading("Parameters"))
                    .child(command(
                        "compare",
                        if self.baseline {
                            "Show edits"
                        } else {
                            "Compare"
                        },
                        Action::Compare,
                    )),
            )
            .child(
                div()
                    .flex()
                    .items_center()
                    .justify_between()
                    .child("Apply edits to")
                    .child(scope),
            )
            .when_some(option, |editor, (label, menu)| {
                editor.child(
                    div()
                        .flex()
                        .items_center()
                        .justify_between()
                        .child(label)
                        .child(menu),
                )
            })
            .child(self.inspector(dark, cx))
            .child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(10.))
                    .child(command("save", "Save", Action::Save))
                    .child(command("reload", "Reload", Action::Reload))
                    .child(command("reset", "Reset", Action::Reset(w.appearance()))),
            )
            .child(div().text_size(px(12.)).child(if self.status.is_empty() {
                if self.study == Study::Menus {
                    "Drag to tune  ·  Arrow keys for fine steps".to_string()
                } else {
                    "Scroll for more  ·  Arrow keys for fine steps".to_string()
                }
            } else {
                self.status.clone()
            }));
        div()
            .size_full()
            .flex()
            .text_size(px(14.))
            .bg(rgb(if dark { 0x15191d } else { 0xf6f8f9 }))
            .text_color(rgb(if dark { 0xf3f7fa } else { 0x1f323a }))
            .track_focus(&self.focus)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|this, event: &KeyDownEvent, window, cx| {
                if event.is_held || event.keystroke.modifiers != Default::default() {
                    return;
                }
                use Study::{Layers, Menus, Playback, Surface, Sweep};
                let key = event.keystroke.key.as_str();
                let next = match key {
                    "g" => Some(Playback(Track::Stripes)),
                    "m" => Some(Playback(Track::Slider)),
                    "w" => Some(Playback(Track::Switch)),
                    "a" => Some(Layers),
                    "u" => Some(Menus),
                    _ => None,
                };
                if let Some(next) = next {
                    let toggle = next.segment() == this.study.segment();
                    return this.select_study(if toggle { Surface } else { next }, window, cx);
                }
                let playback = matches!(this.study, Playback(_));
                let action = match key {
                    "t" => {
                        let next = match this.study {
                            Playback(Track::Stripes) => Sweep,
                            Sweep => Playback(Track::Stripes),
                            Playback(Track::Switch) => Playback(Track::ReducedSwitch),
                            Playback(Track::ReducedSwitch) => Playback(Track::Switch),
                            Layers => {
                                return this
                                    .perform(Action::Layers(layers::Command::ToggleGap), cx);
                            }
                            Menus => {
                                this.menus.next();
                                cx.notify();
                                return;
                            }
                            Surface => return this.perform(Action::Backdrop, cx),
                            Playback(Track::Slider) => return,
                        };
                        return this.select_study(next, window, cx);
                    }
                    "v" if this.study == Menus => {
                        this.menus.live = !this.menus.live;
                        cx.notify();
                        return;
                    }
                    "b" => Action::Compare,
                    "p" if playback => Action::Playback(Transport::Toggle),
                    "[" if playback => Action::Playback(Transport::Step(false)),
                    "]" if playback => Action::Playback(Transport::Step(true)),
                    "p" if this.study == Layers => Action::Layers(layers::Command::Play),
                    "[" if this.study == Layers => Action::Layers(layers::Command::Step(-1)),
                    "]" if this.study == Layers => Action::Layers(layers::Command::Step(1)),
                    "n" if this.study == Layers => Action::Layers(layers::Command::Next),
                    "d" if this.study == Layers => Action::Layers(layers::Command::NextScene),
                    "s" => Action::Save,
                    "l" => Action::Reload,
                    "r" => Action::Reset(window.appearance()),
                    _ => return,
                };
                this.perform(action, cx);
            }))
            .child(study)
            .child(editor)
    }
}

fn main() {
    let path = std::env::args_os()
        .nth(1)
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            let output = Path::new(ROOT).join("target");
            fs::create_dir_all(&output).expect("create calibration output folder");
            output.join("glassloom.calibration")
        });
    eprintln!("Calibration file {}", path.display());
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(move |cx: &mut App| {
        let size = size(px(930.), px(658.));
        let bounds = Bounds::centered(None, size, cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size),
                ..Default::default()
            },
            move |window, cx| {
                window.set_window_title("Glassloom Calibration");
                let focus = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&focus, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&focus);
                cx.new(|_| Workbench {
                    focus,
                    path,
                    samples: Default::default(),
                    profiles: GlassProfiles::default(),
                    edit_current: false,
                    baseline: false,
                    status: String::new(),
                    material: 1,
                    steps: false,
                    enabled: true,
                    amount: 0.55,
                    study: Study::Surface,
                    layers: Default::default(),
                    menus: Default::default(),
                    motion: Motion::default(),
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}
