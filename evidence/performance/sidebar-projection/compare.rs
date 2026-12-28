// The driver supplies the two implementations and their setup expressions.
#![allow(dead_code, unused_imports)]
use std::{
    borrow::Cow,
    cell::OnceCell,
    collections::{BTreeSet, HashMap},
    hint::black_box,
    rc::Rc,
    sync::Arc,
    time::Instant,
};

type SharedString = Cow<'static, str>;
type Hsla = [f32; 4];
#[derive(Debug, PartialEq)]
struct Snapshot {
    headings: Vec<usize>,
    slots: Vec<usize>,
    ids: Vec<usize>,
    selection: Vec<[usize; 2]>,
    rows: Vec<(usize, bool, bool, bool, bool)>,
}

#[derive(Default)]
struct Work {
    ns: u128,
    maps: usize,
    updates: usize,
}

macro_rules! version {
    ($name:ident, $model:literal, $setup:literal) => {
        mod $name {
            use super::*;
            include!($model);
            include!($setup);

            fn make(
                size: usize,
                mode: &str,
                step: usize,
            ) -> (Vec<GlassListSection>, Rc<GlassListState>) {
                let selected = if mode == "visible" { 0 } else { size - 1 };
                let mut state = GlassListState::new(Some(selected));
                let mut sections = Vec::new();
                let row = |id| GlassListRow::new(id, "Document");
                for i in 0..4 {
                    let base = i * (size / 4);
                    let mut section = GlassListSection::new(if i == 2 { "" } else { "Projects" });
                    if matches!(mode, "expanded" | "hidden" | "disclosure") {
                        for start in (base..base + size / 4).step_by(8) {
                            if mode == "expanded"
                                || start + 8 < size
                                || (mode == "disclosure" && step % 2 == 1)
                            {
                                state.set_expanded(start, true);
                            }
                            section
                                .rows
                                .push(row(start).children((start + 1..start + 8).map(row)));
                        }
                    } else {
                        section.rows.extend((base..base + size / 4).map(row));
                        if i == 3 && mode == "moving" && step % 2 == 1 {
                            let n = section.rows.len();
                            section.rows.swap(n - 1, n - 2);
                        }
                    }
                    sections.push(section);
                }
                (sections, Rc::new(state))
            }

            // The first twelve rows are on screen. Verify all section offsets
            // and the AppKit index/ID pairs before timing either version.
            pub fn exercise<const VERIFY: bool>(
                size: usize,
                mode: &str,
                iterations: usize,
            ) -> (Vec<Snapshot>, Work) {
                let inputs: Vec<_> = (0..iterations).map(|i| make(size, mode, i)).collect();
                let mut snapshots = Vec::new();
                let mut last = Vec::new();
                let mut previous = None;
                let mut work = Work::default();
                let records = std::array::from_fn::<_, 12, _>(|index| Record {
                    index,
                    kind: 3,
                    row: index,
                    selected: mode == "visible" && index == 0,
                    ..Record::default()
                });
                let start = Instant::now();
                for (sections, state) in black_box(inputs) {
                    let (lines, headings, slots, mut rows) = project(sections, state);
                    let reuse = match previous.as_mut() {
                        Some(old) => rows.inherit(old),
                        None => false,
                    };
                    if !reuse {
                        last = rows.selection(black_box(&records));
                        work.updates += 1;
                    }
                    work.maps += usize::from(rows.reverse.get().is_some());
                    if VERIFY {
                        for (index, &slot) in slots.iter().enumerate() {
                            assert_eq!(lines[slot].id(), Some(rows.ids[index]));
                            assert_eq!(slot - headings.partition_point(|&h| h < slot), index);
                        }
                        let states = (0..rows.ids.len())
                            .map(|index| {
                                let mut r = Record::default();
                                rows.describe(index, &mut r);
                                if let Some(visible) = records.get(index) {
                                    assert_eq!(
                                        (visible.row, visible.selected),
                                        (r.row, r.selected)
                                    );
                                }
                                (r.level, r.focused, r.selected, r.branch, r.expanded)
                            })
                            .collect();
                        snapshots.push(Snapshot {
                            headings: headings.clone(),
                            slots: slots.to_vec(),
                            ids: rows.ids.to_vec(),
                            selection: last.clone(),
                            rows: states,
                        });
                    }
                    black_box((&lines, &headings, &slots, &rows, &last));
                    previous = Some(rows);
                }
                work.ns = start.elapsed().as_nanos();
                (snapshots, work)
            }
        }
    };
}

version!(before, "before.rs", "before_setup.rs");
version!(after, "after.rs", "after_setup.rs");

fn main() {
    println!(
        "rows,case,round,iterations,before_ns,after_ns,before_maps,after_maps,before_updates,after_updates"
    );
    for size in [32, 512, 8192] {
        let count = 32768 / size;
        for mode in [
            "visible",
            "offscreen",
            "expanded",
            "hidden",
            "moving",
            "disclosure",
        ] {
            assert_eq!(
                before::exercise::<true>(size, mode, 4).0,
                after::exercise::<true>(size, mode, 4).0
            );
            let old = || before::exercise::<false>(size, mode, count).1;
            let new = || after::exercise::<false>(size, mode, count).1;
            for round in 0..14 {
                let (a, b) = if round % 2 == 0 {
                    (old(), new())
                } else {
                    let b = new();
                    (old(), b)
                };
                if round >= 2 {
                    println!(
                        "{size},{mode},{},{count},{},{},{},{},{},{}",
                        round - 2,
                        a.ns,
                        b.ns,
                        a.maps,
                        b.maps,
                        a.updates,
                        b.updates
                    );
                }
            }
        }
    }
}
