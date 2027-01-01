//! Target only the front window. Capture actual title, window ID and count
//! after the event loop settles, independently of the expected destination.
#[path = "../crates/glassloom/examples/almanac/scene.rs"]
mod almanac;
#[path = "../crates/glassloom/examples/atlas/scene.rs"]
mod atlas;
#[path = "../crates/glassloom/examples/daybreak/scene.rs"]
mod daybreak;
#[path = "../crates/glassloom/examples/dispatch/scene.rs"]
mod dispatch;
#[path = "../crates/glassloom/examples/folio/scene.rs"]
mod folio;
#[path = "../crates/glassloom/examples/lightbox/scene.rs"]
mod lightbox;
#[path = "../crates/glassloom/examples/material/scene.rs"]
mod material;
#[path = "../crates/glassloom/examples/postcard/scene.rs"]
mod postcard;
#[path = "../crates/glassloom/examples/preferences/scene.rs"]
mod preferences;
#[path = "../crates/glassloom/examples/quill/scene.rs"]
mod quill;
#[path = "../crates/glassloom/examples/studio/scene.rs"]
mod scene;
use gpui::{App, Keystroke, px};
use std::{io::Write, path::PathBuf, time::Duration};

fn record_files(dir: &std::path::Path, step: &str) {
    let mut file = std::fs::OpenOptions::new()
        .append(true)
        .create(true)
        .open(dir.join("disk.tsv"))
        .unwrap();
    for folder in ["Inbox", "Shelf", "Archive"] {
        for entry in std::fs::read_dir(dir.join("sample").join(folder)).unwrap() {
            let entry = entry.unwrap();
            assert!(entry.file_type().unwrap().is_file());
            let name = entry.file_name().into_string().unwrap();
            let bytes = std::fs::read(entry.path()).unwrap();
            write!(file, "{step}\t{folder}/{name}\t").unwrap();
            for byte in bytes {
                write!(file, "{byte:02x}").unwrap();
            }
            writeln!(file).unwrap();
        }
    }
}

pub enum Study {
    Studio,
    Folio,
    Daybreak,
    Almanac,
    Atlas,
    Dispatch,
    Preferences,
    Material,
    Lightbox,
    Postcard,
    Quill,
}

pub fn run(dir: PathBuf, study: Study) {
    let files = matches!(study, Study::Folio);
    gpui_platform::application().run(move |cx: &mut App| {
        let configure = |w: &gpui::Window| crate::mac::set_capture_appearance(w, false);
        let record_edits = matches!(study, Study::Quill | Study::Atlas);
        let steps = if matches!(study, Study::Lightbox) {
            lightbox::install(cx, configure, Some(dir.join("actions.tsv")));
            include_str!("../ports/lightbox.steps")
        } else if matches!(study, Study::Postcard) {
            postcard::install(cx, configure, Some(dir.join("actions.tsv")));
            include_str!("../ports/postcard.steps")
        } else if matches!(study, Study::Preferences) {
            preferences::install(cx, configure);
            include_str!("../ports/preferences.steps")
        } else if matches!(study, Study::Material) {
            material::install(cx, configure);
            include_str!("../ports/material.steps")
        } else if matches!(study, Study::Dispatch) {
            dispatch::install(cx, configure);
            include_str!("../ports/dispatch.steps")
        } else if matches!(study, Study::Atlas) {
            atlas::install(cx, configure);
            include_str!("../ports/atlas.steps")
        } else if matches!(study, Study::Quill) {
            quill::install(cx, configure);
            include_str!("../ports/quill.steps")
        } else if matches!(study, Study::Almanac) {
            almanac::install(cx, configure);
            include_str!("../ports/almanac.steps")
        } else if matches!(study, Study::Daybreak) {
            daybreak::install(cx, configure);
            include_str!("../ports/daybreak.steps")
        } else if files {
            assert_eq!(
                std::env::var_os("GLASS_FOLIO_DIR").unwrap(),
                dir.join("sample").into_os_string()
            );
            folio::install(cx, configure);
            include_str!("../ports/folio.steps")
        } else {
            scene::install(cx, configure);
            include_str!("../ports/studio.steps")
        };
        cx.spawn(async move |cx| {
            let mut log = std::fs::File::create(dir.join("windows.tsv")).unwrap();
            for line in steps.lines() {
                let step = line.split(':').next().unwrap();
                let input = line.rsplit(':').next().unwrap();
                if !input.is_empty() {
                    let handle = cx.update(|cx| cx.active_window().unwrap());
                    if let Some(ms) = input.strip_prefix("wait,") {
                        cx.background_executor()
                            .timer(Duration::from_millis(ms.parse().unwrap()))
                            .await;
                    } else if matches!(input, "wheel-up" | "wheel-down") {
                        let dy = if input == "wheel-up" { 60 } else { -60 };
                        handle
                            .update(cx, |_, w, _| {
                                crate::mac::collection_wheel(w, 480., 241., 0, dy)
                            })
                            .unwrap();
                    } else if let Some((x, y)) = input.split_once(',') {
                        let (phases, x): (&[u8], _) = match x {
                            "down" => (&[0], y),
                            "move" => (&[1], y),
                            "up" => (&[2], y),
                            _ => (&[0, 2], input),
                        };
                        let (x, y) = x.split_once(',').unwrap();
                        let at = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                        for &phase in phases {
                            handle
                                .update(cx, |_, w, _| crate::mac::strength_pointer(w, phase, at))
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(80))
                                .await;
                        }
                    } else {
                        let key = input.replace("ctrl-", "cmd-");
                        handle
                            .update(cx, |_, w, cx| {
                                w.dispatch_keystroke(
                                    Keystroke::parse_with_os(&key, cx.platform_info().os).unwrap(),
                                    cx,
                                );
                            })
                            .unwrap();
                    }
                }
                cx.background_executor()
                    .timer(Duration::from_millis(730))
                    .await;
                let (handle, count) =
                    cx.update(|cx| (cx.active_window().unwrap(), cx.windows().len()));
                let (title, capture) = handle
                    .update(cx, |_, w, _| {
                        (
                            w.window_title(),
                            crate::mac::capture(w, &dir.join(format!("{step}.png"))),
                        )
                    })
                    .unwrap();
                writeln!(
                    log,
                    "{step}\t{title}\t{count}\t{}",
                    handle.window_id().as_u64()
                )
                .unwrap();
                println!("{step} {title} {count}");
                assert!(capture.await.unwrap());
                if record_edits {
                    let mut edits = std::fs::OpenOptions::new()
                        .create(true)
                        .append(true)
                        .open(dir.join("edits.tsv"))
                        .unwrap();
                    writeln!(
                        edits,
                        "{step}\t{}",
                        std::fs::read_to_string(dir.join("latest.tsv")).unwrap()
                    )
                    .unwrap();
                }
                if files {
                    record_files(&dir, step);
                }
            }
            cx.update(|cx| cx.quit());
        })
        .detach();
    });
}
