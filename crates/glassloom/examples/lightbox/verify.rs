// Drive the owning view and the background decoder without installing a tray
// item. Channels hold the provider at an exact stage until the owner responds.
use super::*;
use gpui::{AsyncApp, WeakEntity};
use std::time::Duration;

type View = WeakEntity<Lightbox>;

async fn settled(view: &View, cx: &mut AsyncApp, count: usize, index: usize) {
    while view.update(cx, |s, _| s.pending.is_some()).unwrap() {
        cx.background_executor()
            .timer(Duration::from_millis(2))
            .await;
    }
    view.update(cx, |s, _| {
        assert_eq!(s.count, count);
        let (selected, image) = s.selected.as_ref().unwrap();
        assert_eq!(*selected, index);
        let (width, height) = if index == PHOTO {
            (1672., 941.)
        } else {
            (320., 192.)
        };
        assert_eq!(image.intrinsic_size(), size(px(width), px(height)));
        assert_eq!(s.available(), CAPTURES[s.device]);
    })
    .unwrap();
}

async fn exercise(view: &View, cx: &mut AsyncApp) {
    // Drive the same source changes and imports as the desktop recording.
    for (device, command, count) in [(0, SCAN, 1), (1, SKETCH, 1), (3, PHOTO, 2)] {
        view.update(cx, |s, cx| {
            if device == 1 {
                s.clear(cx);
            }
            if device == 3 {
                s.device(2, cx);
                for index in [PHOTO, SCAN, SKETCH] {
                    s.capture(s.commands, index, cx);
                }
                assert_eq!(s.pending, None);
            }
            s.device(device, cx);
            s.capture(s.commands, command, cx);
            assert_eq!(s.pending, Some(command));
            assert!(s.available().is_empty());
        })
        .unwrap();
        settled(view, cx, count, command).await;
        println!("{} imported {} once", DEVICES[device], TITLES[command]);
    }

    for (failure, notice) in [
        (io::ErrorKind::PermissionDenied, "Access denied"),
        (io::ErrorKind::Interrupted, "Import cancelled"),
        (io::ErrorKind::InvalidData, "Import failed"),
    ] {
        view.update(cx, |s, cx| {
            s.request(
                s.commands,
                PHOTO,
                async move {
                    if failure == io::ErrorKind::InvalidData {
                        GlassImageData::from_encoded(b"\x89PNG\r\n\x1a\n", 1.)
                    } else {
                        Err(failure.into())
                    }
                },
                cx,
            );
        })
        .unwrap();
        settled(view, cx, 2, PHOTO).await;
        view.update(cx, |s, _| assert_eq!(s.notice, Some(notice)))
            .unwrap();
        println!("{notice}, prior photo retained");
    }

    let mut count = 2;
    for stage in ["prompt", "transfer"] {
        for interrupt in ["cancel", "reconnect", "replace", "clear"] {
            let (advance, wait) = async_channel::bounded::<()>(1);
            let (entered, ready) = async_channel::bounded(1);
            let previous = view
                .update(cx, |s, cx| {
                    s.device(3, cx);
                    let previous = s.commands;
                    s.request(
                        previous,
                        PHOTO,
                        async move {
                            entered.send("prompt").await.unwrap();
                            wait.recv().await.unwrap();
                            entered.send("transfer").await.unwrap();
                            wait.recv().await.unwrap();
                            page(false)
                        },
                        cx,
                    );
                    assert_eq!(s.pending, Some(PHOTO));
                    s.capture(s.commands, PHOTO, cx);
                    previous
                })
                .unwrap();
            assert_eq!(ready.recv().await.unwrap(), "prompt");
            if stage == "transfer" {
                advance.send(()).await.unwrap();
                assert_eq!(ready.recv().await.unwrap(), stage);
            }
            view.update(cx, |s, cx| {
                match interrupt {
                    "cancel" => s.cancel(cx),
                    "reconnect" => {
                        s.device(2, cx);
                        s.device(3, cx);
                    }
                    "replace" => s.device(1, cx),
                    "clear" => {
                        s.clear(cx);
                        count = 0;
                    }
                    _ => unreachable!(),
                }
                assert!(s.available().contains(&PHOTO));
                s.capture(previous, PHOTO, cx);
                assert_eq!(s.pending, None);
                assert_eq!(s.count, count);
                assert_eq!(s.selected.is_none(), count == 0);
                s.device(1, cx);
                s.capture(s.commands, SKETCH, cx);
            })
            .unwrap();
            // Cancellation releases the waiting permission/transfer future.
            advance.closed().await;
            count += 1;
            settled(view, cx, count, SKETCH).await;
            println!("{stage} {interrupt}, stale command rejected and retry committed");
        }
    }
}

