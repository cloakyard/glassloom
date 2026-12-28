// Build both complete table models. Unused view glue is stubbed.
#![allow(dead_code, unused_imports)]
extern crate self as gpui;
use std::{hint::black_box, time::Instant};
pub type Pixels = f32;
pub type SharedString = std::sync::Arc<str>;
pub struct AnyElement;
pub struct Window;
pub struct App;
pub trait IntoElement {
    fn into_any_element(self) -> AnyElement;
}
pub fn px(value: f32) -> Pixels {
    value
}

mod table {
    use super::*;
    pub mod after;
    pub mod before;
    const LEFT: f32 = 10.;
    const RIGHT: f32 = 27.;

    macro_rules! runner {
        ($module:ident) => {{
            use $module::*;
            let make = |size: usize, mode: &str| {
                let cell = |id: usize| {
                    let row = GlassTableRow::new(id)
                        .text("category", "Album")
                        .number("id", id as i64);
                    // The key order has ties and missing values in the text case.
                    let key = (id as u64 * 2_654_435_761) % 65_537;
                    match mode {
                        "ordered" => row.number("rank", id as i64),
                        "text" if id % 11 == 0 => row,
                        "text" => row.text("rank", format!("Édition {}", key % 191)),
                        _ => row.number("rank", key as i64),
                    }
                };
                let cols =
                    ["category", "id", "rank"].map(|key| GlassTableColumn::new(key, key, 120.));
                let nested = matches!(mode, "nested" | "disclose" | "folder");
                let stride = if nested { 8 } else { 1 };
                let rows = (0..size).step_by(stride).map(|id| {
                    if nested {
                        GlassDisclosureTableRow::new(cell(id), (id + 1..id + stride).map(cell))
                            .into()
                    } else {
                        cell(id)
                    }
                });
                let data = GlassTableData::new(cols, rows);
                let mut first = GlassTableState::default();
                if nested {
                    for id in (0..size).step_by(stride) {
                        first.set_expanded(id, true);
                    }
                }
                let mut next = first.clone();
                if mode == "disclose" {
                    // Remeasure the list after closing all branches and reopening.
                    next = GlassTableState::default();
                } else if mode == "folder" {
                    first.sort_by("rank", false);
                    next.sort_by("rank", false);
                    next.set_expanded(size / 2, false);
                } else {
                    first.sort_by("rank", false);
                    next.sort_by("rank", mode != "cache");
                }
                (data, [first, next])
            };
            let run = |(data, states): &(GlassTableData, [GlassTableState; 2]), n: usize| {
                let start = Instant::now();
                for i in 0..n {
                    black_box(data.visible_rows(black_box(&states[i % 2])));
                }
                start.elapsed().as_secs_f64() * 1e9 / n as f64
            };
            (make, run)
        }};
    }

    pub fn bench() {
        let (old, before) = runner!(before);
        let (new, after) = runner!(after);
        println!("action,rows,first_order,next_order,batch,iterations,before_ns,after_ns");
        for size in [32, 512, 8192] {
            for mode in [
                "number", "text", "ordered", "nested", "disclose", "folder", "cache",
            ] {
                let a = old(size, mode);
                let b = new(size, mode);
                let mut sums = [0u64; 2];
                for i in [0, 1, 0, 1] {
                    let x = a.0.visible_rows(&a.1[i]);
                    let y = b.0.visible_rows(&b.1[i]);
                    assert_eq!(
                        x.len(),
                        match (mode, i) {
                            ("disclose", 1) => size / 8,
                            ("folder", 1) => size - 7,
                            _ => size,
                        }
                    );
                    assert_eq!(x, y);
                    sums[i] = x
                        .iter()
                        .enumerate()
                        .map(|(pos, &id)| (pos + 1) as u64 * (id + 1) as u64)
                        .sum();
                }
                let [first, next] = sums;
                let n = if mode == "cache" {
                    100_000
                } else {
                    (16_384 / size).max(4)
                };
                for batch in 0..12 {
                    let (x, y) = if batch % 2 == 0 {
                        (before(&a, n), after(&b, n))
                    } else {
                        let y = after(&b, n);
                        (before(&a, n), y)
                    };
                    println!("{mode},{size},{first},{next},{batch},{n},{x:.3},{y:.3}");
                }
            }
        }
    }
}

fn main() {
    table::bench();
}
