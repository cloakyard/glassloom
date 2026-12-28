//! Measure focus bookkeeping inside real GPUI effect flushes, without timing a draw.
use gpui::{
    App, AppContext, Application, AsyncApp, Context, FocusHandle, Render, WeakFocusHandle, Window,
    WindowHandle, WindowOptions, canvas, prelude::*,
};
use std::{hint::black_box, time::Instant};

struct Target {
    handle: WeakFocusHandle,
    losses: usize,
}

impl Render for Target {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        // The tab-stop list owns a clone. Register only the dispatch ID
        // so the test controls the exact lifetime of the last handle.
        let weak = self.handle.clone();
        canvas(
            move |_, w, cx| {
                if let Some(handle) = weak.upgrade() {
                    w.set_focus_handle(&handle, cx);
                }
            },
            |_, _, _, _| {},
        )
        .size_full()
    }
}

fn target(cx: &mut App, focus: &FocusHandle) -> WindowHandle<Target> {
    cx.open_window(
        WindowOptions {
            show: false,
            focus: false,
            ..Default::default()
        },
        |w, cx| {
            w.focus(focus);
            cx.new(|cx| {
                cx.on_focus_lost(w, |view: &mut Target, _, _| view.losses += 1)
                    .detach();
                Target {
                    handle: focus.downgrade(),
                    losses: 0,
                }
            })
        },
    )
    .unwrap()
}

fn check(
    cx: &mut AsyncApp,
    win: WindowHandle<Target>,
    active: Option<&FocusHandle>,
    losses: usize,
) {
    cx.update_window(win.into(), |_, w, cx| {
        w.draw(cx).clear();
        assert_eq!(w.focused(cx).as_ref(), active);
    })
    .unwrap();
    win.update(cx, |view, _, _| assert_eq!(view.losses, losses))
        .unwrap();
}

fn lifecycle(cx: &mut AsyncApp) {
    let (first, second, a, b) = cx
        .update(|cx| {
            let a = cx.focus_handle().tab_index(9);
            let b = cx.focus_handle();
            (target(cx, &a), target(cx, &b), a, b)
        })
        .unwrap();
    let weak = a.downgrade();
    let owner = weak.upgrade().unwrap();
    assert_eq!(owner.tab_index, 9);
    drop(a);
    check(cx, first, Some(&owner), 0);
    check(cx, second, Some(&b), 0);
    // The final release can happen off the main thread, before the next flush.
    std::thread::spawn(move || drop(owner)).join().unwrap();
    assert!(weak.upgrade().is_none());
    cx.update(|_| ()).unwrap();
    check(cx, first, None, 1);
    check(cx, second, Some(&b), 0);
    let next = cx.update(|cx| cx.focus_handle()).unwrap();
    assert!(weak.upgrade().is_none());
    first
        .update(cx, |view, w, cx| {
            view.handle = next.downgrade();
            w.focus(&next);
            cx.notify();
        })
        .unwrap();
    check(cx, first, Some(&next), 1);
    // Dropping a batch must only blur windows still using a retired ID.
    let survivor = cx.update(|cx| cx.focus_handle()).unwrap();
    first
        .update(cx, |view, w, cx| {
            view.handle = survivor.downgrade();
            w.focus(&survivor);
            drop((b, next));
            cx.notify();
        })
        .unwrap();
    check(cx, first, Some(&survivor), 1);
    check(cx, second, None, 1);
    check(cx, second, None, 1);
    // Race independent final releases with app effects. A weak reference
    // must never start resolving to a new occupant of a recycled slot.
    let batch = cx
        .update(|cx| (0..512).map(|_| cx.focus_handle()).collect::<Vec<_>>())
        .unwrap();
    let weak: Vec<_> = batch.iter().map(FocusHandle::downgrade).collect();
    let release = std::thread::spawn(move || {
        for handle in batch {
            drop(handle);
            std::thread::yield_now();
        }
    });
    while !release.is_finished() {
        cx.update(|cx| drop(cx.focus_handle())).unwrap();
    }
    release.join().unwrap();
    cx.update(|_| ()).unwrap();
    let _reused = cx
        .update(|cx| (0..512).map(|_| cx.focus_handle()).collect::<Vec<_>>())
        .unwrap();
    assert!(weak.iter().all(|handle| handle.upgrade().is_none()));
    check(cx, first, Some(&survivor), 1);
    check(cx, second, None, 1);
    println!("focus lifecycle passed");
}

fn measure(cx: &mut AsyncApp, windows: usize, count: usize) {
    let live: Vec<_> = cx
        .update(|cx| (0..count).map(|_| cx.focus_handle()).collect())
        .unwrap();
    for (name, effects, churn) in [
        ("update", 0, 0),
        ("effects", 16, 0),
        ("release", 0, 1),
        ("batch", 0, 24),
    ] {
        let iterations = if count >= 1000 && effects != 0 {
            100
        } else {
            1000
        };
        for round in 0..10 {
            let start = Instant::now();
            for _ in 0..iterations {
                cx.update(|cx| {
                    black_box(live[0].clone());
                    for _ in 0..effects {
                        cx.defer(|_| {});
                    }
                    for _ in 0..churn {
                        black_box(cx.focus_handle());
                    }
                })
                .unwrap();
            }
            let elapsed = start.elapsed().as_nanos();
            if round > 0 {
                println!("{windows},{count},{name},{iterations},{elapsed}");
            }
        }
    }
    assert!(live.iter().all(|h| h.downgrade().upgrade().is_some()));
}

fn main() {
    Application::new().run(|cx| {
        cx.spawn(async move |cx| {
            if std::env::args().nth(1).as_deref() == Some("--measure") {
                for count in [1, 24, 256, 1000, 4096] {
                    measure(cx, 0, count);
                }
                let (one, two, a, b) = cx
                    .update(|cx| {
                        let a = cx.focus_handle();
                        let b = cx.focus_handle();
                        (target(cx, &a), target(cx, &b), a, b)
                    })
                    .unwrap();
                for count in [1, 24, 256, 1000, 4096] {
                    measure(cx, 2, count);
                }
                check(cx, one, Some(&a), 0);
                check(cx, two, Some(&b), 0);
            }
            lifecycle(cx);
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}
