//! Compare the picker label-width passes using one hidden GPUI window.
//! See README.md for commands and limits.
use gpui::{
    App, Application, Context, Pixels, Render, SharedString, Window, WindowOptions, div,
    prelude::*, px,
};
use std::{hint::black_box, time::Instant};

struct EmptyWindow;

impl Render for EmptyWindow {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
    }
}

fn width(w: &Window, labels: &[SharedString], revised: bool) -> Pixels {
    let lines = labels.iter().flat_map(|label| label.lines());
    if revised {
        let mut run = w.text_style().to_run(0);
        lines
            .map(|line| {
                run.len = line.len();
                w.text_system()
                    .layout_line(line, px(13.), std::slice::from_ref(&run), None)
                    .width
                    .ceil()
            })
            .max()
            .unwrap_or_default()
    } else {
        let style = w.text_style();
        lines
            .map(|line| {
                w.text_system()
                    .shape_line(
                        line.to_owned().into(),
                        px(13.),
                        &[style.to_run(line.len())],
                        None,
                    )
                    .width
                    .ceil()
            })
            .max()
            .unwrap_or_default()
    }
}

fn measure(w: &Window, labels: &[SharedString], revised: bool, expected: Pixels) -> f64 {
    const COUNT: usize = 2_000;
    let start = Instant::now();
    for _ in 0..COUNT {
        assert_eq!(black_box(width(w, black_box(labels), revised)), expected);
    }
    start.elapsed().as_secs_f64() * 1e9 / COUNT as f64
}

fn compare(w: &Window) {
    println!("case,iteration,width_pt,old_ns,new_ns");
    for (name, labels) in [
        ("standard", ["Near", "Mid", "Far"]),
        (
            "multiline",
            ["Whitewater\r\nOcean", "Blue hour\n海岸", "Spectrum\n🌈"],
        ),
        ("mixed", ["أزرق", "धूप", "夕暮れ"]),
    ] {
        let labels = labels.map(SharedString::new_static);
        for label in &labels {
            let one = std::slice::from_ref(label);
            assert_eq!(width(w, one, false), width(w, one, true));
        }
        let expected = width(w, &labels, false);
        for n in 0..22 {
            let mut elapsed = [0.; 2];
            for revised in [n % 2 == 1, n % 2 == 0] {
                elapsed[usize::from(revised)] = measure(w, &labels, revised, expected);
            }
            if n >= 2 {
                println!(
                    "{name},{},{},{:.2},{:.2}",
                    n - 1,
                    f32::from(expected),
                    elapsed[0],
                    elapsed[1]
                );
            }
        }
    }
}

fn main() {
    Application::new().run(|cx: &mut App| {
        cx.open_window(
            WindowOptions {
                show: false,
                focus: false,
                ..Default::default()
            },
            |w, cx| {
                compare(w);
                cx.new(|_| EmptyWindow)
            },
        )
        .unwrap();
        cx.quit();
    });
}
