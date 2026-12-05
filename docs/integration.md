## Prepare the renderer

Use an up-to-date stable Rust toolchain with Cargo. The verified macOS build used Rust 1.100.1 and Xcode 27.2. Use the default GPUI Metal backend to see refraction. Building the SwiftUI comparison also requires an Xcode SDK for macOS 26 or newer and a Mac running macOS 26 or newer to capture it.

From the root of your `gpui-liquidglass` checkout, run the following commands.

```sh
./scripts/prepare
cargo run --locked -p gpui-liquidglass --example surface
```

The first command downloads GPUI 0.2.2, checks its SHA-256 and applies the checked-in renderer patch. The example opens a Rust window with a refracted stripe beneath a labeled capsule. The surface crate has no Swift compiler or screen-capture dependency. Use the probe binary when you want the Apple reference views.

## Add the crate to an app

Assume `my-app/` and `gpui-liquidglass/` are sibling directories. Prepare the glass checkout first, then add this entry to your app’s `Cargo.toml`.

```toml
[dependencies]
gpui-liquidglass = { path = "../gpui-liquidglass/crates/gpui-liquidglass" }
```

Import GPUI through `gpui_liquidglass::gpui`. An existing application that imports GPUI directly must point its direct dependency to the same `../gpui-liquidglass/.deps/gpui` path. For transitive crates that depend on GPUI 0.2.2 from crates.io, add `[patch.crates-io]` with `gpui = { path = "../gpui-liquidglass/.deps/gpui" }` at the consuming workspace root. Git dependencies on another GPUI revision need to be aligned separately. Check `cargo tree -d` for duplicate GPUI sources if element types fail to match. Distribution is currently by local checkout.

## Put glass behind content

Add the surface as the first child of a sized, positioned container. Paint something with visible detail behind the container. Later children stay sharp and receive input according to the host control’s normal GPUI behavior.

```rust
use gpui_liquidglass::{
    gpui::{div, prelude::*, px, rgb},
    GlassMaterial, GlassSurface,
};

fn capsule(reduce_transparency: bool) -> impl IntoElement {
    div()
        .relative()
        .w(px(220.))
        .h(px(76.))
        .flex()
        .items_center()
        .justify_center()
        .child(GlassSurface::new(GlassMaterial::Clear, px(38.))
            .opaque(reduce_transparency))
        .child(div().text_color(rgb(0x121820)).child("Soundings"))
}
```

Use `GlassMaterial::Regular` for a frosted surface. Radius and bounds are in logical pixels. The crate clamps the radius to half the short side. `opaque(true)` draws a solid light surface. The host supplies its reduced-transparency preference and a suitable foreground color. The same solid surface is the default fallback on renderers without the backdrop operation. This primitive supplies the material only. Give interactive hosts their normal keyboard, focus, action and accessibility behavior. A complete application lives in `crates/gpui-liquidglass/examples/surface.rs`.

## Compare a change against SwiftUI

In a graphical macOS session, run the probe and select **GPUI glass**, **SwiftUI**, or **AppKit**. **Shift contours** moves the same background under each surface. **Zero bend** provides the displacement control.

```sh
cargo run --locked -p gpui-glass-probe
```

Install the measurement dependencies into a virtual environment and rerun the fixture. Grant the test binary window capture access if macOS prompts. The images are saved locally in a new directory under `target/`.

```sh
python3 -m venv target/glass-python
target/glass-python/bin/python -m pip install 'Pillow>=10.1' numpy 'wgpu==0.33.0'
PYTHON=target/glass-python/bin/python ./scripts/compare-native
target/glass-python/bin/python scripts/check_wgsl.py
```

Keep the fixture window visible during capture. If the verifier reports identical Backdrop and GPUI frames, run the comparison again when the window can redraw. Out-of-configuration captures report informational scores.

Review the unchanged foreground, the bent line, material error and the separate rim error for Clear and Regular. The numeric regression limits apply to the documented key-window Aqua configuration. The offscreen test uses that recorded configuration. To test a backend port, capture the same scene from a real GPUI window on the target OS.
