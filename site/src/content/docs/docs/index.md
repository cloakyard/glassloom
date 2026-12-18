---
title: Glassloom documentation
description: Build a native Rust app with Glassloom, choose a glass material and integrate controls on macOS, Windows and Linux.
---

Glassloom brings Liquid Glass surfaces and controls to native Rust apps built with GPUI. Add the developer preview to your app with `cargo add glassloom@0.1.0`. [Glassloom 0.1.0 on crates.io](https://crates.io/crates/glassloom/0.1.0)

The [0.2 candidate](https://github.com/cloakyard/glassloom/blob/dev/release/0.2.0/README.md) adds touch handling, adaptive toolbars and table editing. Use the development checkout to try those examples. [Watch the controls in motion](/showcase/preview/), [explore measured GPU times](/showcase/preview/#performance) or [compare the glass with SwiftUI](/#compare).

## Start here

1. [Run your first app](/docs/start-a-standalone-app/) on macOS, Linux or Windows. On Windows you can [enable D3D11 glass](/docs/try-windows-d3d11/).
2. [Place a glass surface](/docs/put-glass-behind-content/) between the backdrop and the foreground content.
3. [Add a slider](/docs/add-a-glass-slider/) and [connect the appearance setting](/docs/give-users-an-appearance-setting/) to switch between Clear, Regular and Frosted.

For an existing app, follow the [dependency guide](/docs/install-into-an-existing-app/). Use the [Rust API reference](/docs/rust-api/) to find a type or open rustdoc for your installed version. The [platform support table](/docs/platform-support/) lists the graphics, input and accessibility checks for each desktop.

## Build an interface

- [Buttons](/docs/add-a-glass-button/), [switches](/docs/add-a-glass-switch/) and [text fields](/docs/edit-single-line-fields/) handle actions and editing.
- [Stacks](/docs/lay-out-a-glass-panel/), [sidebars](/docs/build-a-sidebar/) and [navigation](/docs/navigate-between-views/) organize a window.
- [Settings forms](/docs/build-a-settings-form/) and [confirmation sheets](/docs/present-a-confirmation-sheet/) combine controls into complete workflows.

## Follow the release

Read the [0.1 API compatibility policy](/docs/api-compatibility/) and [Cargo installation guide](/docs/install-from-cratesio/). The [roadmap](/roadmap/#after-01) lists the platform and component checks for 0.2 and beyond. The [Web prototype](/showcase/web/) runs separately from the Rust library. The [component inventory](/components/) and [SwiftUI studies](/showcase/studies/) show what has already been measured.
