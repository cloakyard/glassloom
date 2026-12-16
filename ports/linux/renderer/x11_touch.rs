//! Listen on physical direct-touch devices only. Trackpads, pens and
//! emulated scroll buttons keep the window's normal master-pointer path.
use super::glass_contacts::Contacts;
use gpui::TouchEvent;
use std::collections::BTreeSet;
use x11rb::protocol::{xinput as xi, xproto::Window};

type Slot = (Window, xi::DeviceId, u32);
type Delivery = Option<(Window, TouchEvent)>;

pub(crate) struct Touchscreens {
    selected: BTreeSet<(Window, xi::DeviceId)>,
    contacts: Contacts<Window, Slot>,
}

impl Touchscreens {
    pub(crate) fn new(major: u16, minor: u16) -> Option<Self> {
        ((major, minor) >= (2, 2)).then(|| Self {
            selected: BTreeSet::new(),
            contacts: Contacts::new(),
        })
    }

    /// Update a window on creation and hotplug. Failure to select leaves
    /// pointer emulation available on that window for that device.
    pub(crate) fn select(
        &mut self,
        window: Window,
        devices: &[xi::XIDeviceInfo],
        mut apply: impl FnMut(xi::EventMask) -> bool,
    ) -> Delivery {
        let mut screens = BTreeSet::new();
        for device in devices {
            let id = device.deviceid;
            let direct = device.enabled
                && matches!(
                    device.type_,
                    xi::DeviceType::SLAVE_POINTER | xi::DeviceType::FLOATING_SLAVE
                )
                && device.classes.iter().any(|class| {
                    class
                        .data
                        .as_touch()
                        .is_some_and(|touch| touch.mode == xi::TouchMode::DIRECT)
                });
            if direct {
                let mask = xi::XIEventMask::TOUCH_BEGIN
                    | xi::XIEventMask::TOUCH_UPDATE
                    | xi::XIEventMask::TOUCH_END;
                if apply(xi::EventMask {
                    deviceid: id,
                    mask: vec![mask],
                }) {
                    screens.insert(id);
                }
            } else if self.selected.contains(&(window, id)) {
                apply(xi::EventMask {
                    deviceid: id,
                    mask: vec![],
                });
            }
        }
        self.selected.retain(|&(w, _)| w != window);
        self.selected.extend(screens.iter().map(|&id| (window, id)));
        if self.selected.is_empty() {
            return self.contacts.cancel();
        }
        self.contacts
            .cancel_where(|(w, id, _)| w == window && !screens.contains(&id))
    }

    pub(crate) fn duplicate(&self, event: &xi::ButtonPressEvent) -> bool {
        event
            .flags
            .contains(xi::PointerEventFlags::POINTER_EMULATED)
            && self.selected.contains(&(event.event, event.sourceid))
    }

    pub(crate) fn event(&mut self, e: &xi::TouchBeginEvent, scale: f32) -> Delivery {
        if !self.selected.contains(&(e.event, e.sourceid)) {
            return None;
        }
        // XI2 coordinates are signed 16.16 device pixels, including when
        // dragging outside a window. Preserve fractions until GPUI layout.
        let logical = |v: xi::Fp1616| f64::from(v) / 65536.0 / f64::from(scale);
        let slot = (e.event, e.sourceid, e.detail);
        let (x, y) = (logical(e.event_x), logical(e.event_y));
        match e.event_type {
            xi::TOUCH_BEGIN_EVENT => self.contacts.down(slot, e.event, x, y),
            xi::TOUCH_UPDATE_EVENT => self.contacts.motion(slot, x, y),
            xi::TOUCH_END_EVENT => {
                // The last sample can arrive on the release itself.
                self.contacts.motion(slot, x, y);
                self.contacts.up(slot)
            }
            _ => None,
        }
    }

    pub(crate) fn interrupt(&mut self, window: Window) -> Delivery {
        self.contacts.cancel_where(|(w, _, _)| w == window)
    }

    pub(crate) fn forget(&mut self, window: Window) {
        self.selected.retain(|&(w, _)| w != window);
        self.interrupt(window);
    }
}
