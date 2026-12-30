#![windows_subsystem = "windows"]
use std::{fs, path::PathBuf};
use windows::{
    ApplicationModel::{
        Activation::ShareTargetActivatedEventArgs,
        AppInstance,
        DataTransfer::{ShareTarget::ShareOperation, StandardDataFormats},
    },
    Storage::ApplicationData,
    Win32::System::WinRT::{RO_INIT_MULTITHREADED, RoInitialize},
    core::Interface,
};

const LINK: &str = "https://example.org/trails?bay=west&stop=jetty#sunset";
const TEXT: &str = "Meet at the jetty at 7 • bring tea & a map.";

fn receive(op: &ShareOperation) -> Result<String, Box<dyn std::error::Error>> {
    op.ReportStarted()?;
    let data = op.Data()?;
    let text = data.GetTextAsync()?.join()?.to_string_lossy();
    let link = if data.Contains(&StandardDataFormats::WebLink()?)? {
        data.GetWebLinkAsync()?.join()?.RawUri()?.to_string_lossy()
    } else {
        String::new()
    };
    if !matches!((text.as_str(), link.as_str()), (LINK, LINK) | (TEXT, "")) {
        return Err("Unexpected Postcard formats or payload".into());
    }
    op.ReportDataRetrieved()?;
    Ok(format!("{text}\n{link}\n"))
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    unsafe { RoInitialize(RO_INIT_MULTITHREADED)? };
    let folder = PathBuf::from(
        ApplicationData::Current()?
            .LocalFolder()?
            .Path()?
            .to_string_lossy(),
    );
    let outcome = folder.join("receipt.txt");
    let result = (|| -> Result<(), Box<dyn std::error::Error>> {
        let activation =
            AppInstance::GetActivatedEventArgs()?.cast::<ShareTargetActivatedEventArgs>()?;
        let op = activation.ShareOperation()?;
        match receive(&op) {
            Ok(value) => {
                fs::write(&outcome, value)?;
                op.ReportCompleted()?;
                fs::write(folder.join("completed.txt"), "reported")?;
            }
            Err(err) => {
                op.ReportError(&"Expected only the Postcard test payload.".into())?;
                return Err(err);
            }
        }
        Ok(())
    })();
    if let Err(err) = &result {
        fs::write(folder.join("failure.txt"), err.to_string())?;
    }
    result
}
