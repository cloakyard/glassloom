export const sources = [
  { path: "crates/gpui-liquidglass/src/lib.rs", file: "lib.rs", label: "Rust surface API" },
  { path: "crates/gpui-liquidglass/examples/surface.rs", file: "surface.rs", label: "Complete example application" },
  { path: "patches/gpui-0.2.2-metal-glass.patch", file: "metal.patch", label: "GPUI Metal renderer patch" },
  { path: "patches/gpui-0.2.2-glass-strength.patch", file: "strength.patch", label: "Continuous-strength renderer extension" },
  { path: "shaders/glass.wgsl", file: "glass.wgsl", label: "Portable WGSL material" },
  { path: "reference/SwiftUIGlass.swift", file: "SwiftUIGlass.swift", label: "SwiftUI reference" },
  { path: "reference/appkit.m", file: "appkit.m", label: "AppKit reference" },
  { path: "docs/research.md", file: "research.md", label: "Feasibility study and sources" },
  { path: "evidence/macos/conditions.json", file: "conditions.json", label: "Capture conditions" },
  { path: "evidence/linux/wgsl-results.txt", file: "linux-vulkan", label: "Linux software Vulkan measurements" },
  { path: "LICENSE", file: "LICENSE", label: "MIT license" },
  { path: "licenses/GPUI-APACHE-2.0.txt", file: "GPUI-APACHE-2.0", label: "Upstream GPUI license" },
];
