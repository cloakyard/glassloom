//! A single pointer device for the headless Sway fixture. Coordinates are
//! logical pixels relative to the fixed 1024 × 720 test output.
use std::{io, time::Instant};
use wayland_client::{
    Connection, Dispatch, QueueHandle, delegate_noop,
    globals::{GlobalListContents, registry_queue_init},
    protocol::{
        wl_pointer::{Axis, AxisSource, ButtonState},
        wl_registry,
    },
};
use wayland_protocols_wlr::virtual_pointer::v1::client::{
    zwlr_virtual_pointer_manager_v1::ZwlrVirtualPointerManagerV1 as Manager,
    zwlr_virtual_pointer_v1::ZwlrVirtualPointerV1 as Pointer,
};

struct Seat;
delegate_noop!(Seat: ignore Manager);
delegate_noop!(Seat: ignore Pointer);
impl Dispatch<wl_registry::WlRegistry, GlobalListContents> for Seat {
    fn event(
        _: &mut Self,
        _: &wl_registry::WlRegistry,
        _: wl_registry::Event,
        _: &GlobalListContents,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(std::env::var("WLR_BACKENDS")?, "headless");
    let connection = Connection::connect_to_env()?;
    let (globals, mut queue) = registry_queue_init::<Seat>(&connection)?;
    let handle = queue.handle();
    let manager: Manager = globals.bind(&handle, 1..=1, ())?;
    let device = manager.create_virtual_pointer(None, &handle, ());
    queue.roundtrip(&mut Seat)?;
    println!("ready");
    let start = Instant::now();
    for line in io::stdin().lines() {
        let line = line?;
        let ms = start.elapsed().as_millis() as u32;
        match line.split_whitespace().collect::<Vec<_>>().as_slice() {
            ["move", x, y] => device.motion_absolute(ms, x.parse()?, y.parse()?, 1024, 720),
            ["wheel", axis, sign] => {
                let axis = match *axis {
                    "h" => Axis::HorizontalScroll,
                    "v" => Axis::VerticalScroll,
                    _ => return Err("Invalid wheel axis".into()),
                };
                let sign: i32 = sign.parse()?;
                device.axis_source(AxisSource::Wheel);
                device.axis_discrete(ms, axis, f64::from(sign) * 10., sign);
            }
            ["pixels", dx, dy] => {
                for (axis, delta) in [(Axis::HorizontalScroll, dx), (Axis::VerticalScroll, dy)] {
                    let delta: f64 = delta.parse()?;
                    if delta != 0.0 {
                        // The pinned GPUI Wayland backend negates the axis and
                        // multiplies continuous wl_pointer values by three.
                        device.axis(ms, axis, -delta / 3.0);
                        device.axis_source(AxisSource::Finger);
                    }
                }
            }
            ["right-press"] => device.button(ms, 0x111, ButtonState::Pressed),
            ["right-release"] => device.button(ms, 0x111, ButtonState::Released),
            ["press"] => device.button(ms, 0x110, ButtonState::Pressed),
            ["release"] => device.button(ms, 0x110, ButtonState::Released),
            _ => return Err("Invalid fixture pointer event".into()),
        }
        device.frame();
        queue.roundtrip(&mut Seat)?;
        println!("ok");
    }
    Ok(())
}
