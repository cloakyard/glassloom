//! Capture the consuming toolbar example on the same layout sweep as the native reference.
#[path = "../crates/gpui-liquidglass/examples/toolbar/pair.rs"]
mod pair;
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, canvas, div,
    fill, point, prelude::*, px, rgb, size,
};
use std::{path::PathBuf, time::Duration};

struct Specimen {
    bare: bool,
    gap: f32,
    stripes: u8,
    actions: [u32; 2],
}
impl Render for Specimen {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let mut column = div().size_full().flex().flex_col();
        for (row, spacing) in [0., 16., 32., 32.].into_iter().enumerate() {
            let diameter = if row == 3 { 60. } else { 44. };
            let view = cx.weak_entity();
            let stripes = self.stripes;
            column = column.child(
                div()
                    .id(row)
                    .relative()
                    .w(px(320.))
                    .h(px(80.))
                    .flex_none()
                    .overflow_hidden()
                    .flex()
                    .items_center()
                    .justify_center()
                    .bg(rgb(if row == 3 { 0xa3617a } else { 0x388fa3 }))
                    .when(stripes > 0, |el| {
                        el.child(
                            canvas(
                                |_, _, _| (),
                                move |b, _, w, _| {
                                    for i in 0..20 {
                                        let x = (16 * i + if stripes == 1 { 0 } else { 8 }) as f32;
                                        w.paint_quad(fill(
                                            Bounds::new(
                                                b.origin + point(px(x), px(0.)),
                                                size(px(16.), b.size.height),
                                            ),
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
                        el.child(pair::toolbar_pair(
                            diameter,
                            self.gap,
                            spacing,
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
pub fn run(directory: PathBuf, dark: bool) {
    std::fs::create_dir_all(&directory).unwrap();
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(320.), px(320.)), cx);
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
                        bare: true,
                        gap: 48.,
                        stripes: 0,
                        actions: [0; 2],
                    })
                },
            )
            .unwrap();
        cx.activate(true);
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
                        v.gap = gap;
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
            let mut rows = String::from("decrease,increase\n");
            for x in [134., 160., 186.] {
                for phase in [0, 2] {
                    handle
                        .update(cx, |_, w, _| {
                            crate::mac::strength_pointer(w, phase, point(px(x), px(200.)))
                        })
                        .unwrap();
                    cx.background_executor()
                        .timer(Duration::from_millis(80))
                        .await;
                }
                let [left, right] = handle.read_with(cx, |v, _| v.actions).unwrap();
                rows.push_str(&format!("{left},{right}\n"));
            }
            std::fs::write(directory.join("actions.csv"), rows).unwrap();
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
