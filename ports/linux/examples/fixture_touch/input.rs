use super::{glass_contacts::Contacts, samples, x11_touch::Touchscreens};
use gpui::TouchEvent;
use std::collections::BTreeMap;
use x11rb::{
    connection::Connection,
    protocol::{
        xinput::{self as xi, ConnectionExt as _},
        xproto::{ConnectionExt as _, WindowClass},
    },
};

type Delivery = Option<(u32, TouchEvent)>;

pub enum Stream {
    Wayland(Contacts<u32>),
    X11 {
        router: Touchscreens,
        samples: BTreeMap<i32, xi::TouchBeginEvent>,
        scale: f64,
        source: u16,
    },
}

impl Stream {
    pub fn new(w: &gpui::Window) -> Self {
        let scale = w.scale_factor();
        if !std::env::args().any(|a| a == "--x11") {
            return Self::Wayland(Contacts::new());
        }
        let (mut router, source) = check_subscription(w);
        for window in [1, 2] {
            router.select(
                window,
                &[samples::device(source, xi::TouchMode::DIRECT)],
                |_| true,
            );
        }
        Self::X11 {
            router,
            samples: BTreeMap::new(),
            scale: scale.into(),
            source,
        }
    }

    pub fn sample(&mut self, sequence: &[serde_json::Value], step: usize) -> Delivery {
        let event = &sequence[step][0];
        let slot = event[3].as_i64().unwrap_or(1) as i32;
        let xy = || (event[1].as_f64().unwrap(), event[2].as_f64().unwrap());
        match event[0].as_str().unwrap() {
            "initial" | "hold" => None,
            "down" => Some(self.down(slot, 1, xy().0, xy().1).unwrap()),
            "move" => Some(self.motion(slot, xy().0, xy().1).unwrap()),
            "cancel" => Some(self.cancel().unwrap()),
            "up" => {
                if step > 0 && sequence[step - 1][0][0] == "move" {
                    // Rest before lifting after a pan. This measures the
                    // scroll distance without a variable release velocity.
                    std::thread::sleep(std::time::Duration::from_millis(65));
                }
                self.up(slot)
            }
            _ => unreachable!(),
        }
    }

    pub fn down(&mut self, id: i32, window: u32, x: f64, y: f64) -> Delivery {
        match self {
            Self::Wayland(c) => c.down(id, window, x, y),
            Self::X11 {
                router,
                samples,
                scale,
                source,
            } => {
                let sample = samples::contact(
                    xi::TOUCH_BEGIN_EVENT,
                    window,
                    *source,
                    id as u32,
                    x * *scale,
                    y * *scale,
                );
                let delivery = router.event(&sample, *scale as f32);
                samples.insert(id, sample);
                delivery
            }
        }
    }

    pub fn motion(&mut self, id: i32, x: f64, y: f64) -> Delivery {
        match self {
            Self::Wayland(c) => c.motion(id, x, y),
            Self::X11 {
                router,
                samples,
                scale,
                source,
            } => {
                let sample = samples.get_mut(&id)?;
                *sample = samples::contact(
                    xi::TOUCH_UPDATE_EVENT,
                    sample.event,
                    *source,
                    sample.detail,
                    x * *scale,
                    y * *scale,
                );
                router.event(sample, *scale as f32)
            }
        }
    }

    pub fn up(&mut self, id: i32) -> Delivery {
        match self {
            Self::Wayland(c) => c.up(id),
            Self::X11 {
                router,
                samples,
                scale,
                ..
            } => {
                let mut last = samples.remove(&id)?;
                last.event_type = xi::TOUCH_END_EVENT;
                router.event(&last, *scale as f32)
            }
        }
    }

    pub fn cancel(&mut self) -> Delivery {
        match self {
            Self::Wayland(c) => c.cancel(),
            Self::X11 { router, .. } => router.interrupt(1),
        }
    }
}

// Xvfb has no physical touchscreen. Exercise the actual XI2 mask round trip
// on a private window with a test pointer, then simulate direct-touch samples.
fn check_subscription(w: &gpui::Window) -> (Touchscreens, u16) {
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    let (conn, screen) = x11rb::connect(None).unwrap();
    let RawWindowHandle::Xcb(handle) = HasWindowHandle::window_handle(w).unwrap().as_raw() else {
        panic!("expected a GPUI X11 window");
    };
    // A desktop window manager owns focus and may not have mapped the
    // new XWayland surface yet. Only assign it on the private Xvfb display.
    if !super::desktop() {
        conn.set_input_focus(
            x11rb::protocol::xproto::InputFocus::PARENT,
            handle.window.get(),
            x11rb::CURRENT_TIME,
        )
        .unwrap()
        .check()
        .unwrap();
    }
    let version = conn.xinput_xi_query_version(2, 4).unwrap().reply().unwrap();
    let mut router = Touchscreens::new(version.major_version, version.minor_version).unwrap();
    let devices = conn.xinput_xi_query_device(0u16).unwrap().reply().unwrap();
    let source = devices
        .infos
        .iter()
        .find(|d| d.type_ == xi::DeviceType::SLAVE_POINTER && d.enabled)
        .unwrap()
        .deviceid;
    let window = conn.generate_id().unwrap();
    conn.create_window(
        0,
        window,
        conn.setup().roots[screen].root,
        0,
        0,
        10,
        10,
        0,
        WindowClass::INPUT_ONLY,
        0,
        &Default::default(),
    )
    .unwrap()
    .check()
    .unwrap();
    let pointer = xi::EventMask {
        deviceid: 1,
        mask: vec![xi::XIEventMask::BUTTON_PRESS],
    };
    conn.xinput_xi_select_events(window, &[pointer])
        .unwrap()
        .check()
        .unwrap();
    router.select(
        window,
        &[samples::device(source, xi::TouchMode::DIRECT)],
        |mask| {
            conn.xinput_xi_select_events(window, &[mask])
                .unwrap()
                .check()
                .unwrap();
            true
        },
    );
    let masks = conn
        .xinput_xi_get_selected_events(window)
        .unwrap()
        .reply()
        .unwrap()
        .masks;
    assert!(masks.iter().any(|m| m.deviceid == source
        && m.mask[0].contains(
            xi::XIEventMask::TOUCH_BEGIN
                | xi::XIEventMask::TOUCH_UPDATE
                | xi::XIEventMask::TOUCH_END
        )));
    assert!(
        masks
            .iter()
            .any(|m| m.deviceid == 1 && m.mask[0].contains(xi::XIEventMask::BUTTON_PRESS))
    );
    let pointer = xi::ButtonPressEvent {
        event: window,
        sourceid: source,
        flags: xi::PointerEventFlags::POINTER_EMULATED,
        ..Default::default()
    };
    assert!(router.duplicate(&pointer));
    router.forget(window);
    assert!(!router.duplicate(&pointer));
    (router, source)
}
