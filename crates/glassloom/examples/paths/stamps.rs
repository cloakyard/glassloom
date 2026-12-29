// Rotate, mirror, overlap and clip repeated marks. Pick the front mark, or
// use the accessible Next button to cycle through the three arrangements.
use glassloom::{
    GlassButton, GlassCanvas, GlassGeometryReader, GlassPath,
    gpui::{
        Bounds, Context, FillRule, FocusHandle, KeyDownEvent, MouseButton, Pixels, Point, Render,
        Window, div, point, prelude::*, px, rgb, size,
    },
};

pub struct Stamps {
    root: FocusHandle,
    pub index: usize,
    pub hit: i32,
    trace: bool,
}
fn p(x: f32, y: f32) -> Point<Pixels> {
    point(px(x), px(y))
}
fn bounds(x: f32, y: f32, w: f32, h: f32) -> Bounds<Pixels> {
    Bounds::new(p(x, y), size(px(w), px(h)))
}

fn marks(index: usize) -> [[GlassPath; 2]; 5] {
    let symbol = [
        GlassPath::rect(bounds(0., 0., 44., 32.)),
        GlassPath::rect(bounds(18., 12., 38., 32.)),
    ];
    let shift = if index == 1 { 18. } else { 0. };
    [
        [1., 0., 0., 1., 12. + shift, 18.],
        [1., 0., 0., 1., 52. + shift, 36.],
        [0., 1., -1., 0., 154. - shift, 60.],
        [-1., 0., 0., 1., 238., 22. + shift],
        [1., 0.15, -0.125, 1., 220. - shift, 88.],
    ]
    .map(|[a, b, c, d, x, y]| {
        let matrix = if index == 2 {
            [-a, b, -c, d, 320. - x, y]
        } else {
            [a, b, c, d, x, y]
        };
        symbol
            .each_ref()
            .map(|path| path.transformed(matrix).unwrap())
    })
}

impl Stamps {
    pub fn new(window: &mut Window, cx: &mut Context<Self>, trace: bool) -> Self {
        let root = cx.focus_handle().tab_stop(false);
        #[cfg(gpui_accesskit)]
        window.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        window.focus(&root);
        Self {
            root,
            index: 0,
            hit: -1,
            trace,
        }
    }

    fn advance(&mut self, cx: &mut Context<Self>) {
        self.index = (self.index + 1) % 3;
        self.hit = -1;
        cx.notify();
    }
}
impl Render for Stamps {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let index = self.index;
        let selected = self.hit;
        if self.trace {
            println!(
                "paths state {}",
                serde_json::json!({"index":index,"hit":selected})
            );
        }
        let view = cx.weak_entity();
        let next = GlassButton::new("next", "Next", move |_, cx| {
            let _ = view.update(cx, |s, cx| s.advance(cx));
        });
        let owner = cx.weak_entity();
        let stamps = GlassGeometryReader::new(move |g| {
            let symbols = std::rc::Rc::new(marks(index));
            let painted = symbols.clone();
            let clip = bounds(16., 8., 294., 118.);
            div()
                .size_full()
                .child(GlassCanvas::new(move |draw, _| {
                    draw.clipped(clip, |layer| {
                        for (i, [first, second]) in painted.iter().enumerate() {
                            layer.fill(first, rgb(0x2673ff), FillRule::NonZero);
                            layer.fill(
                                second,
                                rgb(if i as i32 == selected {
                                    0xff4040
                                } else {
                                    0x1fcc80
                                }),
                                FillRule::NonZero,
                            );
                        }
                    });
                }))
                .on_mouse_down(MouseButton::Left, move |e, _, cx| {
                    let point = e.position - g.frame.origin;
                    let hit = if clip.contains(&point) {
                        symbols
                            .iter()
                            .rposition(|paths| {
                                paths
                                    .iter()
                                    .any(|path| path.contains(point, FillRule::NonZero))
                            })
                            .map_or(-1, |i| i as i32)
                    } else {
                        -1
                    };
                    let _ = owner.update(cx, |s, cx| {
                        s.hit = hit;
                        cx.notify()
                    });
                    cx.stop_propagation();
                })
        });
        let dashed = GlassCanvas::new(move |draw, _| {
            let mut curve = GlassPath::new();
            curve.move_to(p(6., 112.));
            curve.cubic_to(p(48., 4.), p(102., 132.), p(154., 26.));
            let path = curve
                .dashed(&[px(15.), px(7.), px(4.)], px([0., 9., -6.][index]))
                .unwrap();
            draw.stroke(&path, rgb(0xff4040), px(8.));
        });
        super::scene::panels(w, index)
            .child(div().absolute().left(px(246.)).top(px(5.)).child(next))
            .child(
                div()
                    .absolute()
                    .left(px(24.))
                    .top(px(192.))
                    .w(px(320.))
                    .h(px(136.))
                    .child(stamps),
            )
            .child(
                div()
                    .absolute()
                    .left(px(376.))
                    .top(px(192.))
                    .w(px(160.))
                    .h(px(136.))
                    .child(dashed),
            )
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, _, cx| {
                if e.keystroke.key == "c" && !e.is_held {
                    s.advance(cx)
                }
            }))
    }
}
