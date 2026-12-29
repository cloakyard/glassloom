//! Drive the public inspector and its real divider without switching foreground windows.
mod control_replay;
#[path = "scroll_bars/scene.rs"]
mod scene;
fn main() {
    control_replay::replay(720., 400., scene::Samples::study, scene::Samples::snapshot);
}
