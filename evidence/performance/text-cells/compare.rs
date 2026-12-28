//! Replay the desktop accessibility path with synthetic, pre-shaped rows.
use std::{hint::black_box, ops::Range, time::Instant};
use unicode_segmentation::UnicodeSegmentation;

type Pixels = f32;
struct Cell {
    bytes: Range<usize>,
    span: Range<Pixels>,
    rtl: bool,
}

#[path = "../../../crates/glassloom/src/editor/visual/access.rs"]
mod access;

type Output = Vec<(Range<usize>, Range<Pixels>, Pixels)>;
struct Row {
    text: String,
    width: Pixels,
    glyphs: Vec<(usize, Pixels)>,
    cells: Vec<Cell>,
    clip: Range<Pixels>,
}

impl Row {
    fn new(count: usize, mixed: bool, visible: usize) -> Self {
        let text = if mixed { "AאבC" } else { "Wave" }.repeat(count / 4);
        let mut glyphs = Vec::new();
        let mut cells = Vec::new();
        for (i, (start, ch)) in text.char_indices().enumerate() {
            let x = (i as f32) * 7.25;
            glyphs.push((start, x));
            if mixed {
                let rtl = matches!(i % 4, 1 | 2);
                let left = match i % 4 {
                    1 => x + 7.25,
                    2 => x - 7.25,
                    _ => x,
                };
                cells.push(Cell {
                    bytes: start..start + ch.len_utf8(),
                    span: left..left + 7.25,
                    rtl,
                });
            }
        }
        cells.sort_unstable_by(|a, b| a.span.start.total_cmp(&b.span.start));
        let width = count as f32 * 7.25;
        Self {
            text,
            width,
            glyphs,
            cells,
            clip: width - visible as f32 * 7.25..width,
        }
    }

    fn edge(&self, byte: usize) -> Pixels {
        if let Some(cell) = self.cells.iter().find(|c| c.bytes.contains(&byte)) {
            if cell.rtl {
                cell.span.end
            } else {
                cell.span.start
            }
        } else {
            self.glyphs
                .iter()
                .find(|g| g.0 >= byte)
                .map_or(self.width, |g| g.1)
        }
    }

    // Previous stop collection and span lookup, followed by one leading
    // edge lookup per visible cell as in the AppKit peer at bcc9ab6a3.
    #[inline(never)]
    fn before(&self, out: &mut Output) {
        let stops: Vec<_> = self
            .text
            .grapheme_indices(true)
            .map(|(i, _)| i)
            .chain([self.text.len()])
            .collect();
        let spans: Vec<_> = if self.cells.is_empty() {
            let mut glyphs = self.glyphs.iter().peekable();
            let mut edges = stops.iter().map(|&i| {
                while glyphs.next_if(|g| g.0 < i).is_some() {}
                glyphs.peek().map_or(self.width, |g| g.1)
            });
            let mut previous = edges.next().unwrap_or_default();
            edges
                .map(|end| std::mem::replace(&mut previous, end)..end)
                .collect()
        } else {
            let mut spans = vec![0.0..0.0; stops.len() - 1];
            for c in &self.cells {
                let start = stops.partition_point(|&i| i < c.bytes.start);
                let end = stops.partition_point(|&i| i < c.bytes.end);
                spans[start..end].fill(c.span.clone());
            }
            spans
        };
        for (pair, span) in stops.windows(2).zip(spans) {
            if span.end > self.clip.start && span.start < self.clip.end {
                out.push((pair[0]..pair[1], span, self.edge(pair[0])));
            }
        }
    }
    #[inline(never)]
    fn after(&self, out: &mut Output) {
        access::visit(
            &self.text,
            self.width,
            self.glyphs.iter().copied(),
            &self.cells,
            |bytes, span, leading| {
                if span.end > self.clip.start && span.start < self.clip.end {
                    out.push((bytes, span, leading));
                }
            },
        );
    }
}

fn main() {
    println!("kind,graphemes,visible,iterations,pair,before_ns,after_ns");
    for (count, visible, n) in [
        (16, 16, 20000),
        (80, 80, 4000),
        (256, 80, 1500),
        (2048, 80, 200),
        (2048, 2048, 10),
    ] {
        for mixed in [false, true] {
            let row = Row::new(count, mixed, visible);
            let mut reference = Vec::new();
            let mut out = Vec::new();
            row.before(&mut reference);
            row.after(&mut out);
            assert_eq!(out, reference);
            assert_eq!(out.len(), visible);
            let mut time = |visit: fn(&Row, &mut Output)| {
                let start = Instant::now();
                for _ in 0..n {
                    out.clear();
                    visit(black_box(&row), &mut out);
                    black_box(&out);
                }
                let ns = start.elapsed().as_nanos() as f64 / n as f64;
                assert_eq!(out, reference);
                ns
            };
            let kind = if mixed { "mixed" } else { "latin" };
            for i in 0..10 {
                let (a, b) = if i % 2 == 0 {
                    (time(Row::before), time(Row::after))
                } else {
                    let b = time(Row::after);
                    (time(Row::before), b)
                };
                println!("{kind},{count},{visible},{n},{i},{a:.2},{b:.2}");
            }
        }
    }
}
