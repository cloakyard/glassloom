//! Native GPUI path panels and the same operations for app-owned pickers.
//! None is cancellation. A missing panel, invalid selection or I/O error is Err.
use gpui::{App, PathPromptOptions, Task};
use std::{
    collections::HashSet,
    fs::{self, OpenOptions},
    io::{self, Error, ErrorKind, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
};

/// The result distinguishes cancellation from failure and success.
pub type GlassFileResult<T> = io::Result<Option<T>>;

fn invalid(reason: &str) -> Error {
    Error::new(ErrorKind::InvalidInput, reason.to_owned())
}

fn panel_error(error: impl std::fmt::Display) -> Error {
    Error::other(error.to_string())
}

// Keep a user-entered filename a single portable component, including on Windows.
fn filename(name: &str) -> io::Result<()> {
    if name.trim().is_empty()
        || name.ends_with(['.', ' '])
        || name.contains(['/', '\\', ':', '<', '>', '"', '|', '?', '*'])
        || name.chars().any(char::is_control)
    {
        return Err(invalid("Expected a single file name"));
    }
    let base = name
        .split('.')
        .next()
        .unwrap()
        .trim_end()
        .to_ascii_uppercase();
    if matches!(
        base.as_str(),
        "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$"
    ) || ["LPT", "COM"].iter().any(|p| {
        base.strip_prefix(p)
            .is_some_and(|s| s.len() == 1 && s.as_bytes()[0].is_ascii_digit())
    }) {
        return Err(invalid("Reserved file name"));
    }
    Ok(())
}

fn regular(path: &Path) -> io::Result<()> {
    if !fs::symlink_metadata(path)?.is_file() {
        return Err(invalid("Expected a regular file"));
    }
    Ok(())
}

/// Validate the complete selection before delivering any file. An empty
/// extension list accepts all regular files. Extensions are matched without
/// a leading dot, ignoring ASCII case. This does not inspect file contents.
#[derive(Clone, Debug, Default)]
pub struct GlassFileImporter {
    extensions: Vec<String>,
    multiple: bool,
}

impl GlassFileImporter {
    pub fn new(extensions: impl IntoIterator<Item = impl Into<String>>) -> Self {
        Self {
            extensions: extensions.into_iter().map(Into::into).collect(),
            multiple: false,
        }
    }

    pub fn multiple(mut self, allow: bool) -> Self {
        self.multiple = allow;
        self
    }

    /// Open the platform file panel. Type checks run after selection.
    pub fn prompt(self, cx: &App) -> Task<GlassFileResult<Vec<PathBuf>>> {
        let panel = cx.prompt_for_paths(PathPromptOptions {
            files: true,
            directories: false,
            multiple: self.multiple,
            prompt: Some("Import".into()),
        });
        cx.background_executor().spawn(async move {
            self.finish(panel.await.map_err(panel_error)?.map_err(panel_error)?)
        })
    }

    /// Resolve an app picker on a worker thread. Keep the first occurrence
    /// of each canonical path. Reject directories, file symlinks and mixed types.
    pub fn finish(&self, selected: Option<Vec<PathBuf>>) -> GlassFileResult<Vec<PathBuf>> {
        let Some(paths) = selected else {
            return Ok(None);
        };
        if paths.is_empty() || (!self.multiple && paths.len() != 1) {
            return Err(invalid("Unexpected number of selected files"));
        }
        let mut result = vec![];
        let mut seen = HashSet::new();
        for path in paths {
            regular(&path)?;
            let path = path.canonicalize()?;
            if !self.extensions.is_empty()
                && !path
                    .extension()
                    .and_then(|s| s.to_str())
                    .is_some_and(|ext| {
                        self.extensions
                            .iter()
                            .any(|allowed| ext.eq_ignore_ascii_case(allowed))
                    })
            {
                return Err(invalid("Unsupported file type"));
            }
            if seen.insert(path.clone()) {
                result.push(path);
            }
        }
        Ok(Some(result))
    }
}

/// Export bytes to a new file. The suggested extension determines the format.
/// An existing destination is never replaced, even if a panel approved overwrite.
#[derive(Clone, Debug)]
pub struct GlassFileExporter {
    directory: PathBuf,
    suggested: String,
}

impl GlassFileExporter {
    pub fn new(
        directory: impl Into<PathBuf>,
        suggested_name: impl Into<String>,
    ) -> io::Result<Self> {
        let suggested = suggested_name.into();
        filename(&suggested)?;
        Ok(Self {
            directory: directory.into(),
            suggested,
        })
    }

    pub fn prompt(self, data: Vec<u8>, cx: &App) -> Task<GlassFileResult<PathBuf>> {
        let panel = cx.prompt_for_new_path(&self.directory, Some(&self.suggested));
        cx.background_executor().spawn(async move {
            self.finish(
                panel.await.map_err(panel_error)?.map_err(panel_error)?,
                &data,
            )
        })
    }

    /// Synchronous for use on a worker thread. Stage beside the destination
    /// so a partial write is never published under the chosen file name.
    pub fn finish(&self, selected: Option<PathBuf>, data: &[u8]) -> GlassFileResult<PathBuf> {
        let Some(mut path) = selected else {
            return Ok(None);
        };
        filename(
            path.file_name()
                .and_then(|s| s.to_str())
                .ok_or_else(|| invalid("Missing file name"))?,
        )?;
        if let Some(ext) = Path::new(&self.suggested).extension() {
            if let Some(actual) = path.extension() {
                if !ext.eq_ignore_ascii_case(actual) {
                    return Err(invalid("Unexpected file extension"));
                }
            } else {
                path.set_extension(ext);
            }
        }
        static NEXT: AtomicU64 = AtomicU64::new(0);
        for _ in 0..32 {
            let id = NEXT.fetch_add(1, Ordering::Relaxed);
            let temp = path.with_file_name(format!(".glassloom-{}-{id}.tmp", std::process::id()));
            if temp == path {
                continue;
            }
            let mut options = OpenOptions::new();
            options.create_new(true).write(true);
            #[cfg(unix)]
            std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
            let mut file = match options.open(&temp) {
                Err(e) if e.kind() == ErrorKind::AlreadyExists => continue,
                opened => opened?,
            };
            let result = file.write_all(data).and_then(|_| file.sync_all());
            drop(file);
            if let Err(error) = result.and_then(|_| publish(&temp, &path)) {
                let _ = fs::remove_file(temp);
                return Err(error);
            }
            return Ok(Some(path));
        }
        Err(ErrorKind::AlreadyExists.into())
    }
}

/// Move a regular file without replacing any destination. The source and
/// destination must be on the same filesystem. Never fall back to copy/delete.
#[derive(Clone, Debug)]
pub struct GlassFileMover {
    source: PathBuf,
}

impl GlassFileMover {
    pub fn new(source: impl Into<PathBuf>) -> Self {
        Self {
            source: source.into(),
        }
    }

    /// Ask for a directory. Keep the current file name.
    pub fn prompt(self, cx: &App) -> Task<GlassFileResult<PathBuf>> {
        let panel = cx.prompt_for_paths(PathPromptOptions {
            files: false,
            directories: true,
            multiple: false,
            prompt: Some("Move".into()),
        });
        cx.background_executor().spawn(async move {
            let selection = panel.await.map_err(panel_error)?.map_err(panel_error)?;
            let Some(mut dirs) = selection else {
                return Ok(None);
            };
            if dirs.len() != 1 {
                return Err(invalid("Choose one folder"));
            }
            self.finish(dirs.pop())
        })
    }

    /// Move into a selected directory. Run this on a worker thread.
    pub fn finish(&self, directory: Option<PathBuf>) -> GlassFileResult<PathBuf> {
        let Some(directory) = directory else {
            return Ok(None);
        };
        let name = self
            .source
            .file_name()
            .ok_or_else(|| invalid("Missing source name"))?;
        self.move_to(directory.join(name)).map(Some)
    }

    /// Rename in place. A name cannot escape the source directory.
    pub fn rename(&self, name: &str) -> io::Result<PathBuf> {
        filename(name)?;
        self.move_to(self.source.with_file_name(name))
    }

    fn move_to(&self, dest: PathBuf) -> io::Result<PathBuf> {
        regular(&self.source)?;
        if dest != self.source {
            publish(&self.source, &dest)?;
        }
        Ok(dest)
    }
}

// std::fs::rename can silently replace a destination created after a preflight
// check. Use each platform's exclusive rename primitive in a single operation.
#[cfg(any(target_os = "linux", target_os = "macos"))]
fn publish(from: &Path, to: &Path) -> io::Result<()> {
    use std::{
        ffi::{CString, c_char, c_int, c_uint},
        os::unix::ffi::OsStrExt,
    };
    let from = CString::new(from.as_os_str().as_bytes())?;
    let to = CString::new(to.as_os_str().as_bytes())?;
    #[cfg(target_os = "linux")]
    let result = {
        unsafe extern "C" {
            fn renameat2(
                a: c_int,
                from: *const c_char,
                b: c_int,
                to: *const c_char,
                flags: c_uint,
            ) -> c_int;
        }
        const AT_FDCWD: c_int = -100;
        const RENAME_NOREPLACE: c_uint = 1;
        // SAFETY: both C strings are terminated and alive throughout the call.
        unsafe {
            renameat2(
                AT_FDCWD,
                from.as_ptr(),
                AT_FDCWD,
                to.as_ptr(),
                RENAME_NOREPLACE,
            )
        }
    };
    #[cfg(target_os = "macos")]
    let result = {
        unsafe extern "C" {
            fn renamex_np(from: *const c_char, to: *const c_char, flags: c_uint) -> c_int;
        }
        const RENAME_EXCL: c_uint = 0x4;
        // SAFETY: both C strings are terminated and alive throughout the call.
        unsafe { renamex_np(from.as_ptr(), to.as_ptr(), RENAME_EXCL) }
    };
    if result == 0 {
        Ok(())
    } else {
        Err(Error::last_os_error())
    }
}

#[cfg(target_os = "windows")]
fn publish(from: &Path, to: &Path) -> io::Result<()> {
    use std::os::windows::ffi::OsStrExt;
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn MoveFileExW(from: *const u16, to: *const u16, flags: u32) -> i32;
    }
    fn wide(path: &Path) -> io::Result<Vec<u16>> {
        let mut value: Vec<_> = path.as_os_str().encode_wide().collect();
        if value.contains(&0) {
            return Err(invalid("Invalid path"));
        }
        value.push(0);
        Ok(value)
    }
    let from = wide(from)?;
    let to = wide(to)?;
    // SAFETY: both buffers are NUL-terminated and live. Zero flags disallow
    // replacement and cross-volume copy/delete.
    if unsafe { MoveFileExW(from.as_ptr(), to.as_ptr(), 0) } == 0 {
        Err(Error::last_os_error())
    } else {
        Ok(())
    }
}

#[cfg(not(any(target_os = "linux", target_os = "macos", target_os = "windows")))]
fn publish(_: &Path, _: &Path) -> io::Result<()> {
    Err(ErrorKind::Unsupported.into())
}
