//! Shared form panels for the Mac replay and interactive desktop studies.
use super::trip::Trip;
use glassloom::{
    GlassGroupBox, GlassText, GlassTextStyle,
    gpui::{
        Context, Div, FocusHandle, KeyDownEvent, MouseButton, Window, WindowAppearance, div,
        prelude::*, px, rgb, rgba,
    },
};
use std::{cell::RefCell, rc::Rc};

pub struct Scene {
    dark: bool,
    mode: String,
    pub trip: Trip,
    pub hits: Rc<RefCell<Vec<usize>>>,
    host: Option<Host>,
}

struct Host {
    root: FocusHandle,
    panes: std::vec::IntoIter<(f32, bool)>,
}

impl Scene {
    pub fn new(trip: Trip, mode: String, dark: bool) -> Self {
        Self {
            trip,
            mode,
            dark,
            hits: Rc::default(),
            host: None,
        }
    }

    // Resize the pane while the actual native window keeps its input focus.
    #[allow(dead_code)]
    pub fn interactive(mut self, panes: &str, w: &mut Window, cx: &mut Context<Self>) -> Self {
        let root = cx.focus_handle().tab_stop(false);
        #[cfg(gpui_accesskit)]
        w.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&root);
        let range = match self.mode.as_str() {
            "boxes" | "fields" => 140.0..=372.0,
            _ => 264.0..=472.0,
        };
        let panes = panes
            .split(',')
            .map(|pane| {
                let (width, direction) = pane
                    .split_once('-')
                    .expect("expected WIDTH-ltr or WIDTH-rtl");
                let width = width.parse::<f32>().unwrap();
                assert!(range.contains(&width));
                assert!(matches!(direction, "ltr" | "rtl"));
                (width, direction == "rtl")
            })
            .collect::<Vec<_>>()
            .into_iter();
        self.dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        self.host = Some(Host { root, panes });
        self
    }

    fn change(&mut self, event: &KeyDownEvent, _: &mut Window, cx: &mut Context<Self>) {
        match event.keystroke.key.as_str() {
            "f5" => {
                let Some((width, rtl)) = self.host.as_mut().and_then(|h| h.panes.next()) else {
                    return;
                };
                self.trip.width = width;
                self.trip.rtl = rtl;
            }
            "f6" => self.trip.large = !self.trip.large,
            _ => return,
        }
        cx.stop_propagation();
        cx.notify();
    }
    fn groups(&self) -> Div {
        let rtl = self.trip.rtl;
        let trace = self.host.is_some();
        let tile = |id: usize, width: f32, height: f32| {
            let hits = self.hits.clone();
            div()
                .flex_none()
                .w(px(width))
                .h(px(height))
                .bg(rgb([0xe54441, 0x20a160, 0x2e6ee0, 0xab40bb][id]))
                .on_mouse_down(MouseButton::Left, move |_, _, _| {
                    hits.borrow_mut().push(id);
                    if trace {
                        println!("group hit {id}");
                    }
                })
        };
        let body = |index, trailing| {
            div()
                .flex()
                .w_full()
                .when(rtl != trailing, |row| row.justify_end())
                .child(tile(index, 60., 44.))
        };
        let mut groups = div().flex().flex_col().w(px(self.trip.width)).gap(px(16.));
        if self.mode == "boxes" {
            let inner = GlassGroupBox::new(tile(1, 48., 12.))
                .when(rtl, |g| g.mirrored())
                .child(body(2, false));
            groups = groups
                .child(
                    GlassGroupBox::new(tile(0, 76., 14.))
                        .when(rtl, |g| g.mirrored())
                        .child(inner),
                )
                .child(GlassGroupBox::untitled().child(body(3, true)));
        } else {
            let title = if self.trip.large {
                GlassText::new("title", "Destination and arrival")
                    .text_style(GlassTextStyle::SUBHEADLINE.scaled(2.))
            } else {
                GlassText::new("title", "Destination")
            };
            groups = groups
                .child(
                    GlassGroupBox::new(title)
                        .when(rtl, |g| g.mirrored())
                        .child(self.trip.fields[0].clone()),
                )
                .child(GlassGroupBox::untitled().child(self.trip.fields[1].clone()));
        }
        GlassTextStyle::BODY
            .apply(div())
            .size_full()
            .p(px(24.))
            .bg(rgb(if self.dark { 0x202020 } else { 0xf6f6f6 }))
            .text_color(rgba(if self.dark { 0xffffffd9 } else { 0x000000d9 }))
            .child(groups)
    }
}

impl Render for Scene {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let panel = if matches!(self.mode.as_str(), "boxes" | "fields") {
            self.groups()
        } else {
            self.trip.panel(w, cx)
        };
        let Some(host) = &self.host else {
            return panel;
        };
        println!(
            "form pane {} {} {}",
            self.trip.width, self.trip.rtl, self.trip.large
        );
        div()
            .size_full()
            .bg(rgb(0xffffff))
            .track_focus(&host.root)
            .capture_key_down(cx.listener(Self::change))
            .child(panel)
    }
}
