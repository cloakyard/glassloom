// Exercise ashpd over a private bus. No test connects to the user's session.
use super::*;
use crate::GlassSharePreview;
use std::{
    collections::HashMap,
    io::{BufRead, BufReader},
    process::{Child, Command, Stdio},
    time::Duration,
};
use zbus::{Connection, OwnedObjectPath, OwnedVariant, connection::Builder, message::Header};

#[test]
fn x11_portal_uses_the_initiating_window() {
    use raw_window_handle::{XcbWindowHandle, XlibWindowHandle};
    let xlib = XlibWindowHandle::new(0xa7);
    let xcb = XcbWindowHandle::new(std::num::NonZeroU32::new(0xa7).unwrap());
    for handle in [RawWindowHandle::Xlib(xlib), RawWindowHandle::Xcb(xcb)] {
        assert_eq!(parent(handle).unwrap().to_string(), "x11:a7");
    }
    assert!(parent(RawWindowHandle::Xlib(XlibWindowHandle::new(0))).is_none());
}

struct Bus(Child);

impl Drop for Bus {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

struct Portal {
    code: u32,
    seen: std::sync::mpsc::Sender<(String, bool)>,
}

#[zbus::interface(name = "org.freedesktop.portal.OpenURI")]
impl Portal {
    #[zbus(property, name = "version")]
    fn version(&self) -> u32 {
        5
    }

    #[zbus(name = "OpenURI")]
    async fn open(
        &mut self,
        _parent: &str,
        uri: &str,
        mut options: HashMap<String, OwnedVariant>,
        #[zbus(header)] header: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> zbus::fdo::Result<OwnedObjectPath> {
        let token = String::try_from(options.remove("handle_token").unwrap()).unwrap();
        let asked = options
            .remove("ask")
            .and_then(|v| bool::try_from(v).ok())
            .unwrap_or(false);
        self.seen.send((uri.to_owned(), asked)).unwrap();
        let caller = header.sender().unwrap().as_str()[1..].replace('.', "_");
        let path = OwnedObjectPath::try_from(format!(
            "/org/freedesktop/portal/desktop/request/{caller}/{token}"
        ))
        .unwrap();
        conn.emit_signal(
            header.sender().cloned(),
            &path,
            "org.freedesktop.portal.Request",
            "Response",
            &(self.code, HashMap::<String, OwnedVariant>::new()),
        )
        .await?;
        self.code += 1;
        Ok(path)
    }
}

#[test]
fn portal_requests_a_chooser_and_preserves_cancellation_failure_and_draft_fields() {
    let mut bus = Bus(Command::new("dbus-daemon")
        .args(["--session", "--nofork", "--print-address=1"])
        .stdout(Stdio::piped())
        .spawn()
        .expect("private test bus"));
    let address = BufReader::new(bus.0.stdout.take().unwrap())
        .lines()
        .next()
        .unwrap()
        .unwrap();
    let (done, result) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        pollster::block_on(async move {
            let (seen, requests) = std::sync::mpsc::channel();
            let _server = Builder::address(address.as_str())
                .name("org.freedesktop.portal.Desktop")
                .serve_at("/org/freedesktop/portal/desktop", Portal { code: 0, seen })
                .build()
                .await
                .unwrap();
            let client = Builder::address(address.as_str()).build().await.unwrap();
            let item = GlassShareItem::text("tea + café?\n&bcc=a#b")
                .unwrap()
                .preview(GlassSharePreview::new("Meet & plan"));
            for outcome in [
                GlassShareResult::HandedOff,
                GlassShareResult::Cancelled,
                GlassShareResult::Failed,
            ] {
                let request = OpenFileRequest::default().connection(Some(client.clone()));
                assert_eq!(submit(draft(&item), request).await, outcome);
                let (uri, asked) = requests.try_recv().unwrap();
                assert!(asked);
                assert_eq!(
                    uri,
                    "mailto:?subject=Meet%20%26%20plan&body=tea%20%2B%20caf%C3%A9%3F%0A%26bcc%3Da%23b"
                );
            }
            done.send(()).unwrap();
        })
    });
    result.recv_timeout(Duration::from_secs(10)).unwrap();
}
