//! Replay the public palette with real GPUI controls in a hidden Mac window.
mod control_replay;
mod scene {
    include!("palette/scene.rs");

    impl Palette {
        pub fn report(&self) -> serde_json::Value {
            let bytes = |v: Rgba| [v.r, v.g, v.b, v.a].map(|x| (x * 255.).round() as u8);
            serde_json::json!({"preview":bytes(self.preview),"selection":bytes(self.tint.color()),
                "commits":self.commits, "resets":self.resets, "presented":self.tint.is_presented(),
                "details":self.details.is_presented(), "rgbOnly":self.rgb_only})
        }
    }
}

fn main() {
    control_replay::replay(
        760.,
        540.,
        |w, cx| {
            let mut scene = scene::Palette::new(w, cx);
            // Enable the same F5 host replacement as the interactive study.
            scene.record = Some(|_| {});
            scene
        },
        scene::Palette::report,
    );
}
