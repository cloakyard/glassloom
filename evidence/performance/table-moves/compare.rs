// Build both complete table models. Unused view glue is stubbed.
#![allow(dead_code, unused_imports)]
extern crate self as gpui;
use std::{hint::black_box, rc::Rc, time::Instant};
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

    // The lowest ID may be in the middle of a selection.
    fn id(i: usize) -> usize {
        (i * 8011) % 65536 + 23
    }

    #[derive(Clone, Copy)]
    struct Case {
        rows: usize,
        count: usize,
        retain: bool,
        scattered: bool,
        reverse: bool,
    }

    macro_rules! runner {
        ($module:ident) => {{
            use $module::*;
            let make = |case: Case| {
                let data = GlassTableData::new(
                    [GlassTableColumn::new("n", "Number", 140.)],
                    (0..case.rows).map(|i| GlassTableRow::new(id(i))),
                );
                let mut state = GlassTableState::default();
                for i in (0..case.count).rev() {
                    let index = case.rows / 2 + if case.scattered { 2 * i } else { i };
                    assert!(data.select_row(&mut state, id(index), GlassTableSelection::Add));
                }
                data.visible_rows(&state);
                (data, state)
            };
            let step =
                |(data, state): &mut (GlassTableData, GlassTableState), case: Case, i: usize| {
                    let old = case.retain.then(|| black_box(data.clone()));
                    let direction = if i % 2 == 0 {
                        GlassTableMoveDirection::Up
                    } else {
                        GlassTableMoveDirection::Down
                    };
                    let mut request = if case.scattered {
                        data.selection_move_to(state, case.rows / 2).unwrap()
                    } else {
                        data.adjacent_selection_move(state, direction).unwrap()
                    };
                    if case.reverse {
                        request.rows.reverse();
                    }
                    assert!(data.move_rows(black_box(request)));
                    let projection = data.visible_rows(state);
                    if case.scattered {
                        *data = old.unwrap();
                    }
                    projection
                };
            let run = move |host: &mut (GlassTableData, GlassTableState), case, n| {
                let start = Instant::now();
                for i in 0..n {
                    black_box(step(black_box(host), case, i));
                }
                start.elapsed().as_secs_f64() * 1e9 / n as f64
            };
            (make, step, run)
        }};
    }

    // Enumerate length 0 through 5 with repetition from six sibling IDs
    // and one stale ID, crossed with every anchor, append and a stale anchor.
    fn verify_requests() {
        let ids = [7, 4, 12, 8, 5, 2];
        let old = before::GlassTableData::new(
            [before::GlassTableColumn::new("n", "n", 120.)],
            ids.map(before::GlassTableRow::new),
        );
        let new = after::GlassTableData::new(
            [after::GlassTableColumn::new("n", "n", 120.)],
            ids.map(after::GlassTableRow::new),
        );
        let x = old.visible_rows(&Default::default());
        let y = new.visible_rows(&Default::default());
        let mut queries = 0;
        let mut changed = 0;
        for len in 0..=5 {
            for mut mask in 0..7usize.pow(len) {
                let mut rows = Vec::new();
                for _ in 0..len {
                    rows.push(*ids.get(mask % 7).unwrap_or(&42));
                    mask /= 7;
                }
                for anchor in ids.map(Some).into_iter().chain([None, Some(42)]) {
                    let mut a = old.clone();
                    let mut b = new.clone();
                    let accepted = a.move_rows(before::GlassTableGroupMove {
                        rows: rows.clone(),
                        parent: None,
                        before: anchor,
                    });
                    assert_eq!(
                        accepted,
                        b.move_rows(after::GlassTableGroupMove {
                            rows: rows.clone(),
                            parent: None,
                            before: anchor
                        }),
                        "{rows:?} before {anchor:?}"
                    );
                    let left = a.visible_rows(&Default::default());
                    let right = b.visible_rows(&Default::default());
                    assert_eq!(left, right);
                    assert_eq!(Rc::ptr_eq(&x, &left), Rc::ptr_eq(&y, &right));
                    queries += 1;
                    changed += usize::from(accepted);
                }
            }
        }
        assert_eq!((queries, changed), (156864, 2834));
        eprintln!("Compared {queries} requests, {changed} applied");
        assert_eq!(*x, ids);
        assert_eq!(*y, ids);
    }

    pub fn bench() {
        verify_requests();
        let (old, check_old, before) = runner!(before);
        let (new, check_new, after) = runner!(after);
        println!("rows,count,retain,scattered,reverse,checked,batch,iterations,before_ns,after_ns");
        for rows in [32, 8192, 65536] {
            for (count, retain, scattered, reverse) in [
                (1, true, false, false),
                (2, false, false, false),
                (2, true, false, false),
                (8, true, false, false),
                (2, true, true, false),
                (2, true, true, true),
            ] {
                let case = Case {
                    rows,
                    count,
                    retain,
                    scattered,
                    reverse,
                };
                let mut a = old(case);
                let mut b = new(case);
                let source: Vec<_> = (0..rows).map(id).collect();
                let mut expected: Vec<_> = source
                    .iter()
                    .copied()
                    .filter(|v| !b.1.selection().contains(v))
                    .collect();
                expected.splice(
                    rows / 2 - 1..rows / 2 - 1,
                    source
                        .iter()
                        .copied()
                        .filter(|v| b.1.selection().contains(v)),
                );
                for i in 0..32 {
                    let x = check_old(&mut a, case, i);
                    let y = check_new(&mut b, case, i);
                    assert_eq!(x, y);
                    assert_eq!(
                        *y,
                        if i % 2 == 0 || scattered {
                            &expected
                        } else {
                            &source
                        }[..]
                    );
                    assert_eq!(a.1.selection(), b.1.selection());
                    assert_eq!(a.1.current(), b.1.current());
                }
                let n = (1_048_576 / rows).max(32);
                for batch in 0..12 {
                    let (x, y) = if batch % 2 == 0 {
                        (before(&mut a, case, n), after(&mut b, case, n))
                    } else {
                        let y = after(&mut b, case, n);
                        (before(&mut a, case, n), y)
                    };
                    assert_eq!(*a.0.visible_rows(&a.1), source);
                    assert_eq!(*b.0.visible_rows(&b.1), source);
                    println!(
                        "{rows},{count},{retain},{scattered},{reverse},32,{batch},{n},{x:.3},{y:.3}"
                    );
                }
            }
        }
    }
}

fn main() {
    table::bench();
}
