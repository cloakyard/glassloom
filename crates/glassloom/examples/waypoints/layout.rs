//! Optional app-owned storage. Only the two preferred footprints are durable.
use async_channel::Sender;
use glassloom::gpui::{App, Pixels, px};
use serde::{Deserialize, Serialize};
use std::{fs, io, path::Path};

#[derive(Deserialize, Serialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct Layout {
    version: u8,
    sidebar_width: f32,
    content_width: f32,
}

impl Layout {
    fn read(path: &Path) -> io::Result<Option<[Pixels; 2]>> {
        match fs::symlink_metadata(path) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e),
            Ok(meta) if !meta.is_file() || meta.len() > 4096 => {
                return Err(io::Error::other("Expected a small layout file"));
            }
            Ok(_) => {}
        }
        let data: Self = serde_json::from_slice(&fs::read(path)?)?;
        let widths = [data.sidebar_width, data.content_width];
        if data.version != 1 || !widths.iter().all(|v| v.is_finite() && *v >= 1.) {
            return Err(io::Error::other("Unsupported layout or invalid width"));
        }
        Ok(Some(widths.map(px)))
    }

    fn save(path: &Path, widths: [Pixels; 2]) -> io::Result<()> {
        let [sidebar_width, content_width] = widths.map(f32::from);
        let layout = Self {
            version: 1,
            sidebar_width,
            content_width,
        };
        let mut staged = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
        serde_json::to_writer(&mut staged, &layout)?;
        staged.as_file().sync_all()?;
        staged.persist(path)?;
        Ok(())
    }
}

pub struct Preferences {
    pub widths: [Pixels; 2],
    pub revision: u64,
    writer: Option<Sender<[Pixels; 2]>>,
}

impl Preferences {
    pub fn open(cx: &App) -> Self {
        let mut state = Self {
            widths: super::default_widths(),
            revision: 0,
            writer: None,
        };
        let Some(dir) = std::env::var_os("GLASSLOOM_WAYPOINTS_DIR").filter(|d| !d.is_empty())
        else {
            return state;
        };
        let path = Path::new(&dir).join("waypoints-layout.json");
        match Layout::read(&path) {
            Ok(Some(widths)) => state.widths = widths,
            Ok(None) => {}
            Err(e) => {
                // Don't replace a malformed file or one written by a newer app.
                eprintln!("Waypoints using session sizes only: {e}");
                return state;
            }
        }
        // Serialize writes off the foreground thread. An older save must not
        // finish after a newer reset, even when arrow keys repeat rapidly.
        let (tx, rx) = async_channel::unbounded();
        let mut writer = Some(cx.background_executor().spawn(async move {
            while let Ok(mut widths) = rx.recv().await {
                while let Ok(newer) = rx.try_recv() {
                    widths = newer;
                }
                if let Err(e) = Layout::save(&path, widths) {
                    eprintln!("Waypoints could not save sizes: {e}");
                }
            }
        }));
        state.writer = Some(tx.clone());
        cx.on_app_quit(move |_| {
            tx.close();
            let pending = writer.take();
            async move {
                if let Some(task) = pending {
                    task.await;
                }
            }
        })
        .detach();
        state
    }

    pub fn commit(&mut self, column: super::Column, width: Pixels) {
        let index = match column {
            super::Column::Sidebar => 0,
            super::Column::Content => 1,
            super::Column::Detail => return,
        };
        self.widths[index] = width;
        self.save();
    }

    pub fn reset(&mut self) {
        self.revision = self.revision.wrapping_add(1);
        self.widths = super::default_widths();
        self.save();
    }

    fn save(&self) {
        if let Some(writer) = &self.writer {
            let _ = writer.try_send(self.widths);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fractional_footprints_replace_a_whole_pair_without_rounding() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("layout.json");
        assert_eq!(Layout::read(&path).unwrap(), None);
        for pair in [[px(201.5), px(247.25)], super::super::default_widths()] {
            Layout::save(&path, pair).unwrap();
            assert_eq!(Layout::read(&path).unwrap(), Some(pair));
            assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 1);
        }
    }

    #[test]
    fn invalid_layouts_never_restore_only_one_pane() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("layout.json");
        for data in [
            r#"{"version":1,"sidebarWidth":211,"contentWidth":0}"#,
            r#"{"version":1,"sidebarWidth":1e50,"contentWidth":251}"#,
            r#"{"version":1,"sidebarWidth":211}"#,
            r#"{"version":1,"sidebarWidth":211,"contentWidth":251,"note":"private"}"#,
            r#"{"version":1,"sidebarWidth":211,"contentWidth":"#,
        ] {
            fs::write(&path, data).unwrap();
            assert!(Layout::read(&path).is_err(), "{data}");
        }
    }
}
