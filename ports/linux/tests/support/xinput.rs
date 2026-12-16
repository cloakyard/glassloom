use x11rb::protocol::xinput as xi;

pub fn device(id: u16, mode: xi::TouchMode) -> xi::XIDeviceInfo {
    xi::XIDeviceInfo {
        deviceid: id,
        type_: xi::DeviceType::SLAVE_POINTER,
        attachment: 2,
        enabled: true,
        name: b"Touch replay".to_vec(),
        classes: vec![xi::DeviceClass {
            len: 2,
            sourceid: id,
            data: xi::DeviceClassData::Touch(xi::DeviceClassDataTouch {
                mode,
                num_touches: 10,
            }),
        }],
    }
}

pub fn contact(
    event_type: u16,
    window: u32,
    device: u16,
    detail: u32,
    x: f64,
    y: f64,
) -> xi::TouchBeginEvent {
    xi::TouchBeginEvent {
        event_type,
        event: window,
        deviceid: device,
        sourceid: device,
        detail,
        event_x: (x * 65536.).round() as i32,
        event_y: (y * 65536.).round() as i32,
        ..Default::default()
    }
}
