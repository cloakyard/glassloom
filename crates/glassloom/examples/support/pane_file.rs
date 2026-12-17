//! Example-owned preferences. The UI reports logical sizes and stays usable
//! without a filesystem. The host chooses a private directory and schema.
use async_channel::Sender;
use glassloom::gpui::App;
use serde::{Serialize, de::DeserializeOwned};
use std::{
    fs,
    io::{self, Read, Write},
    path::{Path, PathBuf},
};

pub trait Layout: Serialize + DeserializeOwned + Send + 'static {
    const DIRECTORY: &'static str;
    const FILE: &'static str;
    fn valid(&self) -> bool;
}

fn read(path: &Path) -> io::Result<Option<Vec<u8>>> {
    match fs::symlink_metadata(path) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(e),
        Ok(meta) if !meta.is_file() => return Err(io::Error::other("Expected a regular file")),
        Ok(_) => {}
    }
    let mut data = Vec::new();
    fs::File::open(path)?.take(4097).read_to_end(&mut data)?;
    if data.len() > 4096 {
        return Err(io::Error::other("Layout exceeds 4096 bytes"));
    }
    Ok(Some(data))
}

pub struct File {
    path: PathBuf,
    last: Option<Vec<u8>>,
}

impl File {
    pub fn load<T: Layout>(dir: &Path) -> io::Result<(Self, Option<T>)> {
        let path = dir.join(T::FILE);
        let last = read(&path)?;
        let layout = last
            .as_deref()
            .map(serde_json::from_slice::<T>)
            .transpose()?;
        if layout.as_ref().is_some_and(|value| !value.valid()) {
            return Err(io::Error::other("Unsupported layout or invalid size"));
        }
        Ok((Self { path, last }, layout))
    }

    pub fn replace<T: Layout>(&mut self, layout: &T) -> io::Result<()> {
        if !layout.valid() {
            return Err(io::Error::other("Invalid pane size"));
        }
        let bytes = serde_json::to_vec(layout)?;
        if self.last.as_ref() == Some(&bytes) {
            return Ok(());
        }
        let mut staged = tempfile::NamedTempFile::new_in(self.path.parent().unwrap())?;
        staged.write_all(&bytes)?;
        staged.as_file().sync_all()?;
        // One writer per profile. Also protect edits already visible from
        // another instance or a newer app while this window was open.
        if read(&self.path)? != self.last {
            return Err(io::Error::other("Layout changed on disk"));
        }
        staged.persist(&self.path)?;
        self.last = Some(bytes);
        Ok(())
    }
}

pub struct Store<T>(Option<Sender<T>>);

impl<T: Layout> Store<T> {
    pub fn open(cx: &App) -> (Self, Option<T>) {
        let Some(dir) = std::env::var_os(T::DIRECTORY).filter(|d| !d.is_empty()) else {
            return (Self(None), None);
        };
        let (mut file, initial) = match File::load::<T>(Path::new(&dir)) {
            Ok(saved) => saved,
            Err(e) => {
                eprintln!("{} using session sizes only: {e}", T::FILE);
                return (Self(None), None);
            }
        };
        // Each message contains the entire layout. Keep at most one newer
        // snapshot while the previous write is in flight, then drain at quit.
        let (tx, rx) = async_channel::bounded::<T>(1);
        let mut writer = Some(cx.background_executor().spawn(async move {
            while let Ok(value) = rx.recv().await {
                if let Err(e) = file.replace(&value) {
                    eprintln!("Could not save {}: {e}", T::FILE);
                }
            }
        }));
        let store = Self(Some(tx.clone()));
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
        (store, initial)
    }

    pub fn save(&self, value: T) {
        if let Some(writer) = &self.0 {
            let _ = writer.force_send(value);
        }
    }
}
