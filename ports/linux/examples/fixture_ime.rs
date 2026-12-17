//! A fixed input-method replay for the disposable headless Sway seat.
use std::io::{self, BufRead};
use std::time::{Duration, Instant};
use wayland_client::{
    Connection, Dispatch, QueueHandle, delegate_noop,
    globals::{GlobalListContents, registry_queue_init},
    protocol::{wl_registry, wl_seat::WlSeat},
};
use wayland_protocols_misc::zwp_input_method_v2::client::{
    zwp_input_method_manager_v2::ZwpInputMethodManagerV2 as Manager,
    zwp_input_method_v2::{Event, ZwpInputMethodV2 as Input},
};

#[derive(Default)]
struct Fixture {
    active: bool,
    serial: u32,
}

delegate_noop!(Fixture: ignore Manager);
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

impl Dispatch<Input, ()> for Fixture {
    fn event(
        state: &mut Self,
        _: &Input,
        event: Event,
        _: &(),
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            Event::Activate => state.active = true,
            Event::Deactivate => state.active = false,
            Event::Done => state.serial = state.serial.wrapping_add(1),
            Event::Unavailable => panic!("the fixture needs an unused headless seat"),
            _ => {}
        }
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(std::env::var("WLR_BACKENDS")?, "headless");
    let connection = Connection::connect_to_env()?;
    let (globals, mut queue) = registry_queue_init::<Fixture>(&connection)?;
    let handle = queue.handle();
    let seat: WlSeat = globals.bind(&handle, 1..=1, ())?;
    let manager: Manager = globals.bind(&handle, 1..=1, ())?;
    let input = manager.get_input_method(&seat, &handle, ());
    let mut state = Fixture::default();
    queue.roundtrip(&mut state)?;
    println!("ready");
    for line in io::stdin().lock().lines() {
        let command = line?;
        queue.roundtrip(&mut state)?;
        // A focused window can still be preparing its first input frame.
        // Wait for the compositor's activation and done events only at
        // startup. Losing the connection during an edit is a test failure.
        if command == "seed" {
            let deadline = Instant::now() + Duration::from_secs(12);
            while (!state.active || state.serial == 0) && Instant::now() < deadline {
                std::thread::sleep(Duration::from_millis(50));
                queue.roundtrip(&mut state)?;
            }
        }
        assert!(state.active && state.serial != 0, "no active text input");
        match command.as_str() {
            "seed" => input.commit_string("la".into()),
            "mark" | "convert" | "cancel" => {
                let text = match command.as_str() {
                    "mark" => "🌊とうきょうわんのちかくのみずうみ",
                    "convert" => "🌊東京湾",
                    _ => "みず",
                };
                // Wayland specifies UTF-8 byte offsets, unlike NSTextInputClient.
                let end = text.len() as i32;
                input.set_preedit_string(text.into(), end, end);
            }
            // Same mark, first a caret after the emoji, then select 京.
            "hidden" => input.set_preedit_string("🌊東京湾".into(), -1, -1),
            "inside" => input.set_preedit_string("🌊東京湾".into(), 4, 4),
            "segment" => input.set_preedit_string("🌊東京湾".into(), 7, 10),
            "commit" => input.commit_string("東京".into()),
            "discard" => input.set_preedit_string(String::new(), 0, 0),
            _ => return Err("unknown input-method step".into()),
        }
        input.commit(state.serial);
        queue.roundtrip(&mut state)?;
        println!("ok");
    }
    Ok(())
}
