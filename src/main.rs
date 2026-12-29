#[cfg(target_os = "macos")]
mod activation;
#[cfg(target_os = "macos")]
mod adaptive_study;
#[cfg(target_os = "macos")]
mod bars_study;
mod chart;
#[cfg(target_os = "macos")]
mod collection_study;
#[cfg(target_os = "macos")]
mod control_study;
#[cfg(target_os = "macos")]
mod field_cards;
#[cfg(target_os = "macos")]
mod fields_study;
#[cfg(target_os = "macos")]
mod grid_study;
#[cfg(target_os = "macos")]
mod form_study;
#[cfg(all(target_os = "macos", feature = "presentation-trace"))]
mod frame_study;
#[cfg(target_os = "macos")]
#[path = "../crates/glassloom/examples/gradients/scene.rs"]
mod gradient_scene;
#[cfg(target_os = "macos")]
mod group_study;
#[cfg(target_os = "macos")]
#[path = "../crates/glassloom/examples/images/scene.rs"]
mod image_scene;
#[cfg(target_os = "macos")]
#[path = "../crates/glassloom/examples/library/scene.rs"]
mod library_scene;
#[cfg(target_os = "macos")]
mod navigation_study;
#[cfg(target_os = "macos")]
mod outline_study;
#[cfg(target_os = "macos")]
mod path_study;
#[cfg(target_os = "macos")]
mod preferences;
mod probe_profile;
#[cfg(target_os = "macos")]
mod recovery;
#[cfg(target_os = "macos")]
mod scroll_glass;
#[cfg(target_os = "macos")]
mod search_study;
#[cfg(target_os = "macos")]
mod shape_study;
#[cfg(target_os = "macos")]
mod sidebar_study;
#[cfg(target_os = "macos")]
mod split_study;
#[cfg(target_os = "macos")]
mod stack_study;
#[cfg(target_os = "macos")]
mod still_study;
#[cfg(target_os = "macos")]
mod studio_study;
#[cfg(target_os = "macos")]
mod table_study;
#[cfg(target_os = "macos")]
mod toolbar_study;
use chart::draw_chart;
#[cfg(target_os = "macos")]
mod mac;
mod strength;

use glassloom::GlassSurface;
use gpui::{
    App, Application, Bounds, Context, FontWeight, Pixels, Render, SharedString, TitlebarOptions,
    Window, WindowBounds, WindowOptions, canvas, div, prelude::*, px, rgb, size,
};

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Bare,
    Flat,
    Glass,
    Native,
    SwiftUI,
}

impl Mode {
    fn label(self) -> &'static str {
        match self {
            Self::Bare => "Backdrop",
            Self::Flat => "Zero bend",
            Self::Glass if cfg!(target_os = "macos") => "Glassloom",
            Self::Glass => "Opaque fallback",
            Self::Native => "AppKit",
            Self::SwiftUI => "SwiftUI",
        }
    }
}

struct Probe {
    mode: Mode,
    shifted: bool,
    percent: u8,
    strength_focus: gpui::FocusHandle,
    strength_bounds: Option<Bounds<Pixels>>,
    slider_editing: bool,
    slider_comparison: bool,
    preference_path: Option<std::path::PathBuf>,
    paired_opaque: Option<bool>,
    neutral: bool,
    calibration_ramp: bool,
    calibration_fill: Option<u32>,
    has_native: bool,
    timing_frame: Option<u32>,
}

