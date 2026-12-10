//! A two-photo contact sheet with a floating magnification slider and per-photo picks.
use glassloom::{
    GlassButton, GlassButtonSize, GlassImage, GlassMaterial, GlassSlider, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, CursorStyle, FocusHandle, MouseButton, MouseDownEvent,
        MouseMoveEvent, MouseUpEvent, Pixels, Render, Window, WindowBounds, WindowOptions, canvas,
        div, linear_color_stop, linear_gradient, prelude::*, px, rgb, rgba, size,
    },
};

const TITLES: [&str; 2] = ["River delta", "Black sand"];
const HEADER: f32 = 56.0;
const MIN_ZOOM: f64 = 100.;
const MAX_ZOOM: f64 = 180.;

struct Fieldwork {
    photos: [GlassImage; 2],
    current: usize,
    picked: [bool; 2],
    zoom: f64,
    focus: FocusHandle,
    scrub: Option<(Pixels, f64)>,
}

impl Fieldwork {
    fn scrub_to(&mut self, x: Pixels) {
        if let Some((origin, initial_zoom)) = self.scrub {
            self.zoom = (initial_zoom + f64::from(f32::from(x - origin))).clamp(MIN_ZOOM, MAX_ZOOM);
        }
    }

    fn release_scrub(&mut self, event: &MouseUpEvent, _: &mut Window, cx: &mut Context<Self>) {
        if self.scrub.is_some() {
            self.scrub_to(event.position.x);
            self.scrub = None;
            cx.notify();
        }
    }
}

