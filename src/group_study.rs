//! Capture the consuming toolbar example on the same layout sweep as the native reference.
#[path = "../crates/gpui-liquidglass/examples/toolbar/pair.rs"]
mod pair;
use gpui::{
    App, Application, Axis, Bounds, Context, Render, Window, WindowBounds, WindowOptions, canvas,
    div, fill, point, prelude::*, px, rgb, size,
};
use gpui_liquidglass::GlassPairMotion;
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
    stripes: u8,
    actions: Vec<u32>,
    app_reduced_motion: bool,
}
impl Render for Specimen {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let gap = self.motion.gap(window, cx).into();
        let vertical = self.axis == Axis::Vertical;
        let mut column = div()
            .w_full()
            .h(px(320.))
            .flex()
            .when(!vertical, |el| el.flex_col())
            .items_center()
            .justify_center();
        for (row, spacing) in [0., 16., 32., 32.].into_iter().enumerate() {
            let diameter = if row == 3 { 60. } else { 44. };
            let sizes = [[44.; 3], [36., 60., 44.], [60., 36., 52.], [52., 40., 64.]];
            let diameters = if self.mixed {
                sizes[row]
            } else {
                [diameter; 3]
            };
            let view = cx.weak_entity();
            let stripes = self.stripes;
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
                    .when(stripes > 0, |el| {
                        el.child(
                            canvas(
                                |_, _, _| (),
                                move |b, _, w, _| {
                                    for i in 0..20 {
                                        let x = (16 * i + if stripes == 1 { 0 } else { 8 }) as f32;
                                        w.paint_quad(fill(
                                            if vertical {
                                                Bounds::new(
                                                    b.origin + point(px(0.), px(x)),
                                                    size(b.size.width, px(16.)),
                                                )
                                            } else {
                                                Bounds::new(
                                                    b.origin + point(px(x), px(0.)),
                                                    size(px(16.), b.size.height),
                                                )
                                            },
                                            rgb(if i % 2 == 0 { 0xf29e26 } else { 0x2e548c }),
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
                            gap,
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
        view.motion.set_target(px(gap as f32));
        if view.app_reduced_motion {
            view.motion.finish();
        }
        cx.notify();
    });
}

pub fn run(directory: PathBuf, dark: bool, flag: &str) {
    let animated = flag == "--capture-group-motion";
    let vertical = flag == "--capture-vertical";
    let mixed = vertical || flag == "--capture-mixed";
    let trio = mixed || flag == "--capture-trio";
    std::fs::create_dir_all(&directory).unwrap();
    Application::new().run(move |cx: &mut App| {
        // Reserve a side margin so macOS titlebar buttons stay outside the measured image.
        let margin = if trio { 64. } else { 0. };
        let bounds = Bounds::centered(None, size(px(320. + 2. * margin), px(320.)), cx);
        let handle = cx
            .open_window(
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
                        motion: GlassPairMotion::new(px(32.)),
                        stripes: 0,
                        app_reduced_motion: std::env::var("GPUI_GLASS_APP_REDUCED").as_deref()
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
                            Box::into_raw(context).cast(),
                            change_gap,
                        )
                    };
                })
                .unwrap();
            return;
        }
        cx.spawn(async move |cx| {
            for entry in include_str!("../reference/groups/cases.csv")
                .lines()
                .skip(1)
            {
                let mut fields = entry.split(',');
                let name = fields.next().unwrap();
                let gap = fields.next().unwrap().parse().unwrap();
                let stripes = fields.next().unwrap().parse().unwrap();
                handle
                    .update(cx, |v, _, cx| {
                        v.motion = GlassPairMotion::new(px(gap));
                        v.stripes = stripes;
                        v.bare = name == "backdrop";
                        cx.notify();
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(360))
                    .await;
                let captured = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &directory.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(captured.await.unwrap(), "capture {name}");
            }
            let (mut rows, clicks): (String, &[f32]) = if trio {
                (
                    "decrease,reset,increase\n".into(),
                    if mixed {
                        &[100., 122., 156., 190., 216.]
                    } else {
                        &[108., 134., 160., 186., 212.]
                    },
                )
            } else {
                ("decrease,increase\n".into(), &[134., 160., 186.])
            };
            let cross = if mixed { 120. } else { 200. };
            for &position in clicks {
                let (x, y) = if vertical {
                    (cross, position)
                } else {
                    (position, cross)
                };
                for phase in [0, 2] {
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
            std::fs::write(directory.join("actions.csv"), rows).unwrap();
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
