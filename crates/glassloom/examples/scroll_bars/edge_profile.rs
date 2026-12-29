//! Match the four native study panes in reference/interaction/EdgeProfile.swift.
//! The bottom strip records the current pose and individual button activations.
use glassloom::{
    GlassButton, GlassColor, GlassLayoutDirection, GlassSafeAreaBar, GlassScrollAnchor,
    GlassScrollEdgeStyle, GlassScrollReader, GlassScrollView,
    gpui::{Context, FocusHandle, KeyDownEvent, Render, Window, div, prelude::*, px, rgb, size},
};

const MARKERS: [i32; 27] = [
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 22, 27, 32, 27, 22, -7, -5, -3, -1, -3, -7, 32, 6, 3, 0,
];
const BANDS: [u32; 6] = [0x217e92, 0xd87639, 0x6557a2, 0xc14e75, 0x328663, 0x4666aa];

pub struct Profile {
    root: FocusHandle,
    pub(super) focus: [FocusHandle; 8],
    readers: [GlassScrollReader; 4],
    rtl: bool,
    step: usize,
    hits: [u8; 8],
}

impl Profile {
    pub fn new(rtl: bool, window: &mut Window, cx: &mut Context<Self>) -> Self {
        let root = cx.focus_handle();
        #[cfg(gpui_accesskit)]
        window.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        window.focus(&root);
        Self {
            root,
            focus: std::array::from_fn(|_| cx.focus_handle().tab_stop(true)),
            readers: std::array::from_fn(|_| GlassScrollReader::new()),
            rtl,
            step: 0,
            hits: [0; 8],
        }
    }

    fn advance(&mut self) {
        self.step = (self.step + 1) % (2 * MARKERS.len());
        self.hits = [0; 8];
        let marker = MARKERS[self.step % MARKERS.len()];
        for reader in &self.readers {
            if marker < 0 {
                reader.scroll_to((96 + marker) as usize, GlassScrollAnchor::End);
            } else {
                reader.scroll_to(marker as usize, GlassScrollAnchor::Start);
            }
        }
    }

    fn pane(
        &self,
        k: usize,
        start: f32,
        end: f32,
        window: &Window,
        cx: &mut Context<Self>,
    ) -> impl IntoElement {
        let horizontal = k == 3;
        let style = if self.step >= MARKERS.len() {
            GlassScrollEdgeStyle::Hard
        } else {
            GlassScrollEdgeStyle::Soft
        };
        let bar = |i: usize, extent: f32| {
            let owner = cx.weak_entity();
            let button = GlassButton::new(
                ("edge-button", i),
                format!("{k}{}", if i % 2 == 0 { "Start" } else { "End" }),
                move |_, cx| {
                    let _ = owner.update(cx, |s, cx| {
                        s.hits[i] += 1;
                        cx.notify()
                    });
                },
            )
            .content(div().child(if i % 2 == 0 { "↑" } else { "↓" }))
            .track_focus(&self.focus[i])
            .on_shared_surface(size(px(40.), px(40.)));
            GlassSafeAreaBar::new(
                px(extent),
                div()
                    .size_full()
                    .flex()
                    .justify_center()
                    .items_center()
                    .child(button),
            )
            .edge_style(style)
        };
        let id = ("edge-pane", k);
        let view = if horizontal {
            GlassScrollView::horizontal(id, &self.readers[k], px(320.))
        } else {
            GlassScrollView::vertical(id, &self.readers[k], px(320.))
        };
        let cell = if horizontal {
            size(px(8.), px(128.))
        } else {
            size(px(128.), px(8.))
        };
        let flat = GlassColor::adaptive(0x282828, 0xdcdcdc).resolve(window);
        view.layout_direction(if self.rtl {
            GlassLayoutDirection::RightToLeft
        } else {
            GlassLayoutDirection::LeftToRight
        })
        .start_bar(bar(2 * k, start))
        .end_bar(bar(2 * k + 1, end))
        .items(96, cell, move |i, _, _| {
            let color = if k == 0 {
                flat
            } else {
                rgb(BANDS[(i / 5) % 6])
            };
            div().w(cell.width).h(cell.height).bg(color)
        })
    }
}

impl Render for Profile {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let mut panes = div()
            .w(px(704.))
            .h(px(320.))
            .flex()
            .when(self.rtl, |d| d.flex_row_reverse());
        for (k, (start, end)) in [(44., 44.), (56., 72.), (72., 56.), (44., 44.)]
            .into_iter()
            .enumerate()
        {
            panes = panes.child(self.pane(k, start, end, w, cx));
        }
        let chip = |color| div().size(px(16.)).bg(rgb(color));
        div()
            .size_full()
            .bg(GlassColor::adaptive(0xffffff, 0x1e1e1e).resolve(w))
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, w, cx| {
                match e.keystroke.key.as_str() {
                    "n" => s.advance(),
                    "f" => GlassButton::focus_for_navigation(&s.focus[0], w, cx),
                    _ => return,
                }
                cx.notify();
            }))
            .child(panes)
            .child(
                div()
                    .flex()
                    .child(chip(0x2070d0 + ((self.step as u32) * 3 << 16)))
                    .children(
                        self.hits
                            .iter()
                            .map(|&n| chip(0x102030 + (n as u32) * 0x304010)),
                    ),
            )
    }
}
