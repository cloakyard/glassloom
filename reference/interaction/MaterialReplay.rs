//! The live Metal chart follows the same keys and state as the guest examples.
mod control_replay;
#[allow(dead_code)]
#[path = "material/scene.rs"]
mod scene;

fn main() {
    control_replay::replay(
        640.,
        480.,
        |w, cx| {
            let mut view = scene::Chart::new(w, cx);
            view.dark = std::env::args().nth(1).as_deref() == Some("dark");
            view
        },
        scene::Chart::snapshot,
    );
}
