//! Run the desktop edge study in the hidden inspector workspace.
#[path = "scroll_bars/edge_profile.rs"]
mod edge_profile;
use edge_profile::Profile;
use glassloom::gpui::{
    App, Application, Bounds, KeyDownEvent, KeyUpEvent, Keystroke, MouseButton, MouseDownEvent,
    MouseUpEvent, PlatformInput, Window, WindowBounds, WindowOptions, point, prelude::*, px, size,
};
use serde_json::json;

fn key(k: &str, w: &mut Window, cx: &mut App) {
    let keystroke = Keystroke::parse(k).unwrap();
    w.dispatch_event(
        PlatformInput::KeyDown(KeyDownEvent {
            keystroke: keystroke.clone(),
            is_held: false,
        }),
        cx,
    );
    w.dispatch_event(PlatformInput::KeyUp(KeyUpEvent { keystroke }), cx);
    w.draw(cx).clear();
}

fn actions(rtl: bool, focus: &[gpui::FocusHandle; 8], w: &mut Window, cx: &mut App) {
    for (x, y) in [
        (64., 22.),
        (64., 298.),
        (192., 28.),
        (192., 284.),
        (320., 36.),
        (320., 292.),
        (406., 64.),
        (682., 64.),
    ] {
        let position = point(px(if rtl { 704. - x } else { x }), px(y));
        w.dispatch_event(
            PlatformInput::MouseDown(MouseDownEvent {
                position,
                button: MouseButton::Left,
                click_count: 1,
                ..Default::default()
            }),
            cx,
        );
        w.draw(cx).clear();
        w.dispatch_event(
            PlatformInput::MouseUp(MouseUpEvent {
                position,
                button: MouseButton::Left,
                click_count: 1,
                ..Default::default()
            }),
            cx,
        );
        w.draw(cx).clear();
    }
    w.focus(&focus[0]);
    w.draw(cx).clear();
    for i in 0..8 {
        if i > 0 {
            w.focus_next();
            w.draw(cx).clear();
        }
        assert!(focus[i].is_focused(w));
        key("space", w, cx);
    }
}

fn main() {
    let rtl = std::env::var("GLASS_EDGE_PROFILE").unwrap() == "rtl";
    Application::new().run(move |cx| {
        unsafe extern "C" {
            fn glassloom_edge_appearance(dark: bool);
        }
        // The reference links this process-only helper in EdgeAppearance.m.
        unsafe {
            glassloom_edge_appearance(rtl);
        }
        let app = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                        None,
                        size(px(720.), px(400.)),
                        cx,
                    ))),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |w, cx| cx.new(|cx| Profile::new(rtl, w, cx)),
            )
            .unwrap();
        cx.spawn(async move |cx| {
            let focus = app.update(cx, |p, _, _| p.focus.clone()).unwrap();
            for i in 0..54 {
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_activation(true, cx);
                        w.draw(cx).clear();
                        if i > 0 {
                            key("n", w, cx);
                        }
                        if [0, 14, 20].contains(&(i % 27)) {
                            actions(rtl, &focus, w, cx);
                        }
                        let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                        image::save_buffer(
                            format!("{i}.png"),
                            &rgba,
                            width,
                            height,
                            image::ColorType::Rgba8,
                        )
                        .unwrap();
                        if i == 0 {
                            let info = json!({
                                "adapter": device, "scale": w.scale_factor(),
                                "appearance": format!("{:?}", w.appearance()),
                                "reduceTransparency": w.reduced_transparency(),
                                "increaseContrast": w.inspect_contrast()
                            });
                            println!("{info}");
                        }
                    })
                    .unwrap()
                })
                .unwrap();
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
