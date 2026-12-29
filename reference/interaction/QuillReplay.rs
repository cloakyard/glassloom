//! Capture opted-in synthetic document state after real input and rendering.
mod control_replay;
#[allow(dead_code)]
#[path = "quill/scene.rs"]
mod scene;

fn main() {
    control_replay::replay(640., 488., scene::Quill::new, |_| {
        println!("quill observed");
        serde_json::Value::Null
    });
}
