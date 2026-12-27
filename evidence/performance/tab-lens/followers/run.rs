pub(super) fn bytes() -> usize {
    std::mem::size_of::<Response>()
}
#[inline(never)]
pub(super) fn run<const PAINT: bool, const CHECK: bool>(traces: &[Trace], out: &mut Vec<u64>) {
    let mut m = Motion::default();
    for trace in traces {
        let (down, p) = trace.down;
        m = Motion {
            current: trace.index,
            boxes: m.boxes,
            ..Motion::default()
        };
        m.boxes.clone_from(&trace.boxes);
        let style = GlassTabLens::default();
        m.sample(down, style);
        m.begin(m.target(p).unwrap(), p, true, down);
        for &(at, pos) in &trace.moves {
            m.track(pos, at);
            if PAINT {
                let t = at + Duration::from_nanos(8_333_333);
                let g = m.grip.unwrap();
                let bounds = g.bounds(&m.boxes, t);
                let plate = m
                    .pull
                    .map(|p| p.plate(t, m.boxes[0], m.elasticity.plate_travel));
                black_box((bounds, plate));
                if CHECK {
                    for dt in [0, 8_333_333, 16_666_667, 155_000_000, 500_000_000] {
                        for r in [Some(g.center), Some(g.width), m.pull]
                            .into_iter()
                            .flatten()
                        {
                            let p = r.sample(at + Duration::from_nanos(dt));
                            out.extend([p.value.to_bits(), p.velocity.to_bits()]);
                        }
                    }
                    out.push(m.velocity.to_bits());
                }
            }
        }
        black_box(&m);
    }
}
