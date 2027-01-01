//! Capture the consuming toolbar example on the same layout sweep as the native reference.
#[path = "../crates/glassloom/examples/calibration/layer_pair.rs"]
mod layer_pair;
#[path = "../crates/glassloom/examples/toolbar/pair.rs"]
mod pair;
use glassloom::GlassPairMotion;
use gpui::{
    App, Axis, Bounds, Context, Render, Window, WindowBounds, WindowOptions, canvas, div, fill,
    point, prelude::*, px, rgb, size,
};
use std::{
    ffi::{CString, c_char, c_void},
    path::PathBuf,
    time::Duration,
};

struct Specimen {
    axis: Axis,
    mixed: bool,
    bare: bool,
    motion: GlassPairMotion,
    second_gap: Option<f32>,
    stripe_width: i32,
    stripe_offset: i32,
    wrap_stripes: bool,
    varied: bool,
    live: bool,
    line_background: Option<&'static str>,
    dark: bool,
    artwork: Option<std::sync::Arc<gpui::RenderImage>>,
    layers: Vec<i32>,
    actions: Vec<u32>,
    app_reduced_motion: bool,
}
impl Render for Specimen {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let gap = f32::from(self.motion.gap(window, cx));
        let vertical = self.axis == Axis::Vertical;
        let mut column = div()
            .w_full()
            .h(px(320.))
            .flex()
            .when(!vertical, |el| el.flex_col())
            .items_center()
            .justify_center();
        if self.line_background.is_some() || self.live || self.artwork.is_some() {
            let offset = self.stripe_offset as f32;
            let mut scene = column.relative().overflow_hidden();
            if let Some(background) = self.line_background {
                let (paper, ink) = match background {
                    "slate" => (0x354f7a, 0xf4df90),
                    "sand" => (0xe7c797, 0x273b60),
                    _ => unreachable!(),
                };
                let width = self.stripe_width as f32;
                scene = scene.bg(rgb(paper)).child(
                    div()
                        .absolute()
                        .top_0()
                        .left(px(160. - width / 2.))
                        .w(px(width))
                        .h_full()
                        .bg(rgb(ink)),
                );
            } else if self.live {
                let mut page = div()
                    .absolute()
                    .left(px(10.))
                    .top(px(132. - offset))
                    .w(px(300.))
                    .h(px(200.))
                    .pl(px(10.))
                    .font_family("Menlo")
                    .text_size(px(14.))
                    .line_height(px(20.))
                    .text_color(rgb(if self.dark { 0xf0f0f0 } else { 0x1c1c1c }))
                    .bg(rgb(if self.dark { 0x1c1c1c } else { 0xf7f7f7 }));
                for line in include_str!("../reference/groups/live.txt").lines() {
                    page = page.child(div().h(px(20.)).child(line));
                }
                scene = scene.child(page);
            } else if let Some(image) = self.artwork.clone() {
                let dimensions = image.size(0);
                let width = dimensions.width.0 as f32 * 0.5;
                let height = dimensions.height.0 as f32 * 0.5;
                scene = scene.child(
                    canvas(
                        |_, _, _| (),
                        move |b, _, window, _| {
                            let bounds = Bounds::new(
                                b.origin
                                    + point(
                                        px((160. - width / 2.).floor()),
                                        px((232. - height / 2.).floor() - offset),
                                    ),
                                size(px(width), px(height)),
                            );
                            window
                                .paint_image(bounds, bounds, Default::default(), image, 0, false)
                                .unwrap();
                        },
                    )
                    .absolute()
                    .inset_0()
                    .size_full(),
                );
            }
            let center = (160., 200.);
            for &side in &self.layers {
                let view = cx.weak_entity();
                scene = scene.child(layer_pair::group(center, side, gap, move |i, _, cx| {
                    let _ = view.update(cx, |view, _| view.actions[i] += 1);
                }));
            }
            return scene.when(!self.layers.contains(&0), |el| {
                el.child(layer_pair::marker(center))
            });
        }
        for (row, spacing) in [0., 16., 32., 32.].into_iter().enumerate() {
            let diameter = if row == 3 { 60. } else { 44. };
            let sizes = [[44.; 3], [36., 60., 44.], [60., 36., 52.], [52., 40., 64.]];
            let diameters = if self.mixed {
                sizes[row]
            } else {
                [diameter; 3]
            };
            let view = cx.weak_entity();
            let width = self.stripe_width;
            let offset = self.stripe_offset;
            let wrap = self.wrap_stripes;
            let palette: &[u32] = if self.varied {
                &[
                    0x24324b, 0xf2ede0, 0x158f81, 0xb495d9, 0x953855, 0x60c9e7, 0xf7cd5b, 0x46444a,
                ]
            } else {
                &[0xf29e26, 0x2e548c]
            };
            column = column.child(
                div()
                    .id(row)
                    .relative()
                    .w(px(if vertical { 80. } else { 320. }))
                    .h(px(if vertical { 320. } else { 80. }))
                    .flex_none()
                    .overflow_hidden()
                    .flex()
                    .items_center()
                    .justify_center()
                    .bg(rgb(if row == 3 {
                        0xa3617a
                    } else if self.mixed {
                        0x1f596b
                    } else {
                        0x388fa3
                    }))
                    .when(width > 0, |el| {
                        el.child(
                            canvas(
                                |_, _, _| (),
                                move |b, _, w, _| {
                                    let start = if wrap { -2 } else { 0 };
                                    for i in start..320 / width {
                                        let x = (width * i + offset) as f32;
                                        w.paint_quad(fill(
                                            if vertical {
                                                Bounds::new(
                                                    b.origin + point(px(0.), px(x)),
                                                    size(b.size.width, px(width as f32)),
                                                )
                                            } else {
                                                Bounds::new(
                                                    b.origin + point(px(x), px(0.)),
                                                    size(px(width as f32), b.size.height),
                                                )
                                            },
                                            rgb(palette
                                                [i.rem_euclid(palette.len() as i32) as usize]),
                                        ));
                                    }
                                },
                            )
                            .absolute()
                            .inset_0()
                            .size_full(),
                        )
                    })
                    .when(!self.bare, |el| {
                        el.child(pair::toolbar(
                            self.axis,
                            &diameters[..self.actions.len()],
                            [gap, self.second_gap.unwrap_or(gap)],
                            if self.mixed { 32. } else { spacing },
                            move |i, _, cx| {
                                let _ = view.update(cx, |view, _| view.actions[i] += 1);
                            },
                        ))
                    }),
            );
        }
        column
    }
}
unsafe extern "C" {
    fn probe_start_group_motion(
        view: *mut c_void,
        path: *const c_char,
        scrolling: u8,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32),
    );
}

