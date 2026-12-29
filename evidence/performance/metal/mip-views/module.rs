mod NAME {
    use super::*;

    // ENTRY

    struct Renderer {
        device: metal::Device,
        glass_backdrops: Vec<GlassBackdrop>,
    }

    impl Renderer {
        // METHOD
    }

    thread_local! {
        static POOL: RefCell<Option<Renderer>> = const { RefCell::new(None) };
    }
    pub fn take(
        src: &metal::TextureRef,
        commands: &metal::CommandBufferRef,
        viewport: [u32; 2],
        pass: &glass_region::Pass,
    ) -> *mut c_void {
        POOL.with_borrow_mut(|pool| {
            let renderer = pool.get_or_insert_with(|| Renderer {
                device: src.device().to_owned(),
                glass_backdrops: Vec::new(),
            });
            renderer
                .snapshot_backdrop(src, commands, viewport, pass)
                .0
                .as_ptr()
                .cast()
        })
    }
}
