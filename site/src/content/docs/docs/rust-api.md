---
title: Rust API reference
description: Find Glassloom’s public Rust types and generate searchable rustdoc for the version and features used by your app.
---

Import controls from `glassloom` and renderer types from `glassloom::gpui`. Browse [the published API on docs.rs](https://docs.rs/glassloom/latest/glassloom/) or go straight to [GlassSurface](https://docs.rs/glassloom/latest/glassloom/struct.GlassSurface.html) and [GlassSlider](https://docs.rs/glassloom/latest/glassloom/struct.GlassSlider.html).

For the [0.3 development build](/docs/try-glassloom-03/), generate rustdoc in the installed app. Run `cargo tree -p glassloom --depth 0` to confirm that Cargo uses the path to your local snapshot.

## Browse your installed version

Run this in the app directory.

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

## New in 0.3 development

- [Choose black or white label text](/docs/put-glass-behind-content/#choose-label-contrast-on-desktop) with `GlassSurface::with_foreground_over` and a known background color.
- [Set a prompt color and focus ring](/docs/edit-single-line-fields/#style-a-field-inside-a-card) on `GlassTextField`, `GlassSecureField`, `GlassTextEditor` and `GlassSearch`.
- [Share a spring between toolbar pairs](/docs/group-two-toolbar-buttons/#animate-the-gap) with `GlassPairSpring` and `GlassPairMotion::with_spring`.

[Public exports](https://docs.rs/crate/glassloom/latest/source/src/lib.rs) · [Compatibility](/docs/api-compatibility/) · [Upgrade to 0.2](/docs/try-glassloom-02/#upgrade-to-02)
