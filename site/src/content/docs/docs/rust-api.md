---
title: Rust API reference
description: Find Glassloom’s public Rust types and generate searchable rustdoc for the version and features used by your app.
---

Import controls from `glassloom` and renderer types from `glassloom::gpui`. Browse [Glassloom 0.2.0 on docs.rs](https://docs.rs/glassloom/0.2.0/glassloom/) or go straight to [GlassSurface](https://docs.rs/glassloom/0.2.0/glassloom/struct.GlassSurface.html) and [GlassSlider](https://docs.rs/glassloom/0.2.0/glassloom/struct.GlassSlider.html).

## Browse your installed version

Run this in the app directory, such as `glassloom-02`.

```sh
cargo doc --package glassloom --no-deps --open
```

Open **Start with a surface**. Follow `GlassSurface::at_strength` to change the finish or `GlassSurface::with_adaptive_foreground` to choose a label color. To open the files yourself, omit `--open` and look for `doc/glassloom/index.html` under Cargo’s target directory.

On Windows, `windows-glass` is an app feature in the [0.2 starter](/docs/try-windows-d3d11/#enable-glass-in-the-02-starter). Cargo rejects that feature when you select the dependency with `--package glassloom`. To check that your starter forwards it to the library, run this from the app directory and look for `glassloom feature "windows-glass"`.

```sh
cargo tree --locked --features windows-glass -i glassloom -e features
```

## Find a type

| Rust type | Integration example |
| --- | --- |
| `GlassAdaptiveToolbar` | [Move actions into overflow](/docs/adapt-a-toolbar-to-available-width/) |
| `GlassTable` | [Select and sort rows](/docs/build-a-table/) |
| `GlassSurface`, `GlassMaterial`, `GlassProfiles` | [Place glass behind content](/docs/put-glass-behind-content/) |
| `GlassButton`, `GlassLabel` | [Button actions](/docs/add-a-glass-button/) and [labels](/docs/add-links-and-labels/) |
| `GlassSlider`, `GlassSwitch`, `GlassCheckbox` | [Sliders](/docs/add-a-glass-slider/), [switches](/docs/add-a-glass-switch/) and [checkboxes](/docs/add-a-checkbox/) |
| `GlassTextField`, `GlassSecureField` | [Single-line editing](/docs/edit-single-line-fields/) |
| `GlassNavigationStack`, `GlassTabView` | [Navigation and tabs](/docs/navigate-between-views/) |

[Public exports](https://github.com/cloakyard/glassloom/blob/v0.2.0/crates/glassloom/src/lib.rs) · [Compatibility](/docs/api-compatibility/) · [Upgrade to 0.2](/docs/try-glassloom-02/#upgrade-to-02)
