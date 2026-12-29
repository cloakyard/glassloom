// Compiled with slices of the actual editor implementations by run.py.
mod after;
mod before;

use std::hint::black_box;
use std::ops::Range;
use std::time::Instant;

fn compare(text: &str, ranges: impl IntoIterator<Item = Range<usize>>) -> usize {
    let old = before::Editor { text: text.into() };
    let new = after::Editor { text: text.into() };
    let mut count = 0;
    for range in ranges {
        let bytes = old.bytes(range.clone());
        assert_eq!(new.bytes(range.clone()), bytes);
        let units = old.units(bytes.clone());
        assert_eq!(new.units(bytes.clone()), units);
        let (mut a, mut b) = (None, None);
        assert_eq!(
            old.read(range.clone(), &mut a),
            new.read(range.clone(), &mut b)
        );
        assert_eq!(a, b);
        assert_eq!(b, Some(units));
        count += 1;
    }
    count
}

fn check() -> usize {
    let mut count = 0;
    let mut seed = 47u32;
    let mut next = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as usize
    };
    for n in 0..128 {
        let mut text = String::new();
        let alphabet = [
            "x",
            " ",
            "أ",
            "न",
            "影",
            "🌊",
            "\r\n",
            "e\u{301}",
            "🇩🇪",
            "👩🏽‍💻",
            "\0",
        ];
        for _ in 0..n {
            text.push_str(alphabet[next() % alphabet.len()]);
        }
        let end = text.encode_utf16().count();
        let ranges = (0..1024).map(|i| {
            let start = next() % (end + 2);
            match i % 8 {
                0 => 0..start,
                1 => start..start,
                2 => start..start + 1,
                3 => start..start + 16,
                4 => start..usize::MAX,
                5 => usize::MAX..usize::MAX,
                _ => start..next() % (end + 2),
            }
        });
        count += compare(&text, ranges);
    }
    count
}

fn timed(count: usize, mut f: impl FnMut(usize)) -> u128 {
    let start = Instant::now();
    for i in 0..count {
        f(i);
    }
    start.elapsed().as_nanos()
}

fn main() {
    let checked = check();
    println!("input,bytes,action,round,count,checked,before_ns,after_ns");
    for (name, sample, copies) in [
        ("search", "Lake", 1),
        ("marked", "東京🌊", 1),
        ("address", "Marine Drive, Mumbai", 1),
        ("caption", "مرفأ • Málaga 👋🏽", 1),
        ("paragraph", "المدخل 3 • Círculo azul 波🌊\n", 40),
        ("english", "Calm waters off the coast.\n", 2400),
        ("mixed", "أهلاً بالمدينة • 海風と波 🌊🌊.\n", 1200),
        ("ideographs", "朝日を映す海と砂浜。\n", 2000),
    ] {
        let text = sample.repeat(copies);
        let len = text.encode_utf16().count();
        let old = before::Editor { text: text.clone() };
        let new = after::Editor { text: text.clone() };
        let ranges = (0..8)
            .map(|i| {
                // Short reads near the insertion point. Start-of-document reads
                // use the same prefix even as the document grows.
                let end = len.saturating_sub(i % len.min(6));
                end.saturating_sub(1 + i % 4)..end
            })
            .collect::<Vec<_>>();
        let selected = ranges
            .iter()
            .map(|r| old.bytes(r.clone()))
            .collect::<Vec<_>>();
        assert_eq!(compare(&text, ranges.iter().cloned()), ranges.len());
        assert_eq!(compare(&text, (1..=4).map(|end| 0..end)), 4);
        for action in ["select", "report", "read", "prefix"] {
            let count = if action == "prefix" {
                65536
            } else {
                (2_000_000 / text.len()).clamp(64, 131072)
            };
            macro_rules! batch {
                ($e:ident) => {{
                    let editor = black_box(&$e);
                    match action {
                        "select" => timed(count, |i| {
                            black_box(editor.bytes(black_box(ranges[i % 8].clone())));
                        }),
                        "report" => timed(count, |i| {
                            black_box(editor.units(black_box(selected[i % 8].clone())));
                        }),
                        "read" | "prefix" => {
                            let prefix = action == "prefix";
                            timed(count, |i| {
                                let r = if prefix {
                                    0..1 + i % 4
                                } else {
                                    ranges[i % 8].clone()
                                };
                                let mut actual = None;
                                black_box((editor.read(black_box(r), &mut actual), actual));
                            })
                        }
                        _ => unreachable!(),
                    }
                }};
            }
            for round in 0..12 {
                let (a, b) = if round % 2 == 0 {
                    (batch!(old), batch!(new))
                } else {
                    let b = batch!(new);
                    (batch!(old), b)
                };
                println!(
                    "{name},{},{action},{round},{count},{checked},{a},{b}",
                    text.len()
                );
            }
        }
    }
}
