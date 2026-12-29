//! Replay Dispatch through the hidden Metal host and real AppKit peers.
mod control_replay;
#[path = "dispatch/scene.rs"]
mod scene;
fn main() {
    control_replay::replay(704., 512., scene::Dispatch::new, scene::Dispatch::snapshot);
}
