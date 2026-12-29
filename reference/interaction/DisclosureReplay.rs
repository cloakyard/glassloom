mod control_replay;
#[allow(dead_code)]
#[path = "table/scene.rs"]
mod scene;
use std::ffi::{CStr, c_char};

unsafe extern "C" {
    fn glassloom_read_table() -> *const c_char;
}

fn main() {
    control_replay::replay(
        560.,
        328.,
        |_, _| scene::Library::nested(),
        |s| {
            let mut state = s.snapshot();
            state["outline"] = unsafe {
                serde_json::from_slice(CStr::from_ptr(glassloom_read_table()).to_bytes()).unwrap()
            };
            state
        },
    );
}
