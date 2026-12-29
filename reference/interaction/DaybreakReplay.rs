//! Hidden Metal playback for the public Daybreak scene.
mod control_replay;
#[path = "daybreak/scene.rs"]
mod scene;

fn main() {
    control_replay::replay(704., 484., scene::Daybreak::new, |_| {
        // Delimit render traces. Read the last complete mounted frame even
        // when an invalidation didn't require a new render.
        println!("daybreak observed");
        serde_json::Value::Null
    });
}
