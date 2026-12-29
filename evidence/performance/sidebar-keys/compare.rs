// The driver supplies the actual sidebar state, flattening and key handlers.
#![allow(dead_code, unused_imports)]
use std::{borrow::Cow, collections::BTreeSet, hint::black_box, sync::Arc, time::Instant};

type SharedString = Cow<'static, str>;
type Hsla = [f32; 4];

fn id(row: usize) -> usize {
    // Deliberately different from display index and ordinal within a section.
    (row * 8011) % 65536 + 23
}

#[derive(Debug, PartialEq)]
struct Snapshot {
    lines: Vec<(
        Option<usize>,
        SharedString,
        usize,
        bool,
        usize,
        Option<Hsla>,
    )>,
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    accessible: (Vec<usize>, Vec<usize>, Vec<usize>, Option<[usize; 2]>),
    changes: Vec<Option<(usize, Option<usize>, [bool; 8])>>,
}

const KEYS: [&str; 5] = ["left", "right", "up", "down", "return"];

macro_rules! workload {
    () => {
        fn row(i: usize) -> GlassListRow {
            GlassListRow::new(id(i), if i % 2 == 0 { "Album" } else { "Track" })
                .marker([0.4, 0.6, 0.5, 1.0])
                .badge(i % 5)
        }

        pub fn check(shape: u8, mask: u8, selected: Option<usize>) -> Snapshot {
            let mut state = GlassListState::new(selected);
            for i in 0..8 {
                state.set_expanded(id(i), mask & (1 << i) != 0);
            }
            // Vary the section order, remove a heading, reparent two rows
            // and exchange a leaf with a parent. Row IDs stay unique.
            let mut deep = row(1).children([row(2)]);
            let mut other = row(5);
            if shape & 1 != 0 {
                deep = deep.children([row(3), row(4)]);
            } else {
                other = other.children([row(3), row(4)]);
            }
            if shape & 2 != 0 {
                std::mem::swap(&mut deep, &mut other);
            }
            let mut sections = vec![
                GlassListSection::new("First").rows([row(0).children([deep])]),
                GlassListSection::new("Empty"),
                GlassListSection::new(if shape & 4 != 0 { "" } else { "Second" }).rows([
                    other,
                    row(6),
                    row(7),
                ]),
            ];
            if shape & 8 != 0 {
                sections.reverse();
            }
            let p = outline(sections, &state);
            let changes = KEYS
                .map(|key| {
                    drive(&state, &p, key).map(|(line, next)| {
                        (
                            line,
                            next.selection,
                            std::array::from_fn(|i| next.is_expanded(id(i))),
                        )
                    })
                })
                .into();
            assert_eq!(state.selection, selected);
            for i in 0..8 {
                assert_eq!(state.is_expanded(id(i)), mask & (1 << i) != 0);
            }
            Snapshot {
                lines: p
                    .lines
                    .iter()
                    .map(|line| match line {
                        Line::Header(title) => (None, title.clone(), 0, false, 0, None),
                        Line::Row {
                            row, depth, branch, ..
                        } => (
                            Some(row.id),
                            row.label.clone(),
                            *depth,
                            *branch,
                            row.badge,
                            row.marker,
                        ),
                    })
                    .collect(),
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                accessible: (
                    p.accessible.headings,
                    p.accessible.indices,
                    p.accessible.ids,
                    p.accessible.selected,
                ),
                changes,
            }
        }

        fn sections(size: usize, flat: bool) -> Vec<GlassListSection> {
            (0..4)
                .map(|i| {
                    let start = size / 4 * i;
                    let range = start..start + size / 4;
                    let section = GlassListSection::new(if i == 2 { "" } else { "Albums" });
                    if flat {
                        section.rows(range.map(row))
                    } else {
                        section.rows(
                            range
                                .step_by(8)
                                .map(|j| row(j).children((j + 1..j + 8).map(row))),
                        )
                    }
                })
                .collect()
        }

        pub fn run(size: usize, case: &str, rebuild: bool, n: usize) -> u128 {
            let flat = case == "flat";
            let (key, selected) = match case {
                "flat" | "expanded" => ("up", size - 1),
                "parent" => ("left", size - 1),
                "disclose" => ("left", size - 8),
                "pass" => ("return", size - 1),
                "hidden" => ("down", size - 1),
                _ => unreachable!(),
            };
            let mut state = GlassListState::new(Some(id(selected)));
            if !flat {
                for i in (0..size).step_by(8) {
                    state.set_expanded(id(i), case != "hidden" || i < size - 8);
                }
            }
            let p = outline(sections(size, flat), &state);
            let result = drive(&state, &p, key);
            assert_eq!(result.is_some(), case != "pass");
            if let Some((line, next)) = result {
                let expected = match case {
                    "parent" | "disclose" => size - 8,
                    "hidden" => 0,
                    _ => size - 2,
                };
                assert_eq!(p.lines[line].id(), Some(id(expected)));
                assert_eq!(next.selection, Some(id(expected)));
                assert_eq!(
                    next.is_expanded(id(size - 8)),
                    matches!(case, "parent" | "expanded")
                );
            }
            let start = Instant::now();
            if rebuild {
                for _ in 0..n {
                    // Mirror GlassList::new and the retained state check. A
                    // fresh source tree and projection are built every time.
                    let current = black_box(&state).clone();
                    if black_box(&state) != black_box(&current) {
                        panic!("cloned state changed");
                    }
                    let view = outline(sections(black_box(size), flat), &current);
                    black_box(drive(&current, black_box(&view), black_box(key)));
                }
            } else {
                for _ in 0..n {
                    black_box(drive(black_box(&state), black_box(&p), black_box(key)));
                }
            }
            start.elapsed().as_nanos()
        }
    };
}

