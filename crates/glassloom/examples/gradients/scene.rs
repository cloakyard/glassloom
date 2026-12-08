use glassloom::{
    GlassColor, GlassGradient,
    gpui::{Div, Window, div, point, prelude::*, px},
};

pub const STATES: [&str; 4] = ["standard", "shifted", "translucent", "restored"];

pub fn study(window: &Window, state: usize) -> Div {
    let shifted = STATES[state] == "shifted";
    let faded = STATES[state] == "translucent";
    let first = GlassColor::rgb(0x2454ed).opacity(if faded { 0.2 } else { 1. });
    let middle = GlassColor::adaptive(0x17beb7, 0x35d699).opacity(if faded { 0.85 } else { 1. });
    let last = GlassColor::rgb(0xff6040).opacity(if faded { 0.45 } else { 1. });
    let stops = [
        (0., first),
        (if shifted { 0.68 } else { 0.36 }, middle),
        (1., last),
    ];
    let center = if shifted {
        point(0.25, 0.75)
    } else {
        point(0.5, 0.5)
    };
    let leading = if shifted { 1. } else { 0. };
    let frame = |x, y, h| div().absolute().left(px(x)).top(px(y)).w(px(160.)).h(px(h));
    div()
        .relative()
        .size_full()
        .bg(GlassColor::adaptive(0xeef1f8, 0x192336).resolve(window))
        .child(frame(24., 40., 112.).child(GlassGradient::linear(
            point(leading, 0.5),
            point(1. - leading, 0.5),
            stops,
        )))
        .child(frame(200., 40., 112.).child(GlassGradient::radial(center, px(0.), px(76.), stops)))
        .child(frame(376., 40., 112.).child(GlassGradient::angular(
            center,
            if shifted { -45. } else { 0. },
            360.,
            stops,
        )))
        .child(frame(24., 168., 112.).child(GlassGradient::linear(
            point(0.15, 0.75),
            point(0.85, 0.25),
            stops,
        )))
        .child(frame(200., 168., 112.).child(GlassGradient::radial(
            center,
            px(20.),
            px(54.),
            stops,
        )))
        .child(frame(376., 168., 112.).child(GlassGradient::angular(center, 45., 240., stops)))
        .child(frame(24., 296., 32.).child(first))
        .child(frame(200., 296., 32.).child(middle.opacity(0.5)))
        .child(frame(376., 296., 32.).child(last))
}
