//! Handle paint and hit testing share the shaped text coordinates. The
//! finger can land beside a small knob without shifting the selected byte.
use super::{Editor, Layout};
use gpui::{Bounds, Pixels, Point, Window, WindowAppearance, fill, point, px, rgb, size};

#[derive(Clone, Copy)]
pub(super) struct Handle {
    pub fixed: usize,
    pub caret: Point<Pixels>,
    knob: Point<Pixels>,
    height: Pixels,
}

impl Handle {
    pub(super) fn pair(
        editor: &Editor,
        layout: &Layout,
        active: bool,
    ) -> impl FnOnce(Bounds<Pixels>, &mut Window) -> [Option<Self>; 2] + use<> {
        let range = editor.selection();
        let doc = editor.document.clone();
        let layout = layout.clone();
        let show = active && !range.is_empty() && editor.marked.is_none();
        move |bounds, w| {
            if !show || bounds.size.width < px(10.) || bounds.size.height < px(10.) {
                return [None; 2];
            }
            let tint = rgb(
                if matches!(
                    w.appearance(),
                    WindowAppearance::Dark | WindowAppearance::VibrantDark
                ) {
                    0x409cff
                } else {
                    0x007aff
                },
            );
            let mut paint = |byte: usize, fixed: usize, end: bool| {
                let (top, height) = if let Some(doc) = &doc {
                    doc.endpoint(byte, end)?
                } else {
                    let layout = layout.borrow();
                    let line = layout.as_ref()?;
                    let x = line.bounds.left() + line.line.x_for_index(byte);
                    if x < line.viewport.left() || x > line.viewport.right() {
                        return None;
                    }
                    (point(x, line.bounds.top()), line.bounds.size.height)
                };
                let caret = top + point(px(0.), height * 0.5);
                let tip = if end {
                    top.y + height + px(2.)
                } else {
                    top.y - px(2.)
                };
                let knob = point(
                    top.x.clamp(bounds.left() + px(4.), bounds.right() - px(4.)),
                    tip.clamp(bounds.top() + px(4.), bounds.bottom() - px(4.)),
                );
                w.paint_quad(fill(
                    Bounds::new(
                        point(top.x - px(1.), top.y.min(knob.y)),
                        size(px(2.), (top.y + height).max(knob.y) - top.y.min(knob.y)),
                    ),
                    tint,
                ));
                w.paint_quad(
                    fill(
                        Bounds::new(knob - point(px(4.), px(4.)), size(px(8.), px(8.))),
                        tint,
                    )
                    .corner_radii(px(4.)),
                );
                Some(Self {
                    fixed,
                    caret,
                    knob,
                    height,
                })
            };
            [
                paint(range.start, range.end, false),
                paint(range.end, range.start, true),
            ]
        }
    }

    pub(super) fn hit(handles: &[Option<Self>; 2], at: Point<Pixels>) -> Option<Self> {
        handles
            .iter()
            .flatten()
            .filter_map(|h| {
                let d = at - h.knob;
                let radius = f32::from(d.x).hypot(f32::from(d.y));
                // Keep the adjacent row's text available for a fresh hold.
                (radius <= 22. && (at.y - h.caret.y).abs() <= h.height * 0.5 + px(7.))
                    .then_some((radius, *h))
            })
            .min_by(|a, b| a.0.total_cmp(&b.0))
            .map(|(_, h)| h)
    }
}
