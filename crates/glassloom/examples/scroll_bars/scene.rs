use glassloom::{
    GlassButton, GlassColor, GlassGeometryReader, GlassInspector, GlassLayoutDirection,
    GlassMaterialThickness, GlassSafeAreaBar, GlassScrollAnchor, GlassScrollEdgeStyle,
    GlassScrollReader, GlassScrollView, GlassSlider, GlassSwitch,
    gpui::{
        Context, FocusHandle, FontWeight, KeyDownEvent, Pixels, Render, Window, div, prelude::*,
        px, rgb, size,
    },
};

const COLORS: [u32; 6] = [0x217e92, 0xd87639, 0x6557a2, 0xc14e75, 0x328663, 0x4666aa];
const COUNT: usize = 48;
pub const MIN_WIDTH: f32 = 164.;
pub const MAX_WIDTH: f32 = 280.;
const INITIAL_WIDTH: f32 = 200.;

struct Study {
    width: Pixels,
    edits: std::rc::Rc<std::cell::Cell<usize>>,
}

pub struct Samples {
    root: FocusHandle,
    details: FocusHandle,
    done: FocusHandle,
    inspector: GlassInspector,
    save_width: std::rc::Rc<dyn Fn(Pixels)>,
    scroll: GlassScrollReader,
    style: GlassScrollEdgeStyle,
    strength: f64,
    opaque: bool,
    rtl: bool,
    selected: usize,
    horizontal: bool,
    wide_bars: bool,
    eager: bool,
    study: Option<Study>,
}

impl Samples {
    pub fn new(
        w: &mut Window,
        cx: &mut Context<Self>,
        saved: Option<Pixels>,
        save: impl Fn(Pixels) + 'static,
    ) -> Self {
        let save_width = std::rc::Rc::new(save);
        let on_resize = save_width.clone();
        let root = cx.focus_handle();
        #[cfg(gpui_accesskit)]
        w.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&root);
        Self {
            root,
            details: cx.focus_handle().tab_stop(true),
            done: cx.focus_handle().tab_stop(true),
            inspector: GlassInspector::new()
                .column_width(
                    px(MIN_WIDTH),
                    saved.unwrap_or(px(INITIAL_WIDTH)),
                    px(MAX_WIDTH),
                )
                .content_minimum(px(160.))
                .on_resize(move |next, _, _| {
                    println!("resized inspector {}", f32::from(next));
                    on_resize(next);
                }),
            save_width,
            scroll: GlassScrollReader::new(),
            style: GlassScrollEdgeStyle::Soft,
            strength: 0.5,
            opaque: false,
            rtl: false,
            selected: 0,
            horizontal: false,
            wide_bars: false,
            eager: false,
            study: None,
        }
    }

    // Exercise the same bounded view on all hosts without resizing their
    // outer windows or reading a saved layout from the user's profile.
    pub fn study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let edits = std::rc::Rc::new(std::cell::Cell::new(0));
        let observed = edits.clone();
        let mut scene = Self::new(w, cx, None, move |_| observed.set(observed.get() + 1));
        scene.study = Some(Study {
            width: px(720.),
            edits,
        });
        scene
    }

    pub fn snapshot(&self) -> serde_json::Value {
        serde_json::json!({
            "width": self.study.as_ref().map(|s| f32::from(s.width)),
            "preferred": f32::from(self.inspector.preferred_width()),
            "presented": self.inspector.is_presented(),
            "saved": self.study.as_ref().map(|s| s.edits.get()),
            "rtl": self.rtl,
            "sample": self.selected + 1,
        })
    }

    fn panel(&self, cx: &mut Context<Self>) -> impl IntoElement {
        let inspector = self.inspector.clone();
        let done = GlassButton::new("done", "Done", move |w, cx| inspector.dismiss(w, cx))
            .track_focus(&self.done)
            .strength(self.strength as f32)
            .opaque(self.opaque);
        let owner = cx.weak_entity();
        let slider = GlassSlider::new(
            "density",
            "Glass strength",
            0.0..=1.0,
            self.strength,
            move |n, _, cx| {
                let _ = owner.update(cx, |s, cx| {
                    s.strength = n;
                    cx.notify();
                });
            },
        )
        .step(0.05)
        .strength(self.strength as f32)
        .opaque(self.opaque)
        .disabled(self.opaque);
        let owner = cx.weak_entity();
        let toggle = GlassSwitch::new("solid", "Opaque", self.opaque, move |v, _, cx| {
            let _ = owner.update(cx, |s, cx| {
                s.opaque = v;
                cx.notify();
            });
        })
        .strength(self.strength as f32)
        .opaque(self.opaque);
        let owner = cx.weak_entity();
        let label = match self.style {
            GlassScrollEdgeStyle::Material(_) => "Material edge".to_string(),
            _ => format!("{:?} edge", self.style),
        };
        let next = GlassButton::new("edge", label, move |_, cx| {
            let _ = owner.update(cx, |s, cx| {
                use GlassScrollEdgeStyle::*;
                s.style = match s.style {
                    Soft => Hard,
                    Hard | Material(_) => Hidden,
                    Hidden => Soft,
                };
                cx.notify();
            });
        })
        .strength(self.strength as f32)
        .opaque(self.opaque);
        div()
            .size_full()
            .relative()
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .child(GlassColor::adaptive(0xf3f3f5, 0x252528)),
            )
            .child(
                div()
                    .size_full()
                    .flex()
                    .flex_col()
                    .p(px(14.))
                    .gap(px(12.))
                    .child(
                        div()
                            .font_weight(FontWeight::SEMIBOLD)
                            .child(format!("Sample {}", self.selected + 1)),
                    )
                    .child(
                        div()
                            .w_full()
                            .h(px(44.))
                            .rounded(px(8.))
                            .bg(rgb(COLORS[self.selected % COLORS.len()])),
                    )
                    .child(format!("Strength {:.0}%", self.strength * 100.))
                    .child(slider)
                    .child(
                        div()
                            .flex()
                            .items_center()
                            .justify_between()
                            .child("Opaque")
                            .child(toggle),
                    )
                    .child(div().flex().justify_center().child(next))
                    .child(div().flex().justify_center().child(done)),
            )
    }
}

