# Which controls should Glassloom keep?

Start with surfaces, buttons, switches, sliders and pickers. They recur across the shipped examples and share gesture handling, glass layers and motion. Navigation, search, text input and lists belong in the same interaction checks. Use a focused example for each specialized workflow, such as editing a large table.

## What changed in 0.3

- Removed three obsolete reference listings from the catalog. Navigation uses stacks and split views. Menus use Menu and the contextMenu modifier. The three old names never had separate implementations or counted toward the 134 verification targets.
- Moved the sound and notification form to the [Preferences example](../../../site/src/preferences.mjs). Its keyboard shortcuts and field names belong to that form. Applications can compose a picker, switch and slider with their own form model.
- Removed both Library controllers from the default Web import. The standalone package still supplies them as opt-in [list](../../../ports/web/library.mjs) and [settings](../../../ports/web/library-settings.mjs) modules.
- Replaced custom toggle and choice handling in [Glass in motion](../../../site/src/pages/showcase/interaction.astro), [Shapes](../../../site/src/pages/showcase/shapes.astro) and [Postcard](../../../site/src/pages/showcase/postcard.astro) with the shared switch and picker. Postcard draws the picker on the same live surface.

## What the inventory measures

The [desktop inventory](desktop.md) traces starter projects and illustrative apps separately from studies, integration tests and internal references. Its 134 catalog rows map to 104 Rust types in 46 modules. The narrower sample misses 40 roles that appear elsewhere in examples. Notebook's View menu assembles the sidebar, inspector and toolbar command groups. Paths exercises relative and concentric geometry. Those roles share two types.

The [Web inventory](web.json) counts direct named imports in application files. Of 90 exports, 24 occur in multiple files, 58 in one and eight have no direct match. The most frequent are mountSurface (29), mountTouchSlider (20) and shapeLayer (19). Static imports can be unused. A single import can serve many pages. React wrappers, dynamic calls, local re-exports and use inside Glassloom can hide dependencies. Neither inventory measures external app usage.

| Web exports absent from direct app imports | Reason to keep |
| --- | --- |
| arrangementFrames, editorDefaults | Pane layout and editor, slider and refresh policies use these internally. |
| createGlassRenderer, lensParameters | Low-level rendering and material packing underlie the surface and GPU checks. |
| mountLazyCollection | Tables and virtual pickers use the same scrolling engine. |
| loadIntrinsicGrid, mountDisclosure, mountStepper | Content-sized forms, expandable sections and numeric input have independent interaction checks and integration instructions. |

The [independent app review](independent-apps.md) found direct matches for 94 of 134 roles across four public SwiftUI projects. In particular, 32 of the 40 roles absent from the starter and app sample appeared in independent code.

## Cost of the Web entry

On December 29, 2026 we traced the files loaded during a clean ES module import on Node 26.15.1. The first two builds differ only in packaging of the three app controllers. The last row uses [direct imports](../../../ports/web/README.md#load-only-the-controls-a-page-uses) from the same trimmed build.

| Import | Eager modules | Raw JavaScript bytes |
| --- | ---: | ---: |
| Full entry before removal, glassloom-b37bfd0c5483216a | 60 | 912,836 |
| Full entry after removal, glassloom-071387ad40bd2ea2 | 57 | 889,216 |
| Surface, shader loader, button, slider, switch and picker | 19 | 383,129 |

The default entry now loads 23,620 fewer bytes of JavaScript. Direct imports avoid another 506,087 bytes for the illustrated form. These measurements exclude compression, CSS, shaders, lazy loading, bundler optimizations and runtime timing.

## Repeat

Run from the repository root with the site dependencies installed.

```sh
python3 scripts/audit-control-usage.py
node site/scripts/audit-control-usage.mjs
```

Inspect the listed files before changing scope. Pass `--write` to refresh either inventory after review. The release workflow also checks the actual extracted entry for app-specific exports and eager imports.
