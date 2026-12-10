# Glassloom

Liquid Glass surfaces and controls for native Rust applications built with GPUI. Choose Clear, Regular or Frosted, or set a strength between them. Import the compatible renderer through `glassloom::gpui`.

## Install

For the crates.io release, add the library to an existing Rust project.

```sh
cargo add glassloom@0.1
```

macOS uses Metal. Linux supports X11 and Wayland through wgpu and provides `glassloom::gpui_linux` for platform setup. Windows uses opaque surfaces by default. Enable the `windows-glass` feature for the D3D11 glass renderer.

The integration guide covers platform prerequisites, a runnable window, accessibility and preview installation. [Integration guide](https://glassloom.cloakyard.com/guide/) · [SwiftUI comparisons](https://glassloom.cloakyard.com/showcase/studies/) · [Source](https://github.com/cloakyard/glassloom)

Glassloom is MIT licensed. The modified GPUI renderer packages retain their Apache-2.0 licenses.
