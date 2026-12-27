//! Compare Glassloom controls over a photograph, with a movable sample of the material.
use glassloom::{
    GlassButton, GlassButtonSize, GlassCheckbox, GlassImage, GlassMaterial, GlassMenu,
    GlassPairMotion, GlassSegmentedPicker, GlassSheet, GlassSlider, GlassStepper, GlassSurface,
    GlassSwitch, GlassTextField, SheetAction,
    gpui::{
        App, Application, Bounds, Context, CursorStyle, Div, Entity, FocusHandle, FontWeight,
        MouseButton, MouseDownEvent, MouseMoveEvent, MouseUpEvent, Pixels, Point, Render,
        SharedString, WeakEntity, Window, WindowBounds, WindowOptions, div, linear_color_stop,
        linear_gradient, point, prelude::*, px, rgb, rgba, size,
    },
};

const TITLES: [&str; 2] = ["Black sand", "River delta"];
const PANEL: f32 = 328.;
const MARGIN: f32 = 24.;

struct Settings {
    photo: usize,
    shape: usize,
    strength: f64,
    size: f64,
    refraction: bool,
    grid: bool,
    zoom: f64,
    // A fraction of the remaining travel keeps the entire lens visible after a resize.
    position: Point<f32>,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            photo: 0,
            shape: 0,
            strength: 0.14,
            size: 3.,
            refraction: true,
            grid: false,
            zoom: 100.,
            position: point(0.5, 0.44),
        }
    }
}

struct Studio {
    photos: [GlassImage; 2],
    settings: Settings,
    caption: Entity<GlassTextField>,
    focus: FocusHandle,
    opener: FocusHandle,
    sheet: Option<GlassSheet>,
    grab: Option<Point<Pixels>>,
    lift: GlassPairMotion,
    heading_family: Option<SharedString>,
}

fn bind<T: 'static>(
    view: WeakEntity<Studio>,
    set: impl Fn(&mut Settings, T) + 'static,
) -> impl Fn(T, &mut Window, &mut App) + 'static {
    move |value, _, cx| {
        let _ = view.update(cx, |s, cx| {
            set(&mut s.settings, value);
            cx.notify();
        });
    }
}

impl Studio {
    fn heading(&self, points: f32) -> Div {
        div()
            .when_some(self.heading_family.clone(), |el, family| {
                el.font_family(family)
            })
            .font_weight(FontWeight::SEMIBOLD)
            .text_size(px(points))
    }

    fn lens(&self, w: &Window) -> (Bounds<Pixels>, Point<Pixels>, Pixels) {
        let viewport = w.viewport_size();
        let d = 80. + 20. * self.settings.size as f32;
        let (width, height, radius) = match self.settings.shape {
            0 => (d * 1.75, d * 0.75, d * 0.375),
            1 => (d, d, d * 0.5),
            _ => (d, d, d * 0.24),
        };
        let travel = point(
            (viewport.width - px(PANEL + 3. * MARGIN + width)).max(px(1.)),
            (viewport.height - px(92. + height)).max(px(1.)),
        );
        let pos = self.settings.position;
        let origin = point(px(MARGIN) + travel.x * pos.x, px(12.) + travel.y * pos.y);
        (
            Bounds::new(origin, size(px(width), px(height))),
            travel,
            px(radius),
        )
    }

    fn drag(&mut self, cursor: Point<Pixels>, w: &Window) {
        if let Some(grab) = self.grab {
            let (_, travel, _) = self.lens(w);
            let origin = cursor - grab;
            self.settings.position = point(
                ((origin.x - px(MARGIN)) / travel.x).clamp(0., 1.),
                ((origin.y - px(12.)) / travel.y).clamp(0., 1.),
            );
        }
    }

    fn release(&mut self, e: &MouseUpEvent, w: &mut Window, cx: &mut Context<Self>) {
        if self.grab.is_some() {
            self.drag(e.position, w);
            self.grab = None;
            cx.notify();
        }
    }

