---
title: Rust API reference
description: Find Glassloom’s public Rust types and generate searchable rustdoc for the version and features used by your app.
---

Glassloom exports its controls at the crate root. Import GPUI through `glassloom::gpui` so your application uses the same renderer types as its controls.

Browse the published type signatures, methods and trait implementations in the [Glassloom 0.1.0 API reference](https://docs.rs/glassloom/0.1.0/glassloom/). For a first control, see [`GlassSlider`](https://docs.rs/glassloom/0.1.0/glassloom/struct.GlassSlider.html).

For 0.2 signatures, [generate the reference locally](#browse-your-installed-version) in the starter directory. The [0.2 upgrade guide](/docs/try-glassloom-02/) covers renderer dependencies and custom HTTP clients. For the candidate, see [tables](/docs/build-a-table/), [adaptive toolbars](/docs/adapt-a-toolbar-to-available-width/) and [touch targets](/docs/size-controls-for-touch/). These examples use the development sources.

## Browse your installed version

From an app that already builds with Glassloom, generate the API reference with Cargo. Rustdoc opens in your browser with the signatures, trait implementations and documentation for that dependency.

```sh
cargo doc --package glassloom --no-deps --open
```

Run this from the app directory, such as `glassloom-02`. If you prefer to open the files yourself, omit `--open` and look for `doc/glassloom/index.html` under Cargo’s target directory.

On Windows, `windows-glass` is an app feature in the [0.2 starter](/docs/try-windows-d3d11/#enable-glass-in-the-02-starter). Cargo rejects that feature when you select the dependency with `--package glassloom`. To check that your starter forwards it to the library, run this from the app directory and look for `glassloom feature "windows-glass"`.

```sh
cargo tree --locked --features windows-glass -i glassloom -e features
```

## Find a type

For 0.2, look up `GlassProfiles`, `GlassAdaptiveToolbar` and `GlassTable` in the local reference. The table below links the common controls to their examples.

| Rust type | Integration example |
| --- | --- |
| `GlassSurface`, `GlassMaterial` | [Place glass behind content](/docs/put-glass-behind-content/) |
| `GlassButton`, `GlassLabel` | [Button actions](/docs/add-a-glass-button/) and [labels](/docs/add-links-and-labels/) |
| `GlassSlider`, `GlassSwitch`, `GlassCheckbox` | [Sliders](/docs/add-a-glass-slider/), [switches](/docs/add-a-glass-switch/) and [checkboxes](/docs/add-a-checkbox/) |
| `GlassTextField`, `GlassSecureField` | [Single-line editing](/docs/edit-single-line-fields/) |
| `GlassNavigationStack`, `GlassTabView` | [Navigation and tabs](/docs/navigate-between-views/) |

The [public exports](https://github.com/cloakyard/glassloom/blob/main/crates/glassloom/src/lib.rs) and [0.1 compatibility policy](/docs/api-compatibility/) describe the API available to consumers.
