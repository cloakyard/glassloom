use crate::pane_file::Layout;
use serde::{Deserialize, Serialize};

/// A required null means automatic equal shares, distinct from a fixed
/// width that happens to be half of today's window.
#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Sizes {
    version: u8,
    #[serde(deserialize_with = "Deserialize::deserialize")]
    pub library_width: Option<f32>,
    #[serde(deserialize_with = "Deserialize::deserialize")]
    pub preview_height: Option<f32>,
}

impl Sizes {
    pub const EQUAL: Self = Self {
        version: 1,
        library_width: None,
        preview_height: None,
    };
    pub const INITIAL: Self = Self {
        library_width: Some(170.),
        ..Self::EQUAL
    };
}

impl Layout for Sizes {
    const DIRECTORY: &'static str = "GLASSLOOM_PANES_DIR";
    const FILE: &'static str = "splits-layout.json";
    fn valid(&self) -> bool {
        self.version == 1
            && [self.library_width, self.preview_height]
                .into_iter()
                .flatten()
                .all(|v| v.is_finite() && v >= 100.)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pane_file::File;
    use std::fs;

    #[test]
    fn missing_is_not_automatic_and_a_stale_writer_cannot_replace_newer_data() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join(Sizes::FILE);
        let load = || File::load::<Sizes>(dir.path());
        fs::write(&path, r#"{"version":1,"libraryWidth":null}"#).unwrap();
        assert!(load().is_err());
        fs::remove_file(&path).unwrap();
        let (mut file, _) = load().unwrap();
        file.replace(&Sizes::EQUAL).unwrap();
        let restored = load().unwrap().1.unwrap();
        assert_eq!(
            (restored.library_width, restored.preview_height),
            (None, None)
        );
        let newer = r#"{"version":2,"libraryWidth":175,"previewHeight":173}"#;
        fs::write(&path, newer).unwrap();
        assert!(file.replace(&Sizes::INITIAL).is_err());
        assert_eq!(fs::read_to_string(path).unwrap(), newer);
        assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 1);
    }
}