    fn inspector(&self, w: &Window, cx: &Context<Self>) -> impl IntoElement {
        let s = &self.settings;
        let (surface, ink) = GlassSurface::at_strength(0.58, px(32.))
            .content_backing(0.52)
            .with_adaptive_foreground(w);
        let shape = GlassSegmentedPicker::new(
            "shape",
            "Lens shape",
            ["Capsule", "Circle", "Tile"],
            s.shape,
            bind(cx.weak_entity(), |s, v| s.shape = v),
        )
        .touch_targets(size(px(91.), px(34.)));
        let strength = GlassSlider::new(
            "strength",
            "Glass strength",
            0.0..=1.0,
            s.strength,
            bind(cx.weak_entity(), |s, v| s.strength = v),
        )
        .touch_pickup(true)
        .smooth_tracking(true);
        let scale = GlassStepper::new(
            "size",
            "Lens size",
            1.0..=6.0,
            s.size,
            bind(cx.weak_entity(), |s, v| s.size = v),
        );
        let refraction = GlassSwitch::new(
            "refraction",
            "Refraction",
            s.refraction,
            bind(cx.weak_entity(), |s, v| s.refraction = v),
        );
        let grid = GlassCheckbox::new(
            "grid",
            "Show grid",
            s.grid,
            bind(cx.weak_entity(), |s, v| s.grid = v),
        );
        let view = cx.weak_entity();
        let reset = GlassButton::new("reset", "Reset", move |w, cx| {
            let _ = view.update(cx, |v, cx| {
                v.sheet = Some(GlassSheet::present(&v.opener, w, cx));
                cx.notify();
            });
        })
        .track_focus(&self.opener)
        .presenting_sheet(self.sheet.as_ref())
        .control_size(GlassButtonSize::ExtraLarge);
        let view = cx.weak_entity();
        let next = GlassButton::new("next", "Next photo", move |_, cx| {
            let _ = view.update(cx, |v, cx| {
                v.settings.photo = (v.settings.photo + 1) % v.photos.len();
                cx.notify();
            });
        })
        .control_size(GlassButtonSize::ExtraLarge)
        .prominent(true);
        let row = || div().w_full().flex().items_center().justify_between();
        let group = || div().w_full().flex().flex_col().gap(px(8.));
        div()
            .absolute()
            .right(px(MARGIN))
            .top(px(MARGIN))
            .bottom(px(MARGIN))
            .w(px(PANEL))
            .flex()
            .flex_col()
            .px(px(24.))
            .py(px(24.))
            .justify_between()
            .text_color(ink)
            .text_size(px(15.))
            .child(surface)
            .child(
                row()
                    .child(self.heading(25.).child("Glass Studio"))
                    .child(div().opacity(0.65).child("0.3")),
            )
            .child(group().child("Lens shape").child(shape))
            .child(
                group()
                    .child(
                        row()
                            .child("Glass strength")
                            .child(format!("{:.0}%", s.strength * 100.)),
                    )
                    .child(strength),
            )
            .child(
                row()
                    .child(format!("Lens size    {:.0}", s.size))
                    .child(scale),
            )
            .child(row().child("Refraction").child(refraction))
            .child(grid)
            .child(group().child("Caption").child(self.caption.clone()))
            .child(row().child(reset).child(next))
    }
}

