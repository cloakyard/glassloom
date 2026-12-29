//! Reuse the Atlas destinations and tab accessory for hidden Metal studies.
mod control_replay;
#[allow(dead_code)]
#[path = "atlas/scene.rs"]
mod scene;

fn main() {
    control_replay::replay(704., 512., scene::Atlas::new, scene::Atlas::snapshot);
}