impl Render for Probe {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if let Some(frame) = &mut self.timing_frame {
            *frame += 1;
            self.shifted = *frame % 2 == 0;
            if *frame <= 140 {
                window.request_animation_frame();
            } else {
                cx.quit();
            }
        }
        let mode = self.mode;
        let shifted = self.shifted;
        let percent = self.percent;
        #[cfg(target_os = "macos")]
        let reference_percent = self.reference_percent();
        let dark = matches!(
            window.appearance(),
            gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
        );
        let neutral = self.neutral;
        let ramp = self.calibration_ramp;
        let fill = self.calibration_fill;
        let capsule = div()
            .relative()
            .w(px(248.))
            .h(px(76.))
            .flex()
            .items_center()
            .justify_center();
        #[cfg(target_os = "macos")]
        let capsule = capsule.child(
            canvas(
                |_, _, _| (),
                move |bounds, _, window, _| {
                    mac::place_native(window, bounds, mode, reference_percent);
                },
            )
            .absolute()
            .inset_0()
            .size_full(),
        );
        let capsule = capsule.when(matches!(mode, Mode::Glass | Mode::Flat), |host| {
            let surface = GlassSurface::at_strength(f32::from(percent) / 100., px(38.))
                .refraction(mode == Mode::Glass);
            let (surface, ink) = match self.paired_opaque {
                Some(opaque) => surface.opaque(opaque).with_adaptive_foreground(window),
                // Preserve the original unpaired preference study as a control.
                None => (surface, rgb(if dark { 0xffffff } else { 0x000000 })),
            };
            host.child(surface).child(
                div()
                    .text_color(ink)
                    .text_size(px(20.))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Soundings"),
            )
        });
        let chart = div()
            .relative()
            .w_full()
            .flex_1()
            .overflow_hidden()
            .child(
                canvas(
                    |_, _, _| (),
                    move |b, _, w, _| {
                        if let Some(color) = fill {
                            w.paint_quad(gpui::fill(b, rgb(color)));
                        } else if ramp {
                            for i in 0..f32::from(b.size.width).ceil() as u32 {
                                let v = ((i as f32 - f32::from(b.size.width) / 2.) / 225. + 0.5)
                                    .clamp(0., 1.);
                                w.paint_quad(gpui::fill(
                                    Bounds::new(
                                        b.origin + gpui::point(px(i as f32), px(0.)),
                                        size(px(1.), b.size.height),
                                    ),
                                    rgb((v * 255.).round() as u32 * 0x010101),
                                ));
                            }
                        } else {
                            draw_chart(b, shifted, neutral, w);
                        }
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            )
            .child(
                div()
                    .absolute()
                    .left(px(if shifted { 263. } else { 224. }))
                    .top(px(123.))
                    .text_size(px(12.))
                    .text_color(rgb(0x123d47))
                    .child(if fill.is_some() { "" } else { "−120 m" }),
            )
            .child(
                div()
                    .absolute()
                    .left(px(26.))
                    .top(px(20.))
                    .text_color(rgb(0x123d47))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child(if neutral {
                        "Tonal steps"
                    } else {
                        "Depth contours"
                    }),
            )
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(capsule),
            );
        let mut controls = div().flex().items_center().gap(px(4.));
        for item in [
            Mode::Bare,
            Mode::Flat,
            Mode::Glass,
            Mode::Native,
            Mode::SwiftUI,
        ] {
            if item == Mode::Flat && !cfg!(target_os = "macos") {
                continue;
            }
            if matches!(item, Mode::Native | Mode::SwiftUI) && !self.has_native {
                continue;
            }
            controls = controls.child(
                div()
                    .id(item.label())
                    .px(px(10.))
                    .py(px(7.))
                    .rounded_full()
                    .cursor_pointer()
                    .when(item == mode, |el| {
                        el.bg(rgb(0x194c53)).text_color(rgb(0xffffff))
                    })
                    .hover(|el| el.bg(rgb(0xd3e3de)).text_color(rgb(0x143f44)))
                    .on_click(cx.listener(move |view, _, _, cx| {
                        view.mode = item;
                        cx.notify();
                    }))
                    .child(item.label()),
            );
        }
        div()
            .flex()
            .flex_col()
            .size_full()
            .bg(rgb(0xf3f7f2))
            .text_color(rgb(0x153e44))
            .child(chart)
            .child(
                div()
                    .flex()
                    .items_center()
                    .justify_between()
                    .w_full()
                    .h(px(32.))
                    .px(px(18.))
                    .text_size(px(14.))
                    .child(controls)
                    .child(
                        glassloom::GlassButton::new("shift", "Shift contours", {
                            let view = cx.weak_entity();
                            move |_, cx| {
                                let _ = view.update(cx, |view, cx| {
                                    view.shifted = !view.shifted;
                                    cx.notify();
                                });
                            }
                        })
                        .strength(f32::from(percent) / 100.)
                        .opaque(
                            self.timing_frame.is_some() || {
                                #[cfg(target_os = "macos")]
                                {
                                    mac::slider_preferences().1
                                }
                                #[cfg(not(target_os = "macos"))]
                                {
                                    false
                                }
                            },
                        ),
                    ),
            )
            .child(self.strength_controls(window, cx))
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(flag.as_str(), "--profile-table" | "--profile-sidebar")
        && matches!(appearance.as_str(), "light" | "dark")
    {
        outline_study::presentation(path.into(), appearance == "dark", flag == "--profile-table");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-grid"
        && matches!(appearance.as_str(), "light" | "dark" | "fields")
    {
        grid_study::run(path.into(), appearance);
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, output] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-quill"
                | "--capture-lightbox"
                | "--capture-postcard"
                | "--capture-grouped-form"
                | "--capture-material"
                | "--capture-dispatch"
                | "--capture-atlas"
                | "--capture-studio"
                | "--capture-folio"
                | "--capture-daybreak"
                | "--capture-almanac"
        )
    {
        let study = match flag.as_str() {
            "--capture-folio" => studio_study::Study::Folio,
            "--capture-lightbox" => studio_study::Study::Lightbox,
            "--capture-postcard" => studio_study::Study::Postcard,
            "--capture-grouped-form" => studio_study::Study::Preferences,
            "--capture-material" => studio_study::Study::Material,
            "--capture-dispatch" => studio_study::Study::Dispatch,
            "--capture-atlas" => studio_study::Study::Atlas,
            "--capture-quill" => studio_study::Study::Quill,
            "--capture-almanac" => studio_study::Study::Almanac,
            "--capture-daybreak" => studio_study::Study::Daybreak,
            _ => studio_study::Study::Studio,
        };
        studio_study::run(output.into(), study);
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, theme] = args.as_slice()
        && flag == "--library-window"
        && matches!(theme.as_str(), "light" | "dark")
    {
        let dark = theme == "dark";
        Application::new().run(move |cx| {
            library_scene::open_library(
                cx,
                if dark {
                    |w| mac::set_capture_appearance(w, true)
                } else {
                    |w| mac::set_capture_appearance(w, false)
                },
            );
            cx.activate(true);
        });
        return;
    }
    #[cfg(all(target_os = "macos", feature = "presentation-trace"))]
    if let [flag, path, width, count, mode, hz] = args.as_slice()
        && flag == "--frame-study"
    {
        frame_study::run(
            path.into(),
            width.parse().unwrap(),
            count.parse().unwrap(),
            mode,
            hz.parse().unwrap(),
        );
        return;
    }
    #[cfg(target_os = "macos")]
    if args == ["--focus-peer"] {
        mac::run_focus_peer();
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-scroll-glass"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        scroll_glass::run(path, appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-shapes" | "--capture-shape-motion" | "--capture-shape-motion-double"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        shape_study::run(
            path.into(),
            appearance == "dark",
            flag != "--capture-shapes",
            flag == "--capture-shape-motion-double",
        );
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--navigate-table" | "--navigate-sidebar" | "--inspect-table" | "--inspect-sidebar"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        outline_study::navigate(
            path.into(),
            appearance == "dark",
            flag.ends_with("-table"),
            flag.starts_with("--inspect-"),
        );
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-sidebar" | "--capture-sidebar-access"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        sidebar_study::run(path.into(), appearance == "dark", flag.ends_with("-access"));
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-adaptive-toolbar"
                | "--capture-toolbar-focus"
                | "--capture-toolbar-captions"
                | "--capture-toolbar-direction"
                | "--capture-toolbar-bidi"
                | "--capture-toolbar-search"
                | "--capture-toolbar-composition"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        toolbar_study::run(path.into(), appearance == "dark", flag.as_str());
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(flag.as_str(), "--capture-table" | "--capture-table-access")
        && matches!(appearance.as_str(), "light" | "dark")
    {
        table_study::run(path.into(), appearance == "dark", flag.ends_with("-access"));
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-scroll-bars" | "--capture-palette" | "--capture-notebook"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        if flag == "--capture-notebook" {
            bars_study::run_notebook(path.into(), appearance == "dark");
        } else if flag == "--capture-palette" {
            bars_study::run_palette(path.into(), appearance == "dark");
        } else {
            bars_study::run(path.into(), appearance == "dark");
        }
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-collections"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        collection_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-forms"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        form_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-navigation"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        navigation_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-search"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        search_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-field-cards"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        field_cards::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-fields" | "--capture-editing" | "--capture-typography"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        fields_study::run(path.into(), appearance == "dark", flag);
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-splits"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        split_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-paths"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        path_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-gradients"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        still_study::run(
            path.into(),
            appearance == "dark",
            &gradient_scene::STATES,
            |_| gradient_scene::study,
        );
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-images" | "--capture-image-strength"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        let strength = flag == "--capture-image-strength";
        const STOPS: [&str; 6] = [
            "clear",
            "quarter",
            "glass",
            "three-quarter",
            "frosted",
            "return",
        ];
        still_study::run(
            path.into(),
            appearance == "dark",
            if strength {
                &STOPS
            } else {
                &image_scene::STATES
            },
            move |cx| {
                let art = image_scene::Artwork::new(cx);
                move |w, step| {
                    if strength {
                        let amount = [0., 0.25, 0.5, 0.75, 1., 0.5][step];
                        art.scene(w, image_scene::GLASS, amount)
                    } else {
                        art.scene(w, step, 0.5)
                    }
                }
            },
        );
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-clear-chart"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        still_study::run(
            path.into(),
            appearance == "dark",
            &image_scene::RefractionChart::STATES,
            |cx| {
                let chart = image_scene::RefractionChart::new(cx);
                move |_, step| chart.scene(step)
            },
        );
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-adaptive"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        adaptive_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && flag == "--capture-stacks"
        && matches!(appearance.as_str(), "light" | "dark")
    {
        stack_study::run(path.into(), appearance == "dark");
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-groups"
                | "--capture-group-motion"
                | "--capture-lines"
                | "--capture-settle"
                | "--capture-field"
                | "--capture-layer-sweep"
                | "--capture-live-text"
                | "--capture-photo"
                | "--capture-text"
                | "--capture-layers"
                | "--capture-scroll"
                | "--capture-trio"
                | "--capture-texture"
                | "--capture-texture-vertical"
                | "--capture-uneven"
                | "--capture-uneven-vertical"
                | "--capture-mixed"
                | "--capture-vertical"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        group_study::run(path.into(), appearance == "dark", flag);
        return;
    }
    #[cfg(target_os = "macos")]
    if let [flag, path, appearance] = args.as_slice()
        && matches!(
            flag.as_str(),
            "--capture-button"
                | "--capture-picker"
                | "--capture-indicators"
                | "--capture-stepper"
                | "--capture-slider-motion"
                | "--capture-checkbox"
                | "--capture-switch"
                | "--capture-menu"
                | "--capture-sheet"
        )
        && matches!(appearance.as_str(), "light" | "dark")
    {
        control_study::run(path.into(), appearance == "dark", flag);
        return;
    }
    let preference_capture = args
        .first()
        .is_some_and(|arg| arg == "--capture-preferences");
    let recovery_capture = args.first().is_some_and(|arg| arg == "--capture-recovery");
    let slider_capture = args.first().is_some_and(|arg| arg == "--capture-slider");
    let app_switch = args
        .first()
        .is_some_and(|arg| arg == "--capture-app-switch");
    let contrast_transition = args
        .first()
        .is_some_and(|arg| arg == "--capture-contrast-transition");
    let activation_study = app_switch
        || args
            .first()
            .is_some_and(|arg| arg == "--capture-activation");
    let capture = match args.as_slice() {
        [flag, dir]
            if flag == "--capture"
                || activation_study
                || contrast_transition
                || slider_capture
                || preference_capture
                || recovery_capture =>
        {
            Some(std::path::PathBuf::from(dir))
        }
        _ => None,
    };
    let timing = match args.as_slice() {
        [flag, name] if flag == "--timing" && name == "bare" => Some(Mode::Bare),
        [flag, name] if flag == "--timing" && name == "glass" => Some(Mode::Glass),
        _ => None,
    };
    if !args.is_empty() && (capture.is_none() && timing.is_none() || !cfg!(target_os = "macos")) {
        eprintln!(
            "Usage: glassloom-probe [--capture DIR | --capture-recovery DIR | --capture-preferences DIR | --capture-lines DIR light|dark | --capture-settle DIR light|dark | --capture-field DIR light|dark | --capture-layer-sweep DIR light|dark | --capture-live-text DIR light|dark | --capture-photo DIR light|dark | --capture-text DIR light|dark | --capture-layers DIR light|dark | --capture-scroll DIR light|dark | --capture-texture DIR light|dark | --capture-texture-vertical DIR light|dark | --capture-uneven DIR light|dark | --capture-uneven-vertical DIR light|dark | --capture-mixed DIR light|dark | --capture-vertical DIR light|dark | --capture-trio DIR light|dark | --capture-groups DIR light|dark | --capture-group-motion DIR light|dark | --capture-indicators DIR light|dark | --capture-stepper DIR light|dark | --capture-slider-motion DIR light|dark | --capture-checkbox DIR light|dark | --capture-switch DIR light|dark | --capture-menu DIR light|dark | --capture-sheet DIR light|dark | --capture-button DIR light|dark | --capture-picker DIR light|dark | --capture-slider DIR | --capture-activation DIR | --capture-app-switch DIR | --capture-contrast-transition DIR | --timing bare|glass] (measurement requires macOS)"
        );
        std::process::exit(2);
    }

    Application::new().run(move |cx: &mut App| {
        probe_profile::install(cx);
        let bounds = Bounds::centered(None, size(px(700.), px(364.)), cx);
        let has_native = {
            #[cfg(target_os = "macos")]
            {
                mac::has_native()
            }
            #[cfg(not(target_os = "macos"))]
            {
                false
            }
        };
        #[cfg(target_os = "macos")]
        if capture.is_some() {
            if let Ok(expected) = std::env::var("GLASSLOOM_CAPTURE_CONTRAST") {
                let increased = match expected.as_str() {
                    "standard" => false,
                    "increased" => true,
                    _ => panic!("GLASSLOOM_CAPTURE_CONTRAST must be standard or increased"),
                };
                if !has_native || !mac::check_contrast(increased) {
                    eprintln!("Contrast capture requires native SwiftUI glass and {expected} contrast in the current macOS session.");
                    std::process::exit(1);
                }
            }
        }
        let preference_path = if capture.is_none() && timing.is_none() {
            strength::preference_path()
        } else {
            None
        };
        let initial_strength = preference_path
            .as_deref()
            .and_then(strength::load)
            .unwrap_or(0);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    titlebar: Some(TitlebarOptions {
                        title: Some(SharedString::new_static("Glass material probe")),
                        ..Default::default()
                    }),
                    window_min_size: Some(size(px(620.), px(300.))),
                    ..Default::default()
                },
                |_window, cx| {
                    cx.new(|cx| {
                        Probe {
                            mode: timing.unwrap_or(Mode::Glass),
                            shifted: false,
                            percent: initial_strength,
                            strength_focus: cx.focus_handle(),
                            strength_bounds: None,
                            slider_editing: false,
                            slider_comparison: slider_capture,
                            preference_path,
                            paired_opaque: (!preference_capture).then_some(false),
                            neutral: false,
                            calibration_ramp: false,
                            calibration_fill: None,
                            has_native,
                            timing_frame: timing.map(|_| 0),
                        }
                    })
                },
            )
            .unwrap();
        cx.on_window_closed(|cx| {
            if cx.windows().is_empty() {
                cx.quit();
            }
        })
        .detach();
        cx.activate(true);
        #[cfg(target_os = "macos")]
        if let Some(dir) = capture {
            if activation_study {
                assert!(
                    has_native,
                    "activation capture requires native SwiftUI glass"
                );
                cx.spawn(async move |cx| {
                    activation::capture(handle, cx, &dir, app_switch).await;
                    cx.update(|cx| cx.quit()).unwrap();
                })
                .detach();
                return;
            }
            if let Ok(appearance) = std::env::var("GLASSLOOM_REFERENCE_APPEARANCE") {
                let dark = match appearance.as_str() {
                    "light" => false,
                    "dark" => true,
                    _ => panic!("GLASSLOOM_REFERENCE_APPEARANCE must be light or dark"),
                };
                handle
                    .update(cx, |_, window, _| mac::set_capture_appearance(window, dark))
                    .unwrap();
            }
            std::fs::create_dir_all(&dir).unwrap();
            if preference_capture {
                cx.spawn(async move |cx| {
                    preferences::capture(handle, cx, &dir).await;
                    cx.update(|cx| cx.quit()).unwrap();
                })
                .detach();
                return;
            }
            if recovery_capture {
                cx.spawn(async move |cx| {
                    recovery::capture(handle, cx, &dir).await;
                    cx.update(|cx| cx.quit()).unwrap();
                })
                .detach();
                return;
            }
            if slider_capture {
                cx.spawn(async move |cx| {
                    strength::capture_slider(handle, cx, &dir).await;
                    cx.update(|cx| cx.quit()).unwrap();
                }).detach();
                return;
            }
            if contrast_transition {
                cx.spawn(async move |cx| {
                    activation::contrast_transition(handle, cx, &dir).await;
                    cx.update(|cx| cx.quit()).unwrap();
                })
                .detach();
                return;
            }
            cx.spawn(async move |cx| {
                let fixtures = [
                    ("backdrop", Mode::Bare, false, 0),
                    ("flat", Mode::Flat, false, 0),
                    ("glass", Mode::Glass, false, 0),
                    ("shifted", Mode::Glass, true, 0),
                    ("backdrop-shifted", Mode::Bare, true, 0),
                    ("appkit", Mode::Native, false, 0),
                    ("appkit-shifted", Mode::Native, true, 0),
                    ("swiftui-clear", Mode::SwiftUI, false, 0),
                    ("swiftui-clear-shifted", Mode::SwiftUI, true, 0),
                    ("gpui-regular", Mode::Glass, false, 50),
                    ("gpui-regular-shifted", Mode::Glass, true, 50),
                    ("swiftui-regular", Mode::SwiftUI, false, 50),
                    ("swiftui-regular-shifted", Mode::SwiftUI, true, 50),
                    ("steps-backdrop", Mode::Bare, false, 0),
                    ("steps-gpui-clear", Mode::Glass, false, 0),
                    ("steps-swiftui-clear", Mode::SwiftUI, false, 0),
                    ("steps-gpui-regular", Mode::Glass, false, 50),
                    ("steps-swiftui-regular", Mode::SwiftUI, false, 50),
                    ("swiftui-frosted", Mode::SwiftUI, false, 100),
                    ("steps-swiftui-frosted", Mode::SwiftUI, false, 100),
                    ("steps-gpui-frosted", Mode::Glass, false, 100),
                    ("ramp-backdrop", Mode::Bare, false, 0),
                    ("ramp-swiftui-regular", Mode::SwiftUI, false, 50),
                    ("ramp-swiftui-frosted", Mode::SwiftUI, false, 100),
                ];
                // Uniform plates isolate directional reflection from refracted detail.
                let mut rim = Vec::new();
                if std::env::var_os("GLASSLOOM_RIM_STUDY").is_some() {
                    for plate in ["303030", "888888", "e0e0e0", "2b8a85", "ramp"] {
                        for (name, mode) in [
                            ("backdrop", Mode::Bare),
                            ("swiftui-clear", Mode::SwiftUI),
                            ("gpui-clear", Mode::Glass),
                        ] {
                            if plate != "ramp" || name != "backdrop" {
                                rim.push((format!("{plate}-{name}"), mode, false, 0));
                            }
                        }
                    }
                }
                let sweep = (0..=100).step_by(5).map(|percent| {
                    (
                        format!("strength-{percent:03}"),
                        Mode::Glass,
                        false,
                        percent,
                    )
                });
                for (name, mode, shifted, percent) in fixtures
                    .into_iter()
                    .map(|(name, mode, shifted, percent)| (name.to_owned(), mode, shifted, percent))
                    .chain(rim)
                    .chain(sweep)
                {
                    if matches!(mode, Mode::Native | Mode::SwiftUI) && !has_native {
                        continue;
                    }
                    handle
                        .update(cx, |view, _, cx| {
                            view.mode = mode;
                            view.shifted = shifted;
                            if !name.starts_with("strength-") {
                                view.percent = percent;
                            }
                            view.neutral = name.starts_with("steps-");
                            view.calibration_ramp = name.starts_with("ramp-");
                            view.calibration_fill = name.split_once('-')
                                .filter(|(prefix, _)| prefix.len() == 6)
                                .and_then(|(prefix, _)| u32::from_str_radix(prefix, 16).ok());
                            cx.notify();
                        })
                        .unwrap();
                    if name.starts_with("strength-") {
                        strength::adjust_for_capture(handle, cx, percent);
                    }
                    cx.background_executor()
                        .timer(std::time::Duration::from_millis(650))
                        .await;
                    let path = dir.join(format!("{name}.png"));
                    let written = handle
                        .update(cx, |_, w, _| {
                            println!("{name}: key window = {}", w.is_window_active());
                            mac::capture(w, &path)
                        })
                        .unwrap();
                    if !written.await.unwrap_or(false) {
                        eprintln!("Could not capture {}", path.display());
                        std::process::exit(1);
                    }
                    println!("Captured {}", path.display());
                }
                strength::check_drag_for_capture(handle, cx).await;
                cx.update(|cx| cx.quit()).unwrap();
            })
            .detach();
        }
        #[cfg(not(target_os = "macos"))]
        let _ = handle;
    });
}
