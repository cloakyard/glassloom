---
title: Rust API reference
description: Find Glassloom’s public Rust types and generate searchable rustdoc for the version and features used by your app.
---

Glassloom exports its controls at the crate root. Import GPUI through `glassloom::gpui` so your application uses the same renderer types as its controls.

## Browse your installed version

From an app that already builds with Glassloom, generate the API reference with Cargo. Rustdoc opens in your browser with the signatures, trait implementations and documentation for that dependency.

```sh
cargo doc --package glassloom --no-deps --open
```

[Add the crate to your app after publication](/docs/start-a-standalone-app/) or check the [Cargo release status](/docs/install-from-cratesio/).

## Find a type

| Rust type | Integration example |
| --- | --- |
| `GlassSurface`, `GlassMaterial` | [Place glass behind content](/docs/put-glass-behind-content/) |
| `GlassButton`, `GlassLabel` | [Button actions](/docs/add-a-glass-button/) and [labels](/docs/add-links-and-labels/) |
| `GlassSlider`, `GlassSwitch`, `GlassCheckbox` | [Sliders](/docs/add-a-glass-slider/), [switches](/docs/add-a-glass-switch/) and [checkboxes](/docs/add-a-checkbox/) |
| `GlassTextField`, `GlassSecureField` | [Single-line editing](/docs/edit-single-line-fields/) |
| `GlassNavigationStack`, `GlassTabView` | [Navigation and tabs](/docs/navigate-between-views/) |

The [public exports](https://github.com/cloakyard/glassloom/blob/main/crates/glassloom/src/lib.rs) and [0.1 compatibility policy](/docs/api-compatibility/) describe the API available to consumers.
