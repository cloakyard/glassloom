//! Drive the same calendar, title menu and help overlay as the public Almanac.
mod control_replay;
#[path = "almanac/scene.rs"]
mod scene;
fn main() {
    control_replay::replay(688., 484., scene::Almanac::new, scene::Almanac::snapshot);
}