impl Render for Fieldwork {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let next = GlassButton::new("browse", "Next photo", move |_, cx| {
            let _ = view.update(cx, |viewer, cx| {
                viewer.current = (viewer.current + 1) % viewer.photos.len();
                viewer.zoom = MIN_ZOOM;
                cx.notify();
            });
        });
        let view = cx.weak_entity();
        let label = if self.picked[self.current] {
            "Kept ✓"
        } else {
            "Keep photo"
        };
        let keep = GlassButton::new("keep", label, move |_, cx| {
            let _ = view.update(cx, |viewer, cx| {
                viewer.picked[viewer.current] = !viewer.picked[viewer.current];
                cx.notify();
            });
        });
        let view = cx.weak_entity();
        let zoom = GlassSlider::new(
            "zoom",
            "Zoom",
            MIN_ZOOM..=MAX_ZOOM,
            self.zoom,
            move |value, _, cx| {
                let _ = view.update(cx, |viewer, cx| {
                    viewer.zoom = value;
                    cx.notify();
                });
            },
        );
        let viewport = window.viewport_size();
        let width = f32::from(viewport.width);
        let height = (f32::from(viewport.height) - HEADER).max(1.);
        let factor = self.zoom as f32 / 100.;
        let paper = rgb(0xf8f6ef);
        let (lens, foreground) =
            GlassSurface::new(GlassMaterial::Regular, px(24.)).with_adaptive_foreground(window);
        let slider = div()
            .relative()
            .w(px(236.))
            .h(px(48.))
            .flex()
            .items_center()
            .gap(px(10.))
            .px(px(16.))
            .text_color(foreground)
            .child(lens)
            .child(
                div()
                    .id("scrub-zoom")
                    .w(px(47.))
                    .cursor(CursorStyle::ResizeLeftRight)
                    .on_mouse_down(
                        MouseButton::Left,
                        cx.listener(|viewer, event: &MouseDownEvent, w, cx| {
                            w.prevent_default();
                            viewer.scrub = Some((event.position.x, viewer.zoom));
                            cx.notify();
                        }),
                    )
                    .text_size(px(16.))
                    .child(format!("{:.0}%", self.zoom)),
            )
            .child(div().flex_1().child(zoom));
        let picked = self.picked.iter().filter(|picked| **picked).count();
        let header = div()
            .h(px(HEADER))
            .w_full()
            .px(px(24.))
            .flex()
            .items_center()
            .justify_between()
            .bg(paper)
            .text_color(rgb(0x172d2c))
            .child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(18.))
                    .child(
                        div()
                            .font_family("Georgia")
                            .italic()
                            .text_size(px(26.))
                            .child("Fieldwork"),
                    )
                    .child(div().w(px(1.)).h(px(20.)).bg(rgb(0xb6bfb7)))
                    .child(div().text_size(px(15.)).child("Iceland")),
            )
            .child(div().text_size(px(16.)).child(format!("{picked} kept")));
        let photo = div()
            .relative()
            .flex_1()
            .w_full()
            .overflow_hidden()
            .child(
                div()
                    .absolute()
                    .left(px(width * (1. - factor) / 2.))
                    .top(px(height * (1. - factor) / 2.))
                    .w(px(width * factor))
                    .h(px(height * factor))
                    .child(self.photos[self.current].clone().scaled_to_fill().clipped()),
            )
            .child(
                div()
                    .absolute()
                    .bottom_0()
                    .w_full()
                    .h(px(140.))
                    .bg(linear_gradient(
                        180.,
                        linear_color_stop(rgba(0x091b2300), 0.),
                        linear_color_stop(rgba(0x091b2399), 1.),
                    )),
            )
            .child(
                div()
                    .absolute()
                    .left(px(24.))
                    .bottom(px(24.))
                    .text_color(paper)
                    .child(
                        div()
                            .text_size(px(13.))
                            .child(format!("{:02}  /  02", self.current + 1)),
                    )
                    .child(
                        div()
                            .font_family("Georgia")
                            .italic()
                            .text_size(px(36.))
                            .child(TITLES[self.current]),
                    ),
            )
            .child(
                div()
                    .absolute()
                    .right(px(24.))
                    .bottom(px(27.))
                    .flex()
                    .items_center()
                    .gap(px(12.))
                    .child(slider)
                    .child(next.control_size(GlassButtonSize::ExtraLarge))
                    .child(
                        keep.control_size(GlassButtonSize::ExtraLarge)
                            .prominent(self.picked[self.current]),
                    ),
            );
        div()
            .size_full()
            .relative()
            .on_mouse_up(MouseButton::Left, cx.listener(Self::release_scrub))
            .on_mouse_up_out(MouseButton::Left, cx.listener(Self::release_scrub))
            .track_focus(&self.focus)
            .on_key_down(GlassButton::handle_tab)
            .flex()
            .flex_col()
            .bg(paper)
            .child(header)
            .child(photo)
            .when(self.scrub.is_some(), |root| {
                let viewer = cx.weak_entity();
                root.child(
                    div()
                        .absolute()
                        .inset_0()
                        .occlude()
                        .cursor(CursorStyle::ResizeLeftRight)
                        .child(
                            canvas(
                                |_, _, _| (),
                                move |_, _, w, _| {
                                    w.on_mouse_event(move |e: &MouseMoveEvent, phase, _, cx| {
                                        if phase.capture() {
                                            let _ = viewer.update(cx, |view, cx| {
                                                if e.pressed_button == Some(MouseButton::Left) {
                                                    view.scrub_to(e.position.x);
                                                } else {
                                                    view.scrub = None;
                                                }
                                                cx.notify();
                                            });
                                        }
                                    });
                                },
                            )
                            .size_full(),
                        ),
                )
            })
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(900.), px(540.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size(px(760.), px(420.))),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Fieldwork");
                let photos = [
                    include_bytes!("fieldwork/river.jpg").as_slice(),
                    include_bytes!("fieldwork/coast.jpg").as_slice(),
                ]
                .map(|jpeg| {
                    let image = image::load_from_memory(jpeg)
                        .expect("embedded landscape")
                        .into_rgba8();
                    GlassImage::from_rgba8(image.width(), image.height(), 1., image.into_raw(), cx)
                        .expect("RGBA landscape")
                });
                let focus = cx.focus_handle().tab_stop(false);
                GlassButton::focus_for_navigation(&focus, window, cx);
                cx.new(|cx| {
                    cx.observe_window_activation(window, |viewer: &mut Fieldwork, w, cx| {
                        if !w.is_window_active() && viewer.scrub.take().is_some() {
                            cx.notify();
                        }
                    })
                    .detach();
                    Fieldwork {
                        photos,
                        current: 0,
                        picked: [false; 2],
                        zoom: MIN_ZOOM,
                        focus,
                        scrub: None,
                    }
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
