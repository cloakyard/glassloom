// Append in a scratch archive to crates/glassloom/src/button/touch_lift.rs.
#[path = "../../../../.deps/gpui/src/platform/mac/touch.rs"]
mod recognizer;

#[test]
fn recorded_button_drags() {
    use gpui::point;
    use recognizer::{Action, Contacts, Phase};
    use std::{fs, path::PathBuf, time::Duration};

    let root = PathBuf::from(std::env::var_os("BUTTON_DRAGS").unwrap());
    let down = Instant::now();
    let travel = down + Duration::from_millis(500);
    let up = travel + Duration::from_millis(450);
    for (name, enabled, scroll, sparse, keep_exit) in [
        ("previous-pan", false, false, false, false),
        ("continuous", true, false, false, true),
        ("previous-endpoint", true, false, true, false),
        ("current-endpoint", true, false, true, true),
        ("scroll", true, true, false, true),
        ("scroll-endpoint", true, true, true, true),
    ] {
        let (mut claimed, mut matches, mut activated) = (0, 0, 0);
        let mut exit_error = Vec::new();
        let mut return_error = Vec::new();
        for family in ["phone", "tablet"] {
            for appearance in ["light", "dark"] {
                let path = root.join(format!("{family}-{appearance}.json"));
                let data: serde_json::Value =
                    serde_json::from_slice(&fs::read(path).unwrap()).unwrap();
                let trials = data["gestures"].as_array().unwrap();
                assert_eq!(trials.len(), 24);
                for row in trials.chunks_exact(8) {
                    for g in row {
                        let dx = g["dx"].as_f64().unwrap() as f32;
                        let dy = g["dy"].as_f64().unwrap() as f32;
                        let scale = 10. / dx.hypot(dy);
                        assert!(scale < 1.);
                        // Two trials have no widths. Use a neighbor on the
                        // same row for hit testing alone.
                        let width = g["rest"]
                            .as_f64()
                            .or_else(|| row.iter().find_map(|a| a["rest"].as_f64()))
                            .unwrap();
                        let bounds = Bounds::centered_at(
                            point(px(0.), px(0.)),
                            size(px(width as f32), px(28.)),
                        );
                        let target = HitTarget::Face(bounds, px(14.));
                        let inside = |[x, y]: [f32; 2]| target.tracks(point(px(x), px(y)));
                        let mut hold = Hold::default();
                        let mut fired = false;
                        let contacts = Contacts::default();
                        let mut dispatch = |event| match event {
                            Action::Begin(_, _) => {
                                hold.lift = Some(Box::new(Contact::press(
                                    None,
                                    down,
                                    Subscription::new(|| {}),
                                )));
                                false
                            }
                            Action::Drag(Phase::Started, start, at) => {
                                let follows = inside(start)
                                    && (inside(at)
                                        || (keep_exit
                                            && follows_exit(
                                                target,
                                                point(px(at[0]), px(at[1])),
                                                travel - down,
                                            )));
                                let owns = enabled && hold.begin_drag(scroll, follows);
                                claimed += usize::from(owns);
                                // A successful drag or pan clears the preview.
                                hold.lift.as_mut().unwrap().cancel_preview(down, travel);
                                owns
                            }
                            Action::Drag(Phase::Ended, start, at) => {
                                fired = hold.finish_drag(up, Some(inside(start) && inside(at)));
                                true
                            }
                            Action::Scroll(..) | Action::Drag(Phase::Moved, ..) => false,
                            other => panic!("unexpected {other:?}"),
                        };
                        contacts.input(1, Phase::Started, [0., 0.], &mut dispatch);
                        if !sparse {
                            contacts.input(
                                1,
                                Phase::Moved,
                                [scale * dx, scale * dy],
                                &mut dispatch,
                            );
                        }
                        contacts.input(1, Phase::Moved, [dx, dy], &mut dispatch);
                        contacts.input(1, Phase::Ended, [dx, dy], &mut dispatch);
                        assert!(!hold.dragging);
                        activated += usize::from(fired);
                        matches += usize::from(g["actions"].as_u64().unwrap() == u64::from(fired));
                        if let Some(dragged) = g["dragged"].as_f64() {
                            let plate = &hold.lift.as_ref().unwrap().lift;
                            let at = |dt| {
                                width + 16. * plate.sample(up + Duration::from_secs_f64(dt)).value
                            };
                            exit_error.push((at(0.) - dragged).abs());
                            for stamp in g["release"].as_array().unwrap() {
                                let t = stamp[0].as_f64().unwrap() / 1000.;
                                return_error.push((at(t) - stamp[1].as_f64().unwrap()).abs());
                            }
                        }
                    }
                }
            }
        }
        assert_eq!((exit_error.len(), return_error.len()), (94, 2200));
        let mean = |v: &[f64]| v.iter().sum::<f64>() / v.len() as f64;
        println!(
            "{name}: {claimed} grips, {activated} actions, {matches}/96 decisions, exit {:.4} pt, release {:.4} pt",
            mean(&exit_error),
            mean(&return_error)
        );
        if enabled && !scroll {
            assert_eq!(
                (claimed, activated, matches),
                (if sparse && !keep_exit { 12 } else { 96 }, 12, 42)
            );
            if keep_exit {
                assert!(mean(&exit_error) < 1. && mean(&return_error) < 1.5);
            }
        } else {
            assert_eq!((claimed, activated, matches), (0, 0, 30));
        }
    }
}
