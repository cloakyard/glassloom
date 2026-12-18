//! The journal owns its file format, including the one-point divider rules.
use crate::pane_file::{Layout, Store};
use glassloom::gpui::{App, Pixels, px};
use serde::{Deserialize, Serialize};

#[derive(Deserialize, Serialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct Widths {
    version: u8,
    sidebar_width: f32,
    content_width: f32,
}

impl Layout for Widths {
    const DIRECTORY: &'static str = "GLASSLOOM_WAYPOINTS_DIR";
    const FILE: &'static str = "waypoints-layout.json";
    fn valid(&self) -> bool {
        self.version == 1
            && [self.sidebar_width, self.content_width]
                .iter()
                .all(|v| v.is_finite() && *v >= 1.)
    }
}

impl From<[Pixels; 2]> for Widths {
    fn from([sidebar, content]: [Pixels; 2]) -> Self {
        Self {
            version: 1,
            sidebar_width: sidebar.into(),
            content_width: content.into(),
        }
    }
}

pub struct Preferences {
    pub widths: [Pixels; 2],
    pub revision: u64,
    store: Store<Widths>,
}

impl Preferences {
    pub fn open(cx: &App) -> Self {
        let (store, initial) = Store::<Widths>::open(cx);
        let widths = initial
            .map(|w| [px(w.sidebar_width), px(w.content_width)])
            .unwrap_or_else(super::default_widths);
        Self {
            widths,
            revision: 0,
            store,
        }
    }

    pub fn commit(&mut self, column: super::Column, width: Pixels) {
        let index = match column {
            super::Column::Sidebar => 0,
            super::Column::Content => 1,
            super::Column::Detail => return,
        };
        self.widths[index] = width;
        self.store.save(self.widths.into());
    }

    pub fn reset(&mut self) {
        self.revision = self.revision.wrapping_add(1);
        self.widths = super::default_widths();
        self.store.save(self.widths.into());
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pane_file::File;
    use std::fs;

    #[test]
    fn fractional_footprints_replace_a_whole_pair_without_rounding() {
        let dir = tempfile::tempdir().unwrap();
        let load = || File::load::<Widths>(dir.path()).unwrap();
        let (mut file, initial) = load();
        assert!(initial.is_none());
        for pair in [[px(201.5), px(247.25)], super::super::default_widths()] {
            file.replace(&Widths::from(pair)).unwrap();
            let saved = load().1.unwrap();
            assert_eq!([px(saved.sidebar_width), px(saved.content_width)], pair);
            assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 1);
        }
    }

    #[test]
    fn invalid_layouts_never_restore_only_one_pane() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join(Widths::FILE);
        for data in [
            r#"{"version":1,"sidebarWidth":211,"contentWidth":0}"#,
            r#"{"version":1,"sidebarWidth":1e50,"contentWidth":251}"#,
            r#"{"version":1,"sidebarWidth":211}"#,
            r#"{"version":1,"sidebarWidth":211,"contentWidth":251,"note":"private"}"#,
            r#"{"version":1,"sidebarWidth":211,"contentWidth":"#,
        ] {
            fs::write(&path, data).unwrap();
            assert!(File::load::<Widths>(dir.path()).is_err(), "{data}");
        }
    }
}
