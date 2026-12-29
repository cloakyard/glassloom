//! A stationary glass sample above a moving backdrop in a 360 × 200 viewport.
use glassloom::{
    GlassButton, GlassMaterial, GlassSurface,
    gpui::{self, ScrollHandle, div, prelude::*, px, rgb},
};

// Synthetic bands from the scroll_glass example. The color changes make
// a stale backdrop visible both at the rim and in the middle of the panel.
const BANDS: [u32; 12] = [
    0x34538b, 0xdc8d62, 0x408982, 0xf1ce81, 0x84456f, 0x63acc1, 0xb85053, 0x88a85d, 0x645789,
    0xe4bca5, 0x34538b, 0xdc8d62,
];

#[derive(Default)]
pub struct Scroll {
    handle: ScrollHandle,
}

impl Scroll {
    pub fn offset(&self) -> f32 {
        f32::from(px(0.) - self.handle.offset().y)
    }

    pub fn render(
        &self,
        callback: impl Fn(&mut gpui::Window, &mut gpui::App) + 'static,
    ) -> gpui::Div {
        let content = div()
            .relative()
            .flex()
            .flex_col()
            .flex_none()
            .w_full()
            .h(px(40. * BANDS.len() as f32))
            .children(BANDS.map(|color| div().flex_none().w_full().h(px(40.)).bg(rgb(color))))
            // The button moves with the bands. A 48 pt upward pan puts its
            // center at (180, 102), ready for an independent tap.
            .child(
                div()
                    .absolute()
                    .left_0()
                    .top(px(128.))
                    .w_full()
                    .h(px(44.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(GlassButton::new("scroll-action", "Soundings", callback)),
            );
        let viewport = div()
            .id("bands")
            .size_full()
            .overflow_y_scroll()
            .track_scroll(&self.handle)
            .child(content);
        // The glass covers the button at a 102 pt offset. It blocks pointer
        // presses but leaves the underlying scroll view reachable by wheel.
        let panel = div()
            .block_mouse_except_scroll()
            .absolute()
            .left(px(84.))
            .top(px(20.))
            .w(px(192.))
            .h(px(56.))
            .child(GlassSurface::new(GlassMaterial::Regular, px(28.)));
        div().relative().size_full().child(viewport).child(panel)
    }
}
