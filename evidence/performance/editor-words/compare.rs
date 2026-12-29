//! Compare the word lookups from revision 9f2857bf7 with the shared editor.
//! Both implementations link the same locked Unicode segmentation library.
use std::{hint::black_box, ops::Range, time::Instant};
use unicode_segmentation::UnicodeSegmentation;

#[path = "../../../crates/glassloom/src/editor/words.rs"]
mod words;

fn next(text: &str, head: usize) -> usize {
    text.unicode_word_indices()
        .map(|(i, word)| i + word.len())
        .find(|&end| end > head)
        .unwrap_or(text.len())
}

fn previous(text: &str, head: usize) -> usize {
    text.unicode_word_indices()
        .rev()
        .find(|&(i, _)| i < head)
        .map_or(0, |(i, _)| i)
}

fn segment(text: &str, index: usize) -> Option<Range<usize>> {
    text.split_word_bound_indices()
        .find(|(i, word)| i + word.len() > index || i + word.len() == text.len())
        .map(|(i, word)| i..i + word.len())
}

fn validate() -> usize {
    let alphabet: Vec<char> = concat!(
        " 、。 ab’+99,אカ🇩🇪③\u{200d}Ⓜℹ\u{301}\u{345}سأ\u{2060}\u{2068}\u{202f}\u{3000}",
        "\u{2003}\u{2028}\r\n\t \n \t\r\t \r   _-:.-\u{fe0f}📍 \u{180e}\u{85}\u{a0}🌊\u{feff}",
    )
    .chars()
    .collect();
    let mut state: u64 = 0x98765412;
    let mut sample = |n: usize| {
        state ^= state << 13;
        state ^= state >> 7;
        state ^= state << 17;
        state as usize % n
    };
    let mut checked = 0;
    for _ in 0..80_000 {
        let s: String = (0..sample(48))
            .map(|_| alphabet[sample(alphabet.len())])
            .collect();
        for i in s.char_indices().map(|(i, _)| i).chain([s.len()]) {
            assert_eq!(next(&s, i), words::next(&s, i));
            assert_eq!(previous(&s, i), words::previous(&s, i));
            assert_eq!(segment(&s, i), words::segment(&s, i));
            checked += 1;
        }
    }
    checked
}

fn measure<T>(
    function: fn(&str, usize) -> T,
    text: &str,
    indices: &[usize],
    iterations: usize,
) -> u128 {
    let start = Instant::now();
    for _ in 0..iterations {
        for &index in indices {
            black_box(function(black_box(text), black_box(index)));
        }
    }
    start.elapsed().as_nanos()
}

fn compare<T: PartialEq + std::fmt::Debug>(
    name: &str,
    text: &str,
    indices: &[usize],
    action: &str,
    before: fn(&str, usize) -> T,
    after: fn(&str, usize) -> T,
    checked: usize,
) {
    for &index in indices {
        assert_eq!(before(text, index), after(text, index));
    }
    let iterations = (500_000 / text.len() / indices.len()).max(3);
    let count = iterations * indices.len();
    let size = text.len();
    for round in 0..12 {
        let a = || measure(before, text, indices, iterations);
        let b = || measure(after, text, indices, iterations);
        let (old, new) = if round % 2 == 0 {
            (a(), b())
        } else {
            let new = b();
            (a(), new)
        };
        println!("{name},{size},{action},{round},{count},{checked},{old},{new}");
    }
}

fn main() {
    let checked = validate();
    let paragraph =
        "Walk along the shore. Explorer’s notes 09:30.\nسبيل البحر. 東京 🏖️ e\u{301}toile. שלום\n";
    println!("input,bytes,action,round,count,checked,before_ns,after_ns");
    for (name, text) in [
        ("field", "lake".to_owned()),
        ("search", "Glass lake café".to_owned()),
        ("paragraph", paragraph.repeat(4)),
        ("notes", paragraph.repeat(640)),
        (
            "single_line",
            "Book a seat on the 10:15 express. ".repeat(1920),
        ),
        ("japanese", "おはようございます。".repeat(256)),
        ("token", "a".repeat(8192)),
    ] {
        let starts: Vec<_> = text
            .char_indices()
            .map(|(i, _)| i)
            .chain([text.len()])
            .collect();
        let intervals = 66.min(starts.len() - 1);
        let indices: Vec<_> = (0..=intervals)
            .map(|i| starts[i * (starts.len() - 1) / intervals])
            .collect();
        compare(name, &text, &indices, "next", next, words::next, checked);
        compare(
            name,
            &text,
            &indices,
            "prev",
            previous,
            words::previous,
            checked,
        );
        compare(
            name,
            &text,
            &indices,
            "segment",
            segment,
            words::segment,
            checked,
        );
    }
}
