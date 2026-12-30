//! Keep a single evdev keyboard and its full US map on the headless Sway seat.
//! Limit input to the test gestures used in the headless fixtures.
use rustix::fs::{MemfdFlags, memfd_create};
use std::{
    fs::File,
    io::{self, Write},
    os::fd::AsFd,
    time::Instant,
};
use wayland_client::{
    Connection, Dispatch, QueueHandle, delegate_noop,
    globals::{GlobalListContents, registry_queue_init},
    protocol::{
        wl_keyboard::{KeyState, KeymapFormat},
        wl_registry,
        wl_seat::WlSeat,
    },
};
use wayland_protocols_misc::zwp_virtual_keyboard_v1::client::{
    zwp_virtual_keyboard_manager_v1::ZwpVirtualKeyboardManagerV1 as Manager,
    zwp_virtual_keyboard_v1::ZwpVirtualKeyboardV1 as Keyboard,
};
use xkbcommon::xkb;

struct Fixture;
delegate_noop!(Fixture: ignore Manager);
delegate_noop!(Fixture: ignore Keyboard);
delegate_noop!(Fixture: ignore WlSeat);
impl Dispatch<wl_registry::WlRegistry, GlobalListContents> for Fixture {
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
    let (globals, mut queue) = registry_queue_init::<Fixture>(&connection)?;
    let handle = queue.handle();
    let seat: WlSeat = globals.bind(&handle, 1..=1, ())?;
    let manager: Manager = globals.bind(&handle, 1..=1, ())?;
    let device = manager.create_virtual_keyboard(&seat, &handle, ());
    let map = xkb::Keymap::new_from_names(
        &xkb::Context::new(xkb::CONTEXT_NO_FLAGS),
        "evdev",
        "pc105",
        "us",
        "",
        None,
        xkb::KEYMAP_COMPILE_NO_FLAGS,
    )
    .ok_or("missing US keymap")?;
    let control = 1u32
        .checked_shl(map.mod_get_index(xkb::MOD_NAME_CTRL))
        .ok_or("missing Control")?;
    let text = map.get_as_string(xkb::KEYMAP_FORMAT_TEXT_V1);
    let mut file = File::from(memfd_create("fixture-keymap", MemfdFlags::CLOEXEC)?);
    file.write_all(text.as_bytes())?;
    file.write_all(&[0])?;
    device.keymap(
        KeymapFormat::XkbV1 as u32,
        file.as_fd(),
        (text.len() + 1) as u32,
    );
    queue.roundtrip(&mut Fixture)?;
    println!("ready");

    let start = Instant::now();
    for line in io::stdin().lines() {
        // Linux input-event-codes.h values, before the XKB offset.
        let line = line?;
        let (code, ctrl) = match line.as_str() {
            "1" => (2, false),
            "7" => (8, false),
            "8" => (9, false),
            "l" => (38, false),
            "ctrl+Prior" => (104, true),
            "ctrl+Next" => (109, true),
            "p" => (25, false),
            "Escape" => (1, false),
            "Tab" => (15, false),
            "space" | "space-down" | "space-up" => (57, false),
            "F1" => (59, false),
            "Return" => (28, false),
            "Down" => (108, false),
            "Up" => (103, false),
            "Right" => (106, false),
            "Left" => (105, false),
            "i" => (23, false),
            "d" => (32, false),
            "ctrl+f" => (33, true),
            "ctrl+comma" => (51, true),
            "ctrl+w" => (17, true),
            _ => return Err("Invalid fixture shortcut".into()),
        };
        let ms = start.elapsed().as_millis() as u32;
        if ctrl {
            device.key(ms, 29, KeyState::Pressed as u32);
            device.modifiers(control, 0, 0, 0);
        }
        // Keep Space down across a route change, on the same device and keymap.
        if line != "space-up" {
            device.key(ms, code, KeyState::Pressed as u32);
        }
        if line != "space-down" {
            device.key(ms, code, KeyState::Released as u32);
        }
        if ctrl {
            device.key(ms, 29, KeyState::Released as u32);
            device.modifiers(0, 0, 0, 0);
        }
        queue.roundtrip(&mut Fixture)?;
        println!("ok");
    }
    Ok(())
}
