---
title: Glassloom documentation
description: Run the Glassloom 0.2 candidate on macOS, Windows or Linux, build the Web preview and choose a glass material.
---

[Try Glassloom 0.2](/docs/try-glassloom-02/) in a standalone Rust app. The candidate adds touch handling, adaptive toolbars, editable tables and shared material profiles. The guide covers setup and migration from 0.1. For the published 0.1.0 package, follow [Install from crates.io](/docs/install-from-cratesio/).

[Watch the music player](/#film) move from Clear to Frosted, [try merging two lenses](/#motion), [compare the glass with SwiftUI](/#compare) or [explore measured GPU times](/#performance).

## Choose a platform

| Platform | First run | What to check |
| --- | --- | --- |
| [macOS](/docs/prepare-the-macos-metal-preview/) | Check Xcode and the SDK, then [start the slider](/docs/try-glassloom-02/#get-the-source). | Metal renders the backdrop as you change glass strength. |
| [Windows](/docs/try-windows-d3d11/) | Use MSVC and [install from Git Bash](/docs/try-glassloom-02/#get-the-source). | Compare the opaque default with opt-in D3D11 glass. |
| [Linux](/docs/use-the-linux-wgpu-port/#linux-build-packages) | Check Vulkan and [run the starter](/docs/try-glassloom-02/#get-the-source) under X11 or Wayland. | The slider moves in steps of five using the arrow keys. |
| [Web](/docs/run-the-web-preview/) | Build the standalone Volume page with Node.js 24. | Check the renderer status and try the [browser demo](/showcase/web/). |

For a current app, [test the local 0.2 dependency](/docs/try-glassloom-02/#try-02-in-an-existing-app) or [add the published crate](/docs/install-into-an-existing-app/). The [platform support table](/docs/platform-support/) distinguishes recorded comparisons from work that still needs hardware.

## Build a Rust app

1. [Run your first app](/docs/start-a-standalone-app/) with the published 0.1.0 crate or use the [0.2 starter](/docs/try-glassloom-02/).
2. [Place a glass surface](/docs/put-glass-behind-content/) between the backdrop and the foreground content.
3. [Add a slider](/docs/add-a-glass-slider/) and [connect the appearance setting](/docs/give-users-an-appearance-setting/) to switch between Clear, Regular and Frosted.

Use the [Rust API reference](/docs/rust-api/) to find a type or generate rustdoc for your build.

## Build an interface

- [Buttons](/docs/add-a-glass-button/), [switches](/docs/add-a-glass-switch/) and [text fields](/docs/edit-single-line-fields/) handle actions and editing.
- [Stacks](/docs/lay-out-a-glass-panel/), [sidebars](/docs/build-a-sidebar/) and [navigation](/docs/navigate-between-views/) organize a window.
- [Settings forms](/docs/build-a-settings-form/) and [confirmation sheets](/docs/present-a-confirmation-sheet/) combine controls into complete workflows.

## Follow the release

Read the [0.1 API compatibility policy](/docs/api-compatibility/) and [Cargo installation guide](/docs/install-from-cratesio/). The [roadmap](/roadmap/#after-01) lists the platform and component checks for 0.2 and beyond. The [Web prototype](/showcase/web/) runs separately from the Rust library. The [component inventory](/components/) and [SwiftUI studies](/showcase/studies/) show what has already been measured.