// Model a synchronous device API that already owns the bytes and cannot
// cancel its last read. Release it only after starting the replacement.
async fn late_transfer(view: &View, cx: &mut AsyncApp) {
    let (ready, entered) = async_channel::bounded(1);
    let (resume, wait) = std::sync::mpsc::channel();
    let (done, returned) = async_channel::bounded(1);
    view.update(cx, |s, cx| {
        s.device(0, cx);
        s.request(
            s.commands,
            SCAN,
            async move {
                let data = page(false);
                ready.try_send(()).unwrap();
                wait.recv_timeout(Duration::from_secs(10)).unwrap();
                done.try_send(()).unwrap();
                data
            },
            cx,
        );
    })
    .unwrap();
    entered.recv().await.unwrap();
    view.update(cx, |s, cx| {
        s.device(3, cx);
        s.capture(s.commands, PHOTO, cx);
    })
    .unwrap();
    resume.send(()).unwrap();
    returned.recv().await.unwrap();
    settled(view, cx, 2, PHOTO).await;
    println!("Late scan discarded after switching to Camera");
}

pub fn run(cx: &mut App) {
    let owner = cx.new(|cx| Lightbox::new(cx, None));
    // Exit even if a broken provider leaves an executor blocked indefinitely.
    std::thread::spawn(|| {
        std::thread::sleep(Duration::from_secs(30));
        eprintln!("Timed out waiting for the import provider");
        std::process::exit(1);
    });
    cx.spawn(async move |cx| {
        let view = owner.downgrade();
        exercise(&view, cx).await;
        late_transfer(&view, cx).await;
        let (keep, provider) = async_channel::bounded::<()>(1);
        view.update(cx, |s, cx| {
            s.request(
                s.commands,
                PHOTO,
                async move {
                    provider.recv().await.unwrap();
                    page(true)
                },
                cx,
            );
            assert_eq!(s.pending, Some(PHOTO));
        })
        .unwrap();
        drop(owner);
        let _ = cx.update(|_| ());
        assert!(view.upgrade().is_none());
        keep.closed().await;
        println!("Closing the owner released the pending provider");
        println!(
            "Passed Lightbox imports on {} {}",
            std::env::consts::OS,
            std::env::consts::ARCH
        );
        std::process::exit(0);
    })
    .detach();
}

#[cfg(test)]
mod tests {
    use super::*;

    const PHOTO_BYTES: &[u8] = include_bytes!("../fieldwork/river.jpg");

    #[test]
    fn sample_sources_decode_on_workers_without_an_app_or_window() {
        for command in [SCAN, SKETCH, PHOTO] {
            std::thread::spawn(move || match command {
                PHOTO => GlassImageData::from_encoded(PHOTO_BYTES, 1.),
                _ => page(command == SKETCH),
            })
            .join()
            .unwrap()
            .unwrap();
        }
    }

    #[test]
    fn a_short_transfer_must_not_produce_an_importable_photo() {
        for length in [0, 1, 2, 8, 32, 64] {
            let bytes = &PHOTO_BYTES[..length];
            assert!(GlassImageData::from_encoded(bytes, 1.).is_err(), "{length}");
        }
    }
}
