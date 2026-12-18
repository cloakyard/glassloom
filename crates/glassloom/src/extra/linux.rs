//! A dedicated bus connection makes the StatusNotifierItem lifetime explicit.
use async_channel::Sender;
use gpui::{App, Task, Window};
use std::{io, time::Duration};
use zbus::{Connection, connection::Builder};

const WATCHER: &str = "org.kde.StatusNotifierWatcher";
const PATH: &str = "/StatusNotifierItem";

struct Item {
    title: String,
    send: Sender<()>,
}

#[zbus::interface(name = "org.kde.StatusNotifierItem")]
impl Item {
    #[zbus(property)]
    fn category(&self) -> &str {
        "ApplicationStatus"
    }
    #[zbus(property)]
    fn id(&self) -> &str {
        &self.title
    }
    #[zbus(property)]
    fn title(&self) -> &str {
        &self.title
    }
    #[zbus(property)]
    fn status(&self) -> &str {
        "Active"
    }
    #[zbus(property)]
    fn icon_name(&self) -> &str {
        "applications-graphics"
    }
    #[zbus(property)]
    fn item_is_menu(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn menu(&self) -> zbus::ObjectPath<'static> {
        zbus::ObjectPath::from_static_str("/NO_DBUSMENU").unwrap()
    }
    fn activate(&self, _x: i32, _y: i32) {
        let _ = self.send.try_send(());
    }
    fn secondary_activate(&self, x: i32, y: i32) {
        self.activate(x, y)
    }
    fn context_menu(&self, x: i32, y: i32) {
        self.activate(x, y)
    }
}

pub(super) type Registration = Connection;

async fn attach(builder: Builder<'_>, item: Item) -> zbus::Result<Connection> {
    let connection = builder
        .method_timeout(Duration::from_secs(5))
        .serve_at(PATH, item)
        .build()
        .await?;
    let name = connection
        .unique_name()
        .expect("a message bus assigns a unique name");
    connection
        .call_method(
            Some(WATCHER),
            "/StatusNotifierWatcher",
            Some(WATCHER),
            "RegisterStatusNotifierItem",
            &(name.as_str(),),
        )
        .await?;
    Ok(connection)
}

pub(super) fn register(
    title: String,
    send: Sender<()>,
    _: &mut Window,
    cx: &mut App,
) -> Task<io::Result<Registration>> {
    cx.background_executor().spawn(async move {
        attach(Builder::session(), Item { title, send })
            .await
            .map_err(io::Error::other)
    })
}
