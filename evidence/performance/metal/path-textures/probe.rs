// The runner inserts GPUI's resize and texture preparation methods below.
#![allow(deprecated, unexpected_cfgs, unused_mut)]
use cocoa::foundation::NSSize;
use gpui::{DevicePixels, Path, ScaledPixels, Size, size};
use metal::{Device, MetalLayer, Texture, TextureDescriptorRef};
use objc::{msg_send, sel, sel_impl};
use std::cell::Cell;

#[derive(Default)]
struct Scene {
    #[allow(dead_code)] // Only the lazy renderer asks whether the scene has paths.
    paths: Vec<Path<ScaledPixels>>,
}

struct Pacing;
impl Pacing {
    fn invalidate(&self) {}
}

struct CountedDevice(Device, Cell<u32>);
impl CountedDevice {
    fn new_texture(&self, descriptor: &TextureDescriptorRef) -> Texture {
        let texture = self.0.new_texture(descriptor);
        self.1.set(self.1.get() + 1);
        texture
    }
}

struct MetalRenderer {
    layer: MetalLayer,
    device: CountedDevice,
    pacing: Pacing,
    path_intermediate_texture: Option<Texture>,
    path_intermediate_msaa_texture: Option<Texture>,
    path_sample_count: u32,
}

impl MetalRenderer {
    fn layer(&self) -> &metal::MetalLayerRef {
        &self.layer
    }
    // INSERT_METHODS
}

fn main() {
    let gpu = Device::system_default().expect("Metal device required");
    println!("{}", gpu.name());
    for (width, height) in [(1920, 1080), (3840, 2160)] {
        let layer = MetalLayer::new();
        layer.set_device(&gpu);
        let mut renderer = MetalRenderer {
            layer,
            device: CountedDevice(gpu.clone(), Cell::default()),
            pacing: Pacing,
            path_intermediate_texture: None,
            path_intermediate_msaa_texture: None,
            path_sample_count: PATH_SAMPLE_COUNT,
        };
        let full = size(DevicePixels(width), DevicePixels(height));
        let half = size(DevicePixels(width / 2), DevicePixels(height / 2));
        let empty = Scene::default();
        let paths = Scene {
            paths: vec![Path::new(Default::default()).scale(1.0)],
        };
        for (step, resize, viewport, scene) in [
            ("pathless", true, full, &empty),
            ("first-path", false, full, &paths),
            ("same-size", true, full, &paths),
            ("shrink", true, half, &empty),
            ("smaller-path", false, half, &paths),
        ] {
            if resize {
                renderer.update_drawable_size(viewport);
            }
            renderer.prepare_path_intermediate_textures(scene, viewport);
            let (w, h) = (viewport.width.0 as u64, viewport.height.0 as u64);
            let bytes = |texture: &Option<Texture>, samples| {
                texture.as_ref().map_or(0, |t| {
                    assert_eq!((t.width(), t.height(), t.sample_count()), (w, h, samples));
                    assert!(t.allocated_size() > 0);
                    t.allocated_size()
                })
            };
            let color = bytes(&renderer.path_intermediate_texture, 1);
            let msaa = bytes(&renderer.path_intermediate_msaa_texture, 4);
            let count = renderer.device.1.replace(0);
            println!("{width} {height} {step} {w} {h} {count} {color} {msaa}");
        }
    }
}
