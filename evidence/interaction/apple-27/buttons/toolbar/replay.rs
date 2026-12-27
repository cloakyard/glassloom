// Append to toolbar_highlight.rs in a scratch checkout. The three schedules
// share the production tint and lift functions and differ only in down delivery.
#[test]
fn recorded_toolbar_contacts() {
    use std::{fs, path::PathBuf, time::Duration};

    let files = PathBuf::from(std::env::var_os("BUTTON_CLOCKS").unwrap());
    let start = Instant::now();
    let at = |ms: f64| start + Duration::from_secs_f64(ms / 1000.);
    let down = Tracking::down(None);
    for pair_us in [0, 500] {
        let mut contacts = 0;
        let mut catch_errors = Vec::new();
        let mut release_errors = Vec::new();
        for study in [
            "retaps/initial",
            "retaps",
            "retaps/validation",
            "retaps/brief",
            "dwell",
            "transitions",
        ] {
            for device in ["phone", "tablet"] {
                for (theme, dark) in [("light", false), ("dark", true)] {
                    let file = files.join(study).join(format!("{device}-{theme}.json"));
                    let data: serde_json::Value =
                        serde_json::from_slice(&fs::read(file).unwrap()).unwrap();
                    for group in data["groups"].as_array().unwrap() {
                        let mut live = Feedback::new(dark, start);
                        let mut prior = Feedback::new(dark, start);
                        let mut current = Feedback::new(dark, start);
                        let mut previous = start;
                        for tap in group["taps"].as_array().unwrap() {
                            let pressed = at(tap["down"].as_f64().unwrap());
                            let up_ms = tap["up"].as_f64().unwrap();
                            let up = at(up_ms);
                            assert!(pressed >= previous && up >= pressed);
                            previous = up + Duration::from_micros(pair_us);
                            if pressed > start {
                                // An interrupted release may have no movie stamp.
                                // Read the incoming sample without painting a frame.
                                let sample = |f: &Feedback| {
                                    (f.lift.sample(pressed), f.tint.get().opacity(pressed))
                                };
                                assert_eq!(sample(&live), sample(&current));
                                catch_errors.push((sample(&live).0.0 - sample(&prior).0.0).abs());
                            }
                            contacts += 1;
                            live.frame(Tracking::Idle, Some(pressed), dark, false, pressed);
                            // The prior path only saw a synthetic click at release.
                            current.preview(pressed, Subscription::new(|| {}));
                            for f in [&mut live, &mut prior, &mut current] {
                                f.track(down, up);
                                f.track(Tracking::Idle, previous);
                            }
                            for stamp in tap["release"].as_array().unwrap() {
                                let time = at(up_ms + stamp[0].as_f64().unwrap());
                                assert!(time >= previous);
                                previous = time;
                                let read = |f: &mut Feedback| {
                                    let frame = f.frame(Tracking::Idle, None, dark, false, time);
                                    (frame.lift, f.tint.get().opacity(time), frame.moving)
                                };
                                let expected = read(&mut live);
                                assert_eq!(expected, read(&mut current));
                                release_errors.push((expected.0 - read(&mut prior).0).abs());
                            }
                        }
                    }
                }
            }
        }
        let mean = |v: &[f32]| v.iter().copied().map(f64::from).sum::<f64>() / v.len() as f64;
        assert_eq!(
            (contacts, catch_errors.len(), release_errors.len()),
            (432, 144, 6519)
        );
        assert!(mean(&catch_errors) > 0. && mean(&release_errors) > 0.);
        println!(
            "{pair_us} us click spacing, {contacts} touches. normalized lift MAE, regrips {:.6} -> 0, release stamps {:.6} -> 0",
            mean(&catch_errors),
            mean(&release_errors)
        );
    }
}
