// Included once under each version of the motion controller.
#[inline(never)]
pub(super) fn replay<const CHECK: bool>(events: &[Event], result: &mut Vec<Snapshot>) {
    let mut row = GlassTabDrag::default();
    let mut slots = &events[0].slots;
    let mut selected = 0;
    for e in events {
        let mut commit = None;
        match e.kind {
            "start" => {
                row = GlassTabDrag::default();
                slots = &e.slots;
                selected = e.index;
            }
            "down" => assert!(row.press(e.position, true, e.time)),
            "move" => row.track(e.position, e.time),
            "up" => {
                commit = row.release(e.position, e.time);
                if let Some(index) = commit {
                    selected = index;
                }
            }
            "check" => (),
            _ => unreachable!(),
        }
        let f = row
            .sample(selected, black_box(slots), e.time, false)
            .unwrap();
        if CHECK {
            let r = f.lens;
            let bits = |p: Pixels| f32::from(p).to_bits();
            let p = row.state.pressure(e.time);
            let b = row.state.plate(slots[0], e.time);
            result.push((
                [
                    bits(r.origin.x),
                    bits(r.origin.y),
                    bits(r.size.width),
                    bits(r.size.height),
                    f.lift.to_bits(),
                    f.highlight.map_or(0, |i| i as u32 + 1),
                    f.held as u32,
                    f.active as u32,
                    commit.map_or(0, |i| i as u32 + 1),
                ],
                [p.value.to_bits(), p.velocity.to_bits()],
                [b.origin.x, b.origin.y, b.size.width, b.size.height].map(bits),
            ));
        } else {
            black_box((f, commit));
        }
    }
}
