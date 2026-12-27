//! Isolated macOS AppKit replay. Link the repository's DirectTouch.m as in README.md.
use glassloom::{GlassSegmentedPicker, GlassSwitch, gpui::*};
use std::{
    ffi::{CStr, c_void},
    time::Duration,
};

unsafe extern "C" {
    fn CFStringCreateWithCString(
        allocator: *const c_void,
        data: *const i8,
        encoding: u32,
    ) -> *const c_void;
    fn CFRelease(value: *const c_void);
    fn GLControlContact(phase: *const c_void, x: f64, y: f64, finger: i32);
}

fn contact(phase: &CStr, x: f64, y: f64) {
    // Core Foundation UTF-8 strings bridge to NSString in the synchronous
    // AppKit responder. The foreground executor owns the active window.
    unsafe {
        let name = CFStringCreateWithCString(std::ptr::null(), phase.as_ptr(), 0x08000100);
        assert!(!name.is_null());
        GLControlContact(name, x, y, 1);
        CFRelease(name);
    }
}

fn tap(x: f64, y: f64) {
    contact(c"down", x, y);
    contact(c"up", x, y);
}

#[derive(Default)]
struct Host {
    expanded: bool,
    switch: bool,
    picker: usize,
    reject: bool,
    renders: usize,
    switches: Vec<bool>,
    picks: Vec<usize>,
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let view = cx.weak_entity();
        let switch = GlassSwitch::new("alerts", "Alerts", self.switch, move |v, _, cx| {
            view.update(cx, |s, cx| {
                s.switches.push(v);
                if !s.reject {
                    s.switch = v;
                }
                cx.notify();
            })
            .unwrap();
        })
        .reduce_motion(true);
        let view = cx.weak_entity();
        let picker = GlassSegmentedPicker::new(
            "range",
            "Range",
            ["Near", "Mid", "Far"],
            self.picker,
            move |v, _, cx| {
                view.update(cx, |s, cx| {
                    s.picks.push(v);
                    if !s.reject {
                        s.picker = v;
                    }
                    cx.notify();
                })
                .unwrap();
            },
        );
        let area = size(px(80.), px(44.));
        let switch = if self.expanded {
            switch.in_touch_target(area).into_any_element()
        } else {
            switch.into_any_element()
        };
        let picker = if self.expanded {
            picker.touch_targets(area)
        } else {
            picker
        };
        let row = |y| div().absolute().left(px(40.)).top(px(y));
        div()
            .size_full()
            .relative()
            .bg(rgb(0xf2f2f7))
            .child(row(40.).child(switch))
            .child(row(95.).child(picker))
    }
}

fn main() {
    let expanded = std::env::args().any(|a| a == "--expanded");
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(360.), px(210.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom queued direct contacts");
                    cx.new(|_| Host {
                        expanded,
                        ..Host::default()
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| replay(cx, window, expanded).await)
            .detach();
    });
}

async fn replay(cx: &mut AsyncApp, window: WindowHandle<Host>, expanded: bool) {
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(460).await;
    let (sx, sy, a, b, y) = if expanded {
        (80., 62., 80., 160., 117.)
    } else {
        (66., 52., 60., 111., 107.)
    };
    println!("expanded={expanded}");
    let mut passed = true;
    for case in ["rendered", "queued", "drag", "cancel", "declined"] {
        window
            .update(cx, |s, _, cx| {
                *s = Host {
                    expanded,
                    reject: case == "declined",
                    ..Host::default()
                };
                cx.notify();
            })
            .unwrap();
        wait(120).await;
        let start = window.read_with(cx, |s, _| s.renders).unwrap();
        tap(sx, sy);
        tap(b, y);
        if case == "rendered" || case == "declined" {
            wait(120).await;
        }
        let mid = window.read_with(cx, |s, _| s.renders).unwrap();
        let mut timed = true;
        if case == "drag" || case == "cancel" {
            // Begin the second drag before the first acknowledgment.
            // Use one control at a time to avoid second-contact cancellation.
            contact(c"down", sx + 15., sy);
            contact(c"move", sx - 15., sy);
            timed &= window.read_with(cx, |s, _| s.renders == mid).unwrap();
            wait(120).await;
            let between = window.read_with(cx, |s, _| s.renders).unwrap();
            timed &= between > mid;
            contact(if case == "drag" { c"up" } else { c"cancel" }, sx - 15., sy);
            // Queue a fresh picker selection and immediately start dragging back.
            tap(a, y);
            contact(c"down", a, y);
            contact(c"move", b, y);
            timed &= window.read_with(cx, |s, _| s.renders == between).unwrap();
            wait(120).await;
            timed &= window.read_with(cx, |s, _| s.renders > between).unwrap();
            contact(if case == "drag" { c"up" } else { c"cancel" }, b, y);
        } else {
            tap(sx, sy);
            tap(b, y);
            if case != "declined" {
                tap(a, y);
            }
            timed &= window.read_with(cx, |s, _| s.renders == mid).unwrap();
        }
        wait(120).await;
        let ok = window
            .read_with(cx, |s, _| {
                let expected = match case {
                    "drag" => (vec![true, false], vec![1, 0, 1], false, 1),
                    "cancel" => (vec![true], vec![1, 0], true, 0),
                    "declined" => (vec![true, true], vec![1, 1], false, 0),
                    _ => (vec![true, false], vec![1, 0], false, 0),
                };
                let timing = timed
                    && start > 0
                    && (mid > start) == matches!(case, "rendered" | "declined")
                    && s.renders > mid;
                let ok =
                    timing && (s.switches.clone(), s.picks.clone(), s.switch, s.picker) == expected;
                let intervening = mid > start;
                let switches = &s.switches;
                let picks = &s.picks;
                let host = (s.switch, s.picker);
                println!(
                    "{case} intervening_render={intervening} timing={timing} \
                              switch={switches:?} picker={picks:?} host={host:?} pass={ok}"
                );
                ok
            })
            .unwrap();
        passed &= ok;
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}