impl Render for Samples {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let width = self.study.as_ref().map(|s| s.width);
        if width.is_some() {
            println!("inspector state {}", self.snapshot());
        }
        let inspector = self
            .inspector
            .clone()
            .adaptive(width.unwrap_or(w.viewport_size().width))
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            });
        let opener = self.details.clone();
        let initial = self.done.clone();
        let control = inspector.clone();
        let details = GlassButton::new("details", "Details", move |w, cx| {
            if control.is_presented() {
                control.dismiss(w, cx);
            } else {
                control.present(&opener, &initial, w, cx);
            }
        })
        .track_focus(&self.details);
        let scroll = self.scroll.clone();
        let owner = cx.weak_entity();
        let top = GlassButton::new("top", "Top", move |_, cx| {
            let _ = owner.update(cx, |s, cx| {
                if s.eager {
                    s.scroll = GlassScrollReader::new();
                } else {
                    s.scroll.scroll_to(0, GlassScrollAnchor::Start);
                }
                cx.notify();
            });
        });
        let strength = self.strength as f32;
        let opaque = self.opaque;
        let style = self.style;
        let horizontal = self.horizontal;
        let wide = self.wide_bars;
        let rtl = self.rtl;
        let eager = self.eager;
        let owner = cx.weak_entity();
        let main = GlassGeometryReader::new(move |geometry| {
            let area = geometry.frame.size;
            let bar = move |first: bool, button: GlassButton| {
                let extent = if horizontal && wide {
                    if first { 128. } else { 120. }
                } else if horizontal {
                    96.
                } else if first {
                    56.
                } else {
                    44.
                };
                let face = div()
                    .size_full()
                    .flex()
                    .items_center()
                    .justify_center()
                    .when(!horizontal, |bar| {
                        bar.child(
                            div()
                                .absolute()
                                .left(px(16.))
                                .size(px(10.))
                                .rounded_full()
                                .bg(rgb(if first { 0x00ccff } else { 0xff9500 })),
                        )
                    })
                    .child(button.strength(strength).opaque(opaque));
                GlassSafeAreaBar::new(px(extent), face)
                    .edge_style(style)
                    .strength(strength)
                    .opaque(opaque)
            };
            let list = if horizontal {
                GlassScrollView::horizontal("samples", &scroll, area.width)
            } else {
                GlassScrollView::vertical("samples", &scroll, area.height)
            }
            .layout_direction(if rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            })
            .start_bar(bar(true, details))
            .end_bar(bar(false, top));
            let cell = if horizontal {
                size(px(120.), area.height)
            } else {
                size(area.width, px(40.))
            };
            let row = move |i: usize| {
                let owner = owner.clone();
                div()
                    .id(("sample", i))
                    .flex_none()
                    .w(cell.width)
                    .h(cell.height)
                    .bg(rgb(COLORS[i % COLORS.len()]))
                    .flex()
                    .items_center()
                    .pl(px(24.))
                    .text_color(rgb(0xffffff))
                    .font_weight(FontWeight::MEDIUM)
                    .child(format!("Sample {}", i + 1))
                    .on_click(move |_, _, cx| {
                        let _ = owner.update(cx, |s, cx| {
                            s.selected = i;
                            cx.notify();
                        });
                    })
            };
            if eager {
                let stack = div()
                    .flex()
                    .flex_none()
                    .when_else(horizontal, |d| d.flex_row(), |d| d.flex_col())
                    .when(horizontal && rtl, |d| d.flex_row_reverse())
                    .children((0..COUNT).map(row));
                list.content(if horizontal { area.height } else { area.width }, stack)
                    .into_any_element()
            } else {
                list.items(COUNT, cell, move |i, _, _| row(i))
                    .into_any_element()
            }
        });
        let content = inspector.view("sample-inspector", main, || self.panel(cx));
        div()
            .size_full()
            .bg(GlassColor::adaptive(0xffffff, 0x1e1e1e).resolve(w))
            .text_color(GlassColor::adaptive(0x202024, 0xf5f5fa).resolve(w))
            .text_size(px(14.))
            .when_some(width, |el, width| el.w(width))
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, w, cx| {
                if e.keystroke.modifiers != Default::default() {
                    return;
                }
                match e.keystroke.key.as_str() {
                    "0" => {
                        if s.inspector.restore_width(px(INITIAL_WIDTH), w) {
                            (s.save_width)(s.inspector.preferred_width());
                        }
                    }
                    "1" | "2" | "3" | "4" => {
                        let Some(study) = s.study.as_mut() else {
                            return;
                        };
                        study.width = px(match e.keystroke.key.as_str() {
                            "1" => 324.,
                            "2" => 325.,
                            "3" => 360.,
                            _ => 720.,
                        });
                    }
                    "m" => s.scroll.scroll_to(16, GlassScrollAnchor::Center),
                    "e" => s.scroll.scroll_to(COUNT - 1, GlassScrollAnchor::End),
                    "t" => s.scroll.scroll_to(0, GlassScrollAnchor::Start),
                    "s" => s.style = GlassScrollEdgeStyle::Soft,
                    "h" => s.style = GlassScrollEdgeStyle::Hard,
                    "b" => {
                        s.style = GlassScrollEdgeStyle::Material(GlassMaterialThickness::Regular)
                    }
                    "v" => s.style = GlassScrollEdgeStyle::Hidden,
                    "o" => s.opaque = !s.opaque,
                    "r" => s.rtl = !s.rtl,
                    "u" if s.horizontal => s.wide_bars = !s.wide_bars,
                    "a" | "g" => {
                        if e.keystroke.key == "a" {
                            s.horizontal = !s.horizontal;
                        } else {
                            s.eager = !s.eager;
                        }
                        s.scroll = GlassScrollReader::new();
                    }
                    _ => return,
                }
                cx.notify();
            }))
            .child(content)
    }
}
