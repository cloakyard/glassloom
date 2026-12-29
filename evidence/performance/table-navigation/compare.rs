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
            let make = |size: usize| {
                let data = GlassTableData::new(
                    [GlassTableColumn::new("n", "Number", 140.)],
                    (0..size).map(|i| GlassTableRow::new(17 * i + 23).number("n", i as i64)),
                );
                let mut state = GlassTableState::default();
                state.sort_by("n", true);
                let ids = data.visible_rows(&state);
                state.navigate(&data, &ids, "end", false, 3);
                (data, state)
            };
            let step =
                |data: &GlassTableData, state: &mut GlassTableState, mode: &str, i: usize| {
                    let ids = data.visible_rows(state);
                    let key = match mode {
                        "jump" => ["home", "end"][i % 2],
                        "pages" => ["pageup", "pagedown"][i / 8 % 2],
                        "arrows" | "shift" => ["up", "down"][i / 8 % 2],
                        "external" => {
                            // Unrelated host updates invalidate the cursor hint.
                            state.select(Some(ids[ids.len() / 2 + (i * 997) % (ids.len() / 2)]));
                            "up"
                        }
                        _ => unreachable!(),
                    };
                    state
                        .navigate(data, &ids, black_box(key), mode == "shift", 3)
                        .unwrap()
                };
            let run = move |(data, state): &mut (GlassTableData, GlassTableState), mode, n| {
                let start = Instant::now();
                for i in 0..n {
                    black_box(step(data, black_box(state), mode, i));
                }
                start.elapsed().as_secs_f64() * 1e9 / n as f64
            };
            (make, step, run)
        }};
    }

    pub fn bench() {
        let (old, check_old, before) = runner!(before);
        let (new, check_new, after) = runner!(after);
        println!("action,rows,checked,checksum,batch,iterations,before_ns,after_ns");
        for size in [32, 8192, 65536] {
            for mode in ["arrows", "shift", "pages", "jump", "external"] {
                let mut a = old(size);
                let mut b = new(size);
                assert_eq!(a.0.visible_rows(&a.1), b.0.visible_rows(&b.1));
                let mut checksum = 0;
                for i in 0..64 {
                    let x = check_old(&a.0, &mut a.1, mode, i);
                    let y = check_new(&b.0, &mut b.1, mode, i);
                    assert_eq!(x, y);
                    assert_eq!(a.1.current(), b.1.current());
                    assert_eq!(b.1.current(), Some((size - y - 1) * 17 + 23));
                    assert_eq!(a.1.selection(), b.1.selection());
                    let selected = b.1.selection().iter().sum::<usize>();
                    checksum +=
                        (i + 1) as u64 * (y + 3 * b.1.current().unwrap() + 7 * selected) as u64;
                }
                let n = (8_388_608 / size).max(512);
                for batch in 0..12 {
                    let (x, y) = if batch % 2 == 0 {
                        (before(&mut a, mode, n), after(&mut b, mode, n))
                    } else {
                        let y = after(&mut b, mode, n);
                        (before(&mut a, mode, n), y)
                    };
                    assert_eq!(a.1.current(), b.1.current());
                    assert_eq!(a.1.selection(), b.1.selection());
                    println!("{mode},{size},64,{checksum},{batch},{n},{x:.3},{y:.3}");
                }
            }
        }
    }
}

fn main() {
    table::bench();
}