type Replay = (gpui::WindowHandle<Specimen>, gpui::AsyncApp);

extern "C" fn change_gap(context: *mut c_void, gap: i32) {
    // Swift calls synchronously on the main actor and releases the handle after its last frame.
    if gap < 0 {
        unsafe { drop(Box::from_raw(context.cast::<Replay>())) };
        return;
    }
    let (handle, cx) = unsafe { &mut *context.cast::<Replay>() };
    let _ = handle.update(cx, |view, _, cx| {
        if view.wrap_stripes {
            view.stripe_offset = if view.artwork.is_some() || view.live {
                gap
            } else {
                gap % 32
            };
            cx.notify();
            return;
        }
        view.motion.set_target(px(gap as f32));
        if view.app_reduced_motion {
            view.motion.finish();
        }
        cx.notify();
    });
}

pub fn run(directory: PathBuf, dark: bool, flag: &str) {
    let lines = flag == "--capture-lines";
    let sweep = flag == "--capture-layer-sweep";
    let field = sweep || flag == "--capture-field";
    let settle = flag == "--capture-settle";
    let live = settle || flag == "--capture-live-text";
    let layers = flag == "--capture-layers" || field || lines;
    let artwork = match flag {
        "--capture-layers" | "--capture-photo" => Some("coffee"),
        "--capture-text" if dark => Some("page-dark"),
        "--capture-text" => Some("page-light"),
        _ => None,
    };
    let scrolling = live || flag == "--capture-scroll" || (artwork.is_some() && !layers);
    let animated = scrolling || flag == "--capture-group-motion";
    let uneven = matches!(flag, "--capture-uneven" | "--capture-uneven-vertical");
    let texture = matches!(flag, "--capture-texture" | "--capture-texture-vertical");
    let vertical = matches!(
        flag,
        "--capture-vertical" | "--capture-uneven-vertical" | "--capture-texture-vertical"
    );
    let mixed = texture || uneven || vertical || flag == "--capture-mixed";
    let trio = mixed || flag == "--capture-trio";
    std::fs::create_dir_all(&directory).unwrap();
    gpui_platform::application().run(move |cx: &mut App| {
        if sweep {
            crate::probe_profile::install(cx);
        }
        let mut photos = std::collections::HashMap::new();
        if field {
            for name in ["coffee", "chelsea", "rocket", "text"] {
                let file = match name {
                    "text" if !sweep => continue,
                    "text" if dark => "page-dark",
                    "text" => "page-light",
                    _ => name,
                };
                let bytes = std::fs::read(format!("reference/groups/{file}.png")).unwrap();
                photos.insert(
                    name,
                    gpui::Image::from_bytes(gpui::ImageFormat::Png, bytes)
                        .to_image_data(cx.svg_renderer())
                        .unwrap(),
                );
            }
        }
        let artwork = artwork.map(|name| {
            let bytes = std::fs::read(format!("reference/groups/{name}.png")).unwrap();
            gpui::Image::from_bytes(gpui::ImageFormat::Png, bytes)
                .to_image_data(cx.svg_renderer())
                .unwrap()
        });
        // Reserve a side margin so macOS titlebar buttons stay outside the measured image.
        let margin = if trio { 64. } else { 0. };
        let bounds = Bounds::centered(None, size(px(320. + 2. * margin), px(320.)), cx);
        let handle = cx
            .open_window_sync(
                WindowOptions {
                    titlebar: None,
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|_| Specimen {
                        axis: if vertical {
                            Axis::Vertical
                        } else {
                            Axis::Horizontal
                        },
                        mixed,
                        bare: !animated,
                        motion: GlassPairMotion::new(px(if scrolling { 8. } else { 32. })),
                        second_gap: None,
                        stripe_width: if scrolling { 16 } else { 0 },
                        stripe_offset: 0,
                        wrap_stripes: texture || scrolling,
                        varied: false,
                        artwork,
                        live: live || field,
                        line_background: lines.then_some("slate"),
                        dark,
                        layers: vec![0],
                        app_reduced_motion: std::env::var("GLASSLOOM_APP_REDUCED").as_deref()
                            == Ok("1"),
                        actions: vec![0; if trio { 3 } else { 2 }],
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        if animated {
            let context = Box::new((handle, cx.to_async()));
            handle
                .update(cx, |_, w, _| {
                    let path = CString::new(directory.as_os_str().as_encoded_bytes()).unwrap();
                    unsafe {
                        probe_start_group_motion(
                            crate::mac::host(w),
                            path.as_ptr(),
                            if settle { 2 } else { u8::from(scrolling) },
                            Box::into_raw(context).cast(),
                            change_gap,
                        )
                    };
                })
                .unwrap();
            return;
        }
        cx.spawn(async move |cx| {
            let cases = if sweep {
                include_str!("../reference/groups/layer-sweep.csv")
            } else if lines {
                include_str!("../reference/groups/lines.csv")
            } else if field {
                include_str!("../reference/groups/field.csv")
            } else if layers {
                include_str!("../reference/groups/layers.csv")
            } else if texture {
                include_str!("../reference/groups/texture.csv")
            } else if uneven {
                include_str!("../reference/groups/gaps.csv")
            } else {
                include_str!("../reference/groups/cases.csv")
            };
            let mut rows = String::from(if trio {
                "decrease,reset,increase\n"
            } else {
                "decrease,increase\n"
            });
            let layout = if uneven {
                "uneven"
            } else if mixed {
                "mixed"
            } else if trio {
                "trio"
            } else {
                "pair"
            };
            let pointers = include_str!("../reference/groups/pointers.csv")
                .lines()
                .skip(1)
                .map(|line| line.split(',').collect::<Vec<_>>())
                .filter(|p| p[0] == layout)
                .collect::<Vec<_>>();
            for entry in cases.lines().skip(1) {
                let mut fields = entry.split(',');
                let name = fields.next().unwrap();
                let first = fields.next().unwrap();
                let gap = if sweep {
                    fields.next().unwrap().parse().unwrap()
                } else if field || lines {
                    8.
                } else {
                    first.parse().unwrap()
                };
                let stripes: i32 = fields.next().unwrap_or("0").parse().unwrap();
                let second_gap = fields.next().map(|v| v.parse().unwrap());
                let offset = fields.next().map(|s| s.parse().unwrap());
                let varied = fields.next() == Some("varied");
                handle
                    .update(cx, |v, _, cx| {
                        v.motion = GlassPairMotion::new(px(gap));
                        v.stripe_width = if texture {
                            stripes
                        } else if stripes > 0 {
                            16
                        } else {
                            0
                        };
                        v.varied = varied;
                        v.stripe_offset = offset.unwrap_or(if stripes == 2 { 8 } else { 0 });
                        v.second_gap = second_gap;
                        if lines {
                            v.line_background = name.split('-').next();
                            v.stripe_width = first.parse().unwrap();
                        } else if field {
                            let scene = name.split('-').next().unwrap();
                            v.live = scene == "live";
                            v.artwork = photos.get(scene).cloned();
                            v.stripe_offset = first.parse().unwrap();
                        }
                        if layers {
                            v.layers = name
                                .split('-')
                                .filter_map(|part| match part {
                                    "left" => Some(-1),
                                    "right" => Some(1),
                                    _ => None,
                                })
                                .collect();
                        }
                        v.bare = name == "backdrop";
                        cx.notify();
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(
                        if layers
                            && (name == "backdrop"
                                || name == "coffee-000-bare"
                                || name == "live-00-bare"
                                || name == "slate-00-bare")
                        {
                            750
                        } else if !texture && !field && !lines {
                            360
                        } else if name == "w16-00" {
                            750
                        } else {
                            180
                        },
                    ))
                    .await;
                let captured = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &directory.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(captured.await.unwrap(), "capture {name}");
                for probe in pointers.iter().filter(|p| p[1] == name) {
                    let cross: f32 = probe[2].parse().unwrap();
                    let path: Vec<f32> = probe[3]
                        .split_whitespace()
                        .map(|v| v.parse().unwrap())
                        .collect();
                    let down = std::iter::once((0, path[0]));
                    let drags = path.iter().skip(1).map(|&position| (1, position));
                    let up = std::iter::once((2, *path.last().unwrap()));
                    for (phase, position) in down.chain(drags).chain(up) {
                        let (x, y) = if vertical {
                            (cross, position)
                        } else {
                            (position, cross)
                        };
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::strength_pointer(w, phase, point(px(x + margin), px(y)))
                            })
                            .unwrap();
                        cx.background_executor()
                            .timer(Duration::from_millis(80))
                            .await;
                    }
                    let counts = handle
                        .read_with(cx, |v, _| {
                            v.actions
                                .iter()
                                .map(u32::to_string)
                                .collect::<Vec<_>>()
                                .join(",")
                        })
                        .unwrap();
                    rows.push_str(&counts);
                    rows.push('\n');
                }
            }
            std::fs::write(directory.join("actions.csv"), rows).unwrap();
            cx.update(|cx| cx.quit());
        })
        .detach();
    });
}
