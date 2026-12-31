//! Present the production glass pass to an HWND in the interactive session.
//! live_window.exe adapter|warp NEW_OUTPUT_DIRECTORY [--stress|--device-only|--fractional]
#[cfg(windows)]
#[path = "live_window/probe.rs"]
mod probe;

#[cfg(windows)]
fn main() -> anyhow::Result<()> {
    probe::main()
}

#[cfg(not(windows))]
fn main() {
    eprintln!("Run this probe from an interactive Windows desktop.");
    std::process::exit(2);
}
