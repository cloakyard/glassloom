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
    use std::rc::Rc;
    pub mod after;
    pub mod before;
    const LEFT: f32 = 10.;
    const RIGHT: f32 = 27.;

    impl before::GlassTableData {
        fn fitted_columns(
            &self,
            state: &before::GlassTableState,
            width: Pixels,
        ) -> Rc<Vec<before::Slot>> {
            Rc::new(self.fit(state, width))
        }
    }

    macro_rules! runner {
        ($module:ident) => {{
            use $module::*;
            let setup = |n: usize, mode: &'static str| {
                let keys: Vec<SharedString> = (0..n).map(|i| format!("key-{i}").into()).collect();
                let columns = keys
                    .iter()
                    .map(|key| GlassTableColumn::new(key.clone(), key.clone(), 100.));
                let data = GlassTableData::new(columns, []);
                let mut host = GlassTableState::default();
                if !matches!(mode, "default" | "cold") {
                    for (i, key) in keys.iter().enumerate() {
                        host.set_width(key.clone(), 100. + (i % 5) as f32);
                        if i % 5 == 3 {
                            host.set_column_visible(key.clone(), false);
                        }
                    }
                    data.restore_column_order(&mut host, keys.iter().rev());
                }
                let mut other = host.clone();
                other.reset_column_order();
                let width = 100. * n as f32;
                let origin = data.fitted_columns(&host, width);
                let mut live = host.clone();
                move |frame: usize| {
                    if mode == "cold" {
                        let columns = keys
                            .iter()
                            .map(|key| GlassTableColumn::new(key.clone(), key.clone(), 100.));
                        let data = GlassTableData::new(columns, []);
                        let incoming = black_box(GlassTableState::default());
                        return data.fitted_columns(&incoming, black_box(width));
                    }
                    if mode == "divider" {
                        let previous = black_box(&live).clone();
                        live.resize(&data, &origin, 0, (frame % 16) as f32 - 8.);
                        if black_box(&live) != &previous {
                            host = live.clone();
                        }
                    }
                    let current = if mode == "alternate" && frame % 2 == 0 {
                        &other
                    } else {
                        &host
                    };
                    let incoming = black_box(current).clone();
                    let width = if mode == "window" {
                        width + (frame % 16) as f32
                    } else {
                        width
                    };
                    let slots = data.fitted_columns(&incoming, black_box(width));
                    black_box(live == incoming);
                    live = incoming;
                    slots
                }
            };
            setup
        }};
    }

    fn time<T>(f: &mut impl FnMut(usize) -> T, count: usize) -> f64 {
        let start = Instant::now();
        for i in 0..count {
            black_box(f(i));
        }
        start.elapsed().as_secs_f64() * 1e9 / count as f64
    }

    pub fn bench() {
        println!("columns,mode,batch,frames,before_ns,after_ns");
        for n in [4, 12, 48] {
            for mode in ["cold", "default", "saved", "window", "divider", "alternate"] {
                let mut old = runner!(before)(n, mode);
                let mut new = runner!(after)(n, mode);
                for i in 0..128 {
                    let a = old(i);
                    let b = new(i);
                    assert_eq!(a.len(), b.len());
                    for (a, b) in a.iter().zip(b.iter()) {
                        assert_eq!((a.index, a.width.to_bits()), (b.index, b.width.to_bits()));
                    }
                }
                let count = match n {
                    4 => 8192,
                    12 => 4096,
                    _ => 1024,
                };
                for i in 0..12 {
                    let (a, b) = if i % 2 == 0 {
                        (time(&mut old, count), time(&mut new, count))
                    } else {
                        let b = time(&mut new, count);
                        (time(&mut old, count), b)
                    };
                    println!("{n},{mode},{i},{count},{a:.2},{b:.2}");
                }
            }
        }
    }
}

fn main() {
    table::bench();
}
