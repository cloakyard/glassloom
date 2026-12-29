// Use the same input, subscription stub, controllers and sample functions as
// the timing run. The frame clock starts at layout. Only paint sees the offset.
fn main() {
    let start = Instant::now();
    let lines: Vec<String> = std::io::stdin().lines().map(Result::unwrap).collect();
    println!("offset_us,frames,before_changed,after_changed,before_max,after_max");
    for gap in [0_u64, 1_000, 4_000, 8_333, 16_667, 33_333] {
        let mut input = lines.iter();
        let mut frames = 0;
        let mut changed = [0; 2];
        let mut peak = [0_f32; 2];
        while let Some(header) = input.next() {
            let dark = header == "toolbar dark";
            let mut reference = before::Feedback::new(dark, start);
            let mut a = before::Feedback::new(dark, start);
            let mut b = after::Feedback::new(dark, start);
            let mut tracking = Tracking::Idle;
            let mut hovered = false;
            for line in input.by_ref() {
                if line == "end" {
                    break;
                }
                let mut parts = line.split_whitespace();
                let now = start + Duration::from_nanos(parts.next().unwrap().parse().unwrap());
                let event = parts.next().unwrap();
                if event == "frame" {
                    let time = Cell::new(now);
                    let paint = now + Duration::from_micros(gap);
                    let clock = || time.replace(paint);
                    let expected = before::sample(&mut reference, tracking, dark, hovered, || now);
                    let old = before::sample(&mut a, tracking, dark, hovered, clock);
                    time.set(now);
                    let new = after::sample(&mut b, tracking, dark, hovered, clock);
                    for (index, actual) in [old, new].into_iter().enumerate() {
                        assert_eq!((expected.0, expected.2), (actual.0, actual.2));
                        if expected.1 != actual.1 {
                            changed[index] += 1;
                            let error = f32::from_bits(expected.1) - f32::from_bits(actual.1);
                            peak[index] = peak[index].max(error.abs());
                        }
                    }
                    frames += 1;
                } else {
                    hovered = parts.next().unwrap() == "1";
                    tracking = match event {
                        "down" => Tracking::down(None),
                        "drag" => tracking.moved(true, hovered),
                        "move" | "up" => Tracking::Idle,
                        _ => panic!("{event}"),
                    };
                    reference.track(tracking, now);
                    a.track(tracking, now);
                    b.track(tracking, now);
                }
            }
        }
        assert_eq!(frames, 2674);
        assert_eq!(changed[1], 0);
        assert_eq!(changed[0] == 0, gap == 0);
        println!(
            "{gap},{frames},{},{},{},{}",
            changed[0], changed[1], peak[0], peak[1]
        );
    }
}
