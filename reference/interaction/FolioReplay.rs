//! Dispatch the same picker, rename, edit and paste sequence on hidden Metal.
mod control_replay;
#[allow(dead_code)]
#[path = "folio/scene.rs"]
mod scene;

fn main() {
    control_replay::replay(696., 430., scene::Folio::study, |_| {
        println!("folio observed");
        serde_json::Value::Null
    });
}
