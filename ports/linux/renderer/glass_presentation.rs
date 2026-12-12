//! Presentation diagnostics for a single marked Wayland window.
//! Only compiled in fixtures that opt into the glass-presentation-probe feature.
use crate::linux::{Globals, WaylandClientStatePtr};
use gpui::WindowId;
use std::cell::Cell;
use wayland_client::{Connection, Dispatch, QueueHandle, protocol::wl_surface::WlSurface};
use wayland_protocols::wp::presentation_time::client::{wp_presentation, wp_presentation_feedback};

type Clock = fn() -> u64;

thread_local! {
    static PAINT: Cell<Option<(WindowId, u32, Clock)>> = const { Cell::new(None) };
    static SERIAL: Cell<u64> = const { Cell::new(0) };
}

/// Associate the fixture's visible paint tag with this window's next draws.
/// Redrawing the same scene can produce distinct commits with the same tag.
pub fn mark_paint(window: WindowId, tag: u32, monotonic_ns: Clock) {
    PAINT.set(Some((window, tag, monotonic_ns)));
}

#[derive(Clone, Copy)]
pub(crate) struct Request {
    serial: u64,
    clock: Clock,
}

pub(crate) fn request(globals: &Globals, surface: &WlSurface, window: WindowId) -> Option<Request> {
    let (marked, tag, clock) = PAINT.get()?;
    if marked != window {
        return None;
    }
    let presentation = globals.presentation.as_ref()?;
    let serial = SERIAL.get() + 1;
    SERIAL.set(serial);
    let request = Request { serial, clock };
    // The protocol associates this feedback with the next surface commit.
    // Never issue an extra commit or round trip to obtain it.
    let start = clock();
    presentation.feedback(surface, &globals.qh, request);
    eprintln!("glass-presentation request {serial} {tag} {start}");
    Some(request)
}

impl Request {
    pub(crate) fn returned(self, drawn: bool) {
        eprintln!(
            "glass-presentation returned {} {} {drawn}",
            self.serial,
            (self.clock)()
        );
    }
}

impl Dispatch<wp_presentation::WpPresentation, ()> for WaylandClientStatePtr {
    fn event(
        _: &mut Self,
        _: &wp_presentation::WpPresentation,
        event: wp_presentation::Event,
        _: &(),
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let wp_presentation::Event::ClockId { clk_id } = event {
            eprintln!("glass-presentation clock {clk_id}");
        }
    }
}

impl Dispatch<wp_presentation_feedback::WpPresentationFeedback, Request> for WaylandClientStatePtr {
    fn event(
        _: &mut Self,
        _: &wp_presentation_feedback::WpPresentationFeedback,
        event: wp_presentation_feedback::Event,
        request: &Request,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        let receipt = (request.clock)();
        let serial = request.serial;
        match event {
            wp_presentation_feedback::Event::Presented {
                tv_sec_hi,
                tv_sec_lo,
                tv_nsec,
                refresh,
                seq_hi,
                seq_lo,
                flags,
            } => {
                let sec = (u64::from(tv_sec_hi) << 32) | u64::from(tv_sec_lo);
                let stamp = sec * 1_000_000_000 + u64::from(tv_nsec);
                let sequence = (u64::from(seq_hi) << 32) | u64::from(seq_lo);
                let flags: u32 = flags.into();
                eprintln!(
                    "glass-presentation shown {serial} {receipt} {stamp} {refresh} {sequence} {flags}"
                );
            }
            wp_presentation_feedback::Event::Discarded => {
                eprintln!("glass-presentation discarded {serial} {receipt}");
            }
            _ => {}
        }
    }
}