mod before {
    use super::*;
    include!("before.rs");
    fn drive(state: &GlassListState, p: &Projection, key: &str) -> Option<(usize, GlassListState)> {
        let mut next = state.clone();
        next.step(&p.lines, key).map(|line| (line, next))
    }
    workload!();
}
mod after {
    use super::*;
    include!("after.rs");
    fn drive(state: &GlassListState, p: &Projection, key: &str) -> Option<(usize, GlassListState)> {
        state.step(&p.lines, p.selected_line, key)
    }
    workload!();
}

fn main() {
    let mut checked = 0;
    let mut changed = 0;
    for shape in 0..16 {
        for mask in 0..=255 {
            for selected in (0..9).map(|i| Some(id(i))).chain([None]) {
                let a = before::check(shape, mask, selected);
                let b = after::check(shape, mask, selected);
                assert_eq!(a, b, "{shape} {mask} {selected:?}");
                checked += KEYS.len();
                changed += a.changes.iter().flatten().count();
            }
        }
    }
    println!("rows,case,scope,round,count,before_ns,after_ns,checked,changed");
    for size in [32, 512, 8192] {
        for case in ["flat", "expanded", "parent", "hidden", "disclose", "pass"] {
            for rebuild in [false, true] {
                // More requests per dispatch batch so the faster version
                // runs long enough to time on a nanosecond clock.
                let (scope, count) = if rebuild {
                    ("rebuild", 32768 / size)
                } else {
                    ("dispatch", (65536 / size).max(1024))
                };
                let old = || before::run(size, case, rebuild, count);
                let new = || after::run(size, case, rebuild, count);
                for r in 0..14 {
                    let (a, b) = if r % 2 == 0 {
                        (old(), new())
                    } else {
                        let b = new();
                        (old(), b)
                    };
                    if r >= 2 {
                        println!(
                            "{size},{case},{scope},{},{count},{a},{b},{checked},{changed}",
                            r - 2
                        );
                    }
                }
            }
        }
    }
}
