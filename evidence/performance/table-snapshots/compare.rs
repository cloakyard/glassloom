// Compile both complete model modules with only the unused view layer stubbed.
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
    impl before::GlassTableState {
        fn same_selection(&self, other: &Self) -> bool {
            self.selection() == other.selection()
        }
    }
    macro_rules! runner {
        ($module:ident) => {{
            use $module::*;
            let make = |selected: usize, expanded: usize| {
                let mut state = GlassTableState::default();
                let roots = (0..expanded).map(|i| {
                    state.set_expanded(2*i, true);
                    GlassDisclosureTableRow::new(GlassTableRow::new(2*i), [GlassTableRow::new(2*i+1)]).into()
                });
                let extra = (2*expanded..selected.max(4)).map(GlassTableRow::new);
                let data = GlassTableData::new([GlassTableColumn::new("name","Name",120.)], roots.chain(extra));
                if selected > 0 {
                    state.select(Some(0));
                    assert!(data.select_row(&mut state, selected-1, GlassTableSelection::Range));
                }
                assert_eq!(data.visible_rows(&state).len(), selected.max(4).max(2*expanded));
                assert_eq!(state.selection().len(), selected);
                (data, state)
            };
            let run = |(data, host): &(GlassTableData, GlassTableState), resize: bool, n: usize| {
                let mut live = host.clone();
                let key = SharedString::from("name");
                let start = Instant::now();
                for i in 0..n {
                    if resize {
                        // View::edit captures the old state and publishes a copy of each width edit.
                        let previous = black_box(&live).clone();
                        live.set_width(key.clone(), 100. + (i % 60) as f32);
                        assert!(black_box(&live) != &previous);
                        black_box(live.clone());
                    } else {
                        // GlassTable::new and render during a held row drag.
                        let incoming = black_box(host).clone();
                        black_box(data.visible_rows(&incoming));
                        assert!(black_box(&live) == &incoming);
                        assert!(black_box(&live).same_selection(&incoming));
                        live = incoming;
                    }
                }
                start.elapsed().as_secs_f64() * 1e9 / n as f64
            };
            (make, run)
        }};
    }
    pub fn bench() {
        let (old, before) = runner!(before);
        let (new, after) = runner!(after);
        println!("action,selected,expanded,batch,iterations,before_ns,after_ns");
        for (selected, expanded) in [(0, 0), (1, 0), (64, 32), (1024, 512), (10000, 5000)] {
            let a = old(selected, expanded);
            let b = new(selected, expanded);
            for resize in [false, true] {
                let action = if resize { "resize" } else { "drag" };
                let n = (120_000 / selected.max(1)).clamp(64, 12_000);
                before(&a, resize, 16);
                after(&b, resize, 16);
                for batch in 0..10 {
                    let (x, y) = if batch % 2 == 0 {
                        (before(&a, resize, n), after(&b, resize, n))
                    } else {
                        let y = after(&b, resize, n);
                        (before(&a, resize, n), y)
                    };
                    println!("{action},{selected},{expanded},{batch},{n},{x:.3},{y:.3}");
                }
            }
        }
    }
}
fn main() {
    table::bench()
}
