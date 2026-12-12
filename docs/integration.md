## Install from crates.io

Add the 0.1.0 developer preview to your Rust app from crates.io. Run this command in the directory containing your app’s `Cargo.toml`.

```sh
cargo add glassloom@0.1.0
```

Cargo selects the matching GPUI renderer for macOS, Linux or Windows. Import controls and GPUI through `glassloom::{GlassSlider, gpui}`. For platform setup and a complete example, follow [Start a standalone app](#start-a-standalone-app). See the [published version](https://crates.io/crates/glassloom/0.1.0) and its [platform verification](roadmap.md#cratesio-release).

Zed maintains GPUI in its standalone repository. Glassloom 0.1 exposes the compatible patched GPUI through `glassloom::gpui`. Use this re-export for window, layout and event types in a Glassloom app. [GPUI upstream](https://github.com/zed-industries/gpui)

### Rehearse a registry install

Release maintainers can reproduce the tests in the [0.1.0 release notes](../release/0.1.0/README.md). The [packaged consumer checks](../release/0.1.0/verification.md) cover macOS Metal, Linux software Vulkan and Windows MSVC on the Microsoft Basic Render Driver.

## Start a standalone app

Create a binary project with Rust and Cargo. The example opens a window with a slider that moves the material from Clear through Regular to Frosted.

```sh
cargo new my-glassloom-app
cd my-glassloom-app
cargo add glassloom@0.1.0
```

Save the [standalone slider](../release/0.1.0/slider.rs) as `src/main.rs`, replacing Cargo’s Hello World example. Then run the app.

```sh
cargo run
```

On macOS, install Xcode for Metal compilation. On Linux, install the [Vulkan and window system dependencies](#use-the-linux-wgpu-port). On Windows, use the MSVC Rust toolchain, Visual Studio C++ build tools and the Windows SDK. To enable refraction on Windows, follow [Try Windows D3D11](#try-windows-d3d11). Commit the generated `Cargo.lock` with your app.

## Install into an existing app

Run `cargo add glassloom@0.1.0` in the package that owns your GPUI window. For a Cargo workspace, use `cargo add --package my-app glassloom@0.1.0`, replacing `my-app` with the member name.

Use `glassloom::gpui` for the window, entities and elements passed to Glassloom. On Linux the crate also exports `glassloom::gpui_linux` for platform startup. See the [standalone slider](../release/0.1.0/slider.rs) for conditional initialization and [the Cargo manifest entry](#add-the-crate-to-an-app) if you edit dependencies by hand.

## API compatibility

The 0.1.x series preserves the public Rust calls in the [external consumer test](../crates/glassloom/tests/api_0_1.rs), the GPUI re-export and the material stops at 0, 0.5 and 1. Breaking changes to these calls require a new minor version and a migration guide. Pixel calibration, motion timing and the measured support of each backend can evolve. Use `cargo update -p glassloom` to take available updates within your app’s version requirement. The [release verification](../release/0.1.0/verification.md) records platform coverage.

## Prepare the macOS Metal preview

Install Xcode and a stable Rust toolchain. The macOS preview was built with Rust 1.100.1 and Xcode 27.2. In the [first app](#start-a-standalone-app), `glassloom::gpui::Application::new()` selects the Metal renderer. The separate [native SwiftUI comparisons](#compare-a-change-against-swiftui) require macOS 26 or newer and its SDK.

## Add the crate to an app

After 0.1.0 is published, add this registry dependency under `[dependencies]` in your app’s `Cargo.toml`. It is equivalent to `cargo add glassloom@0.1.0`.

```toml
[dependencies]
glassloom = "0.1.0"
```

Import GPUI using `glassloom::gpui` throughout code that exchanges elements, entities or window handles with Glassloom. Cargo selects the compatible renderer for the build target.

## Use the Linux wgpu port

The crates.io package selects wgpu on Linux. Install the Rust toolchain, a C/C++ compiler and the development libraries for X11/XCB, Wayland, xkbcommon, Fontconfig, FreeType, ALSA, OpenSSL, udev and Vulkan. The [Linux build environment](https://github.com/cloakyard/glassloom/blob/main/ports/linux/Dockerfile) lists the Debian package names. Run the [first app](#start-a-standalone-app) in an X11 or Wayland session with a working Vulkan driver.

Use `glassloom::gpui::Application::with_platform(glassloom::gpui_linux::current_platform(false))` on Linux. Cargo resolves both re-exports through your Glassloom dependency.

### Linux renderer studies

The Linux renderer [limits each backdrop copy](research.md#linux-backdrop-copies) to the area the lens samples. On readable Vulkan surfaces it [draws directly into the window](research.md#direct-linux-rendering). Render-only surfaces use an intermediate texture automatically.

Run `./scripts/compare-linux --regions` with Docker to compare full copies, local copies and direct rendering on software Vulkan. For a controlled 2× slider test, run `./scripts/compare-linux --slider --load` with CPUs 0 and 1 available to Docker and `PYTHON` pointing to the measurement environment. This exercises both rendering paths on X11 and Wayland in both launch orders. The load and trace fixtures capture uncompressed RGB during each drag and encode the images after release. They compare the settled result with a conventional PNG capture. The load verifier writes `capture.json` with start and end times before it checks motion, so a late sample still leaves a [timing report](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#slider-capture-timing). The normal `--slider` test keeps its stricter checks on every moving frame.

To inspect the [Wayland drag timings](research.md#wayland-slider-presentation) offline, generate a self-contained viewer with the measurement environment. Select a capture to see its recorded window and the corresponding events. The viewer opens on the seventh light drag after CPU paint.

```sh
python3 scripts/verify-slider-presentation.py evidence/interaction/slider/presentation \
    --check-recorded --report target/slider-presentation.html
```

For fresh 2× recordings on CPUs 0 and 1, use the following commands. The fixture enables the Linux `presentation-probe` feature for the trace example. It requires a Wayland compositor supporting `wp_presentation` on `CLOCK_MONOTONIC`. The ordinary slider never waits for feedback.

```sh
./scripts/compare-linux --slider --presentation target/slider-wayland
python3 scripts/verify-slider-presentation.py target/slider-wayland \
    --pack target/slider-archive --report target/slider-fresh.html
```

To reproduce the visual checks on a machine with Docker, run `./scripts/compare-linux` for light windows or `GLASS_APPEARANCE=dark ./scripts/compare-linux` for dark windows. The dark suite changes the GTK settings portal in a private session while each window is open and verifies the return to light. It builds the lab and captures real GPUI client windows under Xvfb/Openbox and headless Sway using Mesa software Vulkan. Pass an output directory to retain the screenshots, adapter logs and comparison sheet at a known path. To compare with a fresh native run, use `python3 ports/linux/verify.py LINUX_CAPTURES --native MACOS_CAPTURES` with NumPy and Pillow installed.

## Check Clear reflections

The [Clear rim comparison](research.md#clear-rim-calibration) covers the ordinary active surface below Regular strength. The appearance scale and control APIs are unchanged.

On a Mac with standard contrast and transparency, capture the eight backdrops and the strength sweep in both appearances. Keep the probe in front throughout. The second command checks the saved comparison without opening any windows.

```sh
GLASSLOOM_RIM_STUDY=1 ./scripts/compare-native --contrast standard
python3 scripts/verify-clear-rim.py evidence/macos/clear-rim --check-recorded
```

To compare two renderer revisions, run the first command on each with the same probe fixtures. Supply their two output directories to `python3 scripts/verify-clear-rim.py target/rim-study --record BEFORE AFTER`. The grader checks focus, backdrops and the Regular-to-Frosted controls before comparing the images.

## Check Regular capsules

Use `GlassSurface::new(GlassMaterial::Regular, radius)` with a radius of half the shorter side for a circular-ended capsule. The renderer uses the actual radius when bending the backdrop. The scroll [example](../crates/glassloom/examples/scroll_glass.rs) shows two 112 × 40 pt capsules over independently moving children. Append `-- --nested` or `-- --horizontal-page` to try either page direction.

Run `./scripts/compare-scroll-glass --nested --diagonals` for fresh Mac captures in both appearances. On Linux run `./scripts/compare-linux --scroll-glass --nested --vertical-page` and repeat with `--horizontal-page` and both values of `GLASS_APPEARANCE` (`light`, `dark`). Regrade the saved results in the measurement environment.

```sh
python3 scripts/verify-capsule-rim.py evidence/interaction/scroll-glass/regular-rim --check-recorded
```

The [calibration study](research.md#regular-capsule-calibration) includes the larger labeled capsule, areas measured, the position that improved least and the interior regression.

## Try Windows D3D11

Windows uses opaque surfaces by default. Add the crate with the `windows-glass` feature to enable D3D11 refraction. Use the MSVC Rust toolchain with Visual Studio C++ build tools and the Windows SDK.

```sh
cargo add glassloom@0.1.0 --features windows-glass
```

Run the [standalone slider](#start-a-standalone-app) with `cargo run`. The [Windows comparisons](research.md#native-windows-readback) cover WARP and six matched material captures in light and dark appearances.

### Reproduce the Windows renderer tests

For contributors working on the renderer, run these fixtures in the development workspace.

```sh
cargo test --locked -p glassloom --features windows-glass --test d3d11
cargo run --locked -p glassloom --features windows-glass --example surface
```

In the development checkout, native Windows builds with `windows-glass` compile the shared glass HLSL during the build. Cargo picks up changes to both the generated shader and the compiler helper. Cross-compiling for Windows from another OS keeps a runtime compiler and reuses the first shader pair across windows and resizes. The published 0.1.0 archive predates this change. [First menu measurements](research.md#first-menu-opening-on-windows)

Check that all three D3D11 tests ran. The bytecode test checks the two shader stages and repeated lookups. The readback tests exercise Direct3D WARP at feature level 10.1. One checks clipping, half opacity, overlapping lenses and three target allocations. The other uses the six original tonal references in the repository checkout. Both fail on shader errors even if an app could fall back to solid paint. A non-Windows host skips the suite.

In the example, look for the orange stripe bending through the capsule behind “Soundings”. Resize the window and move it between displays. Run again without `--features windows-glass` for the opaque control. Record the adapter, display scale and any shader errors with the captures. The hosted Windows workflow also compares the two live builds across resize and replays 13 Settings states against SwiftUI. It uses the Microsoft Basic Render Driver at 100% display scaling. [Windows workflow](https://github.com/cloakyard/glassloom/blob/dev/.github/workflows/windows-glass.yml)

To save the six tonal crops locally, run these commands in Git Bash. Pillow and NumPy are the only Python dependencies for the optical grader.

```sh
export GLASSLOOM_WARP_OUTPUT="$PWD/target/windows-study/warp"
cargo test --locked -p glassloom --features windows-glass --test d3d11
python scripts/verify-windows.py target/windows-study/warp --warp
```

### Compare drawing on Windows

Build and run the bitmap, gradient or shape example with D3D11 enabled. Press C to cycle the layouts. In the shape example, click near a contour to see which shape received the press.

```sh
cargo run --locked -p glassloom --features windows-glass --example images
cargo run --locked -p glassloom --features windows-glass --example gradients -- --study
cargo run --locked -p glassloom --features windows-glass --example shapes
```

To replay the SwiftUI comparisons, use Git Bash on a Windows test desktop set to Light at 100% display scaling. The replay captures the foreground window and switches to Dark for its second pass, then restores the app appearance. Run the grader from the checkout with Pillow and NumPy installed.

```sh
cargo build --locked -p glassloom --features windows-glass --example images --example gradients --example shapes
python ports/windows/drawing.py target/debug/examples target/windows-drawing
for theme in light dark; do
    python scripts/verify-windows-drawing.py "$theme" --capture target/windows-drawing
done
```

The shape report lists each missed optical target under `open_differences`. Add `--require-targets` to make those differences fail the grading command. The [Windows drawing study](research.md#windows-bitmap-color-and-shape-comparisons) describes the pixel and hit tests.

To check progress, capacity and circular toolbars, run the same Windows workflow. It builds the public `indicators` and `toolbar` examples with `windows-glass`. Download the `windows-progress-groups` artifact, then grade the owned-window captures from the repository root with NumPy and Pillow installed.

```sh
python3 scripts/verify-windows-progress-groups.py light --capture target/windows-study
python3 scripts/verify-windows-progress-groups.py dark --capture target/windows-study
```

Use `--check-recorded` in place of `--capture target/windows-study` to regrade the archived Windows runs. The indicator comparison converts native captures through their embedded display profile to sRGB and matches the 2× Mac grid to the 96 DPI Windows grid. Window readbacks provide the Windows motion samples. The grouped control check measures the visible bridge separately from the buttons that receive clicks and drags. [Progress and capacity](research.md#windows-progress-and-capacity) · [Grouped toolbar input](research.md#windows-grouped-toolbar-input)

## Put glass behind content

Add the surface as the first child of a sized, positioned container. Paint something with visible detail behind the container. Later children stay sharp and receive input according to the host control’s normal GPUI behavior.

```rust
use glassloom::{
    gpui::{div, prelude::*, px, Window},
    GlassMaterial, GlassSurface,
};

fn capsule(window: &Window, reduce_transparency: bool) -> impl IntoElement {
    let (surface, foreground) = GlassSurface::new(GlassMaterial::Clear, px(38.))
        .opaque(reduce_transparency)
        .with_adaptive_foreground(window);
    div()
        .relative()
        .w(px(220.))
        .h(px(76.))
        .flex()
        .items_center()
        .justify_center()
        .child(surface)
        .child(div().text_color(foreground).child("Soundings"))
}
```

Call `with_adaptive_foreground(window)` during each render after setting opacity. Use both returned values together. With explicit opacity or macOS Reduce Transparency, the [paired surface and label](research.md#opaque-surfaces-and-labels) change together as the strength moves. Clear uses a dark face and white text in both appearances. In light mode the label changes to black as the face brightens toward Regular. Existing surfaces without this call keep their original fallback colors.

On translucent glass the helper returns the window’s usual black or white text. Check the label over the actual content behind your surface. The opaque contrast measurements apply to solid fills only.

Radius and bounds are in logical pixels. The crate clamps the radius to half the short side. `GlassSurface` reads the current window appearance as it paints. Dark and vibrant-dark windows use the Dark Aqua calibration. In the Metal and Linux wgpu previews, GPUI also redraws glass when window focus changes. An inactive window softens the backdrop, suppresses the bright rim and keeps the app’s selected strength. Returning focus restores the active treatment. `opaque(true)` selects a solid fill for the same appearance. On macOS the patched window follows Reduce Transparency automatically, even while idle. Other platforms need the host to supply the preference through `.opaque(true)`. A renderer without the backdrop operation defaults to an appearance-based solid fill. This primitive supplies the material only. Give interactive hosts their normal keyboard, focus, action and accessibility behavior. A complete application lives in `crates/glassloom/examples/surface.rs`.

## Edit single-line fields

Run the [fields example](../crates/glassloom/examples/fields.rs) with `cargo run --locked -p glassloom --example fields` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example fields` on Linux. Click Name, type `lake`, press Shift–Left twice and copy. Press Right and paste. You should see `lakeke`. Tab to Password and enter test text. Return submits once and selects it. Shift–Tab selects the name.

Create the fields once in the host view's constructor. Keep each entity on the host and render it with `.child(self.name.clone())` or `.child(self.password.clone())`. The controls fill their parent horizontally and use a 24 pt row. Allow space around each for the focus ring.

```rust
use glassloom::{GlassTextField, GlassSecureField, gpui::{Context, Entity, Window, prelude::*}};

fn fields<T: 'static>(window: &mut Window, cx: &mut Context<T>)
    -> (Entity<GlassTextField>, Entity<GlassSecureField>)
{
    let name = cx.new(|cx| GlassTextField::new("Enter name", window, cx));
    let password = cx.new(|cx| GlassSecureField::new("Enter password", window, cx));
    (name, password)
}
```

The [example view](../crates/glassloom/examples/fields/scene.rs) subscribes to `GlassFieldSubmit` on each field. The event carries no value. Read the name with `self.name.read(cx).text()`. Both controls support `set_text`, `select_all` and `selection_utf16`. Keyboard movement and deletion work in grapheme clusters. Platform selections use UTF-16 offsets. Tabs and line breaks in inserted text become spaces.

To move by word in Name or search, use Option–Left or Option–Right on Mac and Ctrl–Left or Ctrl–Right on Linux. Hold Shift to extend the selection. Use the same modifier with Backspace or Delete to delete toward the previous word start or the next word end. In a masked field, these shortcuts treat the entire value as one unit to avoid disclosing word boundaries.

In plain fields and search, drag inside the field to select text, Shift-click to extend the selection, double-click for a word or triple-click for the line. Double-clicking masked text selects the whole value.

Use Command–Z on Mac or Ctrl–Z elsewhere to undo. Add Shift to redo. Ctrl–Y also redoes on Linux and Windows. Consecutive typing and repeated deletions form groups. Undo restores replaced or deleted text and selects it. Editing after Undo discards the redo branch. See the [pointer and undo study](research.md#pointer-selection-and-undo).

Plain editors keep up to 100 groups and 1 MiB of inserted and removed text combined. Calling `set_text` or `set_query` resets history. Masked fields keep no undo history.

Linux fields and search shape text at 12 pt when GPUI resolves the default regular system font to DejaVu Sans. An explicit font family keeps the usual 13 pt size. Selection, caret placement and clicks all use the resulting glyph positions. The [width comparison](research.md#linux-field-typography) includes samples where the difference grew.

On Linux, `GlassTextField` exposes plain text, caret and selection over AT-SPI. A client can change the caret or select a range. AT-SPI counts Unicode code points, while `selection_utf16()` counts UTF-16 units. The password field exposes its role and label without a readable text value.

On Windows, `GlassTextField` exposes the document, caret, selection and range rectangles through UI Automation’s Text pattern. A client can select a word or move by character. An ordinary typed key replaces the selected range and Ctrl–Z restores it. `GlassSecureField` exposes a named password control. Keep the prompts meaningful for both fields. [Windows text ranges](research.md#windows-text-ranges)

**Masked input is experimental.** Use synthetic values while evaluating it. The secure field paints one dot per grapheme, blocks Copy and Cut and declines platform text-range reads. It accepts Paste. The host can read the original with `expose_secret()`. Values live in ordinary memory without guaranteed erasure. OS secure keyboard entry, password manager support, input methods and screen reader disclosure still need work and testing.

The default clipboard belongs to the system. Pass `.private_clipboard(board.clone())` to each constructor's result with a shared `GlassFieldClipboard::default()` to keep transfers inside your app. The [comparison](research.md#single-line-fields) uses this option on Mac.

## Open a searchable library window

Run `cargo run --locked -p glassloom --example library` in the macOS development workspace. Select a place, resize the window, then press Command-F and type “p”. Choose Next to select Pine. New Window opens a fresh list with Lake selected. Close it to return to Pine. The Linux and Windows examples use Ctrl-F.

On the development branch, a Linux `GlassList` with one section uses its nonblank title as the accessible name. Choose a title that describes the whole list. After filtering, Tab announces “Places tree” and Down announces “Pine” in the [Orca replay](research.md#orca-speech-in-the-place-library). Lists with multiple sections keep their individual headings.

For a Linux speech replay, run `./scripts/compare-linux --library --orca x11` and repeat with `wayland`. Both record the reader’s speech requests, audio and focused controls at 1× and 2×. The Wayland fixture keeps one US keyboard attached to headless Sway while Orca uses the shared Xwayland display. Add `--settings-button` to activate the accessible Open Settings button instead of pressing Ctrl-comma. A missing key echo still fails the test, even when Settings passes. [Listen to the comparisons](../evidence/interaction/library-speech/keymap/README.md) or [review the controls](research.md#wayland-keyboard-mapping-and-echo).

To compare Linux display backends from a development checkout, run `cargo run --locked --manifest-path ports/linux/Cargo.toml --example library` and repeat with `-- --x11` when an X display is available. The flag selects GPUI’s X11 backend for the example only. Without the flag GPUI keeps its normal display selection.

Add `--delivery` to either Orca replay to compare the app and reader connections, then test Ctrl-W and Ctrl-F. Closing Settings should announce the Place Library window. Find should select and read the original query. [Compare key echo and restored focus](../evidence/interaction/library-speech/delivery/README.md). On the tested Sway desktop, switching only the app to XWayland left the missing echo unchanged.

The Linux development build uses AccessKit 0.25.2 and its Unix adapter 0.24.2. The published 0.1.0 package still uses the earlier adapter. The [AT-SPI replay](../evidence/interaction/atspi/README.md) checks the enabled and sensitive flags separately from the click action for toolbar buttons, Route and the Layers menu. The `--delivery` replay also checks the structure of cache messages sent by the library. Applications keep their existing keyboard handling.

Use `GlassWindowGroup::new(options, view)` to define a scene. Each call to `group.open(cx)` returns a task with the new window handle or an opening error. The example calls `.detach_and_log_err(cx)` as it opens the window. Create the search field and list selection inside the view factory so each window owns its state.

```rust
let toolbar = GlassToolbar::new("places-tools", GlassText::new("title", "Places"))
    .item(GlassToolbarGroup::new("navigation", px(34.))
        .capsule(px(36.))
        .gap(px(5.5))
        .toolbar_highlight(true)
        .button(previous)
        .button(next))
    .item(new_window);
```

Here `previous`, `next` and `new_window` are `GlassButton` values with their own accessible names and actions. `GlassText` inherits the surrounding text style. On macOS, the example sets a transparent titlebar and leaves space for the system window buttons. Glassloom lays out these toolbar items in the content view. A trailing action that overlaps the transparent titlebar keeps its pointer gesture when dragged. Blank titlebar space remains draggable. Replay on a Mac with `./scripts/compare-library --toolbar-drag`. System toolbar customization and overflow remain open. [Runnable scene](../crates/glassloom/examples/library/scene.rs) · [SwiftUI comparison](research.md#searchable-library-windows)

Use `.capsule(thickness)` for one continuous glass background behind a row or column of buttons. The example uses 34 pt actions, a 5.5 pt gap and a 36 pt high capsule. Button diameter and gap still set the individual hit areas. Omit `.capsule(...)` for circular surfaces that blend according to `.spacing(...)`.

With `.toolbar_highlight(true)`, hovering shades a light button and brightens a dark one. Holding the pointer lifts the face, including part of the highlight when dragged outside. A two-button group also expands its painted edge. Releasing outside cancels. Returning inside before release activates the original button. The action and its accessible bounds stay in their assigned slot.

Replay the nine recorded pointer positions with `./scripts/compare-library --toolbar-motion` on Mac. Use `./scripts/compare-linux --library --toolbar-motion` with Docker for X11 and Wayland, and repeat with `GLASS_APPEARANCE=dark`. The Windows glass workflow uploads `windows-toolbar-motion`. To grade this artifact locally, run the Swift `LibraryActionReadback` reader on its two theme directories, then run `python3 scripts/verify-library-toolbar-motion.py PATH/toolbar-motion --windows` with the measurement dependencies installed. Run `python3 scripts/render-toolbar-release.py evidence/interaction/library-toolbar-capsule/motion/mac` with NumPy, Pillow and FFmpeg to render the paired quarter-speed capsule release. To reproduce the measurements between the button centers, run `python3 scripts/verify-toolbar-contour.py --check-recorded` and repeat with `--platform linux` or `--platform windows`. [Shared toolbar capsule](research.md#shared-toolbar-capsule) [Press and recoil measurements](research.md#toolbar-press-and-recoil)

To capture the outline on your own Mac, run `./scripts/compare-library --toolbar-drag "$PWD/target/capsule-study/mac"`, then `python3 scripts/verify-toolbar-contour.py target/capsule-study`. Use `./scripts/compare-library --toolbar-hit` to check which neighboring action receives each of 17 clicks across the middle of the capsule.

## Act on a library row

Run the `library` example, select Larch and secondary-click Lagoon. Choose **Mark for review…** to see which place the command will affect. Escape cancels the alert. With the list focused, Shift-F10 opens commands for its selected row. Choose **Remove place…** to try the destructive confirmation. Return leaves it open. Clicking Remove deletes that place from the example window.

Use `GlassList::on_context_menu` to receive the target row’s stable ID and a point in window coordinates. Build commands for that ID and call `GlassMenu::open_at(point, window, cx)`. Keep the returned menu in the view and render it above the content. Use a stable list focus handle with `.track_focus(&list_focus)` so dismissal can return keyboard input to the list.

Open a panel with `GlassSheet::alert(&list_focus, window, cx)` or `GlassSheet::destructive_confirmation(&list_focus, window, cx)`. Store it with the target ID. Render `.confirmation(title, message, action_label, callback)` last in a window-sized relative container. Disable background commands during presentation and clear the panel in the callback. Apply the change only on `SheetAction::Confirm`. The example keeps the underlying selection when a command targets a different row. [Runnable scene](../crates/glassloom/examples/library/scene.rs) · [SwiftUI comparison](research.md#actions-on-a-library-row)

### Windows assistive controls

Give each field a meaningful prompt and each button an accessible name, including icon-only actions. `GlassTextField` exposes its current value and accepts UI Automation value edits. `GlassList` exposes its visible rows and selection. A single section supplies the tree’s name. Use stable row IDs and retain the list’s focus handle when opening a row menu or sheet. UI Automation selection and invocation use the same callbacks as pointer input.

A presented library dialog exposes its title, message and action buttons. Dismissal restores focus to the list. The Windows integration is included in the desktop library with either renderer configuration. Regrade the recorded workflow with `python3 scripts/verify-library-accessibility.py --check-recorded`. [Windows and SwiftUI comparison](research.md#windows-assistive-controls)

## Share a Settings window

Create one `GlassSettingsWindow<V>` for the app and clone it into the menu command and each window’s Settings link. Call `show` from either one. The presenter activates an open window, coalesces repeated requests during opening, and constructs a fresh view after close. Keep preferences in a shared GPUI entity and observe it from the views that render them. Your app chooses the backing store if it needs preferences to survive a relaunch.

```rust
use glassloom::{GlassSettingsWindow, gpui::{App, Entity, Render, Window, WindowOptions}};

fn show_settings<V: Render + 'static>(
    presenter: &GlassSettingsWindow<V>,
    cx: &mut App,
    build: impl FnOnce(&mut Window, &mut App) -> Entity<V> + 'static,
) {
    presenter.show(cx, |_| WindowOptions::default(), build);
}
```

Run `cargo run --locked -p glassloom --example library` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example library` on Linux. On Windows use `cargo run --locked -p glassloom --features windows-glass --example library`. Press Command–comma or Ctrl–comma, or choose Open Settings. Type a profile, switch off previews, choose Large and drag the strength slider. The library applies the strength to its navigation buttons. Close Settings with Command–W or Ctrl–W. Find resumes search, and New Window inherits the edited preferences. The example keeps these changes for the current app session. [Example and command bindings](../crates/glassloom/examples/library/settings.rs) · [Native comparison](research.md#the-settings-window)

On Windows, give each switch, segmented picker and slider a name in its constructor. Store the value in the host and update it in the control’s callback. A UI Automation client can toggle the switch, read the picker’s selected item and set the slider through the standard range pattern. For example, a slider with range `0.0..=1.0` and `.step(0.05)` accepts `0.75` and advances to `0.80` on Right. In a form without its own Tab binding, attach `.on_key_down(GlassButton::handle_tab)` to the common container. The picker is one Tab stop. Left and Right move focus between segments and Space commits the focused segment. [Settings comparison](research.md#assistive-editing-in-settings)

## Search a collection

Run the [search example](../crates/glassloom/examples/search.rs) with `cargo run --locked -p glassloom --example search` on Mac, `cargo run --locked -p glassloom --features windows-glass --example search` on Windows, or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example search` on Linux. Focus Find places, type `la`, press Down twice and press Return. Escape clears the completed query. Choose Water and type `laz` to see the empty state. Backspace restores the filtered results.

Create a `GlassSearch` entity once in your view constructor. Keep it in the host so focus, selection and the composing range survive a render.

```rust
use glassloom::{GlassSearch, gpui::{Context, Entity, Window, prelude::*}};

fn search<T: 'static>(window: &mut Window, cx: &mut Context<T>) -> Entity<GlassSearch> {
    cx.new(|cx| {
        GlassSearch::new("Find places", window, cx)
            .scopes(["All", "Water"])
            .suggestions(|query, scope| {
                let term = query.to_lowercase();
                ["Lake", "Lagoon", "Larch", "Pine"].into_iter()
                    .take(if scope == 0 { 4 } else { 2 })
                    .filter(|name| name.to_lowercase().contains(&term))
                    .map(Into::into)
                    .collect()
            })
    })
}
```

Mount the entity with `.child(self.search.clone())`. Give it the full toolbar width and let the suggestion panel overlap the results. The field is right-aligned. The toolbar occupies 52 pt plus 36 pt when scopes are visible. Use `cx.observe` to rerender your results from `.query()` and `.scope()`. Subscribe to `GlassSearchSubmit` for an explicit search action. The [working scene](../crates/glassloom/examples/search/scene.rs) shows both callbacks and uses `GlassContentUnavailableView::search(query)` when no rows match.

Use a descriptive prompt such as “Find places”. Windows UI Automation exposes it as the edit control’s name. Setting its value updates the query and refreshes the open suggestions. Text clients can select a range for replacement, and Escape after a completion dismisses the field. [Windows search comparison](research.md#windows-search-and-nested-scrolling)

The provider supplies up to eight visible suggestions. Call `.refresh(cx)` when the underlying data changes. `.set_query(text, cx)` replaces the text and closes suggestions without submitting. Keep expensive lookups outside the render path. Keyboard completion emits one submit event per Return. The [SwiftUI comparison](research.md#search-and-completion) records an extra callback in the native fixture.

This preview draws in the content area of a fixed-size window. Text entry uses GPUI’s input handler. Full grapheme editing, clipboard commands, live IME composition and assistive navigation of scopes and suggestions still need comparison.

## Navigate between views

Run the [navigation example](../crates/glassloom/examples/navigation.rs) with `cargo run --locked -p glassloom --example navigation` on Mac, `cargo run --locked -p glassloom --features windows-glass --example navigation` on Windows, or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example navigation` on Linux. Open an album and a photo, choose Home, then Restore. Switch to Folders, select Favorites and hide the sidebar. Return to Library to find the same photo.

Store a `GlassNavigationStack<Route>` in your GPUI view. The root has an empty path. Call `.destination(...)` during render to build the current page. For example, this view opens a numbered album from the root.

```rust
use glassloom::{
    GlassNavigationLink, GlassNavigationStack,
    gpui::{Context, Render, Window, div, prelude::*},
};

#[derive(Default)]
struct Library {
    path: GlassNavigationStack<u64>,
}

impl Render for Library {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        self.path.destination(move |route| match route {
            None => div().child(GlassNavigationLink::new(
                "album", "Open album", 42_u64, move |id, _, cx| {
                    let _ = owner.update(cx, |view, cx| {
                        view.path.push(id);
                        cx.notify();
                    });
                },
            )),
            Some(id) => div().child(format!("Album {id}")),
        })
    }
}
```

Use `.pop()` for Back. It returns `None` at the root. Save the vector from `.pop_to_root()` and pass it to `.replace(saved)` to restore the path. For restoration across launches, your application must persist the routes and validate them against current data.

The [two-tab example](../crates/glassloom/examples/navigation/scene.rs) keeps the selected tab, folder and path in the host. Pass the selected key to `GlassTabView::new`, update it in the callback and call `cx.notify()`. Add each page with `.tab(GlassTab::new(key, title, build))`. Use unique, stable keys. On Windows, UI Automation clients can read the selected tab and use `SelectionItem.Select()` to switch pages. Selecting the current tab keeps the path and does not call the selection handler again. Only the selected builder runs. When activating a focused `GlassNavigationLink` removes it from the page, Glassloom moves focus through the remaining tab order. Give distinct controls stable IDs and keep Back mounted when it survives the page change. A missing tab key leaves the body empty. Keep any state you need after switching tabs in the host or a retained entity.

Give the view a bounded parent. Set `GlassNavigationSplitView::new(sidebar, detail).sidebar_width(px(176.))` to reserve a column. Pass `.detail_only(true)` to remove it and let the detail fill the view. The host controls collapse. See the [SwiftUI comparison](research.md#navigation-and-restoration) for what was measured.

## Build a settings form

Use `GlassForm::columns()` when several rows should share a label column. The form measures the widest label each time you render. A standalone `GlassLabeledContent` centers the pair in its frame. Pass a switch or another GPUI element as the value and keep its state in the host.

```rust
use glassloom::{GlassForm, GlassGroupBox, GlassLabeledContent, GlassSwitch};
use glassloom::gpui::{App, Window, div, prelude::*, px};

fn notifications(
    sounds: bool,
    changed: impl Fn(bool, &mut Window, &mut App) + 'static,
) -> impl IntoElement {
    let rows = GlassForm::columns()
        .row(GlassLabeledContent::text("Delivery", "Immediately"))
        .row(GlassLabeledContent::text("Preview", "When unlocked"))
        .row(GlassLabeledContent::new("Play sounds",
            GlassSwitch::new("sounds", "Play sounds", sounds, changed)
        ).centered());

    div().w(px(360.)).text_size(px(13.)).line_height(px(16.))
        .child(GlassGroupBox::new("Notifications")
            .child(div().w_full().p(px(12.)).child(rows)))
}
```

Use `.centered()` for tall controls. Other custom rows line up at the bottom. Call `.mirrored()` on the form, each box and standalone pairs for right-to-left layout. Reserve enough width for both columns and the 8 pt gap. Long labels do not automatically switch to a stacked layout.

A `GlassGroupBox` adds a heading and subtle fill that deepens when nested. To share modifiers without adding a layout container, pass `GlassGroup::new().child(a).child(b).each(|item| div().px(px(4.)).child(item))` to the parent’s `.children(...)`. The parent still controls spacing between those siblings.

Run the [Notifications example](../crates/glassloom/examples/forms.rs) with `cargo run --locked -p glassloom --example forms` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example forms` on Linux. On Windows run `cargo run --locked -p glassloom --features windows-glass --example forms`. Click Play sounds, or Tab to the switch and press Space. Press C to inspect the [layout probes](../crates/glassloom/examples/forms/scene.rs) and [SwiftUI measurements](research.md#settings-forms).

## Lay out a glass panel

Use `GlassStack::horizontal()` for a row and `GlassStack::vertical()` for a column. Both center their children and use an 8 pt gap by default. Set a width on the row so flexible space can push values to the far edge. Each `.spacer(minimum)` shares the remaining space along the stack’s axis. A `.divider()` draws a one-point rule across the stack and follows the window appearance.

```rust
use glassloom::{GlassLayers, GlassMaterial, GlassStack, GlassSurface};
use glassloom::gpui::{Window, prelude::*, px};

fn panel(window: &Window) -> impl IntoElement {
    let (surface, ink) = GlassSurface::new(GlassMaterial::Regular, px(24.))
        .with_adaptive_foreground(window);
    let row = |label: &'static str, value: &'static str| {
        GlassStack::horizontal().w_full()
            .child(label).spacer(px(12.)).child(value)
    };
    GlassLayers::new().w(px(336.)).h(px(136.))
        .child(surface)
        .child(GlassStack::vertical().w(px(288.)).gap(px(16.)).text_color(ink)
            .child(row("Previews", "On"))
            .divider()
            .child(row("Sounds", "Off")))
}
```

`GlassLayers` centers its children in the same grid cell and paints them in insertion order. Give the surface a sized host. Put the content after it and add `.overflow_hidden()` to the host when the content must stay inside its bounds. Use `.items_start()` or `.items_end()` for cross-axis alignment. A horizontal stack can use `.flex_row_reverse()` to mirror the order explicitly. The host still owns text direction, tab order and focus.

The [preferences example](../crates/glassloom/examples/stacks.rs) uses two working switches. Run `cargo run --locked -p glassloom --example stacks` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example stacks` on Linux. Append `-- --study` and press C to compare the wide and narrow [test layouts](../crates/glassloom/examples/stacks/scene.rs).

On Windows run `cargo run --locked -p glassloom --features windows-glass --example stacks -- --study`. Press C to reverse the row and apply the compact spacer minimums. Click the green center, the exposed blue and red edges, then just outside the clip. The terminal prints the layer that received each press.

Reproduce the [stack comparison](research.md#stack-spacing-and-layer-order) with `./scripts/compare-stacks` on a 2× Mac using standard contrast and transparency. Run `./scripts/compare-linux --stacks` on Linux or in Docker and repeat with `GLASS_APPEARANCE=dark`. The Linux grader reads the archived SwiftUI reference. Check the saved Mac and Linux results together with `./scripts/check-preview`.

## Resize two panes

Use `GlassSplitView::horizontal` for a sidebar and detail view. Use `GlassSplitView::vertical` to put a preview above notes. Each pane accepts any GPUI element. The split fills its parent, so give the parent a definite size.

```rust
use glassloom::{GlassSplitView, gpui::{IntoElement, div, prelude::*, px}};

fn workspace() -> impl IntoElement {
    let detail = GlassSplitView::vertical("detail", "Preview", "Notes")
        .minimums(px(100.), px(60.))
        .label("Preview height");
    div().w(px(720.)).h(px(480.)).child(
        GlassSplitView::horizontal("workspace", "Library", detail)
            .minimums(px(100.), px(180.))
            .initial_size(px(170.))
            .label("Library width")
    )
}
```

A stable ID keeps the leading size while the split stays mounted. Without an initial size, both panes share the available space equally until one reaches its minimum. Allow room for both minimums and a 1 pt divider. A smaller parent clips the trailing pane. To remember a size across launches, save the logical width or height from `.on_resize(|size, window, cx| { /* update your view */ })` and pass it back to `.initial_size(...)` on the next mount.

Drag the divider or use the arrow keys along its axis in 8 pt steps. Home and End go to the limits. Attach `GlassButton::handle_tab` to the enclosing focus scope for Tab traversal, as in the [nested example](../crates/glassloom/examples/splits.rs). Run `cargo run --locked -p glassloom --example splits`. The [comparison](research.md#resizable-split-views) covers pointer input on Mac and Linux and extra keyboard and accessibility checks on Linux.

## Adapt to available space

Give `GlassViewThatFits` a bounded parent and put the most informative alternative first. Use `.horizontal()` to test width, `.vertical()` to test height, or `.both()` to check both. The last child appears even if it overflows. Set `.overflow_hidden()` on the parent if you need clipping.

```rust
use glassloom::{GlassGeometryReader, GlassViewThatFits, gpui::{IntoElement, div, prelude::*, px, rgb}};

pub fn sync_status() -> impl IntoElement {
    let label = GlassViewThatFits::horizontal()
        .child("Syncing your photo library · 12 of 16 albums")
        .child("12 of 16 albums")
        .child("75%");
    let progress = GlassGeometryReader::new(|g| {
        div().w(g.frame.size.width * 0.75).h_full().bg(rgb(0x2673ff))
    });
    div().w_full().h(px(44.))
        .child(div().w_full().h(px(40.)).child(label))
        .child(div().w_full().h(px(4.)).child(progress))
}
```

Give each alternative an intrinsic or explicit size on the tested axes. The reader builds its child at the top left after layout. Use `g.local()` for a zero origin, `g.frame` for window coordinates and `g.relative_to(outer)` for the offset from an enclosing reader in the same frame. A one-pixel line has height `px(1.0 / g.scale_factor)`. Keep shared state outside the alternatives and manage keyboard focus in the host when the selected view changes.

Resize the [sync example](../crates/glassloom/examples/adaptive.rs) with `cargo run --locked -p glassloom --example adaptive` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example adaptive` on Linux. Append `-- --study` and press C to cycle through the [SwiftUI comparison](research.md#adaptive-layout-and-coordinates).

## Place color behind glass

Use `GlassColor::rgb(0xRRGGBB)` for a fixed fill or `GlassColor::adaptive(light, dark)` to follow window appearance. A color can fill a bounded parent directly. Call `.resolve(window)` for a GPUI background or text color. Each `.opacity(fraction)` multiplies the existing alpha.

```rust
use glassloom::{GlassColor, GlassGradient, GlassMaterial, GlassSurface,
    gpui::{IntoElement, Window, div, point, prelude::*, px}};

pub fn album(window: &Window) -> impl IntoElement {
    let stops = [
        (0.0, GlassColor::rgb(0x193379)),
        (0.4, GlassColor::adaptive(0x229fbb, 0x068984)),
        (1.0, GlassColor::rgb(0xe15a54)),
    ];
    let background = GlassGradient::linear(point(0.0, 0.8), point(1.0, 0.2), stops);
    let (surface, ink) = GlassSurface::new(GlassMaterial::Regular, px(28.0))
        .with_adaptive_foreground(window);
    div().relative().w(px(360.0)).h(px(180.0)).flex().items_center().justify_center()
        .child(div().absolute().inset_0().child(background))
        .child(div().relative().w(px(132.0)).h(px(56.0)).flex().items_center().justify_center()
            .child(surface).child(div().text_color(ink).child("Albums")))
}
```

Paint the background first. Points are fractions of the frame measured from the top left. A radial fill such as `GlassGradient::radial(point(0.5, 0.5), px(12.0), px(80.0), stops)` uses circular radii in logical pixels. For `GlassGradient::angular(point(0.5, 0.5), -45.0, 240.0, stops)`, the last number before the stops is the clockwise sweep in degrees. Zero points right. The frame stretches the unit circle. Each endpoint fills half the uncovered arc.

Stops are sorted and clamped to 0–1. A single color fills the frame. Empty stops leave it clear. The preview caches CPU-generated images, up to 2,048 pixels per axis and 16 MiB of pixel data per app. Use these fills for static backgrounds. Continuous animation and large-window scaling still need profiling.

Run the [glass backdrop example](../crates/glassloom/examples/gradients.rs) with `cargo run --locked -p glassloom --example gradients` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example gradients` on Linux. Press C to cycle through the fills. Append `-- --study` to see the [SwiftUI comparison](research.md#adaptive-color-and-gradients).

## Draw a bitmap behind glass

Prepare a `GlassImage` in your view state from decoded, tightly packed sRGB RGBA bytes with straight alpha. Supply the asset’s pixel dimensions and its pixels per logical point. The constructor returns `None` for an invalid scale, empty dimensions or a byte count that disagrees with the dimensions. This example takes a 64 × 40 source at 2×, with an intrinsic size of 32 × 20 pt.

```rust
use glassloom::{GlassImage, GlassSurface};
use glassloom::gpui::{App, Div, div, point, prelude::*, px, rgb};

fn prepare(bytes: Vec<u8>, cx: &mut App) -> Option<(GlassImage, GlassImage)> {
    let image = GlassImage::from_rgba8(64, 40, 2., bytes, cx)?;
    let icon = image.tinted(rgb(0x8946bd), cx);
    Some((image, icon))
}

fn panel(image: &GlassImage, strength: f32) -> Div {
    div().relative().w(px(152.)).h(px(64.))
        .child(image.clone().scaled_to_fill().aligned(point(1., 0.5)).clipped())
        .child(div().absolute().left(px(40.)).top(px(16.)).w(px(72.)).h(px(32.))
            .child(GlassSurface::default_shape_at_strength(strength)))
}
```

Use the image directly for its intrinsic size. In a sized parent, `.resizable()` stretches each axis, `.scaled_to_fit()` shows the whole image, and `.scaled_to_fill()` covers the frame. A fill can extend beyond the frame until you apply `.clipped()`. The default anchor is centered. `.tinted(...)` creates an image from the source alpha and the tint’s color and opacity. Prepare the tint once per variant and clone it when drawing. This API covers decorative single-frame artwork. Named accessibility images, symbol rendering, tiling and cap insets remain open.

Run `cargo run --locked -p glassloom --example images` on macOS or use `cargo run --manifest-path ports/linux/Cargo.toml --locked --example images` on Linux after preparing its port. Press C to cycle through alignment, clipping, Regular glass and restoration. [Example scene](../crates/glassloom/examples/images/scene.rs) · [Native comparison](research.md#bitmap-layout-and-template-tint)

To give people control over the glass, pass a value from your appearance settings to `GlassSurface::default_shape_at_strength(value)`. A value of `0.0` selects Clear, `0.5` selects Regular and `1.0` selects Frosted. Intermediate values keep the same continuous capsule geometry. In the bitmap example, press Left or Right to see the effect in 5% steps over the coastline. [Strength and rim measurements](research.md#refraction-in-the-default-capsule)

To compare sizes on the same backdrop, run `cargo run --locked -p glassloom --example images -- --clear-chart` on Mac. On Linux use `cargo run --locked --manifest-path ports/linux/Cargo.toml --example images -- --clear-chart`. Press C to cycle through the bare chart, Clear, quarter strength, Regular, Frosted and back to Clear. [Clear capsule size study](research.md#clear-refraction-across-capsule-sizes)

On Linux CPU adapters, a window whose first glass frame contains only ordinary active surfaces automatically uses a smaller pipeline. The [standalone shader](research.md#immediate-menu-opening-during-shader-preparation) comes from the shared WGSL. Changes to strength, highlight, halo, rim width and saturation reuse the same pipeline. A later button, group or inactive surface can require the general shader on first use. To measure the first draw on your Linux setup, run `./scripts/compare-linux --images --clear-chart --first-draw` with the repository’s software Vulkan fixture. [Native and Linux timings](research.md#first-clear-draw-on-software-vulkan)

## Draw a path in a canvas

Use `GlassPath` to describe a contour in local logical pixels. The origin is the top left of the canvas. The control points come before the destination in `quad_to` and `cubic_to`. Fill and stroke commands paint in order.

```rust
use glassloom::{GlassCanvas, GlassPath, gpui::{FillRule, IntoElement, div, point, prelude::*, px, rgb}};

pub fn wave() -> impl IntoElement {
    let mut path = GlassPath::new();
    path.move_to(point(px(0.), px(52.)));
    path.cubic_to(point(px(60.), px(0.)), point(px(120.), px(96.)),
                  point(px(180.), px(44.)));
    path.line_to(point(px(180.), px(96.)));
    path.line_to(point(px(0.), px(96.)));
    path.close();
    div().w(px(180.)).h(px(96.)).child(GlassCanvas::new(move |draw, _| {
        draw.fill(&path, rgb(0x1ba8bb), FillRule::NonZero);
        draw.stroke(&path, rgb(0x89e2da), px(2.));
    }))
}
```

The canvas fills and clips to its parent. Use `draw.clipped(bounds, |layer| ...)` for a rectangular clip or `draw.translated(offset, |layer| ...)` to move a group. Both restore the previous drawing state after the closure. Place a glass surface after the canvas so the renderer can sample the drawing.

To test a hit, convert the pointer to local coordinates and call `path.contains(local, rule)` with the same rule as the fill. With `FillRule::EvenOdd`, a second contour cuts a hole regardless of direction. With `FillRule::NonZero`, reverse the inner contour to cut a hole. Curves are approximated for hit testing. The host owns gestures, focus and accessible names.

For nested circular rectangles, pass the enclosing reader’s geometry to `GlassContainerShape::new(g, px(38.))`. Put `shape.relative(rgb(0x1ba8bb))` inside an evenly padded child to inherit circular corners. Use `shape.concentric(rgb(0x1ba8bb))` for continuous corners. With 8 pt of padding, both have a 30 pt radius. For a nearer parent, construct a new shape from that parent’s `GlassGeometryReader`. Uneven padding uses the smallest gap on all four corners.

Run the [wave example](../crates/glassloom/examples/paths.rs) with `cargo run --locked -p glassloom --example paths` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example paths` on Linux. Drag the slider to change the waves behind glass. Append `-- --study` and press C to cycle through the [SwiftUI comparison](research.md#nested-corners-and-vector-paths).

## Draw shapes

Use `GlassShape` for a rectangle, rounded rectangle, uneven rounded rectangle, circle, ellipse or capsule. A circle stays centered and fits the shorter side. An ellipse stretches to both edges. The fill and inside stroke take the size of their parent.

```rust
use glassloom::{GlassMaterial, GlassShape, GlassSurface};
use glassloom::gpui::{div, prelude::*, px, rgb};

fn shapes() -> impl IntoElement {
    let circle = GlassShape::Circle.glass(GlassMaterial::Regular).unwrap();
    div().flex().gap(px(16.))
        .child(div().w(px(112.)).h(px(64.)).child(circle))
        .child(div().w(px(112.)).h(px(64.))
            .child(GlassShape::Ellipse.stroke_border(rgb(0xff624a), px(4.))))
        .child(div().relative().w(px(112.)).h(px(64.))
            .child(GlassSurface::default_shape(GlassMaterial::Regular)))
}
```

Paint a backdrop first. The glass circle above has a diameter of 64 pt. The last surface fits a continuous capsule to its frame, following SwiftUI’s implicit glass shape. Use `GlassShape::Capsule.glass(GlassMaterial::Regular)` for circular ends.

For a fixed radius, use `GlassSurface::new(GlassMaterial::Regular, px(16.)).continuous_corners(true)`. Add `.opaque(true)` to draw the curve with a solid fill. Plain `new` surfaces and joined groups keep circular corners. Call `.continuous_corners(false)` on the default shape to restore the previous contour.

The live glass shader accepts a single corner radius. `Ellipse.glass(...)` and `UnevenRoundedRectangle { ... }.glass(...)` return `None`. Choose a fill or stroke for these two shapes.

Use `.fill(rgb(0x2981fa))` for a solid face. Rounded shapes clamp each radius to half the shorter side. Uneven corners use physical positions. Call `.mirrored()` to swap left and right for a right-to-left layout. Call `shape.contains(frame, event.position)` with both arguments in the same coordinates to test the filled contour, including the interior of a stroked shape. The host handles gestures, focus, clipping and accessibility.

Run the [example](../crates/glassloom/examples/shapes.rs) with `cargo run --locked -p glassloom --example shapes` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example shapes` on Linux. Press C to cycle through wide fills, tall mirrored corners, inside borders, continuous corners on three colors and the matching circular controls. Keep pressing C to move three color boundaries behind the glass in 20 pt steps. Watch the top two rows as the boundaries cross each lens. The bottom row stays on three fixed gray tones. Each sequence returns to its starting point before switching from continuous to circular corners or back to the original grid. Click the upper six shapes and check the terminal for the target. The [scene](../crates/glassloom/examples/shapes/scene.rs) shares its geometry with the [SwiftUI comparison](research.md#shape-outlines-and-glass).

To clip a glass panel, give the lens its full size inside a smaller parent. Paint a foreground element after the clipped parent to keep its color independent of the glass. Here the rightmost 24 pt of a 128 pt lens are clipped.

```rust
let lens = div().w(px(128.)).h(px(64.)).flex_none()
    .child(GlassSurface::new(GlassMaterial::Regular, px(16.)).continuous_corners(true));
let clipped = div().w(px(104.)).h(px(64.)).overflow_hidden().child(lens);
```

Run the shapes example with `-- --motion` and press C to move the background. Run `./scripts/compare-shapes --motion` for the Mac recording or `./scripts/compare-linux --shape-motion` in both appearances for settled X11 and Wayland captures. Add `--buffers` after `--motion` in the Mac comparison to replay two and three Metal drawables in both launch orders. The studies page includes the rectangular clip, foreground stripe and timing plot.

## Build a sidebar

Store a `GlassListState` in the host view. Give each row a unique, stable integer ID across the entire list. The selected ID and expanded branches survive sorting, insertion and collapse. Use the change callback to store the new state and notify the view.

```rust
use glassloom::{GlassList, GlassListRow, GlassListSection, GlassListState};
use glassloom::gpui::{Context, Render, Window, prelude::*, px};

#[derive(Default)]
struct Library {
    folders: GlassListState,
}

impl Render for Library {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        GlassList::new("folders", &self.folders, move |next, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.folders = next;
                cx.notify();
            });
        })
        .size(px(248.), px(352.))
        .section(GlassListSection::new("Library").rows([
            GlassListRow::new(1, "Inbox").badge(12),
            GlassListRow::new(2, "Projects").children([
                GlassListRow::new(3, "Design"),
                GlassListRow::new(4, "Notes"),
            ]),
        ]))
    }
}
```

Initialize with `GlassListState::new(Some(1))` to preselect Inbox. Call `set_expanded(2, true)` to open Projects. A count of zero hides the badge. An empty section title omits its heading. You can pass an iterator of rows to `.rows()` or `.children()`. Use model IDs instead of positions in that iterator. When deleting the selected row, choose its replacement or clear `selection` in your host.

Click a row to focus the list. Up and Down skip headings. Right opens a branch and Left closes it or moves to the parent. The chevron toggles a branch independently of selection. The list flattens open branches and renders fixed 32 pt rows through a virtualized viewport. It currently supports single selection. The Linux disclosure button announces its next action by name. The expanded flag and Mac assistive navigation remain open.

Run the [sidebar example](../crates/glassloom/examples/sidebar.rs) with `cargo run --locked -p glassloom --example sidebar` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example sidebar` on Linux. Select Saved, reverse the favorites and add Shared. Saved stays selected as its row moves. The [scene](../crates/glassloom/examples/sidebar/scene.rs) also shows how to handle removal.

On Windows run `cargo run --locked -p glassloom --features windows-glass --example sidebar`. Click Saved and press Down to cross into Library. Right opens a branch. For a short window add `-- --study --height=192`. Continue down to Projects, then back up to Inbox. The list keeps the selected row in view. Both visible section titles are available to Windows UI Automation. [Keyboard scrolling comparison](research.md#keyboard-scrolling-between-sections)

For the [native sidebar comparison](research.md#sidebar-selection-and-disclosure), run `./scripts/compare-sidebar` on a 2× Mac. Run `./scripts/compare-linux --sidebar` on the Docker host and repeat with `GLASS_APPEARANCE=dark`. Regrade the saved evidence with `./scripts/check-preview`.

## Scroll through a collection

Keep one `GlassScrollReader` in your view for each viewport. Pass it to `GlassScrollView::vertical` or `GlassScrollView::horizontal` with a stable ID and the viewport length. One lane makes a stack. More lanes give you columns in a vertical grid or rows in a horizontal grid.

```rust
use glassloom::{GlassScrollAnchor, GlassScrollReader, GlassScrollView};
use glassloom::gpui::{div, prelude::*, px, size};

fn library(reader: &GlassScrollReader) -> impl IntoElement {
    GlassScrollView::vertical("library", reader, px(220.))
        .lanes(3)
        .gap(px(8.))
        .items(1250, size(px(96.), px(32.)), |index, _, _| {
            div().size_full().child(format!("Item {index}"))
        })
}

fn show_selection(reader: &GlassScrollReader, index: usize) {
    reader.scroll_to(index, GlassScrollAnchor::Center);
}
```

Call `show_selection` from an event handler, then call `cx.notify()` on the view. The last request before rendering wins. Use `Start`, `Center` or `End` to place the item along the scrolling axis. A request past the end lands on the final item. Short collections stay at the origin.

Each cell gets its zero-based source index. Keep selection and editable values in your data model so they survive leaving the viewport. The example above needs 304 pt of width for three 96 pt columns and two 8 pt gaps. Items share a fixed size. The callback runs during prepaint and can run more than once for the same index.

For short tables, `GlassGrid::new(3)` accepts explicit rows such as `GlassGridRow::new().span(2, "Title").cell("Value")`. Set the grid width and gap with GPUI styling. Columns have equal widths. A row may omit trailing cells. Adding cells beyond the declared width panics.

Run the [swatch browser](../crates/glassloom/examples/collections.rs) with `cargo run --locked -p glassloom --example collections` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example collections` on Linux. Click a color or use the arrows, Home and End. First and Last move the viewport while Selected brings the current choice back. Append `-- --study` and press C to cycle through the [reference layouts](../crates/glassloom/examples/collections/scene.rs).

Run `./scripts/compare-collections` on a 2× Mac. Repeat `./scripts/compare-linux --collections` in light and with `GLASS_APPEARANCE=dark` on the Docker host. The [collection study](research.md#scrolling-and-grid-placement) describes the measured states and remaining gaps.

## Scroll variable-sized content

Use `GlassScrollView::content` for a row or column whose children have different sizes. Keep a `GlassScrollReader` in the host view and use the same element ID on each render. In this horizontal example the viewport is 320 pt wide and 64 pt high. The four bands add up to 400 pt, leaving 80 pt of travel.

```rust
use glassloom::{GlassScrollReader, GlassScrollView};
use glassloom::gpui::{div, prelude::*, px, rgb};

fn color_strip(reader: &GlassScrollReader) -> impl IntoElement {
    let mut row = div().flex().flex_row().flex_none();
    for (width, color) in [(64., 0x34538b), (92., 0xdc8d62), (128., 0x408982), (116., 0xf1ce81)] {
        row = row.child(div().flex_none().w(px(width)).h(px(64.)).bg(rgb(color)));
    }
    GlassScrollView::horizontal("color-strip", reader, px(320.)).content(px(64.), row)
}
```

To try nested wheel input, pass `-- --nested` to the scroll example below, or `-- --horizontal-page` to rotate the outer page. A child consumes a wheel step until it reaches its limit. The next step along the same axis can scroll its parent.

For a column, pass the viewport height to `vertical`, the viewport width to `content`, and a `flex_col()` child. Both forms lay out the entire subtree. For long equal-sized collections, `items` builds visible cells and supports index jumps.

Run the [scroll example](../crates/glassloom/examples/scroll_glass.rs) with `cargo run --locked -p glassloom --example scroll_glass` on Mac, `cargo run --locked -p glassloom --features windows-glass --example scroll_glass` on Windows, or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example scroll_glass` on Linux. Scroll horizontally over the upper capsules and vertically over the lower ones. The [scene](../crates/glassloom/examples/scroll_glass/scene.rs) shows how to hold glass in place while content moves underneath. The [wheel study](research.md#wheel-input-behind-glass) measures direction, timing and the three materials.

Give each nested viewport its own reader and stable element ID. With `content`, a child consumes an aligned wheel event whenever it can move, including the step that reaches its edge. The next event in that direction can move the parent. When the pointer is over a perpendicular child and the dominant axis of a precise diagonal matches the parent, the parent moves by twice that component, up to its scroll limit. Equal components select the vertical axis.

Append `-- --nested` to the scroll example for a vertical page, or `-- --horizontal-page` for a horizontal page. Scroll over the left capsule (vertical column), the right capsule (horizontal row) and the exposed page at the right. Compare the resulting offsets with the [SwiftUI wheel study](research.md#nested-wheel-routing).

## Add a glass button

Use `GlassButton` for an ordinary desktop action. Give it a stable ID unique among its siblings and a label that describes the action. In a GPUI view's `render` method, capture a weak reference to the view so the same callback can handle pointer, keyboard and accessibility activation.

```rust
use glassloom::{gpui::{div, prelude::*}, GlassButton, GlassButtonSize};

let view = cx.weak_entity();
let button = GlassButton::new("soundings", "Soundings", move |_, cx| {
    let _ = view.update(cx, |view, cx| {
        view.count += 1;
        cx.notify();
    });
}).control_size(GlassButtonSize::Regular);
div().child(button)
```

Omit `.control_size(...)` to keep the original 28 pt Large button. The [five desktop sizes](research.md#glass-button-sizes) set the face height, horizontal padding, label size and focus ring together. On a shared surface, explicit bounds take precedence and only the font size changes. The material strength is independent of button size.

| `GlassButtonSize` | Mini | Small | Regular | Large | ExtraLarge |
| --- | ---: | ---: | ---: | ---: | ---: |
| Face height in points | 13 | 20 | 24 | 28 | 36 |
| Corner radius in points | 4 | 5 | 6 | 14 | 18 |

The default face follows the measured SwiftUI glass button in light and dark appearances. To follow your app's appearance slider, call `.strength(percent as f32 / 100.)`. Use `.opaque(reduce_transparency)` for solid glass and `.disabled(is_disabled)` to suppress activation. Supply `.track_focus(&self.focus)` when the host needs to move keyboard focus to the button.

Standalone text buttons pair the solid face with a readable label automatically. For example, append `.strength(0.0).opaque(true)` to the builder for solid Clear. The Mac preview also follows Reduce Transparency. Use the app setting on Linux. Without a strength override, a solid button uses Regular. The label keeps its color through a press, drag out and return. In light mode near the change to black text, the button darkens less to preserve contrast. [Compare the press states](research.md#opaque-button-presses).

A press belongs to a specific button. If the same button becomes available again before release, releasing inside can still trigger it. A release while disabled, a release outside or removal cancels the action. Keep the element ID stable while it represents the same action. Give a replacement action a distinct ID. [See the interruption tests](research.md#interrupted-button-presses).

This pairing covers the built-in text label. Set colors yourself for custom content. Shared toolbar surfaces and sheet openers retain their existing treatments.

Use `.disabled(true)` to let the default [disabled label follow the glass color](research.md#disabled-labels-and-button-rims). The treatment applies to standalone translucent buttons in the active window. Custom content, shared circles, sheet handoffs, inactive windows, opaque fallbacks and macOS Increase Contrast keep their existing text opacity.

To show [refraction over scrolling content](research.md#button-refraction-over-photographs-and-lines), paint the photograph or list first, then place the button above it in the same window. Keep the button fixed as the content moves. The renderer scales the bend with button height. No extra texture or scroll listener is required. The [continuous comparison](research.md#continuous-scrolling-behind-a-button) shows how the disabled label changes as each photograph passes underneath.

The renderer samples across the button and adjusts narrow grayscale edges automatically. To try the [optional Mac redraw request](research.md#contrast-across-a-button-and-redraw-timing), add one call after your existing state change in the scroll or drag handler.

```rust
// After updating the backdrop position in your event handler
cx.notify();
glassloom::request_glass_frame(window);
```

The function accepts `&Window`. It returns true when the active Mac view accepted a layer display request. On other platforms, hidden views and non-key windows, it returns false and GPUI keeps its usual scheduling. Always notify GPUI about the change. Call the helper once per input update and keep it out of render, layout and paint callbacks. It cannot guarantee when a frame will reach the screen.

Keep the default for motion where every intermediate position matters. In the [drag and wheel comparison](research.md#drag-and-wheel-events-behind-a-button), the Mac layer request roughly halved the median time to the recorded frame, but the capture missed 37 of 1,152 positions versus one with normal scheduling. The [Metal presentation trace](research.md#metal-presentation-after-a-scroll-reversal) confirmed that the optional request also skipped more positions on the display. A successful request only means AppKit accepted the hint. Measure both paths on the target display. Leave GPUI’s repeat submissions enabled. In the [sustained input study](research.md#sustained-input-and-idle-redraws), suppressing them in the probe sometimes left the window showing an earlier frame after scrolling stopped.

For a standalone button, [start the press on the rounded face](research.md#button-corners-and-drag-tracking). A press that begins in an empty corner stays inactive even if dragged inward. Once the press starts on the face, the entire rectangular bounds track the drag. Dragging out removes the pressed shading. Moving back in restores it and releasing inside fires once, including in a corner. Releasing outside cancels.

An ordinary pointer press leaves keyboard focus where it was. Sheet openers handle focus separately. While focused, Space fires on key-down and on repeats. Return stays available to the window’s default action. On macOS the button exposes its label, enabled state, focus and press action through AppKit. [Complete example](../crates/glassloom/examples/button.rs) · [SwiftUI comparison](research.md#desktop-glass-button)

For a window containing only buttons, give the first enabled button a stable focus handle and call `GlassButton::focus_for_navigation(&first, window, cx)` once when opening the window. Pass that same handle to `.track_focus(&first)`. If the host has no Tab bindings, attach the optional handler to the container in `render`.

```rust
div()
    .on_key_down(GlassButton::handle_tab)
    .child(route)
    .child(soundings)
```

These helpers respect macOS Keyboard Navigation when a focus request or Tab event arrives. They enable ordinary keyboard traversal on Linux. Tab moves forward and Shift-Tab moves backward through the window’s tab stops. Other shortcuts stay with the host. With Keyboard Navigation off, the helper leaves focus alone. Direct GPUI focus, accessibility requests and modal focus restoration remain separate. See [which button receives Space after a click](research.md#button-focus-after-a-click).

If the button becomes unavailable, keep its identity and set `.disabled(true)`. A focused button keeps its ring until focus leaves. It refuses Space, clicks and accessibility activation. Tab starts at the first enabled stop in the grid.

If the button leaves the view entirely, pass the same handle you used for `.track_focus(&self.route)` to `prepare_removal` **before** changing the view. For example, in the host’s update callback, use the following sequence.

```rust
GlassButton::prepare_removal(&self.route, window);
self.show_route = false;
cx.notify();
```

The helper remembers the old tab order and checks which stops survived the repaint. It leaves an explicit focus change alone. When the button returns, reuse its handle and let the current button keep focus. In the `button_sizes` example, focus Regular Route, then press D to disable it, R to remove it or E to restore it. See the [SwiftUI comparison and disabled Space exception](research.md#disabling-and-removing-a-focused-button).

If an update can remove the **last button**, use `GlassButton::prepare_removals` even for a single item. Store a separate `container` handle created once with `cx.focus_handle().tab_stop(false)`. Keep its element mounted while the list is empty. In a button-only view, prevent a background click from moving focus to the container.

```rust
// In render, attach the buttons to this persistent container.
div()
    .track_focus(&self.container)
    .on_mouse_down(MouseButton::Left, |_, window, _| window.prevent_default())
    .on_key_down(GlassButton::handle_tab)
    .children(buttons)
```

```rust
// Before changing the list, pass only the handles leaving in this update.
GlassButton::prepare_removals([&self.route, &self.soundings], &self.container, window);
self.show_pair = false;
cx.notify();
```

Focus follows the old tab order and wraps past missing controls. To choose a different surviving button, call `GlassButton::focus_for_navigation(&self.preferred, window, cx)` in the same update. If no stops survive, the container receives keys without a button ring. Bringing buttons back leaves Space idle until the user presses Tab.

Try the [button grid](../crates/glassloom/examples/button/grid.rs) with Keyboard Navigation enabled on Mac or in a Linux session. P removes the Regular row. W removes the last row and the first button. H removes the Regular row and focuses Small Route. X clears the grid. E restores it. [Compare these changes with SwiftUI](research.md#focus-after-removing-several-buttons).

Run the example below, or replace `button` with `button_sizes` to Tab through all five sizes and activate each with Space.

```sh
# macOS
cargo run --locked -p glassloom --example button
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example button
```

On a Linux desktop with AT-SPI active, the following checks the accessible role, label and action through a separate process. It reads the example's counter before and after the click. Install Python GObject bindings and the AT-SPI introspection package (`python3-gi` and `gir1.2-atspi-2.0` on Debian).

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --example button
"${CARGO_TARGET_DIR:-ports/linux/target}/debug/examples/button" &
python3 ports/linux/verify-button.py "$!"
```

## Add links and labels

Use `GlassLink` for a destination and `GlassLabel` for a name. This example uses a decorative dot. Supply your own GPUI icon and keep a descriptive title even when the layout hides it.

```rust
use glassloom::{GlassLabel, GlassLabelStyle, GlassLink, gpui::{div, prelude::*, px, rgb}};

let marker = div().size(px(14.)).rounded_full().bg(rgb(0xf25c2e));
div().flex().items_center().gap(px(12.))
    .child(GlassLabel::new("saved", "Bookmarks", marker)
        .style(GlassLabelStyle::TitleAndIcon))
    .child(GlassLink::new("project", "Glassloom", "https://github.com/cloakyard/glassloom"))
```

`TitleAndIcon` is the default. Use `TitleOnly` or `IconOnly` to hide one part. The title supplies the accessible name in all three layouts. Use a decorative, noninteractive icon.

By default, a link asks the operating system to open the supplied URL. Pass a trusted destination or replace the opener with `.on_open(|url, window, cx| { /* validate or route here */ })`. The replacement handles pointer, keyboard and accessibility activation. Keep the same ID when the URL changes. Use `.track_focus(&self.link_focus)` to follow focus and `.disabled(true)` to block activation and clear focus. With Keyboard Navigation enabled on Mac, Space activates a focused link. Return remains available to a parent shortcut.

On Windows, a link exposes its title as the UI Automation name and its destination as a read-only value. To try the three label styles, run `cargo run --locked -p glassloom --example button_sizes -- --links`. In the Windows example, Tab to Field notes and press Space. Press 2 to disable it, then click the background and press 7 to give the same link its replacement URL. The example intercepts every URL locally. See the [native comparison](research.md#links-and-labels) for focus, cancellation and the accessible names.

## Choose a default action

Use `GlassButtonStyle::Bordered` for a subdued capsule or `GlassButtonStyle::Plain` for an unframed label. Both respond to presses. Plain limits hit testing to the label box. The glass options are `Glass` and `GlassProminent`.

For a dialog with one default action, finish configuring the button with `.into_default_action()`. It returns the button and a bubbling key handler that share a callback. Attach the handler once to the common parent of the focusable controls.

```rust
use glassloom::{GlassButton, GlassButtonStyle, gpui::{div, prelude::*}};

let view = cx.weak_entity();
let (save, on_return) = GlassButton::new("save", "Save", move |_, cx| {
    let _ = view.update(cx, |view, cx| view.save(cx));
})
.disabled(!self.can_save)
.into_default_action();

div()
    .track_focus(&self.container)
    .on_key_down(GlassButton::handle_tab)
    .on_key_down(on_return)
    .child(GlassButton::new("details", "Details", show_details)
        .style(GlassButtonStyle::Plain))
    .child(save)
```

Supply your own `save` and `show_details` callbacks and a persistent `container` focus handle. Focus the container or a descendant when opening the dialog. Rebuild the pair together when availability changes. Remove both when the action leaves the layout. A text editor that consumes Return prevents it from reaching the parent. Avoid binding the same shortcut twice in a scope.

Space activates the focused button. Return, Shift-Return and repeated Return key-downs activate the default. Other modifier combinations remain available to the host. The handler ignores disabled actions, buttons presenting a sheet and toggles. The shortcut leaves the button’s appearance unchanged. Use a separate confirmation flow for destructive work.

```sh
cargo run --locked -p glassloom --example button_sizes -- --variants
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example button_sizes -- --variants
```

The [four-button comparison](research.md#button-variants) uses counters for every action, including Remove. On a 2× Mac run `./scripts/compare-button --variants`. Add `--keyboard-navigation` to temporarily enable the desktop setting for the focused replay and restore it on exit. Run `./scripts/compare-linux --button-variants` in each appearance with `GLASS_APPEARANCE=light` or `dark`.

## Emphasize an action

Use `.prominent(true)` on the primary action in a group. The modifier leaves the button’s size, accessibility role and action handler intact. The host still decides what Return does.

```rust
use glassloom::GlassButton;

let save = GlassButton::new("save", "Save", move |_, cx| {
    let _ = view.update(cx, |view, cx| view.save(cx));
})
.prominent(true)
.disabled(!can_save);
```

Here `view` is a weak handle to your view, `save` is your handler and `can_save` comes from your model. Disabled actions lose the accent. For persistent selection use `GlassButton::toggle`, which owns its own selected appearance and ignores this modifier.

```sh
cargo run --locked -p glassloom --example button_sizes -- --prominent
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example button_sizes -- --prominent
```

The [SwiftUI comparison](research.md#prominent-glass-button) covers the standard blue accent. macOS reads the system accent. Other platforms use blue. Expect differences on light backdrops and with custom accents.

On a 2× Mac with Keyboard Navigation off, use `./scripts/compare-button --prominent` for input and `./scripts/compare-button --prominent --tones` for the four backdrops. For focused replays, append `--keyboard-navigation` to the single-button command or run `./scripts/compare-button --prominent --sizes --keyboard-navigation`. This option temporarily changes the desktop setting and restores it on exit. On Linux, run `./scripts/compare-linux --button-prominent` and repeat with `GLASS_APPEARANCE=dark`.

## Group two toolbar buttons

For equal circular buttons, [`GlassToolbarGroup`](../crates/glassloom/src/toolbar_group.rs) lays out the controls and paints one shared surface behind them. Give the group a stable ID and each button its own ID and accessible name. The group computes its size from the diameter, button count and gaps.

```rust
use glassloom::{
    gpui::{App, Window, px},
    GlassButton, GlassToolbarGroup,
};

fn toolbar(
    gap: f32,
    decrease: impl Fn(&mut Window, &mut App) + 'static,
    increase: impl Fn(&mut Window, &mut App) + 'static,
) -> GlassToolbarGroup {
    GlassToolbarGroup::new("zoom-tools", px(44.))
        .gap(px(gap))
        .spacing(px(32.))
        .button(GlassButton::new("zoom-out", "Zoom out", decrease).content("−"))
        .button(GlassButton::new("zoom-in", "Zoom in", increase).content("+"))
}
```

The default gap is 8 pt and the default blending range is 32 pt. Negative gaps overlap the buttons, with the later button on top. Keep the gap greater than the negative diameter. Use `.axis(Axis::Vertical)` for a column. Set `.strength(value)` or `.opaque(true)` on the group. Buttons keep their own labels, focus handles, disabled states and callbacks.

Run the eight-button example to see the same surface expand and contract. Each number sets the gap in points. On a Mac with Accessibility access the [accessibility check](../evidence/interaction/toolbar-group/ax.json) focuses and presses each button and measures the seven distances between their reported bounds.

```sh
cargo run --locked -p glassloom --example toolbar -- --eight
./scripts/check-toolbar-access
```

Use `GlassSurface::horizontal_pair` and `GlassButton::on_shared_surface` directly for custom slot shapes. A shared group samples one backdrop, so use separate surfaces when later buttons need to refract earlier ones.

```sh
# macOS
cargo run --locked -p glassloom --example toolbar

# Linux, in an X11 or Wayland session
cargo run --locked --manifest-path ports/linux/Cargo.toml --example toolbar
```

The example starts at an 8 pt gap. Use its minus and plus buttons to change the gap by 4 pt. Replay both native appearances with `./scripts/compare-groups` in a graphical macOS session at 2× with standard contrast, motion and transparency. For the Linux window replay, run `./scripts/compare-linux --toolbar` and `GLASS_APPEARANCE=dark ./scripts/compare-linux --toolbar` with Docker running.

### Add a center reset button

For three equal buttons, add a third `.button(...)` to the group. For a custom host, use `horizontal_group(3, px(gap), px(32.))`. Set the container width to `px(3. * 44. + 2. * gap)`, give the center button a unique ID and use `.on_shared_surface(button)` on all three. For any uniform row, the width is the sum of the button widths and all intervening gaps. The first argument is a `u8`. Zero skips painting and one fills the host. The opaque fallback paints each member separately.

```sh
# Run the example after preparing the chosen port
cargo run --locked -p glassloom --example toolbar -- --three
cargo run --locked --manifest-path ports/linux/Cargo.toml --example toolbar -- --three
```

Use minus and plus to change both gaps together. The square button restores the initial 8 pt gap. Run `./scripts/compare-groups --three` for the SwiftUI comparison or `./scripts/compare-linux --toolbar --three` for the Linux accessibility and window checks. [Group layout](../crates/glassloom/examples/toolbar/pair.rs) · [Three-button measurements](research.md#three-button-toolbar)

### Stack buttons or vary their sizes

For equal buttons, use `vertical_group(count, gap, spacing)` and a centered flex column. Its height is the sum of all button heights and gaps. Keep the width equal to one button width.

For three circles of different sizes, use `circle_trio` with diameters in display order. It centers the circles across the row or column and divides the remaining length into two equal gaps. A 60 × 156 pt column fits 36, 60 and 44 pt buttons with 8 pt gaps.

```rust
use glassloom::{GlassMaterial, GlassSurface, gpui::{Axis, px}};

let glass = GlassSurface::new(GlassMaterial::Regular, px(30.))
    .circle_trio(Axis::Vertical, [px(36.), px(60.), px(44.)], px(32.));
```

Place `glass` first in a relative container with `.flex().flex_col().items_center().w(px(60.)).h(px(156.)).gap(px(8.))`. Follow it with three buttons, each using `.on_shared_surface(size(d, d))` for its own diameter. For a row, use `Axis::Horizontal`, omit `.flex_col()` and swap the width and height. The last argument controls blending. Each diameter sets its own corner radius. A zero, negative or nonfinite diameter or an undersized host skips painting. Use the same dimensions for opaque mode.

```sh
cargo run --locked -p glassloom --example toolbar -- --vertical
cargo run --locked -p glassloom --example toolbar -- --mixed
```

On Linux, replace `-p glassloom` with `--manifest-path ports/linux/Cargo.toml`. Pass either layout flag to `./scripts/compare-groups` on macOS or `./scripts/compare-linux --toolbar` for the Linux replay. [Working layout](../crates/glassloom/examples/toolbar/pair.rs) · [SwiftUI comparisons](research.md#vertical-and-mixed-size-toolbars)

### Set each gap independently

Use `circle_trio_with_gaps` to move the middle button while the outer buttons stay fixed. The two gaps run from left to right or top to bottom. A negative gap overlaps adjacent circles. The last argument controls how far the glass blends across a gap.

```rust
use glassloom::{GlassMaterial, GlassSurface, gpui::{Axis, px}};

let glass = GlassSurface::new(GlassMaterial::Regular, px(30.))
    .circle_trio_with_gaps(
        Axis::Horizontal,
        [px(36.), px(60.), px(44.)],
        [px(-8.), px(8.)],
        px(32.),
    );
```

Place the surface first in a 140 × 60 pt relative flex row with centered cross-axis alignment and zero flex gap. Wrap each button in `div().flex_none()`. Give the second wrapper `.ml(px(-8.))` and the third `.ml(px(8.))`. For a column, swap the dimensions, use `Axis::Vertical` and `.flex_col()`, and change both margins to `.mt()`.

Call `.on_shared_circle(diameter)` on each `GlassButton`. The last circle painted under the pointer receives the press. Its transparent corners let clicks reach a circle behind it. Dragging outside and releasing cancels the action. Moving back inside before release restores it.

The group spans the sum of the diameters and both signed gaps. Center the button wrappers along the main axis if the host is larger. An undersized host, invalid diameter, nonfinite gap or overlap as large as the smaller neighbor skips surface painting.

```sh
cargo run --locked -p glassloom --example toolbar -- --uneven
cargo run --locked -p glassloom --example toolbar -- --uneven-vertical
```

Minus and plus move the middle button by 4 pt. The square restores the original position. Use the same flags with `./scripts/compare-groups` on macOS or `./scripts/compare-linux --toolbar` on Linux. [Working layout](../crates/glassloom/examples/toolbar/pair.rs) · [Overlap and drag measurements](research.md#uneven-gaps-and-overlapping-buttons)

### Check the curve of a join

The renderer applies the curve change automatically. Rerun the preparation script for your backend before rebuilding. The surface API and button layout stay the same.

With NumPy and Pillow 10.1 or newer installed, run `python3 scripts/verify-contours.py evidence/interaction/contours` to regenerate the comparison sheets and scores. To test your own build, run `./scripts/compare-groups --mixed` and `./scripts/compare-groups --vertical` in sequence. Put the two printed output directories in one folder as `mixed` and `vertical`. Pass that parent to the verifier. It compares both GPUI versions against one SwiftUI reference per layout and appearance. [Join curvature and shading](research.md#join-curvature-and-shading)

### Keep the toolbar rim visible

Active Regular groups now draw a thin outer edge. The effect needs up to 1 pt of room around the group at 1× and 2×. If a parent clips the toolbar tightly, add the space to that parent. Keep the lens dimensions, button margins and hit areas unchanged.

To reproduce the [rim and highlight comparison](research.md#toolbar-rim-and-highlights), run `python3 scripts/verify-rim.py evidence/interaction/rim --linux` with NumPy and Pillow 10.1 or newer. This reads saved windows from both platforms. For a new Mac run, collect `./scripts/compare-groups` results for `--mixed`, `--vertical`, `--uneven` and `--uneven-vertical` under those four names without the leading dashes. Pass their parent directory to the verifier and omit `--linux` unless you also collected compositor captures. Compare on the same display profile as the baseline.

### Scroll content behind the toolbar

Paint the scrolling content first, then the shared surface, then the buttons. Keep the surface and buttons outside the scrolling subtree if they should stay fixed. Invalidate the view when the backdrop changes. Rebuild after running the preparation script for your platform. The revised bend applies automatically to active Regular groups. [Refraction measurements and playback](research.md#refraction-under-moving-content)

On macOS, run these comparisons one at a time in a graphical session. Keep both fixture windows in focus when they appear. Use the same macOS build and display profile as the archived baseline for the texture sweeps.

```sh
./scripts/compare-groups --texture
./scripts/compare-groups --texture-vertical
./scripts/compare-groups --scroll
```

To check the archived results without opening windows, use Python with NumPy and Pillow with WebP support. Add `--video` to the scroll verifier to regenerate the half-speed clips with FFmpeg.

```sh
python3 scripts/verify-texture.py evidence/interaction/refraction/texture --texture
python3 scripts/verify-texture.py evidence/interaction/refraction/texture-vertical --texture-vertical
python3 scripts/verify-texture.py evidence/interaction/refraction/legacy --legacy
python3 scripts/verify-scroll.py evidence/interaction/refraction/scroll
```

### Overlap independent groups

Use a separate surface for each toolbar that should keep its own outline. Paint each surface followed by its controls, then paint the next group. Draw any indicator that must remain sharp after both groups. The last group covers part of the earlier one. The dark overlap still shows a color difference from SwiftUI. [Compare scrolling text, photos and overlapping groups](research.md#scrolling-text-photographs-and-separate-groups)

Run the three Mac probes from the repository root on the same build and display profile as the baseline. Each needs a key 2× window at standard contrast with Reduce Motion and Reduce Transparency off. The probe reads its backdrops from `reference/groups`. Applications using the crate do not need these files.

```sh
./scripts/compare-groups --text
./scripts/compare-groups --photo
./scripts/compare-groups --layers
```

Regrade the saved runs on any platform with the same Python dependencies. Pass `--video` to either scrolling verifier to encode the half-speed comparison with FFmpeg.

```sh
python3 scripts/verify-content.py evidence/interaction/content/text --text
python3 scripts/verify-content.py evidence/interaction/content/photo --photo
python3 scripts/verify-content.py evidence/interaction/content/layers --layers
```

### Compare live text and new photographs

Use the same paint order for real text and images. Keep text in GPUI’s layout tree, place fixed controls outside the scrolling content and repaint when the content moves. For comparisons, use the same font, size, line height, raster scale and image color profile in both applications. [Live type and layered glass measurements](research.md#live-type-and-layered-glass)

On a matching Mac, run these probes separately. The first checks both paint orders on three photos and live type. The second scrolls text drawn independently by each app, then reverses direction. Keep the preceding `--text` fixture as a control for differences in text rendering.

```sh
./scripts/compare-groups --field
./scripts/compare-groups --live-text
```

Regrade the checked-in captures without opening windows. Add `--video` to a live text command to generate horizontal and stacked half-speed clips with FFmpeg.

```sh
python3 scripts/verify-content.py evidence/interaction/field --field
python3 scripts/verify-content.py evidence/interaction/live-text --live-text
python3 scripts/verify-content.py evidence/interaction/live-text/repeat --live-text
```

### Check scroll pauses and fine lines

The Regular material adapts to isolated details in the painted backdrop. Use the same surface API for layered groups. Keep the intended paint order and place any content that must stay sharp after both groups. No extra timer or blur pass is needed.

Run these commands separately in the same key 2× Mac session as the other toolbar checks. The first records both a stream and independent stills during pauses. Keep those measurements separate because SwiftUI’s light results depend on the capture method. The second compares 1, 2, 4 and 8 pt lines against backgrounds without a line. [Fine line measurements](research.md#fine-lines-through-two-layers)

```sh
./scripts/compare-groups --settle
./scripts/compare-groups --lines
```

Regrade the saved runs without opening windows. The last command uses the photo captures from immediately before and after the line adjustment.

```sh
python3 scripts/verify-content.py evidence/interaction/settle --settle
python3 scripts/verify-content.py evidence/interaction/settle/repeat --settle
python3 scripts/verify-content.py evidence/interaction/lines --lines
python3 scripts/verify-content.py evidence/interaction/lines/photos --field
```

### Animate the gap

Store `GlassPairMotion::new(px(8.))` in the host view. On each command, call `set_target` and notify the view. For repeated presses, calculate the next value from `target()` so that each click counts even while the buttons are moving. During render, pass `f32::from(self.motion.gap(window, cx))` as the first argument to the `toolbar` helper above. That one sample drives both the glass and the controls.

Changing the target during a transition starts a new smooth spring from the last displayed gap. The helper requests frames until the gap settles. It jumps to the target when macOS Reduce Motion or the Linux GPUI app’s motion flag is enabled. Call `finish()` after setting the target for an immediate layout change. [Animated example](../crates/glassloom/examples/toolbar.rs) · [Motion implementation](../crates/glassloom/src/pair_motion.rs)

Use `./scripts/compare-groups --motion` under the same conditions as the settled comparison. With the desktop preference off, `--reduced` exercises an app-level request for immediate changes in both windows. With macOS Reduce Motion already enabled, `--system-reduced` checks the system preference and the SwiftUI environment. Set `PYTHON` to an environment with NumPy and Pillow with WebP support. To grade the saved frames again, run `python3 scripts/verify-group-motion.py evidence/interaction/group-motion/retarget`. Run `python3 scripts/verify-group-motion.py evidence/interaction/group-motion/reduced-system --system-reduced` to check the saved system replay without changing any settings. Add `--video` to regenerate the quarter-speed clips with FFmpeg and a recent Pillow version. [Motion measurements](research.md#toolbar-motion-and-interruption)

## Add a segmented picker

`GlassSegmentedPicker` shows one choice from a list of text labels. Give it a stable ID, an accessible group name, the options in display order, and the selected index. Store the index in your view. The callback receives the new index once per change.

```rust
use glassloom::{gpui::{div, prelude::*}, GlassSegmentedPicker};

let view = cx.weak_entity();
let picker = GlassSegmentedPicker::new(
    "range", "Range", ["Near", "Mid", "Far"], self.selected,
    move |index, _, cx| {
        let _ = view.update(cx, |view, cx| {
            view.selected = index;
            cx.notify();
        });
    },
);
div().child(picker)
```

Dragging previews the segment under the pointer. Releasing inside commits the choice. Releasing outside cancels. Left and Right move the keyboard focus ring and wrap at either end. Space selects the focused segment. An out-of-range index leaves every option unselected, as the preview does when the strength slider sits between presets.

The default track follows the measured translucent Mac control. Call `.strength(fraction)` to paint the app’s Clear–Regular–Frosted material behind it. Use `.opaque(reduce_transparency)`, `.disabled(is_disabled)`, `.accent(color)`, or `.track_focus(&handle)` to supply host settings. Each option gets the same width, based on the longest label. [Complete example](../crates/glassloom/examples/picker.rs) · [Native comparison](research.md#desktop-segmented-picker)

```sh
# macOS
cargo run --locked -p glassloom --example picker
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example picker
```

Run `./scripts/compare-picker` in the same graphical macOS environment as the button replay. Use the blue system accent for the image checks. The fixture makes SwiftUI’s mounted segmented control the first responder for the keyboard sequence. On a Linux desktop with AT-SPI active, run `python3 ports/linux/verify-picker.py PID` against a freshly launched picker example to verify the radio roles, selected state and click action.

## Add a checkbox

For one item, pass a Boolean to `GlassCheckbox::new`. For a group, derive the checkmark from the items each time the view renders. A dash means the values disagree. Clicking the dash asks the host to select every item. Clicking again clears them all.

```rust
use glassloom::{CheckState, GlassCheckbox};

// Inside Render, with self.items: Vec<bool>.
let view = cx.weak_entity();
let state = CheckState::from_values(self.items.iter().copied());
GlassCheckbox::new("all", "Soundings", state.unwrap_or_default(), move |checked, _, cx| {
    let _ = view.update(cx, |view, cx| {
        view.items.fill(checked);
        cx.notify();
    });
})
.disabled(state.is_none())
```

An empty group has no aggregate value. This example displays it unchecked and disabled. The label is clickable. Use `.labels_hidden(true)` to show just the box while keeping its accessible name. Use `.accent(color)` to override the selected fill. For keyboard navigation, pass a stable handle to `.track_focus(&handle)` and use your window’s Tab bindings or `GlassButton::handle_tab` at the root. A window with one checkbox can call `GlassButton::focus_for_navigation` for initial focus.

```sh
cargo run --locked -p glassloom --example checkbox
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example checkbox
```

Try the [group example](../crates/glassloom/examples/checkbox.rs) and [compare it with SwiftUI](research.md#desktop-checkbox). The checkbox keeps its 16-point shape during a press. Moving outside cancels the highlight and moving back restores it.

Run `./scripts/compare-checkbox` on a 2× Mac with the button replay permissions, blue accent and standard display accessibility settings. The optional `--keyboard-navigation` flag temporarily enables Keyboard Navigation for the replay and restores the prior preference on exit. On Linux, run `./scripts/compare-linux --checkbox` and repeat with `GLASS_APPEARANCE=dark` for both compositors and scales.

## Add a toggle button

Use `GlassButton::toggle` for a setting that should stay highlighted after a click. It accepts a Boolean or the same `CheckState` as a checkbox. Keep the value in the host view and use a stable ID.

```rust
use glassloom::GlassButton;

let view = cx.weak_entity();
GlassButton::toggle("soundings", "Soundings", self.soundings, move |on, _, cx| {
    let _ = view.update(cx, |view, cx| {
        view.soundings = on;
        cx.notify();
    });
})
```

The regular-size button shows an accent when selected. Off and mixed look alike, as in the [SwiftUI comparison](research.md#glass-toggle-button). Use a checkbox when people need to see a mixed selection. For groups, derive the state with `CheckState::from_values` and apply the requested Boolean to every item. The button supports `.control_size(...)`, `.track_focus(...)`, `.disabled(...)` and `.strength(...)`. Strength controls the glass behind the unselected label. The selected face uses the accent color.

```sh
cargo run --locked -p glassloom --example checkbox -- --button
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example checkbox -- --button
```

The [example](../crates/glassloom/examples/checkbox.rs) starts with one of two options selected. Click Soundings to select both, then press and drag away to cancel the next change. Use `./scripts/compare-checkbox --button` on a 2× Mac with the checkbox replay setup. Run `./scripts/compare-linux --checkbox --button` in both appearances to exercise the Linux example.

## Add a glass switch

Use `GlassSwitch` for one Boolean setting. Keep the value in your view, supply a stable element ID and give the switch a name that makes sense to a screen reader. Place the visible label alongside it. In the view’s render method, return the control or add it as a child.

```rust
use glassloom::GlassSwitch;

let view = cx.weak_entity();
GlassSwitch::new("soundings", "Soundings", self.selected, move |on, _, cx| {
    let _ = view.update(cx, |view, cx| {
        view.selected = on;
        cx.notify();
    });
})
```

Click or press Space while focused to toggle. During a drag, crossing the midpoint changes the preview. The callback runs on release if the value changed. Dragging back to the original side cancels the change. Releasing past the far end can still commit. Allow room around the 54 × 24 pt track for the lifted thumb, which extends outside the hit area.

For a drag, the pointer’s position at release decides which side wins, even if the last movement event pointed the other way. Escape leaves a held drag active. Removing the switch cancels it, even when you put it back with the same ID before release.

Disabling the switch cancels a pending gesture by default. To follow the [Mac switch during a temporary interruption](research.md#switch-release-and-interruption), use `.finish_drag_when_disabled(true)`. A drag that already began can then request a change on release **even while disabled**. The thumb turns white on the preview side while disabled and lifts again if you re-enable it before release. New presses, Space and accessibility clicks stay blocked. Keep the default when disabling must prevent any further callback.

The thumb uses Clear by default. Pass your app’s fraction to `.strength(fraction)` for the continuous Clear–Regular–Frosted scale. Use `.opaque(true)` for reduced transparency, `.accent(color)` for a custom tint and `.disabled(true)` to block interaction. Supply a stable `.track_focus(&handle)` if your view needs to focus the switch. On macOS, system Reduce Motion keeps the white thumb and lets it slide without lifting or stretching. On Linux the reduced setting skips travel as well. Use `.reduce_motion(true)` on either platform to disable animation locally. Passing `false` still respects the system setting.

```sh
# macOS
cargo run --locked -p glassloom --example switch
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example switch
```

[Complete example](../crates/glassloom/examples/switch.rs) · [Native comparison](research.md#desktop-glass-switch) · [Replay switch motion](#replay-switch-motion)

Run `./scripts/compare-switch` with the button replay’s macOS permissions on a 2× display with blue accent, standard contrast, transparency and motion. Leave both windows focused during their turns. The script prints the capture directory. With NumPy and Pillow installed, use `python3 scripts/verify-switch.py evidence/interaction/switch` to check the saved run offline. Add `--video` with FFmpeg and Pillow 10.1 or newer to regenerate both half-speed clips. For fresh Linux accessibility and pixel checks, run `./scripts/compare-linux --switch` and `GLASS_APPEARANCE=dark ./scripts/compare-linux --switch` with Docker.

Use `./scripts/compare-switch --travel` to compare [repeated crossings](research.md#repeated-switch-crossings) against SwiftUI. Add `--reverse` to capture GPUI first. To compare two builds, use `./scripts/compare-switch --travel --previous /path/to/earlier-probe`. Both probes need the same travel replay. For the saved series, run `python3 scripts/verify-switch-travel.py evidence/interaction/switch/travel --series --check-recorded`. Add `--video` to regenerate the quarter-speed clips. On Linux, use `./scripts/compare-linux --switch --drag` in both appearances.

For [quick turns from both sides](research.md#short-switch-turns-and-reflections), run `./scripts/compare-switch --braking`. To compare two springs, build both probes with the current Swift replay and pass `--previous /path/to/earlier-probe` after `--braking`. For the saved study, run `python3 scripts/verify-switch-braking.py evidence/interaction/switch/braking/paired --check-recorded`. Add `--video` to rebuild the clips. The separate `--turns` mode of the travel grader covers the rejected stronger spring. It reports the missed target even when the recorded files verify.

For a [second set of switch timings](research.md#switch-stretch-through-a-turn), freeze the same two builds and run `./scripts/compare-switch --holdout --reverse --previous /path/to/earlier-probe`. This changes the delays to 120, 190 and 280 ms and reverses capture order. Both builds need the replay with holdout support. Compare position and rim width separately. To inspect the archived trials, use the following commands.

```sh
turns=evidence/interaction/switch/stretch
python3 scripts/verify-switch-braking.py "$turns/matched" --check-recorded
python3 scripts/verify-switch-braking.py "$turns/holdout" --holdout --check-recorded
```

To check the dark edge against a second background, run `./scripts/compare-switch` for each build. Use `python3 scripts/verify-switch-rim.py evidence/interaction/switch/braking --check-recorded` for the archive. The `--plum BEFORE AFTER` option takes two ordinary comparison directories and writes the captured plum holds into a working copy of the study. Linux startup uses the settled pixels from a separate drag replay at the matching appearance and scale.

To check the [last movement after release](research.md#switch-release-and-final-pixels), run `./scripts/compare-switch --settle`. Add `--reverse` to change capture order, then optionally `--previous /path/to/earlier-probe` to compare builds. Both probes need the current replay driver and view render counter. For Linux, run `./scripts/compare-linux --switch --settle` and repeat with `GLASS_APPEARANCE=dark`.

To verify the saved releases without changing desktop settings, run the commands below. Add `--video` to the Mac command to regenerate the magnified clips with FFmpeg.

```sh
study=evidence/interaction/switch/settle
python3 scripts/verify-switch-settle.py "$study" --check-recorded
for theme in light dark; do
  python3 scripts/verify-switch-settle.py "$study/linux/$theme" --linux "$theme" --check-recorded
done
```

On the Linux preview, a visible switch that can lift asks GPUI to prepare glass in the background after the first frame. A switch added after a menu can reuse its prepared surface shader. Opaque, disabled and motion-free switches skip the request. If a [press arrives during startup](research.md#first-switch-press-on-linux), the thumb follows the same spring and lift with a translucent fill and outline while the renderer prepares the lens. This temporary fill has no backdrop blur or refraction. When the switch is the first control to request glass on software Vulkan, the worker prepares a [smaller lens shader](research.md#faster-switch-refraction-on-software-vulkan). If the first draw stalls the window, the rising fade can take longer to complete. Pointer travel and release keep their original timing. No app timer or extra callback is needed.

Use `./scripts/compare-linux --switch --first-press` to capture a first press and a repeat after the window has been visible for a second. Add `--cold` to skip preparation in the test binary. Append `--immediate` to either command to remove the pause. Use `--startup` instead to connect the pointer while the window opens, or `--startup-turn` to drag right, reverse and release before the long holds. Use `GLASS_APPEARANCE=dark` for the dark recordings. The verifier uses the measurement Python environment and the archived SwiftUI and Metal recordings.

Use `./scripts/compare-switch --lifecycle` for six Mac release cases. Add `--drag` after `--switch` in both Linux commands for timed pointer checks. To explore manually, append `-- --study` to either example command. While dragging, press D to disable and cancel, F to disable and allow completion, R to remove or E to restore. S toggles the local motion override.

For the [interruption comparison](research.md#switch-reversals-and-reduce-motion), run `./scripts/compare-switch --interrupts` with standard motion. Use `./scripts/compare-switch --system-reduced` in a Mac session with Reduce Motion already enabled. Neither command changes the desktop preference. To recheck the saved runs and the separate iPhone simulator reference, use the following commands. Add `--video` to the first command to rebuild the paired Mac clips.

```sh
python3 scripts/verify-switch-motion.py evidence/interaction/switch/interruptions --paired
python3 scripts/verify-touch-switch.py evidence/interaction/switch/ios
python3 scripts/verify-switch-lifecycle.py evidence/interaction/switch/lifecycle --check-recorded
for theme in light dark; do
  python3 scripts/verify-switch-drag.py evidence/interaction/switch/lifecycle/linux/$theme "$theme" --check-recorded
done
```

## Add a glass menu

Use a stable ID for each menu and a short, single-line label for each command. Return the builder as a child of your view. The action receives the current GPUI window and app. Keep the result in your view, as in the [complete example](../crates/glassloom/examples/menu.rs).

```rust
use glassloom::GlassMenu;

GlassMenu::new("layers", "Layers")
    .item("Depth contours", |_, _| println!("Toggle contours"))
    .disabled_item("Currents")
    .item("Soundings", |_, _| println!("Toggle soundings"))
    .separator()
    .item("Reset view", |_, _| println!("Reset"))
```

Click or press Space to open. Up and Down skip disabled rows and stop at the ends. Press Return to run the highlighted command. Drag between rows in an open menu to choose on release. Moving off the panel clears the highlight. Escape and an outside click dismiss the menu. The trigger keeps keyboard focus unless your action moves it.

Use `.submenu` to group commands. The closure builds a `GlassMenuItems` list, so it can contain more submenus, disabled commands and dividers. An empty list becomes a disabled row. The same builder works with `.open_at` on a row context menu.

```rust
use glassloom::GlassMenu;

GlassMenu::new("layers", "Layers")
    .submenu("Style", |style| {
        style.item("Ink", |_, _| println!("Ink"))
            .separator()
            .submenu("Weight", |weight| {
                weight.item("Fine", |_, _| println!("Fine"))
                    .disabled_item("Medium")
                    .item("Heavy", |_, _| println!("Heavy"))
            })
    })
    .strength(0.35)
```

Each panel inherits the same glass strength, window calibration, accent and opaque fallback. Hover over a parent row or press Right or Return to open it. Left and Escape return one level. Selecting a command closes every panel before the action runs. You can hold the trigger, move through the open panels and release over a command. When moving diagonally toward an open panel, you can cross adjacent rows without closing the panel. Pause over another row to select it.

Type a prefix in the active panel to highlight a command. Repeating the initial cycles through matches. A pause longer than 750 ms starts a new prefix. Home and End select the first and last available commands. Try the [three-level example](research.md#nested-menu-commands) by appending `-- --submenus` to a command below.

Pass a stable `.track_focus(&handle)` to focus the trigger from your view. The popup stays inside the GPUI window and can scroll when space is limited. Use `.strength(fraction)` on the panel for Clear (0), Regular (0.5, the default) or Frosted (1), including intermediate values. Set `.opaque(true)` for a solid fallback, `.accent(color)` for the highlight or `.disabled(true)` to disable the trigger.

```sh
# macOS
cargo run --locked -p glassloom --example menu
# Windows
cargo run --locked -p glassloom --features windows-glass --example menu
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example menu
```

For a [native comparison](research.md#desktop-glass-menu), use a 2× Mac with Keyboard Navigation on, blue accent and standard contrast, motion and transparency. Run `./scripts/compare-menu` with the button replay’s recording permissions. Keep the test windows in front. The optional `--keyboard-navigation` flag uses Accessibility permission to enable the desktop preference temporarily and restore it after the SwiftUI captures. The default leaves system settings alone.

For the three-level variant, run `./scripts/compare-menu --tree` under the same conditions. The replay opens Style and Weight, returns to the parent, reopens Weight, skips Medium and chooses Heavy. It reopens Layers, types “so” and presses Escape. The [grader](../scripts/verify-menu-native-tree.py) saves each application's action counts, visible focus ring, highlight bounds and image differences in `results.json` before reporting any mismatches. This comparison is ready for a native recording.

Windows UI Automation clients can invoke the menu button, focus an enabled command to highlight it, then press Return or invoke it directly. Escape closes the menu and returns focus to the trigger. [Windows comparison](research.md#windows-menu-activation)

On Linux software Vulkan, a visible, enabled glass trigger can [prepare the first panel](research.md#first-menu-opening-on-linux) automatically. Opaque menus and Reduce Transparency skip that work. If a switch and a menu request preparation in the same frame, one worker prepares the lifted switch lens first, then the menu. You can [place them in either paint order](research.md#menus-and-switches-in-one-window) or [reveal one control later](research.md#controls-that-appear-later). The renderer prepares only missing variants. The panel uses the current window calibration when it opens.

Recheck saved captures with NumPy and Pillow 10.1 or newer. Use Docker for a fresh Linux run.

```sh
python3 scripts/verify-menu.py evidence/interaction/menu
python3 scripts/verify-menu.py evidence/interaction/menu/linux/light --linux light
python3 scripts/verify-menu.py evidence/interaction/menu/linux/dark --linux dark
./scripts/compare-linux --menu
GLASS_APPEARANCE=dark ./scripts/compare-linux --menu
```

## Present a confirmation sheet

Keep an `Option<GlassSheet>` and a stable opener `FocusHandle` in your view. Give the opener that handle with `.track_focus(&self.opener)`. In the opening action, create one presentation and notify the view.

```rust
self.sheet = Some(GlassSheet::present(&self.opener, window, cx).strength(0.5));
cx.notify();
```

Omit `.strength()` for the solid face of a standard macOS sheet. For glass, pass the app’s Clear–Regular–Frosted fraction. The paired captures cover Regular at 0.5. Use the solid face for reduced transparency. Change the secondary label with `.cancel_label("Go back")`.

Place the sheet last inside a relative container that fills the window. Disable background commands, including keyboard shortcuts and accessibility actions, while it is open. The [complete example](../crates/glassloom/examples/sheet.rs) uses `.presenting_sheet(self.sheet.as_ref())` on its `GlassButton` opener. This blocks input immediately and keeps the opener’s ring visible during entry. The overlay blocks pointer input to the underlying view. This is a window-local confirmation with two actions.

```rust
let view = cx.weak_entity();
root.when_some(self.sheet.as_ref(), |root, sheet| {
    root.child(sheet.confirmation(
        "Reset view?", "Restore the original map position.", "Reset",
        move |action, _, cx| {
            let _ = view.update(cx, |view, cx| {
                view.sheet = None;
                if action == SheetAction::Confirm {
                    view.reset_map();
                }
                cx.notify();
            });
        },
    ))
})
```

Import `GlassSheet` and `SheetAction` from `glassloom`. Keep rendering the sheet during dismissal. At the end of the animation the callback receives one result and must remove the sheet. Keyboard input moves to the sheet as it opens. Cancel takes focus once the sheet settles. Tab and Shift-Tab cycle through the actions. Space activates the focused button, Return confirms and Escape cancels. Clicking outside leaves the sheet open. The opener regains focus before the callback. If your callback needs a particular destination, focus it there. Otherwise, when the opener disappears or becomes disabled, the sheet follows the original tab order to the next surviving control, wrapping once. If none of the recorded controls remain, it tries the first available stop in the repainted window. With no stops, focus clears.

Keep the opener’s focus handle stable and call `.presenting_sheet(self.sheet.as_ref())` on every render, including when the sheet is absent. This lets Space during dismissal reopen the sheet once. The queued action only runs if the window is active and that same opener is still focused and enabled. It never activates the fallback control.

```sh
# macOS
cargo run --locked -p glassloom --example sheet
# Windows
cargo run --locked -p glassloom --features windows-glass --example sheet
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example sheet
```

On Windows, a confirmation sheet exposes Cancel and the primary action inside a named pane. Wire both to the same dismissal callback so pointer, keyboard and assistive activation update the same state. To replay both the standard and explicit Regular backgrounds, run the Windows example above with `-- --study`. [Windows comparison](research.md#windows-sheet-dismissal)

Run `./scripts/compare-sheet` for a [SwiftUI comparison](research.md#desktop-confirmation-sheet) on a 2× Mac with the same permissions and settings as the menu replay. With Keyboard Navigation off, the optional `--keyboard-navigation` flag temporarily enables it and restores the original setting after the native run. The default leaves settings alone. Recheck saved runs with NumPy and Pillow 10.1 or newer. Fresh Linux runs require Docker.

```sh
python3 scripts/verify-sheet.py evidence/interaction/sheet
python3 scripts/verify-sheet.py evidence/interaction/sheet/linux/light --linux light
python3 scripts/verify-sheet.py evidence/interaction/sheet/linux/dark --linux dark
./scripts/compare-linux --sheet
GLASS_APPEARANCE=dark ./scripts/compare-linux --sheet
```

### Nest a confirmation inside a review sheet

Run the [two-level example](../crates/glassloom/examples/sheet/nested.rs) from the repository root.

```sh
# macOS
cargo run --locked -p glassloom --example nested_sheet
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example nested_sheet
```

Open Map options, press Tab to reach Review and press Space. Escape dismisses the child and puts focus back on Review. Press Space again, then Return to confirm. The parent stays open. To simulate a disappearing opener, press Forward Delete while the parent is active, then Escape. Focus moves to Layers. Tab wraps to Places.

Store the parent and child as separate `Option<GlassSheet>` fields. Keep background controls disabled for the parent’s entire lifetime. Render only the top sheet so the hidden actions leave the keyboard and accessibility trees.

1. Call `parent.review(title, message, label, on_review, on_cancel)`. The primary action supplies a new child to `on_review(child, window, cx)`. Store it, keep the parent and notify the view. The child inherits the parent’s glass strength and local motion preference. GPUI draws an inactive copy of the parent during travel, so the host still renders only the child.
2. While the child exists, render `child.confirmation(...)`. Handle the result, clear only the child and notify the view. The parent resumes with its primary action focused.
3. Clear the parent in `on_cancel(window, cx)` and notify the view. This restores focus to the host. If the app needs a different destination, set focus inside that callback.

To reproduce the [nested sheet comparison](research.md#nested-review-and-confirmation), use the same Mac settings as the single sheet. The Linux commands run X11 and Wayland at both scales.

```sh
./scripts/compare-sheet --nested
./scripts/compare-linux --sheet --nested
GLASS_APPEARANCE=dark ./scripts/compare-linux --sheet --nested
python3 scripts/verify-sheet-nested.py evidence/interaction/sheet/nested
python3 scripts/verify-sheet-nested.py evidence/interaction/sheet/nested/linux/light --linux light
python3 scripts/verify-sheet-nested.py evidence/interaction/sheet/nested/linux/dark --linux dark
```

### Restore focus after removing several controls

Use stable focus handles for the host buttons. Keep the sheet mounted independently of the opener so removing a button does not remove the dialog. The sheet saves weak references to the original tab stops when it opens. After the callback and repaint, it skips removed handles. The fallback receives focus only. It takes a separate Space to activate it.

Try the [four-button comparison](research.md#focus-after-multiple-removals) with the nested example. Open Map options and press Forward Delete to remove Map options and Layers together. Press Escape. Route gains focus, Space activates it and Tab wraps to Places.

```sh
GLASS_SHEET_RECOVERY=1 cargo run --locked -p glassloom --example nested_sheet
```

Use the same Mac display and Keyboard Navigation settings as the nested replay. The last three commands recheck saved captures offline.

```sh
./scripts/compare-sheet --recovery
./scripts/compare-linux --sheet --recovery
GLASS_APPEARANCE=dark ./scripts/compare-linux --sheet --recovery
python3 scripts/verify-sheet-recovery.py evidence/interaction/sheet/recovery
python3 scripts/verify-sheet-recovery.py evidence/interaction/sheet/recovery/linux/light --linux light
python3 scripts/verify-sheet-recovery.py evidence/interaction/sheet/recovery/linux/dark --linux dark
```

### Check sheet motion

The sheet follows the system motion preference when rendered. Use `.reduce_motion(true)` on the presentation to skip travel and fades locally. Passing `false` still respects the system preference. Pressing Escape during entry lets the sheet finish opening before it closes. An early pointer dismissal can still reverse from the current position. The first dismissal wins.

Record the [motion and focus comparison](research.md#sheet-motion-and-focus) with the same 2× display and permissions as the settled replay. Run the first command with Reduce Motion off and the second in a session with it on. Neither command changes that preference. Append `--keyboard-navigation` if the native control needs temporary keyboard access.

```sh
./scripts/compare-sheet --motion
./scripts/compare-sheet --system-reduced
python3 scripts/verify-sheet-motion.py evidence/interaction/sheet/motion --paired
```

The last command checks the saved frames with NumPy and Pillow. Add `--video` with FFmpeg and Pillow 10.1 or newer to regenerate the half-speed clips. To save a fresh raw run as lossless frames, pass its capture directory to the verifier with `--pack DEST`. Add `--system-reduced` for a reduced run. Use sibling `standard` and `reduced` destinations for a paired comparison.

### Check nested sheet motion

The confirmation slides down over the review sheet. The backdrop stays dimmed once throughout the transition. With Reduce Motion on, the contents change in place. Keep the child in your view until the result callback fires. Returning focus to Review and revealing the parent happen automatically when the callback removes the child and notifies the view.

Use the same settings as the [single sheet replay](research.md#sheet-motion-and-focus). Record the first run with Reduce Motion off and the second with it on. Neither command changes the system motion setting. Append `--keyboard-navigation` for temporary keyboard access if needed.

```sh
./scripts/compare-sheet --nested --motion
./scripts/compare-sheet --nested --system-reduced
python3 scripts/verify-nested-motion.py evidence/interaction/sheet/nested/motion --paired
```

The last command rechecks the [saved comparison](research.md#nested-sheet-motion) offline. Add `--video` to rebuild both half-speed clips with FFmpeg. To compare fresh runs, put their capture directories under `standard` and `reduced` in the same folder. Pass that folder to the verifier with `--paired --pack DEST` for lossless storage.

### Interrupt a nested confirmation

Leave the child mounted until its result callback runs. If Escape arrives during entry, the child finishes opening and then cancels once. If Space arrives during dismissal, the sheet sends the request to the original Review button after the parent returns. Let the sheet handle these keys. Forwarding Space yourself can activate a different button after focus changes.

Use a 2× Mac with Keyboard Navigation on. Run the first command with Reduce Motion off and the second with it on. The third command checks the [saved replays](research.md#interrupted-nested-sheets) without changing any desktop settings.

```sh
./scripts/compare-sheet --nested --interrupts
./scripts/compare-sheet --nested --interrupts --system-reduced
python3 scripts/verify-nested-motion.py evidence/interaction/sheet/nested/interruptions --paired --interrupts
```

The replay posts the second key about 90 ms and 210 ms after the first. At both delays, check for a complete visit to the other sheet. The run ends with five cancellations of the child, one Reset, one cancellation of the parent and no actions on Places or Layers.

### Test interrupted presentations

Run the [interruption comparison](research.md#interrupted-sheet-presentation) with standard motion, contrast and transparency. Use the same Keyboard Navigation setup as above. The replay posts Escape during entry and Space during dismissal, then removes the opener while the sheet is open. A final Space checks that the remaining button works exactly once.

```sh
./scripts/compare-sheet --interrupts
python3 scripts/verify-sheet-interrupts.py evidence/interaction/sheet/interruptions
```

Use `--pack DEST` on a fresh capture directory to save lossless frames. Add `--video` to generate the half-speed clips.

## Show progress and capacity

Use `GlassProgressView` for a task with a known fraction and `GlassGauge` for a reading in its own units. Keep the values in the host view. Give each indicator a stable ID and an accessible name. Add visible labels and units to your layout as needed.

```rust
use glassloom::{GlassGauge, GlassProgressView, gpui::{div, prelude::*, px, rgb}};

let tint = rgb(0xffb333);
let download = GlassProgressView::new("download", "Download", 0.51).tint(tint);
let storage = GlassGauge::new("storage", "Storage used", 0.0..=200., 102.)
    .circular()
    .tint(tint);
let indicators = div().w(px(240.)).flex().flex_col().child(download).child(storage);
```

Bars take the available width. Use `.circular()` for a 32 pt progress ring or a 58 pt capacity ring. The gauge requires a finite increasing range. Both controls clamp out-of-range values and treat NaN as the minimum. They expose the current reading without adding an extra Tab stop. Call `cx.notify()` after a host value changes. On Windows, supply a stable ID and a meaningful label for each indicator. UI Automation reads its name and range. An indeterminate progress indicator keeps its name and omits the numeric range until the total is known.

When a total is unavailable, switch between the two constructors with the same ID and label. For example, let the host supply a fraction as an `Option<f64>`.

```rust
use glassloom::GlassProgressView;

fn sync_progress(fraction: Option<f64>, reduce_motion: bool) -> GlassProgressView {
    let progress = match fraction {
        Some(value) => GlassProgressView::new("sync", "Sync", value),
        None => GlassProgressView::indeterminate("sync", "Sync"),
    };
    progress.circular().reduce_motion(reduce_motion)
}
```

Omit `.circular()` for a moving bar. Tint applies to the bar. The spinner uses the appearance’s neutral foreground. The waiting state has no percentage range. Use `.reduce_motion(true)` to hold a still symbol. Passing `false` leaves system motion preferences in effect. When a fraction arrives, render the same ID with `new` and call `cx.notify()` as usual.

Run the [example](../crates/glassloom/examples/indicators.rs) and adjust the percentage with the Stepper or Left and Right. Press W to wait and R to hold still. Changing the value restores the percentage. Click the material name to cycle through Clear, Regular and Frosted. The bar and ring are foreground content on one shared glass panel.

```sh
cargo run --locked -p glassloom --example indicators
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example indicators
```

Append `-- --study` to show the [four comparison styles](../crates/glassloom/examples/indicators/scene.rs) on a plain background. Home and End select the endpoints. Keys 1 through 6 select amber samples and 7 and 8 select rose. For a [SwiftUI comparison](research.md#progress-and-capacity) run `./scripts/compare-indicators` on a 2× Mac with Screen Recording and Accessibility access. For the Linux replays, run `./scripts/compare-linux --indicators` and repeat with `GLASS_APPEARANCE=dark`.

To reproduce the [waiting and restart comparison](research.md#waiting-for-progress), run `./scripts/compare-indicators --activity` on the same Mac setup. Keep the fixture in front until the replay ends. Run `./scripts/compare-linux --indicators --activity` in both appearances for X11 and Wayland. The reduced state in this replay uses the app override.

### Show a timer

Store the start and end once when work begins. Reuse them in every render. The default bar counts down. Call `.counts_down(false)` to fill it instead.

```rust
use glassloom::GlassProgressView;
use std::time::{Duration, Instant};

fn upload_timer(start: Instant) -> GlassProgressView {
    let end = start + Duration::from_secs(2);
    GlassProgressView::timer_interval("upload", "Upload", start..=end)
        .counts_down(false)
}
```

The host owns completion and cancellation. Use the deadline for business logic. The bar can take up to another half second to ease into its final position. With `.reduce_motion(true)`, it steps directly between readings. A future start keeps the initial value until the interval begins. Equal endpoints finish immediately at that instant. Passing an end before the start panics.

Like the [Mac timer comparison](research.md#timed-progress), `.circular()` displays a spinner that stays busy until you replace or remove it. For a ring that fills, supply a fraction to `GlassProgressView::new` and update it from the host. To interrupt either timer, render a fixed fraction using the same ID and call `cx.notify()`. Supply any visible time label in your layout.

In the indicators example, press T to fill, D to count down, S to step without easing and 3 to interrupt at 50%. Add `-- --study` to see the bar and spinner together. Run `./scripts/compare-indicators --timed` in front on Mac and repeat with `GLASS_TIMER_BACKGROUND=1` for inactive windows. Use `./scripts/compare-linux --indicators --timed` for Linux and repeat with `GLASS_APPEARANCE=dark`.

## Add a stepper

Use `GlassStepper` for a quantity with a lower and upper limit. Keep the current value in your view and display it beside the arrows. Supply a stable ID and an accessible label even when the visible label lives elsewhere.

```rust
use glassloom::GlassStepper;

let view = cx.weak_entity();
let stepper = GlassStepper::new("quantity", "Quantity", 0.0..=20.0, self.value,
    move |value, _, cx| {
        let _ = view.update(cx, |view, cx| {
            view.value = value;
            cx.notify();
        });
    })
    .step(2.);
```

Add `stepper` as a child of your layout. The default increment is one. A positive step starts at the lower bound and the final step can be shorter. Pressing changes the value immediately. Holding repeats after half a second, then about every 100 ms. Dragging off the pressed half stops the repeat and keeps changes already made. Each arrow stops at its own limit. Use `.disabled(true)` to block both.

The default 20 × 24 pt face follows the compact Mac control. Use `.strength(fraction)` for a live Clear–Regular–Frosted background or `.opaque(true)` for a solid one. The native comparison covers the default face. With focus, Up and Down change the value and Home and End choose the bounds. Use `.track_focus(&handle)` for a host-owned focus handle. The example routes Tab at the root.

```sh
cargo run --locked -p glassloom --example stepper
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example stepper
```

[Complete example](../crates/glassloom/examples/stepper.rs) · [Native comparison](research.md#desktop-stepper)

When copying the entire example into a standalone app, replace each `gpui_accesskit` condition with `target_os = "linux"`. The repository sets that flag in its Linux build script. Follow [Install into an existing app](#install-into-an-existing-app) for the Linux platform dependency.

To reproduce the comparison on a 2× Mac with Screen Recording and Accessibility access, run `./scripts/compare-stepper` with standard contrast, transparency and motion. For Linux use `./scripts/compare-linux --stepper`, then repeat with `GLASS_APPEARANCE=dark`.

## Add a glass slider

Use `GlassSlider` for a horizontal value. The view owns the current `f64`. Supply a stable ID, a label for assistive technology and a finite increasing range. In the view’s `render` method, return the new value on the next render.

```rust
use glassloom::GlassSlider;

let view = cx.weak_entity();
let slider = GlassSlider::new(
    "strength",
    "Glass strength",
    0.0..=100.0,
    self.value,
    move |value, _, cx| {
        let _ = view.update(cx, |view, cx| {
            view.value = value;
            cx.notify();
        });
    },
)
.step(5.)
.ticks(true)
.strength((self.value / 100.) as f32);
```

Add `slider` as a child of a container with room for a 26 pt row. Here the thumb’s material follows the value from Clear through Regular to Frosted. To update a separate panel, give `GlassSurface::at_strength` the same normalized value. Omit `.step(5.)` for continuous dragging. A positive step snaps from the lower bound and keeps both endpoints reachable. Ticks appear when they fit.

If you round a continuous value before storing it, holding the pointer still will not keep sending the same fractional edit. A new press can request that value again.

Add `.smooth_tracking(true)` to ease the thumb and filled track during a pointer drag. Keep `.step(5.)` for a discrete control. Its callback receives each snapped value immediately and the thumb can move between those positions on screen. Omit the step for continuous input. Keep `cx.notify()` in the callback. See the [stepped](research.md#stepped-slider-travel) and [continuous](research.md#continuous-slider-travel) comparisons.

Smooth tracking requires an active three-buffer Mac window. Reduce Motion, two-buffer windows and other backends use direct tracking. For direct tracking with [an early redraw](research.md#slider-position-after-a-reversal), leave smoothing off and call `glassloom::request_glass_frame(window)` immediately after `cx.notify()` in the callback.

Arrow keys change the value by one step, or 1% of a continuous range. Page Up and Page Down move ten increments. Home and End select the limits. The example routes Tab at the window root. Use `.track_focus(&self.focus)` to supply a focus handle. For pointer gestures, `.on_editing_change(...)` reports the start and end of tracking. Escape ends tracking and keeps the last published value. Dragging past either end clamps the value.

Pass `.opaque(true)` for reduced transparency and `.reduce_motion(true)` to suppress stretch while retaining the held lens. Use `.disabled(true)` to disable input.

```sh
# macOS
cargo run --locked -p glassloom --example slider

# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example slider
```

[Complete example](../crates/glassloom/examples/slider.rs) · [SwiftUI comparison and platform checks](research.md#desktop-glass-slider)

## Add slider drag feedback

For a custom slider that already handles input and accessibility, use the lower-level thumb on its own.

Keep one `GlassSliderThumb::default()` in the horizontal slider's state. Call `press(event.position.x)` on primary pointer down and `move_to(event.position.x)` during tracking. Update the slider's value from the fixed track each time and notify the view. Call `release()` on pointer up, cancellation or window deactivation. Continue drawing the track, handling keyboard input and exposing the slider's accessible value through its host.

Paint the thumb after the track. `center` is the value’s logical position on that track. Reserve 16 pt on either end for the widest thumb. The host supplies its accessibility preferences. The thumb schedules redraws through lift, recoil and release. Keep painting it after `is_pressed()` becomes false so the release can finish. A new press starts from the shape currently visible. With Reduce Motion enabled, press and release go directly to the held and resting sizes.

```rust
thumb.paint(
    center,
    gpui::rgb(0xffffff).into(),
    GlassSurface::new(GlassMaterial::Clear, gpui::px(16.)).opaque(reduce_transparency),
    reduce_motion,
    window,
);
```

The strength probe now uses the complete `GlassSlider` control. The measured desktop behavior belongs to the horizontal thumb. Buttons and segmented pickers have their own native profiles. [Working host](../src/strength.rs) · [Measured behavior](research.md#press-drag-and-release)

### Replay the interaction study

Run `./scripts/compare-slider-motion` for paired 2× SwiftUI and GPUI recordings in both Mac appearances. Start with standard contrast, motion and transparency. The runner captures only the test windows. Set `PYTHON` to an environment with NumPy and Pillow. To replay the saved checks offline, run `python3 scripts/verify-slider-motion.py evidence/interaction/slider/motion --check-recorded`. Add `--video` with FFmpeg installed to regenerate the quarter-speed clips. The report separates thumb width from center position.

Run `./scripts/compare-linux --slider` and `GLASS_APPEARANCE=dark ./scripts/compare-linux --slider` to compare both drag directions at 1× and 2×. The test records the time before and after each X11 or Wayland screenshot. Those intervals bound the screenshot request and carry no display presentation timestamp.

Run `./scripts/compare-button` for a paired SwiftUI and GPUI button replay at 2× in standard contrast, with Reduce Motion and Reduce Transparency off. Use a graphical macOS session with Accessibility permission for input and window capture access. Set `PYTHON` to an environment with NumPy and Pillow. The runner records the current Keyboard Navigation setting and checks the action counts for the focus state each application reports.

For the focused native Space and repeat comparison, enable Keyboard Navigation before running. Alternatively, `./scripts/compare-button --keyboard-navigation` temporarily operates the switch in the English System Settings Keyboard pane and restores its initial value when the run exits.

To measure the five sizes, run `./scripts/compare-button --sizes` with Keyboard Navigation on. Add `--keyboard-navigation` after `--sizes` to enable it temporarily and restore it on exit. For Linux, run `./scripts/compare-linux --button-sizes` and repeat with `GLASS_APPEARANCE=dark`. To check the saved captures offline with NumPy and Pillow, run the following from the repository root.

```sh
study=evidence/interaction/button/sizes
python3 scripts/verify-button-sizes.py "$study"
python3 scripts/verify-button-sizes.py "$study/linux/light" --linux light
python3 scripts/verify-button-sizes.py "$study/linux/dark" --linux dark
```

To compare disabled text and rims on four backgrounds, run `./scripts/compare-button --tones` with Keyboard Navigation off. It records both appearances without a focus ring. Run `./scripts/compare-linux --button-tones` and repeat with `GLASS_APPEARANCE=dark`. The archived Mac study includes the previous renderer for comparison. A fresh replay compares your build directly with SwiftUI. Current Mac and Linux replay scripts pass `--disabled-strokes` to the tone verifier so it samples the densest disabled strokes. Omit that flag for the original recordings below. Recheck the archived images with these commands.

```sh
study=evidence/interaction/button/tones
python3 scripts/verify-button-tones.py "$study"
python3 scripts/verify-button-tones.py "$study/linux/light" --linux light
python3 scripts/verify-button-tones.py "$study/linux/dark" --linux dark
```

Run `./scripts/compare-button --detail` with Keyboard Navigation off to shift two photographs and fine lines behind the same grid. For Linux run `./scripts/compare-linux --button-detail` in both appearances. The saved crops include the exposed registration strip and both return positions. Use the following to verify them without access to a desktop. Add `--video` to the first Python command to regenerate the five-second clips with FFmpeg.

```sh
study=evidence/interaction/button/detail
python3 scripts/verify-button-detail.py "$study"
python3 scripts/verify-button-detail.py "$study/linux/light" --linux light
python3 scripts/verify-button-detail.py "$study/linux/dark" --linux dark
```

The current Mac detail replay first captures a solid background to locate the disabled strokes. Its report includes the earlier selection method as `legacy_ink`. The archived detail study predates those reference frames.

For continuous motion, use a 2× Mac with Screen Recording access, Keyboard Navigation off and standard display accessibility settings. Run `./scripts/compare-button --scroll`. It moves three photos under the Large disabled button in both appearances and leaves system settings alone. Compare positions actually seen in both recordings. Check `missing` and `median_ms` separately from the color errors. The latter time measures the interval from requesting a position to seeing it in the captured stream.

Recheck both saved runs offline with NumPy and Pillow. Add `--video` to the first command to rebuild the half-speed clips with FFmpeg.

```sh
study=evidence/interaction/button/scroll
python3 scripts/verify-button-scroll.py "$study"
python3 scripts/verify-button-scroll.py "$study/repeat"
```

For the [independent photo and timing test](research.md#an-unseen-photo-and-view-timing), run `./scripts/compare-button --scroll-validation` in the same Mac session. It saves both appearances before returning a failure if any metric exceeds the calibration limits. The recorded build missed the label limits in both appearances and the light interior limit. Use `--check-recorded` only to verify saved measurements, including those misses. It compares the full report without overwriting it.

Run `./scripts/compare-linux --button-scroll` and repeat with `GLASS_APPEARANCE=dark`. The test starts the animation in a GPUI window and separately samples the moving button on X11 and Wayland. It compares equal positions across desktops at each scale. Recheck the archived Mac and Linux recordings with the following commands.

```sh
study=evidence/interaction/button/scroll/validation
python3 scripts/verify-button-scroll.py "$study" --validation --check-recorded
python3 scripts/verify-button-scroll.py "$study/repeat" --validation --check-recorded
python3 scripts/verify-linux-scroll.py "$study/linux/light" --linux light
python3 scripts/verify-linux-scroll.py "$study/linux/dark" --linux dark
```

Run `./scripts/compare-button --scroll-contrast` and repeat with `--reverse` to compare the two GPUI schedules in both orders. The report includes SwiftUI, normal GPUI and the layer request. The archived first run also includes a build with the previous shader. The command saves both appearances and exits unsuccessfully if a photo misses any limit. The earlier Camera recording misses several limits. The revised shader passed the later Camera replay. Check the saved evidence without changing it with these commands.

```sh
study=evidence/interaction/button/scroll/contrast
python3 scripts/verify-button-scroll.py "$study" --contrast --check-recorded
python3 scripts/verify-button-scroll.py "$study/repeat" --contrast --check-recorded
python3 scripts/verify-linux-scroll.py "$study/linux/light" --linux light
python3 scripts/verify-linux-scroll.py "$study/linux/dark" --linux dark
```

To measure input handling, use a 2× Mac with Keyboard Navigation off, standard contrast and transparency, and Reduce Motion off. Keep each fixture window active during the replay. These commands send events directly to the two views without moving the system pointer. They write reports under `target/` and return a failure status when a visual limit is missed. Run the second order even if the first reports a miss.

```sh
./scripts/compare-button --input
./scripts/compare-button --input --reverse
```

Check both archived runs offline with the commands below. Each must reproduce the recorded results, including any misses. The report separates event handling, view updates, stream timestamps and the time spent inside the optional layer request. Add `--video` to regenerate the half-speed clips with FFmpeg.

```sh
study=evidence/interaction/button/scroll/input
python3 scripts/verify-button-scroll.py "$study" --input --check-recorded
python3 scripts/verify-button-scroll.py "$study/repeat" --input --check-recorded
```

To check actual Metal presentation on a 2× Mac, run `./scripts/compare-button --presentation` and then `./scripts/compare-button --presentation --reverse`. The script builds the probe with the optional `presentation-trace` feature. Keep the fixture in front with standard display settings and Keyboard Navigation off. Each run compares four 48 pt Brick reversals per appearance in SwiftUI, GPUI and GPUI with the extra layer request. Only the two GPUI paths report Metal timestamps. A zero presentation timestamp marks a skipped drawable. Repeated drawables can contain the same position.

```sh
study=evidence/interaction/button/scroll/presentation
python3 scripts/verify-button-presentation.py "$study" --check-recorded
python3 scripts/verify-button-presentation.py "$study/repeat" --check-recorded
```

For the [paired Brick replay](research.md#brick-redraw-order-on-the-display), use the same settings with screen recording access. The display filter includes only the fixture’s 112 × 40 pt crop. The live command reports a failure if a stream or Metal goes backward, even when every final position is correct. The offline command reproduces the recorded failures.

```sh
./scripts/compare-button --presentation --display
python3 scripts/verify-button-presentation.py evidence/interaction/button/scroll/paired/brick --display --check-recorded
```

Inspect `presentation_inversions` for drawable IDs, transaction flags and the time between presentations. Compare the affected steps with `stream_regressions` and `display_regressions`. A window recording can miss a brief return to an older frame.

The [single presentation path experiment](research.md#one-metal-presentation-path) adds a fourth schedule. The probe still requests a layer update on each event. It presents those frames through Metal command buffers, just like the display-link repeats. Keep the fixed-size fixture in front for each run. A focus interruption discards that fixture’s entire attempt from the results. The ordinary library keeps GPUI’s transaction behavior.

```sh
./scripts/compare-button --presentation --queued
./scripts/compare-button --presentation --queued --reverse
study=evidence/interaction/button/scroll/queued
for order in forward reverse; do
    python3 scripts/verify-button-presentation.py "$study/$order" --display --queued --check-recorded
done
```

For the [queued scroll after idle](research.md#queued-scrolling-after-idle), run `./scripts/compare-button --isolated --restart --queued` and repeat with `--reverse`. Keep the fixture in front throughout. The live check retains both streams and exits nonzero for timing or pixel differences. Compare the first step in each stream with the first positively timestamped Metal step. Inspect `pixel_variants` for every unequal crop at the same offset. Reproduce both saved results with `./scripts/check-preview`.

The [deferred repeat experiment](research.md#deferring-repeated-presentations) adds a fourth schedule to this probe. The 32 ms interval applies only to repeat submissions of a clean scene. To compare it against the existing schedules in both orders, run the following commands. This is a diagnostic option for the probe.

```sh
./scripts/compare-button --presentation --defer-repeats
./scripts/compare-button --presentation --defer-repeats --reverse
study=evidence/interaction/button/scroll/deferred
python3 scripts/verify-button-presentation.py "$study" --defer-repeats --check-recorded
python3 scripts/verify-button-presentation.py "$study/repeat" --defer-repeats --check-recorded
```

For the [sustained presentation test](research.md#sustained-input-and-idle-redraws), use a key 2× Mac window, standard display settings and Keyboard Navigation off. Each schedule receives 384 local events at each requested rate, then two seconds without input. The two rates share a window. Check the starting image before comparing the second sweep. Run the live commands separately. They save results and exit nonzero for presentation or capture failures. The offline commands succeed when they reproduce the recorded results, including failures.

```sh
./scripts/compare-button --sustained
./scripts/compare-button --sustained --reverse
study=evidence/interaction/button/scroll/sustained
python3 scripts/verify-button-presentation.py "$study" --sustained --check-recorded
python3 scripts/verify-button-presentation.py "$study/repeat" --sustained --check-recorded
python3 scripts/test_button_presentation.py
```

To [isolate each rate and layer request](research.md#fresh-windows-and-layer-requests), run `./scripts/compare-button --isolated` in the same Mac session. It launches 28 fresh processes and takes several minutes. Keep the test window active. If focus changes, the driver saves the interrupted attempt separately and retries that case up to twice. Add `--reverse` to swap both rates and GPUI schedule order. The archived run uses the original order.

```sh
python3 scripts/verify-button-presentation.py evidence/interaction/button/scroll/isolated --isolated --check-recorded
```

The `-direct` schedules skip the layer hint. Compare each with its corresponding layer schedule. Check `layer_requests`, `trailing_skips` and the final view, encoded scene, presented position, stream and still. Only the diagnostic probe changes repeat behavior. Expect a nonzero live result for the recorded failures.

To check [scrolling after idle](research.md#scrolling-after-idle), use the same Mac settings. Each window receives 384 wheel events, waits at least two seconds, then receives 48 reverse events and rests for another two seconds. The following live command runs 120 Hz first and reverses the GPUI schedule order. The second command regrades the archived run, including observed failures.

```sh
./scripts/compare-button --isolated --restart --reverse
python3 scripts/verify-button-presentation.py evidence/interaction/button/scroll/restart --restart --check-recorded
```

Check `before_restart` before interpreting the return. In `restart`, `link_wait_ms` measures the wait for the new display link to dispatch input. Each stage’s `first_change_ms` starts at that first event. A missing value means no change was observed. The two appearances each have a lossless frame atlas. Keep it alongside every trial’s index, timeline, mask crops and final screenshot crop.

To test [single wheel events](research.md#single-wheel-events), leave the default redraw behavior in your app. The diagnostic probe also runs with repeats suppressed and no layer request. Keep the Mac display and accessibility settings from the isolated study.

```sh
./scripts/compare-button --isolated --pulses
python3 scripts/verify-button-presentation.py evidence/interaction/button/scroll/pulses --pulses --check-recorded
```

Each process scrolls 384 pt and receives nine short bursts in the other direction, with at least two seconds of rest before each one. A pair starts on a fresh display link. The second event uses the first available callback after a minimum gap of 0, 25, 50 or 100 ms. The order reverses after one unpaired event. Read the actual interval in `pulses[].gap_ms`. A null interval identifies the single event.

For each stage, `first_ms` starts at the first dispatch and `settled_ms` at the last dispatch of that burst. A late first position arrived at or after the second input. A missing first position never appeared within that observation interval. Check `initial_draw.presented_submission` to see whether a repeat supplied the first positive Metal timestamp. Compare the independent final screenshot with the 367 pt target and the last Metal position. Regrading reproduces recorded failures. A live run exits nonzero if the checks fail.

To compare [window and display capture](research.md#window-and-display-capture), use the same key 2× Mac window with existing screen recording access. The additional display stream includes only the fixture’s button crop. The live study stops if filtered capture is unavailable.

```sh
./scripts/compare-button --isolated --display
python3 scripts/verify-button-display.py evidence/interaction/button/scroll/display --check-recorded
python3 scripts/test_button_display.py
```

In each window, compare two window-only trials with two simultaneous recordings. Each trial resets the chart, waits at least two seconds and moves from 376 to 375 pt. Read `first_ms` for the first changed frame’s timestamp and `arrival_ms` for its delivery time. The display buffer can arrive before its timestamp. In `comparisons`, a positive `window_shift_ms` means the window frame timestamp averaged later with the second recording active. A null Metal time means no positive presentation timestamp was observed. The archive preserves those failures, which cause a nonzero live exit.

To test [adaptive redraws](research.md#adaptive-redraws), use the same Mac display settings. The comparison builds a probe with presentation tracing. Keep the default scheduler in consumer apps. The adaptive option is confined to this single-window experiment.

```sh
./scripts/compare-button --isolated --adaptive
./scripts/compare-button --isolated --adaptive --reverse
python3 scripts/verify-button-adaptive.py evidence/interaction/button/scroll/adaptive --check-recorded
python3 scripts/verify-button-adaptive.py evidence/interaction/button/scroll/adaptive/repeat --check-recorded
python3 scripts/compare-adaptive-orders.py evidence/interaction/button/scroll/adaptive --check-recorded
python3 scripts/test_button_adaptive.py
python3 scripts/test_adaptive_orders.py
```

Each process receives 384 one-point events, reverses immediately for 48 events and pauses for two seconds. A fresh display link delivers one last event. Inspect the 336 pt return and the 335 pt isolated step separately in `rest`. The `adaptive` schedule uses a positive callback for the current input. The `timeout` control hides callbacks from the decision while retaining them in the trace. Its 120 ms fallback starts at the first encoding. Compare `metal.missing`, `encoded.missing` and `view.missing` before interpreting fewer submissions. Live failures exit nonzero after saving results.

The [reverse-order comparison](research.md#adaptive-redraws-in-reverse-order) requests 120 Hz first and reverses the GPUI schedules. SwiftUI still runs first at each rate. To compare fresh recordings, place the second run in a `repeat` subdirectory of the first and pass the first directory to `scripts/compare-adaptive-orders.py` without `--check-recorded`. Inspect `orders.json` for each missed stage and the intervals around it. `next_ms` is the gap to the next dispatch. It excludes the intentional pause. A positive `adaptive_minus_default_ms` means the isolated Metal presentation was later with the adaptive probe.

For [paired wheel input](research.md#paired-wheel-input), run the following on the same 2× Mac. Rebuild the trace-enabled probe after changing the Swift driver.

```sh
./scripts/compare-button --isolated --spacing
python3 scripts/verify-button-adaptive.py evidence/interaction/button/scroll/spacing --spacing --check-recorded
python3 scripts/test_button_spacing.py
```

Each process interleaves 108 pairs driven by separate display ticks with 108 pairs that request a 1 ms pause after the first event. Add `--reverse` to the live command to swap the spacing at every position and reverse the rate and GPUI launch orders. Inspect `spacing.even` and `spacing.short` separately. The measured dispatch gaps include handler and scheduling time. The `gap_bins` boundaries are inclusive at the lower end. Use `outward` for a consistent window comparison across trials, including those with a missing turn. An absent full-sweep window count means the sequence could not be assigned reliably. Keep the nonzero live results and regrade the saved run with `--spacing`.

To compare the [same wheel events on two capture streams](research.md#paired-wheel-input-on-the-display), use the existing screen recording permission. The display filter includes only the fixture window and saves the 224 × 80 pixel crop around the button. Run the commands in this order.

```sh
./scripts/compare-button --isolated --spacing --display --reverse
python3 scripts/verify-button-adaptive.py evidence/interaction/button/scroll/spacing/display --spacing --display --check-recorded
python3 scripts/compare-button-spacing.py evidence/interaction/button/scroll/spacing --check-recorded
```

The live command starts with 120 Hz requested, reverses the GPUI launch order and swaps which positions get short gaps. SwiftUI runs first at each rate. Both recordings stay active through motion, reversal and the isolated step. For an original-order run with both streams, omit `--reverse`. The offline command reads the order from `reversed.txt`.

Use `spacing.short.outward.agreement.first` to distinguish first positions seen by both streams from positions seen by only one. Check `second` separately. Each GPUI schedule has its own `matched.first_steps` list for pairs at identical positions in SwiftUI, with the same appearance, requested rate and spacing mode and an actual gap within 0.25 ms. A zero pair count leaves that comparison open. Neither capture path measures physical panel latency.

#### Measure moving button exposure

To reproduce the [moving button comparison](research.md#button-exposure-under-moving-stripes) and the [sustained wheel study](research.md#moving-grayscale-stripes-and-display-cadence), keep the same Mac settings and run `./scripts/compare-button --stripes`, then `./scripts/compare-button --stripes --reverse`. The second command reverses both the 60 and 120 Hz requests and the two GPUI schedules. Check `display_link.delivered_hz` for the actual input cadence. A request cannot force the panel to a particular rate. Both live commands report the remaining stripe misses with a nonzero exit status after saving measurements. Keep `request_glass_frame` optional. A separate dark Brick replay stopped one point short despite receiving the last event. Verify the final settled position as well as intermediate frames.

The exposure adjustment is automatic for active buttons at standard contrast. The foreground and strength APIs stay the same. Use `./scripts/compare-button --input` for Camera and Brick. On Linux, run `./scripts/compare-linux --button-stripes` and repeat with `GLASS_APPEARANCE=dark`. These captures use the same pattern and a scripted return trip.

Run `python3 scripts/verify-button-exposure.py` to regrade both orders, the photographs, the out-of-order Brick recording and both Linux appearances offline. This checks reproducibility, including the remaining side motion and light capture discrepancies. To compare a new sweep against a previous build, pass `--stripes --baseline PREVIOUS_RUN` to `scripts/verify-button-scroll.py NEW_RUN`. Add `--video` to render the three columns with FFmpeg. Each run needs the same stripe pattern, scale and OS build.

To measure [side motion on the display](research.md#button-rim-motion-on-the-display), use the same setup with screen recording access. Compare `paired.window` and `paired.display` on their shared consecutive positions. The signed pixel insets in `change_by_inset_px` run from the outer shadow to the inner reflection. Check `display_default` for the direct SwiftUI comparison.

```sh
./scripts/compare-button --stripes --display --reverse
python3 scripts/verify-button-scroll.py evidence/interaction/button/scroll/paired/stripes --stripes --display --check-recorded
```

To reproduce the earlier rim measurements separately, use these commands.

```sh
study=evidence/interaction/button/scroll/stripes
python3 scripts/verify-button-scroll.py "$study" --stripes --check-recorded
python3 scripts/verify-button-scroll.py "$study/repeat" --stripes --check-recorded
python3 scripts/verify-button-scroll.py "$study/photos" --input --check-recorded
python3 scripts/verify-linux-scroll.py "$study/linux/light" --linux light
python3 scripts/verify-linux-scroll.py "$study/linux/dark" --linux dark
```

For corner clicks and drag tracking, run `./scripts/compare-button --edges` on a 2× Mac with Keyboard Navigation off to reproduce the recorded focus conditions. The replay uses window-local pointer events and leaves the desktop preference unchanged. Run `./scripts/compare-linux --button-edges` and repeat with `GLASS_APPEARANCE=dark` to exercise the same four drag outcomes in headless X11 and Sway. Regrade the recordings offline as follows. Add `--video` to the first Python command to render the quarter-speed clips with FFmpeg.

```sh
study=evidence/interaction/button/edges
python3 scripts/verify-button-edges.py "$study"
python3 scripts/verify-button-edges.py "$study/linux/light" --linux light
python3 scripts/verify-button-edges.py "$study/linux/dark" --linux dark
```

Run `./scripts/compare-button --focus` to compare the visible ring, reported focus and action at 18 checkpoints per appearance with the current Keyboard Navigation setting. From a session with navigation off, use `./scripts/compare-button --focus --keyboard-navigation` for a second run that temporarily enables it and restores the original setting. The Linux equivalent is `./scripts/compare-linux --button-focus`, repeated with `GLASS_APPEARANCE=dark`. To verify the saved comparisons offline, run the following.

```sh
study=evidence/interaction/button/focus
python3 scripts/verify-button-focus.py "$study" --paired
python3 scripts/verify-button-focus.py "$study/linux/light" --linux light
python3 scripts/verify-button-focus.py "$study/linux/dark" --linux dark
```

To test a button that becomes disabled, disappears and returns, repeat the two Mac runs with `--recovery` in place of `--focus`. For Linux, run `./scripts/compare-linux --button-recovery` in both appearances. The verifier counts a disabled SwiftUI action as a difference and checks that GPUI still blocks it.

```sh
study=evidence/interaction/button/recovery
python3 scripts/verify-button-recovery.py "$study" --paired
python3 scripts/verify-button-recovery.py "$study/linux/light" --linux light
python3 scripts/verify-button-recovery.py "$study/linux/dark" --linux dark
```

For simultaneous removals, run `./scripts/compare-button --traversal` on Mac. Use `--traversal --keyboard-navigation` for the temporary enabled run. Run `./scripts/compare-linux --button-traversal` in light and dark. To check the archived frames, run the following.

```sh
study=evidence/interaction/button/traversal
python3 scripts/verify-button-traversal.py "$study" --paired
python3 scripts/verify-button-traversal.py "$study/linux/light" --linux light
python3 scripts/verify-button-traversal.py "$study/linux/dark" --linux dark
```

Run `./scripts/compare-pointer` on a Mac running macOS 26 or newer with the matching Xcode SDK, a graphical session, standard contrast, Reduce Motion off and Reduce Transparency off. The command captures only the fixture windows. It checks button actions, final selection and thumb geometry. To select a Python environment with NumPy and Pillow, set `PYTHON` as in the material comparison below.

Run `./scripts/compare-touch` with XcodeGen, FFmpeg (including ffprobe), the same Python dependencies and the iOS 26.2 simulator runtime installed. It creates a disposable iPhone 17 Pro, runs the SwiftUI gestures with standard and reduced motion, and deletes that simulator when finished. Each command prints the location of the screenshots and measured results. The touch run also retains cropped movies, the XCTest result bundles and sampled timestamps.

## Give users an appearance setting

Bind an app-owned slider to `GlassSurface::at_strength`. Store the preference once for the app and pass the same value to surfaces that should follow it. This example accepts a percentage from a settings control.

```rust
use glassloom::{gpui::px, GlassSurface};

fn settings_surface(percent: u8, reduce_transparency: bool) -> GlassSurface {
    GlassSurface::at_strength(f32::from(percent) / 100.0, px(38.))
        .opaque(reduce_transparency)
}
```

| Slider | Named constructor argument | Visual reference |
| --- | --- | --- |
| 0% | `GlassMaterial::Clear` | SwiftUI `.glassEffect(.clear)` |
| 50% | `GlassMaterial::Regular` | SwiftUI `.glassEffect(.regular)` |
| 100% | `GlassMaterial::Frosted` | A capsule filled with SwiftUI `.thickMaterial` at 70% opacity over Regular glass |

The renderer accepts any finite fraction between 0 and 1. It clamps values outside that interval and treats NaN as Regular. Changing the strength adjusts backdrop sampling, tint and rim response in the current frame. The explicit opaque setting takes precedence at every strength.

The native probe lets you drag the track, choose a preset, or focus the track and use the arrow keys for 1% changes. Page Up and Page Down move by 10%. Home and End select the endpoints. The probe saves your choice in `glassloom/probe-strength` under the platform’s config directory. Switching to SwiftUI displays the nearest reference preset. AppKit offers Clear and Regular. Measurement runs use fixed values and leave the saved choice untouched. The web showcase remembers its own setting in local browser storage and displays a captured frame every 5%.

Apple describes its macOS 27 system control as a continuum from clear to tinted. This framework exposes an independent app preference. The Frosted reference uses public SwiftUI composition, and intermediate values are calibrated on the framework’s own scale. [Apple’s overview](https://developer.apple.com/videos/play/wwdc2026/102/) · [SwiftUI Glass](https://developer.apple.com/documentation/swiftui/glass)

For a control that starts at Regular and grows more tinted, use the [measured macOS 27 curve](research.md#system-tint-and-reduce-transparency). Supply the app’s tint amount from 0 to 1 and the current window appearance. Recompute on appearance changes. Pass the same strength to a button or slider with `.strength(strength)`.

```rust
use glassloom::{GlassMaterial, GlassSurface, gpui::{px, WindowAppearance}};

fn tinted_surface(amount: f32, appearance: WindowAppearance) -> GlassSurface {
    let dark = matches!(appearance, WindowAppearance::Dark | WindowAppearance::VibrantDark);
    let strength = GlassMaterial::regular_strength_for_tint(amount, dark);
    GlassSurface::at_strength(strength, px(38.))
}
```

This helper leaves the desktop slider alone. At 50% tint it returns 0.75 in light mode and 0.55 in dark mode. It approximates active Regular glass. Keep `at_strength` for the full Clear through Frosted range. On Mac, Reduce Transparency takes priority over either choice, including when `.opaque(false)` is set. Use the [surface and foreground example](#put-glass-behind-content) to opt into the darker reduced Clear treatment.

### Calibrate a shared glass profile

The development checkout adds `GlassCalibration`. The published 0.1.0 crate predates this API. Use a profile to tune the rendering of every glass surface in one GPUI app. Keep the user’s chosen material strength on the surface or control.

```rust
use glassloom::{GlassCalibration, GlassParameter, gpui::App};

fn tune_glass(cx: &mut App) -> Result<(), String> {
    let mut profile = *GlassCalibration::current(cx);
    profile.set(GlassParameter::FrostScale, 0.99)?;
    profile.set(GlassParameter::RimWidthScale, 1.05)?;
    profile.set(GlassParameter::HighlightScale, 0.95)?;
    profile.set(GlassParameter::SliderRefraction, 3.25)?;
    profile.apply(cx);
    Ok(())
}
```

Call `apply` at startup or in an event handler. A changed profile refreshes all windows in that app. `GlassCalibration::default().apply(cx)` restores the built-in values. A `GlassSurface` added as a child, glass shapes, search fields, grouped toolbars and the glass treatments of sheets, pickers and steppers inherit the profile. Buttons and menus also adjust their brightness. A button’s explicit `.strength(...)` takes precedence over the profile’s button strength.

A custom canvas can pass `GlassCalibration::for_window(window, cx)` as the last argument to `surface.paint_with_calibration(bounds, window, profile)` or `thumb.paint_with_calibration(center, color, surface, reduced_motion, window, profile)`. Pass a local profile for an independent comparison. The original manual `paint` calls use the built-in defaults because they receive only a window.

- Frost interpolates between Clear, Regular and Frosted, with separate stops for inactive windows. The global frost and refraction scales affect all lenses. The [group refraction scale](#measure-group-refraction) applies only to multi-member surfaces. Refraction stays off in inactive windows and on surfaces with `.refraction(false)`.
- Surface refraction displaces the backdrop inward. Slider and switch refraction use positive magnitudes for the opposite direction on lift. Zero displacement also leaves the shader’s minifying path. Lengths are in logical points. Brightness is an additive channel offset divided by 255.
- Growth and stretch change the drawn thumbs. Each control still owns its hit area, input, timing and motion preferences. Solid fills and paired label contrast retain their existing color rules.

#### Tune glass by appearance

Use `GlassProfiles` to share most settings and vary selected ones by window appearance. Each control reads the active profile when it paints. Vibrant windows use the matching light or dark settings. The example keeps the same group edge falloff and applies less filtering in light windows.

```rust
use glassloom::{GlassParameter, GlassProfiles, gpui::App};

fn tune_edges(cx: &mut App) -> Result<(), String> {
    let mut profiles = *GlassProfiles::current(cx);
    profiles.set(GlassParameter::GroupEdgeFalloff, 1.)?;
    profiles.light.set(GlassParameter::GroupEdgeFilter, 32. / 255.)?;
    profiles.dark.set(GlassParameter::GroupEdgeFilter, 1.)?;
    profiles.apply(cx);
    Ok(())
}
```

Use `profiles.set(...)` for a shared edit. All other light and dark differences survive. Applying a single `GlassCalibration` replaces both profiles. `GlassCalibration::current(cx)` reads the application appearance. Use `GlassCalibration::for_window(window, cx)` when painting a particular window.

To try this [paired profile](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/filter/paired.calibration), load a copy in the [workbench](#try-the-calibration-workbench). Choose **Layers** and switch the system appearance. The inspector shows **32 / 255** in [light](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/filter/light-load.png) and **255 / 255** in [dark](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/filter/dark-auto.png). The [nine filter settings](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#filter-by-appearance) show how a softer edge affects overlapping toolbars. These are experimental values. Both controls still default to zero.

#### Tune the reflection and color

These four multipliers default to 1. Older profiles inherit that value. A single edit reaches the surface, grouped glass, buttons and menus, and raised slider and switch thumbs. The renderer keeps each shape’s reflection pattern.

| Parameter | Profile key | Range | What to look for |
| --- | --- | --- | --- |
| `RimWidthScale` | `rim.width.scale` | 0.25–2 | The distance the reflected light extends into the glass. The silhouette and refraction stay fixed. |
| `HighlightScale` | `highlight.scale` | 0–2 | The narrow, directional highlight on the edge. |
| `HaloScale` | `halo.scale` | 0–2 | The softer glow extending inward from that edge. |
| `Saturation` | `saturation` | 0–2 | The color of the glass before brightness. Zero gives a gray face and leaves the foreground alone. |

Start on a contour background. Set the halo to zero to isolate the highlight, then reverse the two settings. Compare the width at both scales before changing saturation. Inactive windows retain their diffuse treatment and respond only to saturation among these four controls. Where Increase Contrast is supported, it bypasses all four. Reduce Transparency and opaque surfaces keep their solid treatment.

#### Try the calibration workbench

[Build the calibration workbench for your desktop](https://github.com/cloakyard/glassloom/blob/dev/docs/research.md#build-the-calibration-workbench) from a development checkout. It reads the original macOS captures from the repository.

Compare the recorded SwiftUI capsule above the live Glassloom surface. Select a material, then press **T** to switch between contours and tonal steps. Drag a parameter or use its arrow keys for finer adjustments. Hold the sample button, open the menu and drag the slider and switch to check the control responses. Move focus to another window to see inactive frost. The recorded reference is an active 2× window. For visual checks use the same appearance at 2× with standard contrast and transparency.

Under **Apply edits to**, select **Both** to change a parameter in both appearances, or **Light** or **Dark** to edit just the current appearance. The latter follows the window. A suffix on a parameter marks a value that differs across appearances. **R** resets all parameters in the selected scope.

**B** toggles the defaults without losing edits. **S** saves both edited profiles to `target/glassloom.calibration` even while comparing defaults. **L** reloads the file and selects the current appearance for editing if the profiles differ, or **Both** if they match. Append `-- path/to/file` to select a different save and reload path. The app starts with defaults. A failed reload leaves the previous profile intact.

To try an exaggerated reflection, copy the [sample profile](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/finish.calibration) to the workbench’s save path and press **L**. Compare with the [2× dark appearance capture](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/finish.png). Keep a separate copy of any edits you want to retain.

Use `text.parse::<GlassProfiles>()` for either file version. `profiles.to_string()` writes v1 when both profiles match and v2 when they differ. A single `GlassCalibration` reads and writes v1 only. In v2 a plain key sets both appearances. Prefix it with `light.` or `dark.` to set just one. Assigning the same parameter to the same appearance twice fails, even if one assignment uses a plain key.

```text
glassloom-calibration-v2
group.edge.falloff=1
light.group.edge.filter=0.1254902
dark.group.edge.filter=1
```

`GlassParameter::ALL` provides stable file keys and editing ranges. Missing keys inherit defaults. Unknown or repeated keys, non-finite values and out-of-range numbers fail validation.

For quantitative comparisons, save the profile and run the matching material probe. The scripts retain the input profile beside the captures and use the existing verification thresholds. These runs grade the material. Check control motion and input separately.

```sh
# macOS with a graphical session and the SwiftUI reference
./scripts/compare-native --calibration target/glassloom.calibration

# Linux with Docker
./scripts/compare-linux --calibration target/glassloom.calibration
GLASS_APPEARANCE=dark ./scripts/compare-linux --calibration target/glassloom.calibration
```

#### Replay slider motion

In the [workbench](#try-the-calibration-workbench), press **M** or choose **Slider**. Pick **Fast drag** from the phase menu, then press **P** to play or pause. Playback starts at ¼×. Use **[** and **]** to step through SwiftUI frames or drag the timeline to a specific millisecond. Seeking pauses playback.

Pause during a reversal and adjust `thumb.stretch` or `slider.growth`. Press **B** to compare the same instant with the defaults. The [edited example](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/motion/edited.png) exaggerates both settings to make the change easy to see.

| Row | What it shows |
| --- | --- |
| SwiftUI | The last frame presented by the native Mac slider at the selected time. |
| Glassloom · Metal | A separate Mac recording aligned by pointer command. Each recording has its own frame times, so stepping can leave this row unchanged. |
| Glassloom · Live profile | The production thumb drawn with your profile and the recorded SwiftUI input sequence. Its box gives the drawing dimensions and its center follows the simulated pointer. |

**Metal − SwiftUI** compares the visible widths and centers at a horizontal cut 4 pt above the track center. Positive differences mean wider or farther right. The live drawing skips OS input delivery and presentation delays. A gap between the simulated pointer and a recorded frame cannot measure input latency.

To measure all three rows, save the paused client area as a PNG at 2× without resizing or color conversion. The [verifier](https://github.com/cloakyard/glassloom/blob/dev/scripts/verify-calibration-motion.py) checks both recordings pixel for pixel against the original frames. It needs Pillow and NumPy. Use `--appearance dark` for a dark window.

```sh
python3 scripts/verify-calibration-motion.py --capture target/paused.png --appearance light
python3 scripts/verify-calibration-motion.py --check-recorded
```

For a custom replay, call `press_at(x, time)`, `move_at(x, time)` and `release_at(time)` on a `GlassSliderThumb` in chronological order. Use one `Instant` origin for the sequence. Call `sample_at(time, reduce_motion)` on the state after the last input at or before that time. The resulting `GlassSliderThumbFrame` can be measured with `size(&profile)` and drawn repeatedly with `paint(center, color, surface, window, &profile)` without advancing the animation. Restore an earlier state or replay the inputs when seeking backward.

#### Replay switch motion

Press **W** or choose **Switch** in the [workbench](#try-the-calibration-workbench). Choose **Turn · 150 ms** in the phase menu, then step forward with **]** to watch the glass reverse direction. The other turns start after nominal holds of 90 and 230 ms. **P** plays or pauses. You can also scrub through the early releases in both directions.

- Press **T** to compare **Standard** with **Reduced** at the same time after the last input. Each recording has its own timestamps. If a hold is shorter, playback stops just before the next command. The desktop preference stays unchanged.
- Try `switch.growth` and `thumb.stretch` with **Standard** selected. **B** compares your profile with the defaults. The live switch uses the same spring and painter as `GlassSwitch`. Its **Value** stays on the committed side while the thumb previews a drag.
- **Rim** measures the span between the dark edges of the lifted glass. **White** measures the solid thumb across its middle. The workbench reports differences only when both recordings show the same feature. The live box describes geometry. The [paused captures](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#switch-motion-playback) show how that differs from the visible pixels.

For a color comparison, pause late in **Lift** before the first drag. Keep the standard 52 × 32 pt lifted geometry and vary the finish. Save the 2× client area without resizing. The `--held` check measures the upper and lower arcs, flanks and interior against SwiftUI. Omit it for moving frames.

```sh
python3 scripts/verify-calibration-motion.py --capture target/held.png --study switch --held
python3 scripts/verify-calibration-motion.py --capture target/turn.png --study reduced-switch --appearance dark
```

For custom timelines, start with `GlassSwitchThumb::new(checked, time)`. Pass the committed value to `press_at`, the preview side to `drag_at` and the resulting value to `release_at`. Each takes a Boolean, an `Instant` and a `GlassSwitchMotion`. Use `Glass` for the lifted lens, `Slide` for macOS reduced travel with a white thumb and `Instant` for an immediate jump. Save a copy after each input. Calling `sample_at(time)` on a saved state returns a `GlassSwitchFrame` with `size(&profile)`, `offset()` and `paint(center, window, &profile)`. The center argument is the track center. Use `GlassSwitch` for interactive input, focus and accessibility.

#### Measure group refraction

Press **G** or choose **Stripes** in the [workbench](#try-the-calibration-workbench). The live specimen uses a `GlassToolbarGroup` with two 44 pt circular buttons, an 8 pt gap and 32 pt joining spacing. The [Mac recordings](https://github.com/cloakyard/glassloom/tree/dev/evidence/interaction/refraction/scroll-repeat) move the stripes 64 pt forward and back. Playback matches the stripe position visible above the glass in each window. **P** pauses or resumes, **[** and **]** step by SwiftUI frame, and the phase menu jumps to each 32 pt period. Use this view to compare the bend as a stripe crosses an edge. Each run has its own presentation clock.

Adjust **Group refraction scale** or set `GlassParameter::GroupRefractionScale` in your profile. A surface with two or more members multiplies `surface.refraction` by `refraction.scale` and `group.refraction.scale`. The group multiplier accepts 0 to 2 and defaults to 1, including in older profiles. Set it to zero to check the group without refraction. Single surfaces, standalone buttons, menus and lifted thumbs keep their previous values.

For finer control, keep the group scale at 1 and try the [edge profile](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/group-edge/tuned.calibration). Pass a copy of the file as the workbench path and press **L**. **B** compares with the original rendering at the same position. The three group settings below range from 0 to 1 and default to 0. Older profiles inherit those defaults.

| Parameter | Profile key | Effect at 1 |
| --- | --- | --- |
| `GroupEdgeFalloff` | `group.edge.falloff` | Changes how displacement decays near the edge. Mixed circles share part of the largest radius at the outermost edge. |
| `GroupEdgeFilter` | `group.edge.filter` | Softens fine detail where the ray changes fastest. The filter fades out 2 pt inside the glass. |
| `GroupShadow` | `group.shadow` | Casts a soft shadow below the group. It fades to zero within 10 pt of the contour, even on a vertical toolbar. |

The inspector adjusts each setting in steps of 1/255. The effects peak at Regular and fade toward Clear and Frosted. Inactive windows, opaque surfaces and increased contrast suppress them. Falloff and filtering require refraction. The [edge measurements](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#group-edge-control) cover pairs and mixed trios.

To isolate the shadow, load the [shadow profile](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/shadow/shadow.calibration) and press **A** for Layers. Compare the area below the right pair with **B**. In your app, use `profile.set(GlassParameter::GroupShadow, 1.)?`. The shadow works with `.refraction(false)` and respects the parent clip. Allow 10 pt of clearance around the group to see the entire effect. The [photo comparison](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#group-shadow) also shows how a later group picks up this shadow.

If you construct a patched `gpui::GlassLens` directly, use `group_edge: Default::default()` for the original behavior. For custom values, use `gpui::GlassGroupEdge::new(falloff, filtering).with_shadow(amount)`. Existing two-argument constructor calls keep the shadow off. Direct `GlassGroupEdge` literals need the new byte field `shadow: 0` to retain their previous appearance.

Press **T** for **Sweep**. Read left to right across the rows. Each sample moves the background by 2 pt. The last sample returns to the starting stripe pattern. Use **B** to compare defaults and **S** to save your edits. For measurement, keep the window active at 2× with standard contrast and transparency. Move the pointer off the glass and save the full client area as a PNG at its original resolution, without color conversion.

```sh
python3 scripts/verify-calibration-stripes.py --capture target/sweep.png --appearance light
python3 scripts/verify-calibration-stripes.py --check-recorded
```

Use `--appearance dark` for the dark reference. The [measurements](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#group-refraction) report the left and right edges separately, starting 0.25 pt inside each edge and moving inward in 0.5 pt steps. A positive value means an inward shift. Check the mean and maximum displacement errors alongside the face and rim color errors. The change scores compare neighboring positions. They do not measure frame timing.

To check a result at a fixed screen position, start **Playback** at step 0 and save `00.png`. Press **]** twice between captures through step 32, saving `02.png`, `04.png` and so on in the same directory. Keep the window size and profile unchanged. The verifier checks both recorded lanes pixel for pixel and scores the live one.

```sh
python3 scripts/verify-calibration-stripes.py --playback target/positions --appearance light
```

For detailed edge measurements, advance **one** step per capture and keep every image from `00.png` through `32.png`. With a 2 pt step, changing the starting position can reverse the sign of the apparent error. The full run reports the first 2 pt of each edge across all 32 positions and the even and odd subsets separately.

```sh
python3 scripts/verify-calibration-stripes.py --playback target/positions --every-point --appearance light
```

#### Compare overlapping toolbars

Choose **Layers** in the [workbench](#try-the-calibration-workbench) or press **A**. The first row shows two independent `GlassToolbarGroup` controls. The second row draws both groups in each order. Watch the inner rim and the plus and minus signs beneath it. The small green square is painted last and should stay sharp. Use **B** to compare the original glass with your profile while paused.

- **D** cycles through Coffee, Cat, Rocket and Text. **P** plays or pauses the 64 pt scroll and return. **[** and **]** move one step. **N** advances to the next 16-step stop and wraps from 128 to 0. The slider seeks in either direction.
- **T** switches between a fixed 8 pt gap and a sweep. At steps 0, 16, 32, 48 and 64 the gap is 8, −8, 8, 32 and 8 pt. The return retraces the same geometry. A negative gap overlaps buttons within a pair. The two independent groups keep their own centers and paint order.
- Click **−** or **+** on any toolbar to adjust the gap for all four views in 1 pt steps, from −12 through 32 pt. This holds the selected gap while the background scrolls. **T** resumes the sweep.

With the bundled recordings, the SwiftUI row appears only for matching photographs at an 8 pt gap and a shift of 0, 32 or 64 pt. The [workbench capture](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/layers/workbench.png) shows both orders. The source Mac captures are converted to sRGB for display and measurement. To add reference images for text and other gaps, [capture a native layer sweep](#capture-a-native-layer-sweep). The [layer measurements](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#overlapping-toolbars) separate single groups, intersections and the effect of swapping the order.

For a 2× desktop, keep the window active with standard contrast and transparency. Move the pointer away from the controls. Capture unscaled client PNGs as described in the measurements. Use a separate output folder for each new run.

```sh
python3 scripts/verify-calibration-layers.py --capture target/layer-frames --output target/layer-results
python3 scripts/verify-calibration-layers.py --check-recorded
```

#### Capture a native layer sweep

On a 2× Mac with macOS 26 or later, allow screen recording and keep the test windows active. Use standard contrast, transparency and motion. From a prepared checkout, choose the default, [paired](#tune-glass-by-appearance) or shadow-only Metal profile. SwiftUI uses standard Regular glass in every run.

```sh
./scripts/compare-groups --layer-sweep
./scripts/compare-groups --calibration evidence/linux/calibration/filter/paired.calibration --layer-sweep
./scripts/compare-groups --calibration evidence/linux/calibration/shadow/shadow.calibration --layer-sweep
```

Each run visits nine stops on Coffee, Cat, Rocket and Text in both appearances. It captures the bare background, each toolbar alone and both paint orders. The text is the same raster image in both renderers. The verifier checks focus, display profile, artwork, symbol positions and the foreground mark, then writes `layer-sweep.json` and two sRGB atlases in the printed run directory. The measurements cover settled positions. For the return, the verifier keeps the actual frames and reports how far they differ from the corresponding forward frames.

Set `RUN` to the printed directory. To compare the archived Linux profiles with the same SwiftUI images and inspect the sweep in the workbench, run these commands from the checkout root.

```sh
python3 scripts/verify-calibration-sweep.py --check-recorded --native "$RUN"
GLASSLOOM_LAYER_REFERENCE="$RUN" cargo run --locked -p glassloom --example calibration
```

The first command writes `layer-sweep-linux.json` alongside the Mac captures. It compares the original, fully filtered, paired and shadow-only profiles. The shadow score measures each renderer’s change from its own bare backdrop, 1 to 10 pt outside the lower arcs. In the workbench press **A** for Layers, **T** for the gap sweep and **N** for each stop. **D** changes the backdrop. The reference row appears only at the captured step and gap. Without `GLASSLOOM_LAYER_REFERENCE` the workbench uses the bundled photo references. See the [Linux measurements and capture instructions](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#paired-layer-sweep).

### Replay the preference comparison

Run `./scripts/compare-preferences --paired` on a 2× Mac with the same OS build as the recorded reference, standard contrast, Reduce Transparency off and Reduce Motion off. It captures the app’s opaque setting across 21 strengths on two backgrounds in each appearance. The desktop settings stay unchanged. Keep the window in front. Regrade the saved comparison with `python3 scripts/verify-paired-opaque.py evidence/macos/preferences/paired --check-recorded`.

Run `python3 scripts/verify-preferences.py evidence/macos/preferences --check-recorded` with Pillow and NumPy for an offline comparison. The [recorded results](../evidence/macos/preferences/results.json) include all three native styles, the neutral steps, the rim and idle recovery.

The optional live command `./scripts/compare-preferences --change-system-settings` temporarily changes the desktop-wide Liquid Glass tint and Reduce Transparency. Use a 2× English macOS 27 session with standard contrast, Reduce Motion and Reduce Transparency off, Xcode, Accessibility and window capture permissions. Leave the windows undisturbed. The runner records the original settings, restores and reads them back on exit, then grades the new captures. After a forced shutdown check the original values in `target/glass-preferences.*/settings.json`.

## Test surface recovery

The patched renderers automatically handle a replacement backing layer on Metal and a lost surface on Linux. Keep your view state in the application.

Run the [surface recovery study](research.md#drawing-surface-recovery) from the checkout. Use a 2× Mac with the same capture permissions as the native comparisons, standard contrast and transparency, and Pillow and NumPy installed. The Linux commands use the Docker window environment.

```sh
./scripts/compare-recovery
./scripts/compare-linux --surface-loss
GLASS_APPEARANCE=dark ./scripts/compare-linux --surface-loss
```

Each command prints the capture directory. The [verification script](../scripts/verify-recovery.py) compares two chart positions before and after replacement, repeats at a larger size and checks the return to the original dimensions. The Mac test requests new Metal layers and records native SwiftUI alongside GPUI. The Linux fixture injects a loss into the next acquisition and checks the real replacement surface. Run `./scripts/check-preview` to regrade all 60 saved comparisons without changing any desktop settings. These checks leave GPU device loss and hardware Vulkan unverified.

## Platform support

Use this matrix to choose a preview backend. The archived checks cover the configurations listed here. The [component inventory](components.md) tracks individual SwiftUI behaviors.

| Platform | Rendering and appearance | Input and accessibility | Performance |
| --- | --- | --- | --- |
| macOS Metal | Live glass, Clear, Regular and composed Frosted. SwiftUI comparisons on an M2 Max at 2×. | Pointer, keyboard and selected accessibility actions, including AXSlider. Screen reader announcements remain open. | [32 runs at 1080p and 4K](research.md#metal-frame-times). No idle submissions. All runs exceeded the p95 latency budget. |
| Linux wgpu | Cargo selects the Linux renderer. X11 and Wayland on Mesa llvmpipe at 1× and 2× in light and dark. | Keyboard, AT-SPI actions and slider interruption checked. Physical input devices and screen readers still need testing. | Software Vulkan only. Hardware timing and fractional scaling remain open. |
| Windows | Opaque by default. Opt-in D3D11 glass passed six WARP readbacks against SwiftUI. | The 96 DPI light Settings replay matched 13 SwiftUI states. Windows accessibility and physical GPU testing remain open. | Unmeasured. |

To check the archived results on a clean checkout, use Python 3 with Pillow and NumPy. Run these commands from the repository root.

```sh
python3 -m venv target/glass-python
target/glass-python/bin/python -m pip install 'Pillow>=10.1' numpy
PYTHON=target/glass-python/bin/python ./scripts/check-preview
```

The check compares the Mac material and refraction captures with SwiftUI, reads the recorded Mac accessibility actions, verifies the Linux slider values against its pixels and recomputes the Metal frame report. A successful exit means the evidence is reproducible. The final lines show how many runs met the latency target. No desktop settings change during this check.

For a fresh comparison, use the [SwiftUI setup](#compare-a-change-against-swiftui) and run `./scripts/compare-native`, `./scripts/compare-pointer` and `./scripts/check-slider-access` on a Mac with the necessary capture and accessibility access. For Linux, run `./scripts/compare-linux` and `./scripts/compare-linux --slider` in Docker, then repeat each with `GLASS_APPEARANCE=dark`. See [the Linux setup](#use-the-linux-wgpu-port) for the separate dependency and platform requirements.

## Measure frame times

Use a 2× Mac with a 120 Hz capable display, Xcode and a graphical session. Leave the test windows active and uncovered. The release probe opens 32 windows in sequence. Give each run a new output directory.

```sh
cargo build --locked --release --features presentation-trace
python3 scripts/frame_study.py target/my-frame-study --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/frame_study.py target/my-frame-study --check-recorded
```

Compare opaque controls, individual Regular surfaces and rows of eight buttons on one surface. A shared row uses `horizontal_group(8, px(8.), px(32.))` behind eight independent `GlassButton` elements with `.on_shared_circle(px(48.))`. Use this for controls that should visually merge. Independent surfaces preserve separate contours and paint order.

The [frame study](research.md#metal-frame-times) reports GPU time and the time from a scene update to its first presentation. Inspect the actual drawable size and the display size separately. The update rate is requested by the app and may differ from the display’s refresh rate. The archived report includes skipped drawables, missing callbacks and idle work.

## Choose Metal buffering

GPUI uses three drawables by default. Keep that setting for general use. For windows with a small number of shared surfaces, test `GlassBuffering::Double` to see whether a shorter queue reduces the time to presentation. The setting applies to every element in that window. With two drawables, `request_glass_frame` skips the extra layer request to avoid leaving a stale frame after a quick reversal. On unsupported backends `apply` returns false and leaves the window alone.

```rust
use glassloom::GlassBuffering;

// After cx.open_window returns a handle
let enabled = handle.update(cx, |_, window, _| {
    GlassBuffering::Double.apply(window)
})?;
```

Call this outside render, layout and paint. `GlassBuffering::Triple.apply(window)` restores the pinned GPUI default. Both settings preserve display synchronization.

On the measured Mac, two buffers saved about one refresh interval for the shared 4K toolbar at 120 Hz. With 24 independent surfaces, two buffers cut throughput to 70–73 updates per second. Check your own scene in both modes before opting in. The [buffering study](research.md#metal-buffering) includes the reversed launch order.

```sh
cargo run --locked -p glassloom --example toolbar -- --eight --double-buffered
cargo build --locked --release --features presentation-trace
python3 scripts/buffering.py target/my-buffer-study --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/buffering.py evidence/performance/buffering --check-recorded
```

The replay uses the same Mac display setup as the frame study. It opens 48 fixture windows in sequence. Compare both the p95 update-to-screen time and the rate of distinct presented updates.

## Compare a change against SwiftUI

In a graphical macOS session, run the probe and select **Glassloom**, **SwiftUI**, or **AppKit**. **Shift contours** moves the same background under each surface. **Zero bend** provides the displacement control.

```sh
cargo run --locked -p glassloom-probe
```

Install the measurement dependencies into a virtual environment and rerun the fixture. Grant the test binary window capture access if macOS prompts. The images are saved locally in a new directory under `target/`.

```sh
python3 -m venv target/glass-python
target/glass-python/bin/python -m pip install 'Pillow>=10.1' numpy 'wgpu==0.33.0'
PYTHON=target/glass-python/bin/python ./scripts/compare-native
target/glass-python/bin/python scripts/check_wgsl.py
```

Use `GLASSLOOM_REFERENCE_APPEARANCE=light ./scripts/compare-native` for the Aqua baseline, or set the value to `dark` to measure Dark Aqua. This override applies to the capture window. Leaving it unset follows the desktop appearance. Keep the fixture window visible during capture. If the verifier reports identical Backdrop and GPUI frames, run the comparison again when the window can redraw. Out-of-configuration captures report informational scores.

Review the unchanged foreground, the bent line, material error and the separate rim error for Clear and Regular. The numeric regression limits apply to the documented active Aqua and Dark Aqua configurations. The suite also checks 21 keyboard-selected strength positions and two Frosted comparisons. The offscreen test uses the recorded configuration. To test a backend port, capture the same scene from a real GPUI window on the target OS.

To measure window activation, run the dedicated suite in the same graphical macOS session. A second window in the probe takes keyboard focus and returns it. Leave the probe application active until it exits. The command tests both window appearances and prints the output directory.

```sh
PYTHON=target/glass-python/bin/python ./scripts/compare-native --activation
```

The suite scores Clear, Regular and the Frosted composition on the chart and tonal steps, checks the return to key pixels and exercises all 21 inactive strength stops. Its `verified/` directory contains numerical results, labeled comparisons and the original SwiftUI tonal-step windows. The Linux window suite also transfers focus to a second client and compares with these fixtures. Pass `--activation-native PATH/verified/dark` (or `light`) to `ports/linux/verify.py` when using your own matching native run.

To test switching apps, run `PYTHON=target/glass-python/bin/python ./scripts/compare-native --app-switch` and let the two fixture processes exchange focus until the command exits. Each specimen stays mounted through both a same-app window switch and a handoff to the companion app. The verifier checks the foreground process, compares every pixel inside the capsule between the two cases, and grades recovery against the initial key-window capture.

### Measure Increase Contrast

Run the first command in a standard-contrast macOS session and the second in a session with **System Settings → Accessibility → Display → Increase contrast** enabled. Each command reads the current preference and captures Aqua and Dark Aqua. Keep the raw output directories if you want to compare the change within each renderer.

```sh
PYTHON=target/glass-python/bin/python ./scripts/compare-native --contrast standard
PYTHON=target/glass-python/bin/python ./scripts/compare-native --contrast increased
target/glass-python/bin/python scripts/verify-contrast.py INCREASED_RUN increased --require-calibrated --standard-run STANDARD_RUN
```

Use the same Mac, scale, and OS build for both runs, with Reduce Transparency off and Reduce Motion matched. The Metal preview reads Increase Contrast automatically at startup and when the setting changes. Existing `GlassSurface` calls pick up the material response at the app’s selected strength. The explicit `opaque(true)` setting continues to bypass the glass pass. The Linux window port currently supplies standard contrast.

The verifier checks the macOS preference, the SwiftUI environment, the interior and rim, and the foreground text at all 21 strengths. Open `verified/light-contrast.png` and `verified/dark-contrast.png` after the paired run. To reproduce the key-to-inactive window comparison while Increase Contrast is enabled, run the following command.

```sh
GLASSLOOM_CAPTURE_CONTRAST=increased PYTHON=target/glass-python/bin/python ./scripts/compare-native --activation
```

The opt-in transition test temporarily changes Increase Contrast in System Settings. It uses macOS Accessibility access for the terminal running the test so that the probe can keep keyboard focus. It opens an idle Aqua window, switches contrast, then opens an idle Dark Aqua window and switches back. It restores the original preference on exit and prints a capture directory. Substitute that directory for `TRANSITION_RUN` below.

```sh
./scripts/compare-contrast-transition
target/glass-python/bin/python scripts/verify-contrast.py INCREASED_RUN increased \
    --require-calibrated --standard-run STANDARD_RUN \
    --transition TRANSITION_RUN/light --transition TRANSITION_RUN/dark
```

Use the following command with NumPy, Pillow and SciPy installed to reproduce the original chart fits from the published pre-correction samples. The tonal steps and shifted chart are reserved for validation.

```sh
target/glass-python/bin/python scripts/fit-contrast.py evidence/macos/contrast/increased \
    --focus evidence/macos/contrast/increased/inactive
```
