//! Compile with rustc --edition=2024 -O. Measures input normalization only.
#[path = "../crates/glassloom/src/editor/input.rs"]
mod input;

use std::{borrow::Cow, hint::black_box, time::Instant};

fn previous(value: &str, multiline: bool) -> Cow<'_, str> {
    Cow::Owned(if multiline {
        value.replace("\r\n", "\n").replace('\r', "\n")
    } else {
        value.replace(['\r', '\n', '\t'], " ")
    })
}

type Normalize = for<'a> fn(&'a str, bool) -> Cow<'a, str>;

fn measure(normalize: Normalize, text: &str, multiline: bool, iterations: usize) -> f64 {
    let start = Instant::now();
    for _ in 0..iterations {
        black_box(normalize(black_box(text), black_box(multiline)));
    }
    start.elapsed().as_nanos() as f64 / iterations as f64
}

fn main() {
    let cases = [
        ("field-key", false, "p", 1),
        ("document-key", true, "p", 1),
        ("marked-field", false, "日本語 🌊", 1),
        ("plain-field", false, "North shore 🌊 ", 4096),
        ("lf-document", true, "North shore 🌊\n", 4096),
        ("crlf-document", true, "North shore 🌊\r\n", 4096),
        ("mixed-field", false, "Café\tshore\r\n", 4096),
    ];
    println!("case,bytes,iterations,samples,borrowed,previous_ns,current_ns");
    for (name, multiline, unit, count) in cases {
        let text = unit.repeat(count);
        let current = input::normalize(&text, multiline);
        assert_eq!(previous(&text, multiline), current);
        let borrowed = matches!(current, Cow::Borrowed(_));
        let iterations = if count == 1 { 250_000 } else { 128 };
        let mut times = [[0.; 15]; 2];
        let functions: [Normalize; 2] = [previous, input::normalize];
        for round in 0..=15 {
            for index in [round % 2, 1 - round % 2] {
                let ns = measure(functions[index], &text, multiline, iterations);
                if round > 0 {
                    times[index][round - 1] = ns;
                }
            }
        }
        let [before, after] = times.map(|mut series| {
            series.sort_by(f64::total_cmp);
            series[7]
        });
        println!(
            "{name},{},{iterations},15,{borrowed},{before:.2},{after:.2}",
            text.len()
        );
    }
}
