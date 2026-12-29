# Desktop control usage in Glassloom

The 134 catalog rows with a Rust mapping name **105 types in 46 top-level implementation modules**. These numbers describe different things. One type can support several roles, and a role can involve several types.

In 14 installable starters and 11 illustrative app examples, **31 rows recur, 63 appear once and 40 have no match**. All 40 appear in other examples, including 22 in just one example each.

This is a source inventory of this repository. It measures neither external demand nor runtime cost. The chosen examples deliberately demonstrate features, and several starters focus on one control. Counts overlap across roles.

## Where reuse shows up

Each cell counts distinct consumers with at least one match. The last column excludes the defining module of each matched symbol.

| Catalog role | Starters | Apps | Other examples | Integration tests | Other Rust modules |
|---|---:|---:|---:|---:|---:|
| Button | 9 | 10 | 10 | 3 | 11 |
| Toggle | 6 | 5 | 10 | 1 | 1 |
| Window | 2 | 8 | 1 | 1 | 2 |
| glassEffect | 7 | 2 | 14 | 3 | 18 |
| Slider | 6 | 3 | 5 | 3 | 1 |
| Picker | 6 | 1 | 3 | 1 | 0 |
| TextField | 3 | 3 | 6 | 2 | 2 |
| Table | 0 | 0 | 2 | 1 | 0 |

### Five roles across two shared workflows

- [Notebook](../../../crates/glassloom/examples/notebook/scene.rs) builds its View menu with `GlassCommandMenu::view()`. The audit follows that [factory](../../../crates/glassloom/src/commands.rs) to the shared sidebar group and the inspector and toolbar actions in the menu. Notebook handles all three toggles and toolbar customization. The three rows share one app workflow.
- [Paths](../../../crates/glassloom/examples/paths/scene.rs) exercises `shape.relative(...)`, `shape.concentric(...)` and nested corners. Both [GlassContainerShape methods](../../../crates/glassloom/src/drawing.rs) adjust the radius by the inset. One draws circular corners and the other requests continuous corners. Both are restricted to the Paths study among the examples sampled.

These five roles add no dedicated Cargo dependencies or features. Their marginal build time and binary size remain unmeasured.

## Suggested scope

- Protect shared glass, button, toggle, slider, picker and text input behavior first. Keep host window integration available to app authors. Surface and button changes deserve regression checks in dependent controls.
- Present related roles together. ToolbarItem and toolbar share GlassToolbar and the same six app or starter matches. Group the six GlassShape variants as options, and describe lazy rows and grids under GlassScrollView. Avoid counting each as an independent implementation.
- Keep command groups in the Notebook workflow. Defer separate starting guides for low-reuse variants such as concentric corners, radial and angular gradients, and horizontal and vertical split views. Each pair already has a focused example. Keep table and editor workflows discoverable as recipes. App-specific actions are composed in the host. The audit pairs clipboard availability with the clipboard type, document creation with the NewDraft action and device capture with the Lightbox command group.

## Reproduce and inspect

Run `python3 scripts/audit-control-usage.py` at the repository root. After reviewing source changes, pass `--write` to regenerate [desktop.json](desktop.json) and update the summary here. The JSON lists every consumer, mapping, signal and match. The script checks the JSON only.

- The starter file lists come from [scripts/install](../../../scripts/install). The curated app examples are almanac, atlas, daybreak, dispatch, folio, notebook, palette, postcard, quill, studio and waypoints. Each nonstarter includes its entry point and same-name directory. The other 37 examples include dedicated studies, probes and small workflows.
- Tests cover 10 top-level Rust integration test files under `crates/glassloom/tests`, including API fixtures. Module references cover 69 top-level groups under `crates/glassloom/src`, grouping sibling files and directories. The scanner skips tests.rs, tests directories and conventional top-level test modules. It omits other crates, external consumers and runtime verification.
- The lexical scan drops comments, literals and imports and handles simple type aliases in imports. It counts 103 rows by symbol and 31 by proxy. Button requires `GlassButton::new` to avoid keyboard helpers. Proxies include the View menu factory and method calls paired with an owner type anywhere in one consumer. Outline and disclosure share an array-based children pattern. Lazy grid uses lanes and lazy stack uses items, so a consumer may match both. Shared types, inferred receivers, unqualified variants, macros, conditional code and shared files outside the sampled directories can cause overcounts or omissions.
- SettingsLink uses the [Library starter](../../../crates/glassloom/examples/library/scene.rs) as its example. The audit looks for a `GlassButton::new` callback that calls `.show_settings()` and requires a `GlassSettingsWindow` in the same consumer. The [settings presenter](../../../crates/glassloom/examples/library/settings.rs) can live in a separate file. An unrelated settings shortcut or an ordinary button alone cannot match. This conservative proxy can miss handlers with other names, indirect callbacks and computed labels.

Source inspection on macOS 27.3.1 (26C91). No visual or input comparison was performed.
