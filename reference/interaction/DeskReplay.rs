//! Open the same Field Notes layout in a new process on each launch.
mod control_replay;
#[allow(dead_code)]
#[path = "notebook/scene.rs"]
mod scene;

fn main() {
    let width = std::env::args().nth(3).unwrap().parse().unwrap();
    control_replay::replay(
        width,
        530.,
        |w, cx| {
            scene::install(cx);
            scene::Notebook::new(w, cx)
        },
        |_| {
            println!("desk observed");
            serde_json::Value::Null
        },
    );
}
