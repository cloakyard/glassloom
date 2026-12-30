//! A dedicated bus connection makes the StatusNotifierItem lifetime explicit.
use async_channel::Sender;
use futures_lite::StreamExt;
use gpui::{App, BackgroundExecutor, Task, Window};
use std::{io, time::Duration};
use zbus::{Proxy, connection::Builder};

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

// The retained task owns the proxy and therefore the item's private connection.
// Dropping the status item cancels the subscription without a polling timer.
pub(super) type Registration = Task<()>;

async fn announce(watcher: &Proxy<'_>) -> zbus::Result<Option<String>> {
    let name = watcher
        .connection()
        .unique_name()
        .expect("a message bus assigns a unique name");
    let reply = watcher
        .call_method("RegisterStatusNotifierItem", &(name.as_str(),))
        .await?;
    Ok(reply.header().sender().map(|sender| sender.to_string()))
}

async fn attach(
    builder: Builder<'_>,
    item: Item,
    executor: BackgroundExecutor,
) -> zbus::Result<Registration> {
    let connection = builder
        .method_timeout(Duration::from_secs(5))
        .serve_at(PATH, item)
        .build()
        .await?;
    let watcher = Proxy::new(&connection, WATCHER, "/StatusNotifierWatcher", WATCHER).await?;
    // Subscribe first. A shell can restart while processing registration.
    // A missing watcher on first install still reports the normal error.
    let mut changes = watcher.receive_owner_changed().await?;
    let mut registered = announce(&watcher).await?;
    Ok(executor.spawn(async move {
        while let Some(next) = changes.next().await {
            match next {
                None => registered = None,
                Some(name) if registered.as_deref() != Some(name.as_str()) => {
                    // Address the current owner even if a second restart raced the signal.
                    registered = announce(&watcher).await.unwrap_or_default();
                }
                Some(_) => {}
            }
        }
    }))
}

pub(super) fn register(
    title: String,
    send: Sender<()>,
    _: &mut Window,
    cx: &mut App,
) -> Task<io::Result<Registration>> {
    let executor = cx.background_executor().clone();
    cx.background_executor().spawn(async move {
        attach(Builder::session(), Item { title, send }, executor)
            .await
            .map_err(io::Error::other)
    })
}