impl Render for Studio {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let s = &self.settings;
        let viewport = w.viewport_size();
        let width = f32::from(viewport.width);
        let height = f32::from(viewport.height);
        let zoom = s.zoom as f32 / 100.;
        let (bounds, _, radius) = self.lens(w);
        // Expand around the resting frame. Using that same frame for pointer
        // offsets keeps a rapid re-grab from jumping during spring return.
        self.lift
            .set_target(px(if self.grab.is_some() { 8. } else { 0. }));
        let lift = self.lift.gap(w, cx);
        let face = bounds.dilate(lift);
        let (material, ink) = GlassSurface::at_strength(s.strength as f32, radius + lift)
            .refraction(s.refraction)
            .with_adaptive_foreground(w);
        let lens = div()
            .absolute()
            .left(face.origin.x)
            .top(face.origin.y)
            .w(face.size.width)
            .h(face.size.height)
            .id("lens")
            .cursor(CursorStyle::OpenHand)
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(move |v, e: &MouseDownEvent, w, cx| {
                    w.prevent_default();
                    v.grab = Some(e.position - bounds.origin);
                    cx.notify();
                }),
            )
            .flex()
            .items_center()
            .justify_center()
            .gap(px(5.))
            .child(material)
            .children((0..3).map(|_| {
                div()
                    .rounded_full()
                    .bg(ink)
                    .opacity(0.65)
                    .w(px(3.))
                    .h(px(16.) + lift)
            }));
        let view = cx.weak_entity();
        let place = move |x, y| {
            let view = view.clone();
            move |_: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |v, cx| {
                    v.settings.position = point(x, y);
                    cx.notify();
                });
            }
        };
        let view = cx.weak_entity();
        let preset = move |material: GlassMaterial| {
            let change = bind(view.clone(), |s, strength| s.strength = strength);
            move |w: &mut Window, cx: &mut App| change(f64::from(material.strength()), w, cx)
        };
        let menu = GlassMenu::toolbar_title("place", "Lens options")
            .strength(0.86)
            .item("Clear", preset(GlassMaterial::Clear))
            .item("Regular", preset(GlassMaterial::Regular))
            .item("Frosted", preset(GlassMaterial::Frosted))
            .separator()
            .item("Move left", place(0., 0.44))
            .item("Center lens", place(0.5, 0.44))
            .item("Move right", place(1., 0.44));
        let (bar, ink) = GlassSurface::at_strength(0.52, px(26.))
            .content_backing(0.56)
            .with_adaptive_foreground(w);
        let slider = GlassSlider::new(
            "zoom",
            "Photo zoom",
            100.0..=180.0,
            s.zoom,
            bind(cx.weak_entity(), |s, v| s.zoom = v),
        )
        .touch_pickup(true)
        .smooth_tracking(true);
        let caption = self.caption.read(cx).text().trim();
        let title = if caption.is_empty() {
            TITLES[s.photo]
        } else {
            caption
        };
        let view = cx.weak_entity();
        div()
            .relative()
            .size_full()
            .overflow_hidden()
            .bg(rgb(0x10202b))
            .track_focus(&self.focus)
            .on_key_down(GlassButton::handle_tab)
            .on_mouse_move(cx.listener(|v, e: &MouseMoveEvent, w, cx| {
                if v.grab.is_some() {
                    if e.pressed_button == Some(MouseButton::Left) {
                        v.drag(e.position, w);
                    } else {
                        v.grab = None;
                    }
                    cx.notify();
                }
            }))
            .on_mouse_up(MouseButton::Left, cx.listener(Self::release))
            .on_mouse_up_out(MouseButton::Left, cx.listener(Self::release))
            .child(
                div()
                    .absolute()
                    .left(px(width * (1. - zoom) / 2.))
                    .top(px(height * (1. - zoom) / 2.))
                    .w(px(width * zoom))
                    .h(px(height * zoom))
                    .child(self.photos[s.photo].clone().scaled_to_fill().clipped()),
            )
            .child(
                div()
                    .absolute()
                    .bottom_0()
                    .w_full()
                    .h(px(260.))
                    .bg(linear_gradient(
                        180.,
                        linear_color_stop(rgba(0x07192300), 0.),
                        linear_color_stop(rgba(0x071923ca), 1.),
                    )),
            )
            .when(s.grid, |root| {
                root.children((1..(width / 36.).ceil() as usize).map(|i| {
                    div()
                        .absolute()
                        .left(px(i as f32 * 36.))
                        .h_full()
                        .w(px(1.))
                        .bg(rgba(0xffffff77))
                }))
                .children((1..(height / 36.).ceil() as usize).map(|i| {
                    div()
                        .absolute()
                        .top(px(i as f32 * 36.))
                        .w_full()
                        .h(px(1.))
                        .bg(rgba(0xffffff77))
                }))
            })
            .child(
                div()
                    .absolute()
                    .left(px(32.))
                    .bottom(px(100.))
                    .w(px(width - PANEL - 88.))
                    .text_color(rgb(0xffffff))
                    .child(
                        self.heading(13.)
                            .child(format!("ICELAND     /     {:02}   of   02", s.photo + 1)),
                    )
                    .child(self.heading(44.).truncate().child(title.to_string())),
            )
            .child(lens)
            .child(div().absolute().left(px(28.)).top(px(24.)).child(menu))
            .child(
                div()
                    .absolute()
                    .left(px(32.))
                    .bottom(px(28.))
                    .w(px(360.))
                    .h(px(52.))
                    .flex()
                    .items_center()
                    .px(px(20.))
                    .gap(px(16.))
                    .text_color(ink)
                    .text_size(px(15.))
                    .child(bar)
                    .child("Zoom")
                    .child(div().flex_1().child(slider))
                    .child(div().w(px(44.)).child(format!("{:.0}%", s.zoom))),
            )
            .child(self.inspector(w, cx))
            .when(self.grab.is_some(), |root| {
                root.child(
                    div()
                        .absolute()
                        .inset_0()
                        .occlude()
                        .cursor(CursorStyle::ClosedHand),
                )
            })
            .when_some(self.sheet.as_ref(), |root, sheet| {
                root.child(sheet.confirmation(
                    "Reset view?",
                    "Restore the original photo, caption and lens settings.",
                    "Reset",
                    move |choice, _, cx| {
                        let _ = view.update(cx, |v, cx| {
                            v.sheet = None;
                            if let SheetAction::Confirm = choice {
                                v.settings = Settings::default();
                                v.caption.update(cx, |field, cx| field.set_text("", cx));
                            }
                            cx.notify();
                        });
                    },
                ))
            })
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(980.), px(640.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size(px(830.), px(590.))),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass Studio — Glassloom 0.3");
                let photos = [
                    include_bytes!("fieldwork/coast.jpg").as_slice(),
                    include_bytes!("fieldwork/river.jpg").as_slice(),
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
                    let caption = cx.new(|cx| GlassTextField::new("Custom title", window, cx));
                    cx.observe(&caption, |_, _, cx| cx.notify()).detach();
                    cx.observe_window_activation(window, |viewer: &mut Studio, w, cx| {
                        if !w.is_window_active() && viewer.grab.take().is_some() {
                            cx.notify();
                        }
                    })
                    .detach();
                    // Resolve Linux's installed family once. Requesting a weight on
                    // a missing default family can fall back to a regular face.
                    #[cfg(gpui_accesskit)]
                    let heading_family = {
                        let fonts = window.text_system();
                        let id = fonts.resolve_font(&Default::default());
                        fonts.get_font_for_id(id).map(|font| font.family)
                    };
                    #[cfg(not(gpui_accesskit))]
                    let heading_family = None;
                    Studio {
                        photos,
                        heading_family,
                        lift: GlassPairMotion::new(px(0.)),
                        settings: Settings::default(),
                        caption,
                        focus,
                        opener: cx.focus_handle(),
                        sheet: None,
                        grab: None,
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
