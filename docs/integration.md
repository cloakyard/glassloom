## Try Glassloom 0.3

**0.3.0** is a source preview. Build from your working copy of [`dev`](https://github.com/cloakyard/glassloom/tree/dev) and record the commit you tested. APIs can change before release. For browser projects, [install the Web package with npm](#install-glassloom-web-with-npm).

| Platform | What to install | First run |
| --- | --- | --- |
| [macOS](#macos-03) | Stable Rust, Xcode with the macOS SDK and a Metal GPU | Start a slider with refraction enabled |
| [Windows](#windows-03) | Stable Rust for MSVC, C++ Build Tools, a Windows SDK and Git Bash | Compare opaque controls with opt-in D3D11 |
| [Linux](#linux-03) | Stable Rust, development headers, Vulkan and an X11 or Wayland session | Start the slider with Vulkan on X11 or Wayland |
| [Web](#install-glassloom-web-with-npm) | Node.js LTS, npm and a bundler | Mount a slider or [try the standalone demos](#get-the-development-web-package) |
| [React 19](#try-the-react-editor-on-dev) | The same Web package, Node.js LTS and npm | Build the Vite editor or import its controls |

iOS and iPadOS provide [native SwiftUI references](../reference/catalog/README.md) for comparison. The desktop Rust installer targets macOS, Windows and Linux. The browser module uses app-provided artwork.

| I want to try | Start here |
| --- | --- |
| Touch-sized desktop controls, per-control overrides and a grid shared with Web | [Choose controls and set the application profile](https://github.com/cloakyard/glassloom/blob/dev/docs/control-architecture.md#touch-behavior-on-a-desktop) |
| A native Rust window on macOS, Windows or Linux | [Run the desktop starter](#run-the-development-slider) |
| The same lens and three scenes on desktop and Web | [Run Aperture](https://github.com/cloakyard/glassloom/blob/dev/docs/aperture.md) |
| A movable glass lens over two photographs | [Try Glass Studio](#try-glass-studio) |
| All 14 desktop examples as local executables | [Build and export the starters](#build-and-export-all-starters) |
| Field Notes, adaptive tabs or automatic label contrast | [Build the development Web package](#get-the-development-web-package) |
| A React 19 sidebar and precision inspector | [Get the same Web package](#get-the-development-web-package), then [create the tone editor](#try-the-react-editor-on-dev) |
| An existing Rust app | [Install the 0.3 library](#integrate-03-into-a-rust-app) and check its dependency path |
| State and PNGs for a coding agent | [Inspect the Web examples](#inspect-a-web-control-without-opening-a-window) or [replay native controls on Mac](#inspect-a-native-control-on-mac) |
| A SwiftUI comparison on Mac | [Compare tab motion](#compare-tab-motion-on-mac) or [check the packaged desktop app](#check-the-development-packages-on-mac) |
| A development environment matching the release checks | [Check the contributor toolchain](#check-the-contributor-toolchain) |

### Choose your desktop

The source installer, workspace and 0.3 release candidate share GPUI 0.3.0 across macOS, Windows and Linux. Use [Rust with rustup](https://rustup.rs/), Git, Python 3.12 or newer, curl and tar. Release checks use stable Rust. Run `rustup update stable` to refresh an existing installation. The installer verifies the renderer download. Cargo downloads the remaining dependencies during the first build.

#### macOS setup

Use a Metal-capable Mac. Install Xcode and open it once to finish setup. From the checkout, check the compiler and SDK, then install the pinned WGSL to Metal translator. The installer runs it once when preparing an app or library.

```sh
xcrun --find clang
xcrun --sdk macosx --show-sdk-path
rustc -Vv
python3 --version
cargo install naga-cli --locked --version "$(python3 scripts/shaders.py --naga-version)"
```

If both paths appear, [run the development slider](#run-the-development-slider). If either is missing, [select the Xcode toolchain](#prepare-the-macos-metal-preview). The separate SwiftUI reference recordings require macOS 26 or newer.

#### Windows setup

Install Git for Windows, Python 3.12 or newer and Visual Studio Build Tools. Select **Desktop development with C++**, the MSVC toolset for your processor and a Windows SDK including `fxc.exe`. Open **Git Bash** for all the commands in this guide.

```sh
python --version
command -v cygpath
rustc -Vv
```

Check the `host` line. Use `x86_64-pc-windows-msvc` for x64 or `aarch64-pc-windows-msvc` for ARM64. If it ends in `-gnu`, switch this Git Bash session to MSVC first. These commands show the x64 target. Substitute the ARM64 target on Windows on Arm.

```sh
rustup toolchain install stable-x86_64-pc-windows-msvc
export RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc
rustc -Vv
```

Once the host is correct, [run the development slider](#run-the-development-slider). The first run uses opaque controls. You’ll enable D3D11 after checking the slider.

#### Linux setup

Use a terminal in an X11 or Wayland desktop session. Install the [Linux build packages](#linux-build-packages), including the development headers and Vulkan tools. For Ubuntu ARM64 in UTM, use the [wrapped driver check](#ubuntu-arm64-in-utm). On a regular Linux desktop, check the session and driver directly.

```sh
rustc -Vv
python3 --version
echo "$WAYLAND_DISPLAY $DISPLAY"
vulkaninfo --summary
```

At least one display variable should have a value and Vulkan should list a device. A software device such as llvmpipe works for trying controls. Use a physical GPU for performance measurements. [Run the development slider](#run-the-development-slider).

### Run the development slider

After checking your [desktop prerequisites](#choose-your-desktop), run these commands in a new directory. If you already have the development source, open a terminal in its root and skip the clone.

```sh
git clone --depth 1 --branch dev --filter=blob:none --sparse https://github.com/cloakyard/glassloom.git glassloom-dev
cd glassloom-dev
git sparse-checkout set crates/glassloom licenses patches ports/linux ports/windows/renderer scripts shaders
git rev-parse HEAD
```

Run one of the platform blocks below from that checkout. Each creates a new directory next to it. For a different interface, [choose a starter](#choose-a-desktop-starter) before you run the installer.

#### macOS 0.3

[Check Xcode and the SDK](#macos-setup). Run in Terminal on a Mac with Metal.

```sh
python3 scripts/install ../glassloom-slider
cd ../glassloom-slider
cargo run
```

Press Tab, then Right. **Glass strength** should change from 50% to 55%. Drag across the range and watch the orange stripe through the glass. Reduce Transparency can make the surface solid.

#### Windows 0.3

[Check the MSVC host and Git Bash](#windows-setup). From Git Bash run the opaque version first. Close it before the second command that starts the app.

```sh
python scripts/install ../glassloom-slider
cd ../glassloom-slider
cargo run
cargo run --locked --features windows-glass
```

The starter forwards `windows-glass` to the library. With D3D11 enabled, compare the same orange stripe at 0%, 50% and 100%. Check that the slider responds to keyboard input in both runs.

#### Linux 0.3

**Ubuntu ARM64 in UTM 5.0.9** — Start with [software Vulkan](#ubuntu-arm64-in-utm) before opening a window. The default graphics path failed in this guest.

[Install headers and check Vulkan](#linux-setup). Run in a terminal inside your X11 or Wayland session. If the window stays opaque, [check the Vulkan adapter and session](#use-the-linux-wgpu-port).

```sh
python3 scripts/install ../glassloom-slider
cd ../glassloom-slider
cargo run
```

Tab to the slider and use Right to reach 55%. Check both ends of the range with a drag. The installer enables both Wayland and X11 through `glassloom::gpui_platform`. A software Vulkan adapter can check functionality. Use a hardware adapter for timing.

### Try Glass Studio

[Glass Studio](../crates/glassloom/examples/glass_studio.rs) puts a lens, two photographs and an inspector in one window. Run the commands from the root of the 0.3 checkout. The photos are embedded. Edits last until you reset the view or quit.

For an editable [standalone app](#choose-a-desktop-starter), run `python3 scripts/install --starter glass-studio ../glassloom-studio` and then `cargo run --manifest-path ../glassloom-studio/Cargo.toml`. On Windows use `python` in Git Bash and add `--locked --features windows-glass` to the second run to try D3D11. In [Ubuntu ARM64 on UTM](#ubuntu-arm64-in-utm), prefix every `cargo run` with `./scripts/ubuntu-software-vulkan`.

For a packaged app, use the [editable Icon Composer project](../artwork/Glassloom.icon) as the Xcode app icon named `Glassloom`. On Linux, set `Icon` in the desktop entry to the installed absolute path of [Glassloom-square.png](../artwork/Glassloom-square.png) and `StartupWMClass` to `com.cloakyard.glassloom.studio`. See [how to regenerate the icons](../site/DESIGN.md#product-mark-and-link-previews) after an edit.

To run the example directly in the full checkout on a [Mac with Metal](#macos-setup), use

```sh
./scripts/prepare
cargo run --locked -p glassloom --example glass_studio
```

On [Linux](#linux-build-packages), build the example and start it with Mesa software Vulkan. This also works in the [Ubuntu ARM64 guest in UTM](#ubuntu-arm64-in-utm).

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu --example glass_studio
./scripts/ubuntu-software-vulkan target/ubuntu/debug/examples/glass_studio
```

To use XWayland with window decorations in this GNOME guest, replace the last command with `./scripts/ubuntu-software-vulkan env -u WAYLAND_DISPLAY target/ubuntu/debug/examples/glass_studio`. Keep the software launcher on both paths in UTM.

1. Grab anywhere on the lens, including near its rim. Pressing on the exposed photo brings the lens to the pointer. Keep holding and drag it across the inspector. Picking up the lens clears focus from the previous control. The grip fades and the controls underneath keep their values. Press Escape to undo a drag. Tab ends it at the current position. During resize the lens follows your grip until it reaches an edge. After release it keeps its proportional position.
2. Turn on **Show grid**, choose **Lens options → Clear** and move across the surf. Toggle **Refraction** to isolate the effect on nearby lines. Try **Regular** and **Frosted** at the same position.
3. Change the shape and size, zoom the photo, edit the caption and choose **Next photo**. **Reset** opens a confirmation sheet. Cancel to keep your settings or confirm to start again.

To compare the two windows, choose **Next photo** once from a fresh launch. Leave **River delta** at 100% zoom, select **Circle**, raise **Lens size** to 6 and choose **Lens options → Clear**. Keep **Refraction** on and the grid off. Pick up the lens over a river bend, drag it across the ridge and release. The [automated replays](agent-inspection.md#inspect-glass-studio) cover this clear circle, a rounded tile and the default capsule.

For comparable feedback, include the platform, photo, shape, strength and whether the problem appeared on press, during movement or after release. In UTM, capture the visible VM window from macOS for color comparisons. The UTM 5.0.9 screenshot export brightened the entire desktop in this setup.

### Morph a glass outline

Change the shape or size in Studio, then choose a different destination before the motion finishes. Grab the moving edge to hold its current outline through the drag. Release to finish the change. The [browser example](../examples/morph/README.md) runs locally with the same response.

Keep one `GlassMorph` per independently changing surface. Sample once during GPUI render and use the result for the surface, clip and rounded hit area. The host supplies the position. Width and height must be finite and positive. The radius is clamped to the smaller half dimension.

```rust
// view.outline is initialized with glassloom::GlassMorph::default().
if let Some(face) = view.outline.frame(width, height, radius, window, cx) {
    let size = gpui::size(gpui::px(face.width as f32), gpui::px(face.height as f32));
    let corner = gpui::px(face.radius as f32);
    // Draw and hit-test the same size and corner radius.
}
```

The GPUI helper follows Reduce Motion and requests frames only while moving. For an external clock use `sample(width, height, radius, instant, reduce_motion)`. Passing the visible dimensions and `true` holds the shape and discards velocity. On a normal change the lens carries its velocity into the new target. See [Glass Studio](../crates/glassloom/examples/glass_studio.rs) for the complete pickup and release path and [the replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/morph/README.md) for the measured limits.

### Choose a desktop starter

From the development checkout, choose a fresh destination per app. Omit `--starter` for the slider. In Git Bash on Windows use `python` in place of `python3`. In [Ubuntu ARM64 on UTM](#ubuntu-arm64-in-utm), launch from the checkout with `./scripts/ubuntu-software-vulkan cargo run --manifest-path ../places/Cargo.toml` after installation.

```sh
python3 scripts/install --starter adaptive-toolbar ../places
cd ../places
cargo run
```

| `--starter` | Try this in the new app |
| --- | --- |
| `slider` (default) | Drag the thumb and compare Clear, Regular and Frosted |
| `adaptive-toolbar` | Narrow the window and activate a command from More |
| `field-cards` | Tab between Track title and Artist name and follow the card focus ring |
| `forms` | Change a preference and check its value in the form |
| `preferences` | Press N to narrow the layout and R to mirror it |
| `touch-targets` | Try a compact control near the edge of its larger target |
| `indicators` | Press W to wait, T to animate progress and R for reduced motion |
| `scroll-glass` | Scroll horizontally over the upper capsules and vertically over the lower ones |
| `library` | Choose **Open Settings**, edit **Profile**, then close Settings with Cmd+W on Mac or Ctrl+W elsewhere and check the summary in the main window |
| `glass-studio` | Choose **Next photo**, **Circle** and **Lens options → Clear**, then [drag the lens over the river](#try-glass-studio) |
| `aperture` | Drag the lens across the surf, press **S** to change shape and **M** to compare materials. Press **3** and **G** to inspect refraction over a grid. |
| `fieldwork` | Drag the zoom percentage, choose **Keep photo** and check that **Next photo** resets the zoom |
| `tab-search` | In [Estuary](#drive-search-from-a-rust-view), drag the lens between albums, tap Search and type **coast** |
| `lightbox` | Press D to cycle through sample devices and L to change the toolbar layout |

To edit the lens showcase, run `python3 scripts/install --starter aperture ../aperture` from the checkout. Open `../aperture/src/main.rs` for the controls and `../aperture/src/aperture/symbols.rs` for the icons. Aperture, Estuary, Glass Studio, Fieldwork and Lightbox embed photos from `src/fieldwork/` at compile time. Aperture also embeds `src/aperture/prism.jpg`. Their manifests enable JPEG decoding.

The installer copies the library into `vendor/glassloom`. Run `cargo tree -p glassloom --depth 0` inside the generated app and look for `glassloom v0.3.0` at that path. Save the lockfile after the first build. Run `cargo run --locked` to reopen the app.

### Build and export all starters

From the checkout, run `python3 scripts/check-starters` to build each app with its own manifest and check the library documentation. The check shares a temporary copy of the library across builds. It opens no windows, so you still need to launch the apps to check rendering and input.

To keep the executables, use the following command with a directory that does not yet exist. On Windows use `python` in Git Bash.

```sh
python3 scripts/check-starters --export-bins ../glassloom-apps
```

After all checks pass, the script copies only the host’s development executables into that directory. File names use underscores in place of hyphens. macOS and Linux produce 14 executables each. Windows builds both variants for every starter, giving 28 executables. The apps still need the [platform runtime and graphics driver](#try-glassloom-03).

| Host | Launch Aperture from the checkout |
| --- | --- |
| macOS (Metal) or Linux (Vulkan) | `../glassloom-apps/aperture` |
| Ubuntu ARM64 in UTM | `./scripts/ubuntu-software-vulkan ../glassloom-apps/aperture` |
| Windows in Git Bash | Run `../glassloom-apps/aperture.exe` for opaque controls. Close it and run `../glassloom-apps/aperture_d3d11.exe` for experimental glass. |

To launch Glass Studio instead, replace `aperture` with `glass_studio` in the command for your platform.

For a different host, only metadata checks are available. For example, `python3 scripts/check-starters --metadata-only --platform windows` verifies the generated Windows targets without compiling them. This still prepares the runtime and can require a download. You can’t combine `--metadata-only` with `--export-bins`.

### Integrate 0.3 into a Rust app

Run the library installer from the same development checkout. This example assumes an existing sibling app called `my-app`. Use a fresh directory for each platform snapshot. Windows uses `python` in Git Bash.

```sh
python3 scripts/install --library-only ../my-app/vendor/glassloom
cd ../my-app
```

Add the local dependency under `[dependencies]` in `Cargo.toml`, replacing any registry entry.

```toml
glassloom = { path = "vendor/glassloom" }
```

- **macOS, Linux and Windows** start with `glassloom::gpui_platform::application()`. Opening a window returns a task. Await it or call `opened.detach_and_log_err(cx)` as in the [slider starter](../crates/glassloom/examples/slider.rs).
- **Windows** enables D3D11 when you add `features = ["windows-glass"]` inside the dependency’s braces.
- **Workspaces** keep `vendor` at the root, add it to `workspace.exclude` and [inherit the path dependencies](#use-a-cargo-workspace).

Use the types from `glassloom::gpui` in your views. Run `cargo check` and `cargo tree -p glassloom --depth 0`, then [add a glass slider](#add-a-glass-slider). Reinstall into a new path when you want to pick up changes from the checkout.

#### Use a Cargo workspace

Keep `vendor/glassloom` next to the root manifest, outside the member directories. For an app in `apps/player`, the layout looks like this.

```text
my-app/
  Cargo.toml                  # [workspace] and [workspace.dependencies]
  apps/player/Cargo.toml      # [dependencies]
  vendor/glassloom/Cargo.toml # installed sources
```

1. Under `[workspace]`, add `exclude = ["vendor"]` or append `"vendor"` to the existing list. Keep the existing members.
2. Under `[workspace.dependencies]`, add the [local dependencies for your platform](#integrate-03-into-a-rust-app). Resolve paths from the workspace root.
3. Under `[dependencies]` in `apps/player/Cargo.toml`, add `glassloom.workspace = true`.
4. Run `cargo check` from `apps/player`.

If Cargo reports that `workspace.package.edition` is missing while loading GPUI, check the location of `vendor` and the root exclusion. Installing inside a member can make Cargo look for the renderer’s workspace settings in your project.

### Choose a text style

On the 0.3 branch, use `GlassTextStyle` for a shared size, weight and line height. Pick a role first. Use the same app text scale on related roles and leave room for a second line. The style keeps the host font family and language. GPUI already handles the display scale.

```rust
use glassloom::{GlassText, GlassTextStyle, gpui::div};

let scale = 1.25;
let article = GlassTextStyle::BODY.scaled(scale).apply(div());
let title = GlassText::new("title", "North Pier")
    .text_style(GlassTextStyle::TITLE_2.emphasized().scaled(scale));
```

`GlassLabel` also accepts `.text_style(...)`. A child with its own style needs the scale explicitly. The 11 roles use [macOS text metrics](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/native/README.md). Body starts at 13 pt with a 16 pt line height. The app supplies the preferred scale on desktop. Use Small or larger for buttons with essential labels. The optional Mini face has a measured 9 pt label.

For Web apps, keep the browser's default root size, declare the document language and load the [control styles](../ports/web/README.md#support-larger-text). Test both the reading view and a pressed control at larger sizes. The [typography audit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/README.md) lists supported Dynamic Type roles and compact exceptions.

### Get the development Web package

**Adding controls to an app?** [Install `@cloakyard/glassloom` with npm](#install-glassloom-web-with-npm). The ZIP below contains standalone demos and the React starter. The runtime is the same in both packages.

For a download, open a successful [Glass profiles and browser optics run on dev](https://github.com/cloakyard/glassloom/actions/workflows/glass-profiles.yml?branch=dev). Sign in to GitHub and download `Glassloom-Web-dev-<hash>.zip` from **Artifacts**. Extract it and open the `glassloom-web` directory in a terminal.

To build locally use Git and Node.js LTS. In an existing full development checkout, start at the `node` command. For a fresh clone start in a new parent directory. The builder uses Node built-ins and refuses to overwrite an existing output directory.

```sh
git clone --depth 1 --branch dev --filter=blob:none --sparse https://github.com/cloakyard/glassloom.git glassloom-web-src
cd glassloom-web-src
git sparse-checkout set crates/glassloom/src ports/web shaders
node ports/web/build.mjs ../glassloom-web
cd ../glassloom-web
```

Both paths give you `explore.html`, `editor.html`, `create-react.mjs` and a versioned `glassloom-<hash>` directory. If you only see the slider and GPU check, check that you used the development build. Keep the JS, CSS and shader together when updating.

- **Plain Web** — In `glassloom-web`, run `python3 -m http.server 8080 --bind 127.0.0.1` (Windows uses `py -3` in place of `python3`). Open [Field Notes](http://127.0.0.1:8080/editor.html) and [check editing and touch](#try-the-editor-on-dev).
- **React** — Skip the Python server and [create a Vite app](#try-the-react-editor-on-dev) from the same folder.

For a [sheet with multiple heights](../ports/web/README.md#swipe-a-row-and-resize-a-sheet), supply the visible heights in CSS pixels. Set `expandToEdges: true` on `mountPresentation` if the highest stop should reach the sides and bottom on a phone. Include `viewport-fit=cover` in the viewport meta tag for a full-screen host. The controller keeps the bottom safe area inside the sheet. Adding another inset to the same content leaves a second gap. [Dispatch](../site/src/dispatch.ts) shows the opt-in.

When scaling a [switch](../ports/web/switch.mjs), transform the whole wrapper so the checkbox, track and thumb share one coordinate space. A 16 px horizontal drag on a switch at twice its normal width should move the thumb 16 px before it settles. [Replay both controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/touch-scale/README.md) in a simulator.

For a temporarily unavailable editor panel, set `inert` on its container. The development package also checks `aria-disabled="true"` on ancestors of switches, steppers, tab docks and split handles. Turning the panel back on during a press leaves the old gesture canceled. A held stepper stops repeating when it loses focus. If a tab selection callback moves focus into an editor, the dock leaves it there. See the [contact tests](../site/scripts/test-contact-consumer.mjs) and [pane tests](../site/scripts/test-pane-consumer.mjs).

### Update a control while someone is using it

Keep the same input and controller when a view rerenders. Repeating a slider maximum, stepper label or unchanged bounds preserves the current gesture. Changing a limit or step during a press cancels the old contact, even when the original attribute is restored before release. [Replay these cases](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/control-updates/README.md) before wiring a live data source.

- With `mountGlassButton`, keep the action on the native `click` listener. Call `controller.cancel()` if you replace the action while a pointer or Space is down. A button can still be dragged out and back in. [Replay interrupted submissions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/button-ownership/README.md) with a mouse, keyboard and emulated touch.
- During the [Search transition](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/routing/README.md), let the dock handle presses on the moving field. During expansion, Back and Close accept input once visible. Escape cancels a held command and returns to the tabs once. During [tablet dismissal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/dismissal/README.md), a finger can select another destination while the Search controls finish contracting.
- In [Library Settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/settings/README.md), keep the browser’s composition events on the Profile field. If the dialog closes in the middle of an edit, reopening restores the last committed value. Tab and Shift-Tab skip hidden, disabled and inert controls.
- With `mountCommands`, resolve the current editing target when a command runs. Keep a stable opener for [focus recovery](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-web/README.md) when the editor becomes unavailable. In [Rust menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/README.md), cancel the menu before replacing the action behind an otherwise identical row.
- For `mountLibrary`, keep the original row mounted through the prompt. Opening a dialog creates a new set of listeners. [Closing it ends those listeners](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/row-actions/README.md) so an old command cannot affect a new row.
- With `mountMediaSlider`, use `controller.setValue(value)` to set the current position. Changing `min`, `max`, `step` or the default `value` attribute redraws the thumb at the browser's resulting value. A default can differ from a value the user has edited.
- With `mountSwitch`, use `input.checked = enabled` and then `controller.refresh()` to apply application state. The `checked` attribute controls the default. A change to the default redraws the track when the browser also changes the current checked state.
- With `mountTree`, keep row identifiers stable. When an edit moves or replaces the focused row, the tree [scrolls that row into view](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/collections/README.md). An unrelated refresh leaves the user's scroll position alone.
- In Rust, moving a slider or switch during a press clears the old feedback. A switch normally cancels when disabled. Use `finish_drag_when_disabled(true)` only when a drag already in progress should finish. [Review the native replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/range-feedback/README.md) for the mouse and touch callback sequences.

Rust buttons, checkboxes and segmented pickers [cancel a press after a layout move](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/native-press/README.md). When the display scale changes, a press survives if pixel rounding explains the shift of every edge.

On macOS, [row commands](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/row-actions/README.md#mac-menu-commands) appear in a named `AXMenu`. Focusing a command highlights it without activating it. Query the menu again after reopening because the old commands expire on dismissal. Alerts and destructive confirmations expose a named sheet. VoiceOver announcements still need testing.

### Inspect a native control on Mac

Use a full 0.3 checkout with the [macOS setup](#macos-setup), Python 3.11 or newer and a logged-in Metal session. The [inspection guide](../docs/agent-inspection.md) covers sparse checkouts and the Node entry point. The Python command works without a browser.

```sh
python3 scripts/inspect-macos.py list
python3 scripts/inspect-macos.py suite --jobs 4 --capture failure
python3 scripts/inspect-macos.py run native/strength --scenario drag-return --capture frames
python3 scripts/inspect-macos.py run native/range --scenario touch-key --capture frames
python3 scripts/inspect-macos.py suite native/context --capture frames
python3 scripts/inspect-macos.py suite native/menu --capture frames
python3 scripts/inspect-macos.py suite native/timeline --capture frames
python3 scripts/inspect-macos.py suite native/studio --capture frames
python3 scripts/inspect-macos.py suite native/library --capture frames
python3 scripts/inspect-macos.py run native/views --scenario touch-reverse --capture frames
python3 scripts/inspect-macos.py run native/views --scenario touch-drag-transfer --capture frames
python3 scripts/inspect-macos.py run native/scroll --scenario touch-cancel --capture frames
python3 scripts/inspect-macos.py watch native/soundings --scenario drag-reverse --jsonl
```

For offline debugging, [query the whole interaction](agent-inspection.md#query-a-saved-native-frame) with `--timeline`. Start with `--profile` for a compact view of lens movement and peak drawing costs. Combine the two flags with `--at x,y` to inspect a point across checkpoints. The suite builds once for all 455 scenarios. The [macOS 27.3.1 run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/touch-owner/README.md#full-mac-replay) passed 33,346 checks with simulated input. Add `--tree` to capture the element hierarchy and [compare mouse and scroll targets](agent-inspection.md#distinguish-a-blocked-click-from-scrolling) offline. Check the top-level `status` and examine each case in `results`. A source edit during a run makes the whole suite stale. Repeat after saving or use `watch` to follow a single interaction.

For a single replay, open the images listed in `artifacts` and read `observations.checkpoints`. The slider should reach 100 and return to 50. When the switch reverses, its lens should move both ways with no change to the host value. The tab preview should return to Today without changing the panel. In the scroll scene, the content moves 48 pt behind a fixed glass panel. After cancellation, the next tap should fire exactly once.

For [keyboard and window interruptions](agent-inspection.md#inspect-keyboard-and-window-interruptions), compare the value and change count immediately before and after `late-up`. In the picker’s `touch-key` replay, Right moves the cursor to Mid. Lifting on Far must leave Near selected. Space commits Mid once. Run `python3 scripts/inspect-macos.py suite native/stepper --capture frames` to check the arrows, live repeat and focus transfer in Copies. Use `touch-drag-transfer-burst` in `native/range` to send the release before the next paint. The old control should stay unchanged when Space activates Pin. For the [slider](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/slider-focus/README.md), run `touch-move-transfer-burst` in `native/strength`. A drag from 50% to 75% must roll back to 50% once when focus moves. A late move toward 25% must leave the counter at two changes.

In [Place Library](agent-inspection.md#inspect-place-library), compare the profile at `edited` and `returned`. The new text should survive even when the panel closes in the same update. Use each checkpoint’s `viewport` to size the image for the active window.

The [sixteen scenes](../docs/agent-inspection.md#inspect-native-controls-on-macos) render into a private texture with simulated activation. Direct contacts exercise GPUI’s recognizer with synthetic samples. Use a visible window to test real focus, accessibility and presentation. Stop the watcher with Ctrl+C. Use `cargo clean --target-dir target/inspect-rust` to remove its isolated build.

### Inspect a Web control without opening a window

In a full 0.3 source checkout, use the [headless inspection guide](../docs/agent-inspection.md) to install the site's locked tools and Playwright Chromium. From the repository root, try a cancelled drag, a slider re-grip, overlapping buttons, grouped tabs and a keyboard error on a short display.

```sh
node site/scripts/inspect.mjs list --json
node site/scripts/inspect.mjs run audio/volume --scenario touch-cancel --capture frames
node site/scripts/inspect.mjs run player/position --scenario regrip --hz 120 --capture frames
node site/scripts/inspect.mjs run scroll/soundings --scenario wheel-overlap --capture frames
node site/scripts/inspect.mjs run scroll/soundings --scenario touch-resize --capture frames
node site/scripts/inspect.mjs run editor/views --scenario drag-cancel --capture frames
node site/scripts/inspect.mjs run editor/title-size --scenario invalid-cancel --viewport 390x520 --capture frames
```

Read the returned JSON and open the PNG paths under `target/inspect/`. Use `node site/scripts/inspect.mjs watch audio/volume` for a new result after each edit. A preview can arrive first. Wait for the latest generation's replay to pass before accepting a fix. The inspector runs registered examples with synthetic data and stays out of the Web ZIP.

### What changed for existing apps

Glassloom 0.3 consolidates five action presets. Use a shared `GlassButton` for Paste and New Document. Check `board.has_text()` while rendering and read `board.text()` when activated. Allocate a new document key only inside its action handler. For the standard inspector and toolbar shortcuts use `GlassCommandMenu::view()`. For custom actions use `GlassCommandGroup::new` with `GlassCommand` entries. Your app supplies the capture actions and checks provider availability before dispatch. On Web, group the items under `menus[].groups` for `mountCommands`. Lightbox passes the same group structure to `mountMenuExtra` for its Capture menu.

| Area | How to adopt the change |
| --- | --- |
| Label contrast | [Supply one or more background colors](#choose-label-contrast-on-desktop) for a desktop label or use [`GlassButton::opaque_backdrop`](#add-a-toggle-button) for a text button. On the Web, [select the labels to sample](#try-automatic-label-contrast). All are opt-in. |
| Fields | [Set the prompt color or focus ring](#style-a-field-inside-a-card) on a text, secure, search or multiline field without replacing its editing state. |
| Tab selection | Adjust [desktop lens size and elasticity](#tune-the-tab-lens) or [Web switch compression](#tune-web-tab-motion). Keep the current page visible until release. |
| Motion | [Share a spring](#animate-the-gap) between toolbar pairs or [retarget a spring](#retarget-a-custom-spring) with the current velocity. Desktop [menus](#add-a-glass-menu) and [linear progress bars](#show-progress-and-capacity) have their own durations. |
| Glass materials | [Share a profile between Rust and Web](#share-a-glass-profile-between-rust-and-web) to tune edge color separation and pull sheets. |
| Interrupted drags | [Sliders](#add-a-glass-slider) and [tables](#build-a-table) stop tracking when their bounds change. Keep the last accepted mouse value and discard unfinished touch previews. |
| Web editors | Adopt the [sidebar and inspector](#try-the-react-editor-on-dev) independently of the renderer. [Keep the canvases mounted](#update-an-editor-surface) when switching tools. Revoke artwork before changing files. |
| Performance | [Compare full-frame and overlay rendering](#run-the-web-study-on-dev) on the same adapter. Check idle draws separately from motion and [compare spring travel](research.md#spring-travel-in-the-web-dock) against the recordings. |

For a pilot, check an unfinished edit through search and resize, the opaque fallback, undo and file replacement. Repeat with the intended hardware and input methods. See [platform coverage](#platform-support) and the [open release checks](roadmap.md#release-milestones).

### Share a glass profile between Rust and Web

Glassloom 0.3.0 uses the same `glassloom.calibration` text file on desktop and Web. To try it, save this example. Both appearances use the same pull sheet depth. Dark mode has a softer highlight.

```text
glassloom-calibration-v2
sheet.depth=20
light.highlight.scale=0.95
dark.highlight.scale=0.85
```

- **Web** — Pass one `GlassProfiles` instance to [each surface](../ports/web/README.md#tune-a-shared-glass-profile). Call `profiles.load(text)` to update them together. Save with `profiles.toString()`.
- **Rust** — In a [GPUI event handler](#tune-glass-by-appearance), call `text.parse::<GlassProfiles>()?.apply(cx)`. Save the current settings with `GlassProfiles::current(cx).to_string()`.

Use `light.` and `dark.` for separate values. An unprefixed key sets both appearances. Missing settings take their defaults. Both readers reject unknown keys, duplicate settings for the same appearance and values outside the allowed range. When both appearances match, saving writes the single-profile header `glassloom-calibration-v1`.

| Key | Default | Range | Applies to |
| --- | ---: | ---: | --- |
| `lift.dispersion` | 0.2 | 0–1 | Color separation on raised controls |
| `surface.dispersion` | 0 | 0–1 | Color separation on individual panels, buttons and menus |
| `sheet.depth` | 25 | 0–64 | Maximum inward bend in logical points or CSS pixels |
| `sheet.dispersion` | 0.8 | 0–1 | Color separation as a fraction of the sheet bend |

### Compare tab motion on Mac

Use the `dev` checkout on a Mac with Xcode selected and the iOS Simulator runtime installed. If you followed either sparse checkout above, run `git sparse-checkout add crates/glassloom/src ports/web reference/interaction scripts shaders site/scripts` from the checkout root. Check `xcrun simctl list devices available` before recording. The fixture prefers 27.x and accepts 26.x for exploratory comparisons. Use Python 3.11 or newer and the Node version in `site/.node-version`. Install the missing tools once.

```sh
brew install xcodegen ffmpeg
python3 -m venv target/glass-python
source target/glass-python/bin/activate
python3 -m pip install numpy pillow
npm ci --prefix site
site/node_modules/.bin/playwright install webkit
```

With the Python environment active, run each study separately.

```sh
./scripts/compare-tabs iPhone
./scripts/compare-tabs iPad
```

Each run creates a temporary simulator, records both appearances, deletes that simulator and replays 29 gestures per appearance against a fresh Web build. Open the printed local link. Keep the HTML and PNGs together in their `tab-review-*` folder. To reuse a recording, pass the enclosing `target/touch-comparison.*` directory by its exact name instead of the device family. Use `--browser chromium` or `--browser firefox` with the corresponding Playwright browser installed.

Start with **29 · press-first**. Step through the return to Map with the arrow keys. Compare **27 · press-back** for a shorter switch. Toggle the lens and bar separately. For **right-edge** and **left-edge**, select **After lift**. The viewer matches the first recorded frame for each visible clock mark and skips missing marks. During a drag the marker tracks position, so use the original movie for the moving finger. The outlines measure geometry. Verify optical effects and display timing on hardware.

To measure the horizontal rim on the four held switches, keep a review from the baseline Web build. Replay the same contacts with the new package on the same browser. Substitute the original recording and review directories below.

```sh
node site/scripts/replay-tab-input.mjs "$recording" webkit "$recording/after.json"
python3 scripts/measure-tab-press.py "$review" --compare "$recording/after.json" --json "$recording/press.json"
```

Review the omitted frames, each direction and the first 100 ms separately. The score pairs exact fixture timestamps and estimates the curved sides from native pixels. Reserve a second, independent recording for validation. Add `--held-out` only when neither model was tuned on that recording.

For a moving drag, save one trace per build. Run the first command once with each package and set `before` and `after` to the resulting files. Preserve the original gesture logs alongside the movies.

```sh
node site/scripts/replay-tab-input.mjs "$recording" webkit "$trace" --drag
python3 scripts/measure-tab-drag.py "$recording" "$before" "$after" --json "$result"
```

The [27.3 comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/README.md) uses the first visible frame matching a unique delivered coordinate within one device pixel. Compare each speed in both directions. A repeated coordinate cannot identify a unique frame during a reversal.

To inspect changes of direction, record each family with `scripts/compare-touch --tab-turns iPhone` and `scripts/compare-touch --tab-turns iPad`. Each run adds six reversals and two continuations. On each recording, replay both Web builds with `--drag` as above. Run these commands with `device` set to `iPhone` or `iPad`.

```sh
mkdir -p target/tab-landing
python3 scripts/measure-tab-drag.py "$recording" "$before" "$after" --landings --guard-release \
  --json "target/tab-landing/$device-landings.json" --crops "target/tab-frames/$device"
python3 scripts/measure-tab-drag.py "$recording" "$before" "$after" --turns --guard-release \
  --json "target/tab-landing/$device-turns.json" --crops "target/tab-frames/$device"
```

To compare a browser stall against the same movie, repeat the Web replay with `--drag --queued` on both builds. Save separate files and add `--queued "$delayedBefore" "$delayedAfter"` to the `--turns` measurement above. Keep the original traces as the first two inputs. This delays Web press and lift handlers by up to 80 ms and skips the missing frames. The [timing study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/timing/README.md) reports the effects on position and width separately.

After both families finish, build the offline players from the same frame directory.

```sh
python3 scripts/review-tab-turns.py target/tab-landing --crops target/tab-frames --output target/turns.html
python3 scripts/review-tab-turns.py target/tab-landing --landings --crops target/tab-frames --output target/landings.html
node site/scripts/test-tab-review.mjs target/turns.html target/landings.html
```

Drag along the chart to inspect the original simulator frame. Use **Rim guides** to place the fitted SwiftUI edges or either Web outline over the recording. The dashed line marks the center. Switch between **Center**, **Width**, **Left** and **Right** without moving the playhead. The last two trace screen coordinates, so a change of direction keeps each edge on the same side of the lens. **Lift only** sets time zero to the delivered release. Sweeps already start there. The table jumps to the first matched sample of a phase. If a measured rim jumps farther than a tab width between release observations, select **Inspect** to check the fit against the movie. The [release comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/release/README.md) shows how two such jumps affect the means.

The optional `--guard-release` keeps the original scores and adds a second comparison based on continuity of the SwiftUI rim. The player uses this second set by default. **Include flagged fits in averages** restores the unscreened scores for both builds without moving the playhead. Some jumps deserve inspection even when the filter keeps the frame. See the [unequal tab study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/shoulders/README.md) for an example. Select a gesture in the release table to compare that path with the other paths on the same device and appearance. The [settling study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/settling/README.md) shows how a change in width can improve both edge measurements while its center error rises.

For a manual height check, pass `--heights` with the [height observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/vertical/height.json) and their matching landing receipts. The landing player offers height guides on frames with a horizontal fit. The [height study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/vertical/README.md) also keeps frames with readable top and bottom edges when the horizontal fit fails. Export the full set directly from the checked-in crops.

```sh
study=evidence/interaction/apple-27/tabs/vertical
python3 scripts/review-tab-turns.py "$study" --landings --heights "$study/height.json" --height-output target/heights.html
node site/scripts/test-tab-heights.mjs target/heights.html
```

Select a simulator and gesture, then use the arrow keys to step through the marked frames. Switch between **SwiftUI**, **Previous** and **Current** to move the guides on the same crop. Other recordings need their own observations.

The [flick study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/flick/README.md) and the [clearance study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/clearance/README.md) include both **Web** and **Rust** traces. Switch between **Height** and **Width** to inspect the same frame. Width averages use marked frames with a horizontal fit. An em dash means the recording lacked a reliable fit. The Rust guides come from the optical bounds computed by GPUI before painting. They cannot measure GPU refraction or actual display latency.

```sh
study=evidence/interaction/apple-27/tabs/clearance
python3 scripts/review-tab-turns.py "$study" --landings --heights "$study/height.json" \
  --gpui "$study/gpui/b540f97c.txt" "$study/gpui/707317ae.txt" --height-output target/clearance.html
node site/scripts/test-tab-heights.mjs target/clearance.html
```

The [trajectory study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/trajectory/README.md) pairs every release clock in the landing player. To compare the Rust center, width and both edges, include its two traces when exporting the recorded crops.

```sh
study=evidence/interaction/apple-27/tabs/trajectory
python3 scripts/review-tab-turns.py "$study" --landings --crops "$captures" \
  --gpui "$study/gpui/a5384af3.txt" "$study/gpui/fe8249e6.txt" \
  --heights "$study/height.json" --output target/trajectory.html
node site/scripts/test-tab-review.mjs target/trajectory.html
```

Use the crop directory from the matching recording for `$captures`. **Rust** shows the release phase only. Switching from **Web** during a hold jumps to the nearest available release sample. The native fit and the set of excluded jumps are shared. Partial traces remain available in the marked height review.

Use **Play from start** on the turn or landing page to include every available sample. Choose **1×** to follow the recorded input times or **⅛×** to inspect the first few frames after lift. A slow display can skip samples during playback. Pause and use the arrow keys to see each matched frame. Open a landing page with `#rust-motion` to start on the forward flick with the current GPUI rim guides.

The [paused sweep study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/span/README.md) includes the original marked crops. To compare a width fit with a second reading of the same rim, select **Width** and switch between **Automatic** and **Traced**. The recording, frame and guide stay fixed. The traced guide uses the row where the edges were read. Each average uses only the readings available for that method.

```sh
study=evidence/interaction/apple-27/tabs/span
mkdir -p target
python3 scripts/review-tab-turns.py "$study" --landings \
  --heights "$study/height.json" --widths "$study/width.json" \
  --gpui "$study/gpui/84f6b323.txt" "$study/gpui/d4402e05.txt" \
  --height-output target/span.html
node site/scripts/test-tab-heights.mjs target/span.html
```

Compare only lenses visible in both builds. A missing frame contributes no error measurement. Reserve `--held-out` for independent recordings that did not inform the change.

### Check the contributor toolchain

Use this for a full `dev` checkout when working on the renderer, its test harnesses and the website together. App developers can use the [desktop starter](#run-the-development-slider) or [Web package](#get-the-development-web-package) directly.

Select stable Rust through rustup, Python 3.11 or newer and the Node LTS version in `site/.node-version`. Run the following from the repository root in a POSIX shell. The npm CLI and Naga installations stay inside the checkout.

```sh
rustup update stable
python3 -m venv target/validation
. target/validation/bin/activate
python3 -m pip install --only-binary=:all: wgpu numpy Pillow
tools="$PWD/target/dev-tools"
npm install --global --prefix "$tools" --ignore-scripts "$(node -p "require('./site/package.json').packageManager")"
cargo install --root "$tools" --locked naga-cli --version "$(python3 scripts/shaders.py --naga-version)"
export PATH="$tools/bin:$PATH"
npm --prefix site ci --ignore-scripts
npm --prefix scripts/webgpu ci --ignore-scripts
python3 scripts/check-installed.py
```

The offline check compares the active Rust compiler, Cargo, Node, npm, Naga, the three Python packages and both npm installations with the checkout. Absent optional packages are reported separately. For an older checkout, use the exact Python versions in [the Vulkan image](../scripts/vulkan.Dockerfile). On Windows in Git Bash, activate `target/validation/Scripts/activate` and add both `$tools` and `$tools/bin` to PATH.

After installing the tools above, run `python3 scripts/check-versions.py --host` online. It verifies the active checkout first, then compares Python and rustup with stable releases. On macOS it also checks the Xcode selected by `xcodebuild` against the App Store and XcodeGen against its latest release. Use the same shell and Python environment you use for builds. Apple's system Python may differ from the interpreter in your virtual environment.

Run `python3 scripts/check-versions.py` without `--host` to check just the repository pins against upstream stable releases and the multi-platform Docker image digests. Review differences before changing locks. The [dependency workflow](../.github/workflows/dependencies.yml) checks compatible updates in the root, Linux, Windows probe and Windows share receiver workspaces and both npm locks. It also checks Vite in the Web launch example. The audit checks the shared GPUI pin against stable releases.

#### Try the latest stable GPUI on Mac

With the contributor tools active, run `python3 scripts/check-gpui --native-metal` to verify Metal rendering, run the control tests and type-check the shared examples against the newest stable GPUI. This requires Python 3.12 or newer and a Mac with Metal. For a working copy that can run the examples, choose a new directory under `target`.

```sh
mkdir -p target
python3 scripts/check-gpui --native-metal --prepare target/gpui-mac
cargo +stable run --manifest-path target/gpui-mac/glassloom-check/Cargo.toml --example scroll_glass -- --circle-scroll
```

The prepared build uses Glassloom’s patched upstream renderer and links to this checkout’s control source. Delete only the prepared directory when finished. Add `--version 0.3.0` to the Python command to reproduce the [GPUI comparison](research.md#standalone-gpui-03). The [Linux compatibility run](../.github/workflows/upstream-gpui.yml) uses the same upstream selection. On Windows, run `python scripts/check-gpui --version 0.3.0 --windows` to run the library tests and check all examples with opaque controls and D3D11. Run `python scripts/check-starters` to build all 14 standalone apps in both modes. Use `./scripts/prepare` in the project root to build against the same pinned GPUI as the source installer. `./scripts/prepare-linux` runs the same preparation step.

### Check the development packages on Mac

Use a full `dev` checkout with [the macOS build tools](#macos-setup), Python 3.12 or newer and Node.js. Run from the repository root in a graphical session with Accessibility access for the terminal running the slider check. Choose a new directory for each rehearsal. This prepares the shared desktop sources and tests the packaged macOS app locally without publishing.

```sh
python3 scripts/restore-study.py --fetch 'evidence/interaction/apple-27/buttons/*/*.json' 'evidence/interaction/apple-27/buttons/retaps/*/*.json'
./scripts/check-springs
candidate="target/mac-candidate-$(date +%Y%m%d-%H%M%S)"
python3 scripts/check-registry prepare-dev "$candidate" &&
  python3 scripts/check-registry host --archives "$candidate/archives"
```

The 0.3 candidate includes all 14 [desktop starters](#choose-a-desktop-starter). The package check builds them from the installed archive in a separate app. Look for `Built 14 examples`, the macOS slider accessibility result and the external API test result. The [earlier package rehearsal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/integration/0.3/packaged/README.md) records the examples available at that revision. For an editable app today, use the [source installer](#choose-a-desktop-starter). The 0.3 packages have not been published.

To verify the same archives on another machine, copy the entire `archives` directory without regenerating the packages. Run these commands from the same checkout revision with the [platform prerequisites](#choose-your-desktop) installed.

```sh
# Linux with an accessible display session
python3 scripts/check-registry host --archives target/candidate/archives

# Windows with Git Bash, builds opaque and D3D11 examples
python scripts/check-registry windows --archives target/candidate/archives
```

Use the actual path to the copied archives in place of `target/candidate/archives`. A successful spring comparison alone covers solver output. It cannot confirm that the app presented every frame.

## Run the Web preview

Try [Glass in motion](https://glassloom.cloakyard.com/showcase/interaction/) in your browser or [check GPU support](https://glassloom.cloakyard.com/check-gpu/). Both work without a local build.

For **Glassloom 0.3.0**, [install the npm package](#install-glassloom-web-with-npm) in an app. To try the demos without a bundler, [serve the ZIP](#run-the-packaged-slider) or [build from source](#build-and-serve-the-slider). None of these paths require Rust.

For a responsive page, start with the [CloakPDF, CloakIMG and CloakResume examples](../examples/web-launch/README.md). Put the controls and backdrop on one surface. Use a uniform CSS scale for a press and release midway to check the return. Enlarge the text to 200%, then open a menu while the header wraps. Use `touchPlacement: "avoid-overlap"` on a compact command bar when adjacent openers must stay reachable.

### Install Glassloom Web with npm

Use a browser app with Node.js LTS, npm and a bundler such as Vite. Run the install command in the directory containing your app’s `package.json`.

**Before publication**, download `cloakyard-glassloom-0.3.0.tgz` from a successful [Web workflow on dev](https://github.com/cloakyard/glassloom/actions/workflows/glass-profiles.yml?branch=dev). Keep the archive intact. From a full checkout you can also [build the same package](../release/README.md#rehearse-the-npm-package). For a temporary test, put the archive next to your app’s manifest and run the following command. It leaves the manifest unchanged.

```sh
npm install --no-save ./cloakyard-glassloom-0.3.0.tgz
```

**After publication**, install the scoped package from npm.

```sh
npm install @cloakyard/glassloom
```

Add a range input to your page.

```html
<label>Volume <input id="volume" type="range" value="50"></label>
```

In your client entry, mount the control after the input exists.

```js
import "@cloakyard/glassloom/layout.css";
import {mountTouchSlider} from "@cloakyard/glassloom/slider";

const volume = mountTouchSlider(document.querySelector("#volume"));
```

Start your app. Focus Volume and press Right to change 50 to 51. Drag and release to commit. Call `volume.destroy()` when removing the view. [Add a glass button over artwork](../ports/web/npm.md#draw-glass) or [set up React 19](#try-the-react-editor-on-dev).

The JavaScript entry needs no React dependencies. The shader and grid engine ship in the package. When deploying under a subdirectory, set your bundler’s base URL and serve its entire output over HTTPS. If controls stay solid, [check the renderer](#diagnose-opaque-glass) and look for missing `.wgsl` assets. Only the content-sized grid needs `.wasm`.

### Run the packaged slider

[Get the development Web package](#get-the-development-web-package). From **inside** `glassloom-web`, next to `index.html` and `app.mjs`, run the following command. On Windows, use `py -3` in place of `python3`.

```sh
python3 -m http.server 8080 --bind 127.0.0.1
```

Go straight to [Check the controls](#check-the-controls). To integrate the controls into your app, [import the module](#use-the-module-in-an-app) or [try React 19](#try-the-react-editor-on-dev).

### Build and serve the slider

**1. Get the Web source.** Install Git, Node.js LTS and Python 3. Start in a directory where `glassloom-web-src` and `glassloom-web` are new names. If you already have a full checkout of `dev`, skip to step 2.

```sh
git clone --depth 1 --branch dev --filter=blob:none --sparse https://github.com/cloakyard/glassloom.git glassloom-web-src
cd glassloom-web-src
git sparse-checkout set crates/glassloom/src ports/web shaders
```

**2. Build and start the server.** Run one block from the checkout root. The builder reads the calibration settings from the Rust source and creates a new sibling directory, `glassloom-web`.

**macOS or Linux**

```sh
node ports/web/build.mjs ../glassloom-web
python3 -m http.server 8080 --bind 127.0.0.1 --directory ../glassloom-web
```

**Windows**

```sh
node ports/web/build.mjs ../glassloom-web
python -m http.server 8080 --bind 127.0.0.1 --directory ../glassloom-web
```

### Check the controls

1. Open [Volume](http://127.0.0.1:8080/) on the same computer. Focus the slider and press Right. The value should change from **50% to 51%** while the glass stays at Regular.
2. Look below the slider for **WebGPU**, **WebGL 2** or **Opaque**. With [opaque controls](#diagnose-opaque-glass), the value should still change.
3. Choose **Try the glass fader**. Drag from Clear through Regular to Frosted. With a GPU renderer, turn on [Automatic text contrast](#try-automatic-label-contrast) and choose **Switch background**.
4. Open [Field Notes](http://127.0.0.1:8080/editor.html) to try editing or [Coastline](http://127.0.0.1:8080/explore.html) to [expand Search from the tabs](#expand-search-from-the-tab-bar).

Keep the server running while you edit. Press Ctrl+C to stop it. To serve the same build again, repeat only the Python command. If port 8080 is busy, replace it in the command and the URL. The builder refuses to overwrite an existing output directory.

### Try the editor on dev

Serve the [development Web package](#get-the-development-web-package) and open [Field Notes](http://127.0.0.1:8080/editor.html). Start with the sample landscape. You can test editing, history and touch without sharing a file.

Share [editor options](https://github.com/cloakyard/glassloom/blob/dev/ports/web/README.md#configure-an-editor) across the rail, layout and dock. Set the breakpoints once per editor. Use `adaptive.spring` for tab travel, CSS custom properties for sizing and colors, and `GlassProfiles` for the underlying glass.

For an offline phone demo, return to the root of the `glassloom-web-src` checkout. If you used the sparse checkout above, run `git sparse-checkout add site/scripts` first. Use a new output filename.

```sh
npm --prefix site ci
npm --prefix site run build:offline -- --editor ../field-notes.html
```

Copy just `field-notes.html` from the repository root to the phone and open it in a browser that runs local JavaScript. The file includes WebGPU and WebGL 2. If neither is available, the editor uses solid controls.

Edit the note and narrow the window until the tabs appear. On a phone, select a few words and rotate with the keyboard open. The field should stay visible with its selection intact. If space is tight, scroll the panel to reach **Save text**.

Hold **Edit** and slide toward **Preview**. The lens lifts under your finger and the icon and label change tint. The draft stays visible until you release over **Preview**. Release outside the tabs or press Escape to cancel. **Tab lens** starts on and adds refraction with WebGPU or WebGL 2. Reduce Motion skips the lift and spring.

If you enable Reduce Motion during a drag, the highlight follows whole tabs. Turn it off while still holding and the lens resumes at your finger without carrying over the earlier flick. Removing, disabling or making a tab inert cancels the gesture.

Open **All sections** with the search button, Ctrl+K or ⌘K. Search for **Type**, select part of the query and zoom in. The selection should survive even if the search button moves outside the visible area. Choose **Type**, drag the size slider and press Escape to cancel.

Choose **Background** and select a local JPEG, PNG or WebP photo. Compare Liquid Glass with **Solid controls**, then choose **Remove** to return to the landscape. The photo stays on this device. **Save text** downloads only the title and note.

The sidebar and inspector need only `editor.css`. For the tab dock, load `layout.css` first. Keep both beside their matching JS and shader. Follow the [sidebar, inspector and privacy guide](https://github.com/cloakyard/glassloom/blob/dev/ports/web/README.md#bring-the-editor-controls-into-an-app).

### Expand Search from the tab bar

Try [Coastline](../site/src/pages/showcase/explore.astro) or open [explore.html](http://127.0.0.1:8080/explore.html) from the [development Web package](#get-the-development-web-package). Drag from Guide to Route and lift. Choose Search. The tabs fold into the Route symbol. Tap the field to expand it across the available width. Type **lake** and choose Lake Cove to return to Route. Open **Places**, slide to another stop and lift.

At 700 CSS pixels of bar width, Search joins the centered tab group. Select the magnifying glass to move the selection and reveal a second button at the trailing edge. Tap that button to edit. Tap the artwork or move keyboard focus outside the bar to restore the tabs with Search still selected. Choose a tab or press Escape in the bar to return. Your input keeps its query.

On wide Web layouts, selecting a tab from settled Search removes the separate Search button at commit. The tab lens keeps its momentum. Cancelling a drag keeps Search open. An explicit `spring.duration` on `mountTabSearch` retains the timed field return. [Review the iPad comparison](agent-inspection.md#diagnose-a-delayed-search-lens).

On wide layouts, the field has no adjacent Close button by default. Pass `wideClose: true` for a visible Close action while editing. Compact layouts always include Close. The [example](../ports/web/example/explore.html) keeps the previous tab symbol and the magnifier in the Back button’s face and uses CSS to show the appropriate one. Its compact bar applies `--gl-search-shift` to the bottom inset and disables the default translation. This keeps the visible and accessible bounds aligned above the WebKit keyboard. Apply that shift only once.

**Center a compact bar.** Use inset positioning or a centered grid. If the wrapper already uses a transform, keep the default Search face styles. An explicit `scale: 1` on the inner span can extend the resting accessibility frame over the next tab. The [iOS and iPadOS 27.3 WKWebView checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-parity/frames/README.md) cover transformed wrappers and CSS `zoom` with the bundled `editor.css`. The example below centers a 304 px bar at 1.25× with 32 px below it on a 402 px viewport. Keep the default Search translation inside this wrapper. For narrower screens, let the bar shrink or remove the extra zoom.

```css
.search-host {
  position: fixed;
  width: 304px;
  left: calc(50% - 152px);
  bottom: 25.6px;
  zoom: 1.25;
}
```

Check the accessibility frame as well as the painted button. The test activated Search by name and tapped the center of the expanded field's accessibility frame. VoiceOver behavior still needs checking.

Load `layout.css` before `editor.css`. Copy the `.bar` markup from `explore.html`, including the corresponding tab panels elsewhere in the page. Keep the search input mounted. Give each of the three buttons a single `span` for its face and a localized accessible name.

```js
import "@cloakyard/glassloom/layout.css";
import "@cloakyard/glassloom/editor.css";
import {mountSurface, mountTabDock, mountTabSearch} from "@cloakyard/glassloom";

function attachSearch(app, options, onChange) {
  let surface
  const invalidate = () => surface?.invalidate()
  const dock = mountTabDock(app.querySelector(".tabs"), {
    adaptive: {container: app, invalidate}
  })
  const search = mountTabSearch(app.querySelector(".bar"), dock, {
    invalidate, onChange, activation: "select"
  })
  surface = mountSurface({
    ...options, layers: [...(options.layers ?? []), ...search.layers]
  })
  return () => {
    surface.destroy()
    search.destroy()
    dock.destroy()
  }
}
```

Pass the full app container and the same surface options used for [tab motion](#tune-web-tab-motion). The search layers include the dock and lens. Use `onChange(stage)` to show results for `"selected"` and `"editing"`, and restore the panel for `"tabs"`. Update the results on the input’s own events. Skip submissions during text composition.

For a slow first load, keep the original buttons in a read-only row until you attach their actions. Coastline uses `inert` on the bar, shows the initial story in HTML, and hides the unused input, Back and Close. Remove `inert` in the same synchronous task that mounts the controls. Keep the compact bar mounted during dismissal. Its keyboard correction now eases back as the field closes, even when the host removes an overlay keyboard immediately.

For one tap into editing, set `activation: "focus"`. To keep the compact presentation on a wide display, use `layout: "compact"` and place the bar at the bottom of your own layout. The default follows the width of the bar. Use `spring: {duration: 0}` for instant movement. Reduce Motion also settles the transitions immediately.

Search, Back and Close share an [80 ms initial lift](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/onset/README.md) on direct touch. Lifting early or pressing again carries the current motion into the next response. For another navigation action, call `mountGlassButton(button, {navigation: true, invalidate})` on a button with one inner `span`. Keep its original hit area. Pass a custom `spring` or `touchScale` to override the default touch geometry. On a wide dock, a tab press picks up the selection from Search. Pressing Escape during a hold cancels that contact. Space on Back or Tab into the field also prevents the old contact from changing the destination on release.

#### Drive Search from a Rust view

Try [Estuary](../crates/glassloom/examples/tab_search.rs), a two-photo library with an editable Search tab. From a [prepared checkout](#try-glassloom-03), create a self-contained app with the two photos included. Use `python` in Git Bash on Windows.

```sh
python3 scripts/install --starter tab-search ../estuary
cargo run --manifest-path ../estuary/Cargo.toml
```

To run the demo in the checkout on macOS instead, use the default, wide or reduced-motion layout.

```sh
cargo run --locked -p glassloom --example tab_search
cargo run --locked -p glassloom --example tab_search -- --wide
cargo run --locked -p glassloom --example tab_search -- --reduce-motion
```

Click Search, then the field. Type **coast**. Escape returns to the previous tab. Press Command-F or Control-F to reopen the query, then Return to select Coast. Resize through 700 pt or start with `--wide` to try outside dismissal. Drag the selected lens from Library toward Coast and back to River. The photos change once you release over a destination. Release outside the row or press Escape to cancel. Compare the [compact and wide Mac captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mac/README.md#drag-and-reverse-direction).

For a custom tab row, keep a [`GlassTabDrag`](../crates/glassloom/src/navigation/lens/drag.rs) beside the dock. Call `frame(selected, &slots, window, cx)` with stable tab rectangles in window coordinates. Draw the returned lens while keeping the page bound to the accepted selection. Route a successful `press` to `track` and then `release`. Consume the matching click and apply the returned index once. Call `cancel` when hiding or reordering tabs or losing the pointer. Keyboard and accessibility actions may select directly. Use `GlassTabDrag::new(GlassTabMotion::Touch)` for the touch response on desktop.

To draw finger feedback on custom controls, keep one [`GlassNavigationPressure`](../crates/glassloom/src/navigation/pressure.rs) per button. Start with `GlassNavigationPressure::default()`. On the owning contact call `press(bounds.size, now)`, then `release(now)` on lift or `cancel(now)` if interrupted. The host decides whether to activate the action. Keep the unscaled bounds for hit testing.

Read `let feedback = pressure.frame(window, cx);` while drawing. Apply `feedback.tint` to the face and `feedback.scale` around its center. During the compact transition use `pressed_field_plate(feedback.scale)` on the Search frame for Open or `pressed_rail_plate(feedback.scale)` for Back. Keep sampling after lift. In a headless test, use `pressure.sample(now, reduce_motion)` and advance the clock while `active` is true. Reduce Motion keeps the face at its original size and applies the held tint immediately.

In a GPUI render, call `dock.frame(stage, pane, window, cx)` once. It samples the motion, respects system Reduce Motion and requests another display frame while active. Reuse the returned frame for drawing and hit testing. The example below uses `sample` with explicit timestamps so it can also run headlessly.

With the [0.3 Rust build](#integrate-03-into-a-rust-app), keep one `GlassTabSearch` per dock. It computes geometry, opacity and hit targets. Your view draws the controls, routes input and provides accessibility. Keep the previous tab key and one [`GlassSearch` entity](#search-a-collection) alive across stage changes.

```rust
use glassloom::{GlassTabSearch, GlassTabSearchStage as Stage};
use glassloom::gpui::{Bounds, point, px, size};
use std::time::{Duration, Instant};

fn main() {
    let mut dock = GlassTabSearch::default();
    let pane = Bounds::new(point(px(0.), px(0.)), size(px(402.), px(874.)));
    let now = Instant::now();
    let tabs = dock.sample(Stage::Tabs, pane, now, false).unwrap();
    let next = tabs.hit_test(tabs.field.center()).unwrap().stage();
    assert_eq!(next, Stage::Selected);
    dock.sample(next, pane, now, false);
    let tick = now + Duration::from_millis(100);
    let frame = dock.sample(next, pane, tick, false).unwrap();
    assert!(frame.active && frame.field.size.width > tabs.field.size.width);
}
```

Sample once at rest, then at each activation and display tick. Pass the current Reduce Motion setting in place of `false`. Request another frame while `active`. Skip drawing and hit testing if `sample` returns `None` for an invalid or undersized pane. Clip `tabs` to `rail`. Draw `pressed_field_plate(button_scale)` during selection and `pressed_rail_plate(back_scale)` during return. Supply the live scale of the corresponding button or `1.0` at rest. Keep the original rectangles for input. A settled compact Back before editing returns more quickly than Close after editing. Call `hit_test` on the displayed frame. Forward ordinary tab hits to the host and wait for an accepted selection.

Focus the editor on entry to `Editing`. For one-tap editing, go straight there from `Tabs`. Back, Close and Escape return to `Tabs`. Let the input method handle Escape first during composition.

For an overlay keyboard, set `dock.keyboard_top` to `Some(top)` including accessories, in the same coordinates as `pane`. If the keyboard shrinks the pane, use `Some(pane.bottom())`. Both keep the compact field 8 points above the keyboard. Set it back to `None` when the keyboard hides. Keep sampling while `frame.active` is true, even when focus changes again. If [Search reopens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-refocus/README.md) before the new keyboard appears, the field continues its vertical return until the next keyboard measurement.

At a pane width of 700 logical pixels the row moves to the top. In this layout an outside tap while editing should restore `Selected`. Set `dock.compact = true` to keep the bottom row or `dock.wide_close = true` to add a desktop Close button. The [shared replay](../crates/glassloom/tests/tab_search.rs) checks interrupted motion and mirrored field edges. Native rendering, keyboard behavior and physical touch still need verification in your host.

### Tune Web tab motion

In the [Web package](#install-glassloom-web-with-npm), the dock owns input and selection. Two glass layers draw the bar and lens. Load `layout.css` before `editor.css`. Use the [tab markup](../ports/web/README.md#group-tabs-and-arrange-panes).

Set `disabled` on a tab button or `inert` on a whole section to keep it visible but unavailable. The dock also respects `aria-disabled="true"` on either element. Connect `invalidate` as shown below so the lens redraws the dimmed icons and labels even when nothing moves. Repeating an unchanged attribute leaves a drag intact. [Disabling and restoring a target before lift](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dock-feedback/README.md) cancels the selection.

```js
import "@cloakyard/glassloom/layout.css";
import "@cloakyard/glassloom/editor.css";
import {mountSurface, mountTabDock, tabDockLayers} from "@cloakyard/glassloom";

function attachTabs(tabs, editor, options) {
  let surface
  const dock = mountTabDock(tabs, {
    adaptive: {
      container: editor,
      invalidate: () => surface?.invalidate()
    }
  })
  surface = mountSurface({
    ...options,
    scrollSource: editor,
    layers: [...(options.layers ?? []), ...tabDockLayers(dock, {switchCompression: 0.035})]
  })
  return () => {
    surface.destroy()
    dock.destroy()
  }
}
```

Pass the tab bar, the editor container and the surface options (`art`, `canvas`, `shader`, `paintBackdrop` and any lower `layers`). Call the returned cleanup function before removing the view. [Field Notes](../ports/web/example/editor.mjs) also supplies a painter for its icons.

- **Drag across unequal labels.** The touch spring uses a 190 ms period on phone and short bars and 215 ms on tablet and wide bars. Set `adaptive.spring.followDuration` to use one period on both layouts, or zero for direct tracking. `widthDuration` controls resizing in milliseconds. An explicit `widthTransition` uses distance instead of the resize spring.
- **Press another tab.** The lens widens on a fresh press in either direction. On phone and short layouts, a brief compression fades during the opening. Set `switchCompression: 0` to remove that contraction. An explicit `elasticity` replaces both effects.
- **Hold a distant tab.** On a tablet or wide layout, keep a finger on the first tab for 300 ms while Search is selected. The live lens expands as it slows, then contracts around the label. The same response applies when changing ordinary tabs. Set `overhangX` to override the automatic margin or `elasticity` to replace the automatic stretch. The opaque selection has a smaller highlight.
- **Release between a tap and a hold.** The dock and segmented picker gradually blend between their short and long returns. With the default spring, the transition spans about 171–284 ms of contact. Selection commits on lift. [Check the release motion](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dock-feedback/release/README.md) when changing the spring.
- **Lift quickly on a wide dock.** Tap a tab from Search, then touch the moving lens again as it narrows. The lens continues from its visible position and width. A small wobble during the tap leaves the switch intact. Set `adaptive.spring.releaseDuration` in milliseconds for a fixed release without the extra rebound. [Replay the landing](agent-inspection.md#diagnose-a-delayed-search-lens) to check custom settings.
- **Pull beyond either end.** `adaptive.spring.edgeTravel` limits how far the grip moves beyond the end. The layer option `plateTravel` controls the bar’s flex separately. Neither moves the buttons.

If a layout animates within the bar, invalidate the surface on each change. The Web dock [measures each visible slot once per draw](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dock-feedback/measure/README.md) and shares that measurement between the label painter and selection lens. Relative positions determine when to refresh the lettering. Moving the entire bar together can reuse the same texture.

Check cancellation, a second touch during the return and Reduce Motion. [Lens options and defaults](../ports/web/README.md#magnify-labels-under-a-moving-tab) · [Compare a SwiftUI recording](#compare-tab-motion-on-mac)

### Try the React editor on dev

For a new app, start **inside** the [extracted Web ZIP](#get-the-development-web-package), next to `create-react.mjs`. The starter writes a React 19 and TypeScript project with an exact `@cloakyard/glassloom` dependency. **Before publication**, append `--standalone` to the first command to use the bundled runtime, or replace the install step with the [candidate archive command](#install-glassloom-web-with-npm).

```sh
node create-react.mjs ../tone-editor
cd ../tone-editor
npm install
npm run build
npm run dev
```

Open the URL printed by Vite. Change **Exposure**, press Enter and choose **Undo**. Search for **Saturation** in a narrow window. Choose **Hide artwork** and verify that the controls still work.

For an existing React 19 app, [install the package](#install-glassloom-web-with-npm) and keep the app’s React and React DOM instances. Both React entries include TypeScript declarations.

```tsx
import "@cloakyard/glassloom/editor.css";
import {IconRail, PrecisionField, useEditorLayout} from "@cloakyard/glassloom/react";
import {useEditorGlass} from "@cloakyard/glassloom/react-glass";
```

- **Sidebar** — Use `IconRail` with the editor stylesheet. Keep item IDs stable and pass a new array when tools or availability change. Search stays open across additions, renames and reordering. [Configure search, icons and sections](../ports/web/README.md#try-the-react-editor).
- **Inspector** — Give `PrecisionField` the committed value. Apply temporary values in `onPreview`, restore the value passed to `onCancel` and record one history entry in `onCommit`. Key the field by document and property so a draft cannot follow you to a different file.
- **Optional glass** — The controls work without graphics. To paint approved artwork, import `useEditorGlass` from `@cloakyard/glassloom/react-glass` and pass both canvas refs and the layer refs in paint order.

### Update an editor surface

In the [0.3 development build](#get-the-development-web-package), keep both canvases mounted while the user switches tools. A layout change can reuse the renderer. Changing the drawing resolution can still require a new backdrop.

For active panels and individual lenses, pass [`preferStandalone: true`](../ports/web/README.md#reduce-shader-startup-work) to `mountSurface` to reduce startup work on WebGPU and WebGL 2. The React hook already enables it. For active surfaces with button finishes, set `preferStandalone: "controls"` as in Coastline. Keep the default for joined controls or views that switch between active and inactive glass.

| Change | Plain JavaScript | React with `useEditorGlass` |
| --- | --- | --- |
| Replace a panel or scroll container | Call `surface.setLayout({ layers, scrollSource })` with the new layer array in paint order. Omitted settings stay unchanged. | Update the layer refs or scroll source. |
| Limit the backing resolution | Pass `maxBackdropPixels` to `setLayout`. Use `pixelRatio: undefined` to resume display tracking. | Pass the same options to the hook. The default budget is 4096 × 4096 pixels. |
| Change pixels within the same file | Change the value returned by `backdropKey` and call `surface.invalidate()`. | Keep the backdrop object stable, update its key and call `invalidate()`. |
| Cover the editor temporarily | Call `surface.setSuspended(true)`, then pass `false` to resume. Hidden tabs pause automatically. | Set `suspended` while the editor is covered. |
| Recover from a graphics failure | Show **Retry glass** when `onState` reports `canRetry`. Call `surface.retry()` on activation. | Call the hook's `retry()`. Both APIs accept [`startupTimeoutMs`](../ports/web/README.md#renderer-selection-and-recovery), defaulting to 15 seconds per renderer. |

**Before replacing a file or entering a protected tool**, call `surface.setBackdrop(null)`. In React, call `revoke()` synchronously before setting the backdrop to `null`. The hook blocks that object for its lifetime, including after a canvas replacement. Supply a fresh object for newly approved artwork.

Clear app-owned decoders and caches too. For `createAsyncImage`, call `clear()`. Suspension releases frame textures but retains permission to repaint. Solid controls can still show the artwork. [Artwork lifecycle and privacy](../ports/web/README.md#revoke-artwork-before-switching-files)

### Make the material follow the slider

Choose **Try the glass fader** under Volume or open [Glass strength](http://127.0.0.1:8080/?glass). The same build includes both examples. Drag up to increase the frost. With the slider focused, press Up to go from 50% to 51% and Down to return to 50%. Home and End follow the browser’s native direction. WebKit reverses these two keys compared with Chromium and Firefox on this vertical slider.

| Position | Where to tap | What to look for |
| --- | --- | --- |
| 0% · Clear | Bottom | Follow the blue curve through the panel. |
| 50% · Regular | Middle | Compare the curve inside the panel with the sharp edge outside it. |
| 100% · Frosted | Top | Look for a softer edge and a stronger tint inside the panel. |

If the status says **Opaque**, you can still try the controls. [Check the renderer](http://127.0.0.1:8080/check-gpu.html) to see which step failed. Choose **Back to Volume** to try a horizontal slider that leaves the material at Regular.

To use the fader in your own page, open the generated `glassloom-web/app.mjs`. Three details connect the control to the material.

1. Set `writing-mode: vertical-lr` and `direction: rtl` on the range **before** calling `mountTouchSlider(volume)`. This puts the maximum at the top. The [slider guide](../ports/web/README.md#add-a-touch-slider) covers thumb size, cancelling a drag and applying a value from your app.
2. Read `volume.valueAsNumber / 100` inside the `shapeLayer` callback. That maps the range from 0–100 to the material’s 0–1 strength.
3. Call `surface.invalidate()` on `input` so the glass follows the drag and rolls back on cancellation. Use `change` to save a committed value.

The fader uses `backdropKey: () => reverse` so **Switch background** repaints the gradient. Size and appearance changes repaint it automatically. For album art, [use the cover image as the key](../ports/web/README.md#reuse-an-unchanged-backdrop) and call `surface.invalidate()` when the track changes. Omit the key for a continuously moving background.

When a media slider changes tracks in `onEnd`, call `slider.setValue(next)` to identify a replacement with identical bounds and position. The [Web player comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-web/README.md) covers a keyboard interruption during a drag.

### Make controls follow the background

In the development Web package, load `layout.css` and call `setAdaptiveMaterial(true)` from the package entry point to enable automatic glass for the document. One surface can override it with `adaptiveMaterial: false`. A layer can opt in independently with `adaptiveMaterial: true`. React accepts the same setting on `useEditorGlass`. The existing `adaptiveForeground` option works independently on specific labels. See [the Web API and scrolling example](../ports/web/README.md#adapt-glass-to-the-backdrop) and [the Rust setup](#choose-label-contrast-on-desktop).

**A word crossing light and dark artwork needs its own contrast check.** In the [split-background test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/luminance-split/README.md), every Clear and Regular label lost contrast somewhere with the global setting alone. Enabling `adaptiveForeground` on `gl-legible` spans kept every measured core pixel above 4.5∶1. The renderer can add a local solid backing. It keeps the material elsewhere transparent.

During a delayed GPU read, the renderer uses a 64 × 64 preview of your artwork. A high local range of brightness beneath a label can signal a narrow highlight between samples. In that case, the renderer adds a temporary light or dark backing until it has the full reading. Across [four changing photographs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/luminance-split/photos/README.md), this protected small text that briefly lost contrast on Clear glass. If another draw is queued, the label can [keep its backing through the next draw](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/luminance-split/photos/motion/README.md) to avoid a brief flash. When video pauses, stop invalidating the surface or reuse a stable `backdropKey` for the unchanged frame so the final reading can settle.

### Try automatic label contrast

Serve the [development Web package](#get-the-development-web-package), open [Glass strength](http://127.0.0.1:8080/?glass) and choose **Automatic text contrast**. Move to **Clear**, choose **Switch background**, then try **Frosted**. With WebGPU or WebGL 2 active, the labels can switch between black and white independently.

Pass `adaptiveForeground: () => enabled && labels` to `mountSurface`, where `labels` is an array or NodeList of transparent text elements. Call `surface.invalidate()` when the setting or label positions change. With React, pass `adaptiveForeground: enabled && [titleRef]` to `useEditorGlass`.

If the same artwork recurs, opt in with `foregroundHistory: true` on the surface or React hook. Each `backdropKey` value must identify immutable artwork. For example, switch between two fixed gradients with `backdropKey: () => reversed`. When you edit the colors, assign a new key. Glassloom can reuse up to 16 completed decisions with matching glass and sample locations. First visits still need a GPU read. See the [key rules and measured behavior](../ports/web/README.md#adapt-text-to-the-glass).

For mixed photos, load `layout.css` and put `gl-legible` on each short text span. Glassloom checks the opaque pixels under the span and adds a solid backing if neither black nor white reaches 4.5∶1 across them. The [readback limit](../ports/web/README.md#adapt-text-to-the-glass) is 64 KiB per box including row padding. Larger boxes and ordinary labels use five points, which can miss thin stripes. Keep a readable initial CSS color while waiting for the first result. Opaque mode, forced colors and stalled reads restore your styles.

If adaptive glass and automatic text contrast are both on, the [moving label guard](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-motion/README.md) uses the existing artwork sample while a GPU result is pending. The text may gain a temporary backing, especially over mixed photos. Keep `gl-legible` on the label itself.

The [browser comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/web/README.md) shows the effect on stripes and moving boundaries. The [iPhone and iPad replay](../reference/luminance-web/README.md) checks the demo against two backgrounds with the option on and off. On desktop, [supply background colors](#choose-label-contrast-on-desktop).

To increase the contrast of the material itself, set `increaseContrast: true` on `mountSurface` or `useEditorGlass`. This setting applies to all layers and works independently of the label sampling option. The browser’s increased contrast preference takes precedence.

### Test on a phone or another computer

For **0.3 development**, open the `Glassloom-Device.html` file from the [browser workflow](https://github.com/cloakyard/glassloom/actions/workflows/glass-profiles.yml) in a browser that can run local scripts. Select **Run checks** and keep the page visible. The test uses its own graphics resources and sends no results. Move **Opaque control**, then open **View report**. Save the report with the device, OS, browser and input type. A browser that hides the adapter identity needs an independent hardware check.

To build the same single file from an extracted development ZIP, run these commands from the checkout. Use a new output path and replace the example directory with the one containing `SHA256SUMS`.

```sh
npm ci --prefix site
node site/scripts/build-device-replay.mjs ./glassloom-web ./Glassloom-Device.html
```

The replay compares overlap, reversed order and clipping at the device scale, at four explicit scales and back at automatic sizing. It checks the first image after suspension, attempts to replace the WebGPU device and restore the WebGL 2 context, and measures 30 changes on each available path. A missing loss extension leaves recovery untested. The timing includes canvas readback. The [Mac display study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/display/README.md) measures visible changes separately.

On a Mac with Xcode, XcodeGen and the iOS 27 simulator runtime, [replay Aperture and the device checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refresh/mobile.md) against your extracted ZIP. Run one simulator at a time. Use new output directories for the screenshots.

```sh
npm --prefix site run build:aperture
python3 scripts/check-webkit-editor ./glassloom-web iPhone --showcase target/Aperture.html --captures target/phone-frames
python3 scripts/check-webkit-editor ./glassloom-web iPad --showcase target/Aperture.html --captures target/tablet-frames
```

The 0.3 mobile acceptance run uses both simulators, one at a time with the desktop VMs stopped. XCTest drives the WebKit controls. Each run checks its `DeviceJSON` report against the extracted ZIP and prints a `Checked device` summary. A simulator can expose WebGPU without offering a compatible adapter. The check records that path as untested and still requires working WebGL 2 and opaque controls. Run [both hardware paths on the Mac](roadmap.md#release-milestones) separately. Simulator readback times describe the simulator only.

For an agent-readable summary, pass the saved report or a single XCTest log to `python3 scripts/device_report.py --package ./glassloom-web report.json`. The checker compares the package ID and checksum list, six scales, pixel changes, restoration, opaque input, idle draws and 30 readbacks per renderer. Add `--simulator` only for simulator logs. It records the missing adapter as untested. The default rejects missing renderer coverage.

The summary includes the WebGL 2 renderer and the WebGPU `isFallbackAdapter` flag. A value of `true` identifies a fallback adapter. A value of `null` means the browser did not supply the flag. Keep software timings separate from device measurements. Even a `false` flag cannot establish that a physical phone ran the test.

To check the renderer without setting up a server, open [Glass in motion](https://glassloom.cloakyard.com/showcase/interaction/) on the device. For an offline test, use `interaction.html` from the [showcase build](https://github.com/cloakyard/glassloom/blob/dev/ports/web/README.md#take-the-demos-offline).

To test **your own Volume build**, serve the entire `glassloom-web` directory over trusted HTTPS. Serve `.mjs` files as JavaScript. On a phone, `127.0.0.1` points to the phone itself. A plain HTTP address on your local network may lack a secure context. Only the generated `check-gpu.html` diagnostic can run directly from Downloads in this build.

### Check touch, motion and speech

In **Glass in motion**, try these checks.

1. Set **Sun position** to 50%. Choose **Lens** and drag the **Lens position** slider to move the small lens across the lettering. Reverse direction and release. The sun should stay fixed, with no trail behind the lens. Each target keeps its own position.
2. Start another drag. While holding the slider, rotate the phone or resize the window. The previous value should return and lifting your finger should leave it there. Try a fresh drag, then turn **Opaque** on and off. Reduced transparency or forced colors should produce a solid surface.
3. Select **Lens** and choose **Compare finishes**. Keep the page visible for four seconds. Each finish runs through the same motion and the original finish returns. **Run sweep** measures a single pass. Comparison requires live glass. With Reduce Motion on, use the slider manually.
4. Open **Device check report** and choose **Copy report**. If clipboard access is blocked, copy the selected text. Check that `slider` and `paintedPosition` agree after release. Each completed sweep reports the 95th percentile and longest interval between draw callbacks. Changing the motion, display or renderer clears the comparison. These measurements cannot confirm hardware acceleration or display latency.
5. Reload for the default positions. With a screen reader, focus **Sun position** at 50 and press Right and Left. Listen for 51 and 50. Tab to **Frosted** and press Space twice to hear both states. Choose **Lens** and focus **Lens position** at 80. Press Left and Right to hear 79 and 80. Return to **Sun** and check that **Sun position** is still 50. On touchscreens use the reader’s adjustment and activation gestures.

For the implementation and measured upload counts, see [Move a lens over a stationary panel](../ports/web/README.md#move-a-lens-over-a-stationary-panel).

### Diagnose opaque glass

Open the [GPU check](https://glassloom.cloakyard.com/check-gpu/) on the same device, or use [the local check](http://127.0.0.1:8080/check-gpu.html) while serving Volume. Leave browser safety settings enabled. The check draws Clear and Regular glass over stripes and reads back the pixels. A dash means a step was skipped.

| Result | What to check next |
| --- | --- |
| **Graphics ready** | Both finishes passed on WebGPU. If Volume stays opaque, check its diagnostic, shader delivery, reduced transparency and forced colors. |
| **WebGL 2 fallback ready** | Both finishes passed on WebGL 2. Check that Volume reports **WebGL 2**. |
| **Glass pixels failed** | WebGPU compiled the shader but the rendered pixels failed the check. Use **Copy results** to include the failing stage in a report. |
| **No adapter offered** | Both WebGPU adapter requests returned empty. Read the WebGL 2 context, shader and pixel rows to see why fallback failed. |
| **WebGPU timed out** | In the 0.3 build, find the step marked **Timed out** and choose **Run again**. A slow adapter or device can still lead to a successful WebGL 2 fallback. |
| **Page needs HTTPS** | Use the hosted check or serve the app on a trusted HTTPS origin. |

**Copy results** includes the address scheme and test outcomes. It omits the page address and file path. If the browser blocks clipboard access, copy the selected text manually. See [renderer selection and recovery](../ports/web/README.md#renderer-selection-and-recovery) for when the app tries WebGL 2.

### Use the module in an app

1. [Install with npm](#install-glassloom-web-with-npm). Import `mountSurface`, `loadShader` and the controls you use from `@cloakyard/glassloom`. Import `@cloakyard/glassloom/layout.css` once.
2. Draw the backdrop into the input canvas. Keep the output canvas separate and give the foreground an opaque default style.
3. Call `surface.invalidate()` after changing the backdrop or material. Call `surface.destroy()` when removing the view.

### Pause offscreen Web demos

For several independent demos on a page, set `viewportMargin: 240` in `mountSurface` or React’s `useEditorGlass`. The [layout showcase](../site/src/pages/showcase/layout.astro) uses this to begin drawing just before each section scrolls into view. See the [working link example](../ports/web/README.md#put-a-live-demo-in-a-scrolling-page).

- Use a nonnegative whole number of CSS pixels. Zero waits for intersection. Omit the option for the usual immediate scheduling. Browsers without `IntersectionObserver` keep that default.
- Give the artwork and output canvases the same CSS box. Leave the artwork in the layout. While outside the margin both buffers shrink to 1 × 1 and the HTML controls remain usable. On return the surface paints the current source even if its key is unchanged. Pause any separate video or animation loop you own.
- Update the distance with `surface.setLayout({viewportMargin: 480})` or the React option. Pass `undefined` to stop observing. Returning to view respects an explicit suspension or revoked source. Use `setBackdrop(null)` or React’s `revoke()` before switching away from private artwork.

### Reuse a background while the glass moves

Pass `backdropKey` to `mountSurface` when the renderer can reuse the artwork. Choose a key that changes whenever the pixels behind the glass change.

| Background | What to pass |
| --- | --- |
| Artwork drawn only from size and appearance | `backdropKey: () => true`. The host tracks size and appearance. |
| Album cover replaced on each track | `backdropKey: () => cover` if every cover is a new image object. |
| Canvas edited in place | `backdropKey: () => revision`. Increment `revision` before calling `invalidate()`. |
| Video or continuously changing content | Omit `backdropKey` and invalidate for each new frame. |

In [0.3 development](#try-glassloom-03), pass the scrolling element as `scrollSource` to `mountSurface`. For a fixed toolbar over stationary artwork, the renderer can skip a draw when a scroll or resize leaves the glass unchanged. Include the scroll offset in the key if it changes the painted pixels. An explicit `surface.invalidate()` still requests a fresh frame.

For a symbol drawn on the glass, pass `foreground: symbols, foregroundKey: revision` from the layer’s material function. Increment `revision` whenever you repaint that canvas. Omit `foregroundKey` for live content.

If an old image shows through a moving control, remove the key and try again. If that fixes it, check which edit failed to change the key. [See the music player example](../ports/web/README.md#reuse-an-unchanged-backdrop).

## API compatibility

The [0.3 development guide](#try-glassloom-03) covers source builds, [new APIs](#what-changed-for-existing-apps) and [shared Rust and Web profiles](#share-a-glass-profile-between-rust-and-web). Desktop prompt styling, label contrast and shared spring settings are opt-in. Review interrupted drags if your app changes the layout during input.

Before 1.0, public APIs can change between development builds. Pin a revision when comparing behavior. The [0.3 consumer tests](../crates/glassloom/tests/api_0_3.rs) show how to compose the current controls. Clear, Regular and Frosted still use the stops 0, 0.5 and 1.

## Prepare the macOS Metal preview

Install Xcode and a stable Rust toolchain. From Terminal, verify the active developer directory, compiler and macOS SDK.

```sh
xcode-select -p
xcrun --find clang
xcrun --sdk macosx --show-sdk-path
```

If the SDK or compiler is missing, open Xcode and choose the installed toolchain under **Settings → Locations → Command Line Tools**. Restart Terminal and repeat the checks. Once both paths appear, [run the development slider](#run-the-development-slider).

In the [macOS starter](#macos-03), `glassloom::gpui_platform::application()` selects Metal. The desktop starter enables runtime shaders. No extra Cargo feature is required. The separate [native SwiftUI comparisons](#compare-a-change-against-swiftui) require macOS 26 or newer and its SDK.

### Handle direct touches in AppKit

The GPUI view opts into direct contacts. It keeps the existing handling for indirect trackpad gestures. Leave touch delivery to the view so the host does not turn a tap into an extra click.

GPUI tracks the contact by its AppKit identity across events. Positions are logical points in the view, independent of backing scale. A stationary tap activates on release. Holding a list or table row for 500 ms offers its context action. Once travel exceeds 8 pt, a slider, switch, segmented picker, divider or table row grip can claim its own axis. A swipe across that axis usually scrolls the parent. A fast swipe can continue after lift. Touch a [moving page](#scroll-with-direct-touch) to stop it. A second contact cancels the edit. Wait for both fingers to lift before starting another drag.

In [0.3 development](#try-glassloom-03), buttons, checkboxes, steppers, segmented pickers, switches and sliders can show a press before the finger moves. That visual preview leaves the value unchanged and lets a parent scroll view take over. Use the control’s normal callbacks for edits. A touch can move focus without drawing a keyboard ring. The ring returns on keyboard input.

Inside a vertical scroll view, a finger starting on the slider thumb can move straight up or down without scrolling or changing the value. Switches, enabled segments and the bare slider track share a short delay. If the first directional movement arrives at least 150 ms after contact, the control keeps that vertical drag. Lifting toggles the switch once. The picker and slider keep their values. A faster start lets the page scroll.

The starting point matters for sideways motion. A press on the exposed switch rail still toggles when you drag back over the thumb. A drag from an unselected segment dims the label under the finger and selects the landing option on lift. Starting on the selected face lets you drag diagonally above the strip and land on a different segment. These rules apply to direct touch inside a vertical scroll view. The desktop picker still uses pressed shading for the selected face.

This timing approximates the [SwiftUI scroll tests](../reference/catalog/README.md#vertical-scrolling-and-control-tracking). AppKit uses the time GPUI received the press and the first drag beyond 8 pt. The [Web controls](../ports/web/README.md) use pointer timestamps at 10 CSS pixels, including intermediate samples when available. Delayed or combined events can change the result near the boundary. Windows still handles finger and pen drags together.

Run `./scripts/compare-touch-appkit --scroll-controls` to replay these contacts in a Mac window. Add `--check-recorded` to check [the saved results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/scroll-controls.json) offline. The [browser comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/scroll-tracking/README.md) includes both slider starting positions and the switch reset. Run `./scripts/compare-touch-appkit --scroll-origins` for the [rail and segment cases](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/scroll-origins/README.md), or add `--check-recorded` to inspect the stored AppKit results.

To repeat the [466 recorded states](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) on a Mac with Xcode, Rust and Python 3, run `./scripts/compare-touch-appkit` in a graphical session. Keep the example windows in front. The runner links a test helper into the ranges, switch, split, menu, calendar, rows, `touch_targets` and `touch_edit` examples. It feeds simulated samples to the AppKit responder and records accessibility values and callbacks in `target/appkit-touch`. Run `./scripts/compare-touch-appkit --check-recorded` with Python 3 on any desktop to check the saved actions, roles, values and callbacks. The [new menu capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/README.md#direct-contacts-in-the-mac-example) also checks expansion, command order and focus when a menu and its button share an accessible name. Physical delivery, trackpad behavior and VoiceOver announcements require separate checks.

## Use the Linux wgpu port

Glassloom uses wgpu on Linux. Run the [source starter](#linux-setup) or the [standalone app](#run-the-development-slider) in an X11 or Wayland session with a working Vulkan driver.

### Linux build packages

For Ubuntu 24.04, install the build tools, X11 and Wayland headers, and Vulkan tools. Keep the Vulkan driver supplied for your GPU. Mesa also provides a software path for testing.

```sh
sudo apt-get update
sudo apt-get install -y build-essential clang cmake libclang-dev pkg-config git curl python3 \
  libssl-dev libasound2-dev libudev-dev libfontconfig-dev libfreetype-dev libzstd-dev \
  libxkbcommon-dev libxkbcommon-x11-dev libwayland-dev libx11-dev libx11-xcb-dev \
  libxcb1-dev libxcb-xkb-dev libxcb-xinput-dev libvulkan-dev mesa-vulkan-drivers vulkan-tools
```

On [Ubuntu ARM64 in UTM](#ubuntu-arm64-in-utm), continue with the launcher below. On a regular Linux desktop, check the driver directly.

```sh
vulkaninfo --summary
```

For other distributions, match the development packages in the [Debian build environment](https://github.com/cloakyard/glassloom/blob/main/ports/linux/Dockerfile). If the app builds but no window opens, check `echo "$WAYLAND_DISPLAY $DISPLAY"` from the launching shell. If both values are empty, start it from a graphical session. If Vulkan lists no device, check the installed driver before changing the app.

Next, [check the Linux session](#linux-setup) or [build the standalone slider](#run-the-development-slider).

### Ubuntu ARM64 in UTM

Ubuntu ARM64 in UTM with Mesa lavapipe is the **0.3 Linux validation target**. Windows 11 ARM64 in UTM serves the same role for Windows. Run one VM at a time. Confirm Windows is stopped before starting Ubuntu and vice versa. The [recorded checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ubuntu-arm/README.md) cover clean shutdown after resizing, input on GNOME Wayland and XWayland, and AT-SPI. Physical GPUs and moving between monitors are follow-ups.

**Use CPU Vulkan for this guest.** On Ubuntu 26.10 ARM64 in UTM 5.0.9, the default Venus Vulkan run aborted during teardown. A menu replay with virgl OpenGL crashed UTM. Prepare the current 0.3 port and use the [launcher](../scripts/ubuntu-software-vulkan) for each app, including test programs. Older binaries lack the [adapter restriction](../patches/upstream/linux-runtime.patch).

After installing the [build packages](#linux-build-packages), open a terminal on the guest desktop in the [development checkout](#run-the-development-slider). Look for a CPU device such as `llvmpipe` in the first command.

```sh
./scripts/ubuntu-software-vulkan vulkaninfo --summary
./scripts/prepare-linux
./scripts/ubuntu-software-vulkan cargo run --locked --manifest-path ports/linux/Cargo.toml \
  --target-dir target/ubuntu --example slider
```

Press Tab, then Right. **Glass strength** should reach 55%. For an installed starter, regenerate it from this checkout into a new directory and launch it from here with `./scripts/ubuntu-software-vulkan cargo run --manifest-path ../glassloom-slider/Cargo.toml`.

The launcher points `VK_DRIVER_FILES` and `VK_ICD_FILENAMES` at Mesa lavapipe for the command and its children. It also sets `GLASSLOOM_SOFTWARE_VULKAN=1` so patched GPUI accepts only CPU Vulkan adapters, including during recovery. Setting only the Vulkan loader variables leaves OpenGL available. Record the adapter and input source with each result. Report guest timings separately from physical GPU timings.

To repeat the [Aperture scale check](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/README.md#ubuntu-arm64-in-utm), build the example and run it on Wayland. Close the window before running the final command on XWayland. The override changes only the GPUI client scale. Leave the GNOME scale at 100%.

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu --example aperture
./scripts/ubuntu-software-vulkan ./target/ubuntu/debug/examples/aperture
env -u WAYLAND_DISPLAY GPUI_X11_SCALE_FACTOR=1.25 ./scripts/ubuntu-software-vulkan ./target/ubuntu/debug/examples/aperture
```

Drag the crosshair across the surf. It should stay under the pointer at both scales. Press **2**, **G** and **A** to check the grid and settings on Blue hour. At the same console zoom the default lens should grow by 25% while the size control still reads 270 pt.

#### Check Wayland and XWayland on Ubuntu ARM64

Close the slider and stay in the same checkout. Use a GNOME Wayland desktop with both `WAYLAND_DISPLAY` and `DISPLAY` set. The tests open and focus windows. Leave the desktop idle until they finish. Run the commands below in Bash. In a sparse checkout, first add the reference index with `git sparse-checkout add docs`.

```sh
python3 scripts/restore-study.py --fetch evidence/interaction/{splits,nested,menu,navigation,table,targets,rows,edit}/linux/wayland-touch.json
sudo apt-get install -y xwayland at-spi2-core python3-gi gir1.2-atspi-2.0 libglib2.0-bin dbus-daemon
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu \
  --example fixture_touch --example switch --example slider
bin=target/ubuntu/debug/examples
./scripts/ubuntu-software-vulkan python3 scripts/run-ubuntu-touch.py "$bin/fixture_touch" target/ubuntu-touch
python3 scripts/check-ubuntu-touch.py target/ubuntu-touch --session --require-all --ubuntu-fonts --binary "$bin/fixture_touch"
./scripts/ubuntu-atspi-session ./scripts/ubuntu-software-vulkan \
  /usr/bin/python3 -B scripts/check-ubuntu-atspi.py "$bin/switch" "$bin/slider" > target/ubuntu-atspi.json
python3 scripts/verify-ubuntu-atspi.py target/ubuntu-atspi.json
```

Use a fresh touch output directory for each run. The `--ubuntu-fonts` flag selects the [recorded Ubuntu 26.10 layout](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ubuntu-arm/README.md) for clipped text and line wrapping. Both clients must match exactly. Omit the flag for the original Debian font metrics. Expect 16 reports across eight scripted contact sequences on two clients. Check `session.json` for the CPU adapter and `Vulkan`. The private D-Bus session enables accessibility only for this check. AT-SPI checks focus, the Soundings toggle and the slider’s five-point steps on both clients. These tests do not verify physical touch delivery or frame presentation.

With GPUI 0.3.0 on Ubuntu 26.10 ARM64, GNOME at 1× and llvmpipe Vulkan, all 16 replays passed. The [Wayland adapter](../patches/upstream/ime.patch) preserved marked text across cursor acknowledgments. The [accessibility check](../scripts/check-ubuntu-atspi.py) rejected malformed cache messages from the older adapter on both clients. With the [updated adapters](../patches/upstream/accesskit.patch), four focus checks, four switch callbacks and twelve slider writes passed without a cache warning.

### Start the Linux window

Use `glassloom::gpui_platform::application()` for a windowed app. It calls `Application::with_platform(glassloom::gpui_platform::current_platform(false))`, as in the [slider](../crates/glassloom/examples/slider.rs). One [Glassloom dependency](#integrate-03-into-a-rust-app) supplies the controls, GPUI and Linux platform support.

### Linux renderer studies

The Linux renderer [limits backdrop copies](research.md#linux-backdrop-copies) using the same sampling rules as Metal and D3D11. Regular capsules use a smaller margin. A custom vertical button keeps the whole backdrop for contrast sampling. On readable Vulkan surfaces it [draws directly into the window](research.md#direct-linux-rendering). Render-only surfaces use an intermediate texture automatically.

Run `./scripts/compare-linux --regions` with Docker to compare full copies, local copies and direct rendering on software Vulkan. For a controlled 2× slider test, run `./scripts/compare-linux --slider --load` with CPUs 0 and 1 available to Docker and `PYTHON` pointing to the measurement environment. This exercises both rendering paths on X11 and Wayland in both launch orders. The load and trace fixtures capture uncompressed RGB during each drag and encode the images after release. They compare the settled result with a conventional PNG capture. The load verifier writes `capture.json` with start and end times before it checks motion, so a late sample still leaves a [timing report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#slider-capture-timing). The normal `--slider` test keeps its stricter checks on every moving frame.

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

### Check fractional scales on Linux

From a full checkout, install the [capture tools](../ports/linux/Dockerfile) on the host, including the GTK portal, Xvfb, Openbox, Sway, grim, wtype, NumPy and Pillow. Run as a regular user. The commands below check light windows with Mesa software Vulkan on virtual displays. Use a fresh output directory for each run.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example linux_glass --target-dir target
out="$PWD/target/fractional"
for scale in 1.25 1.5 1.75; do
    for backend in x11 wayland; do
        GLASS_SCALE="$scale" ./scripts/ubuntu-software-vulkan dbus-run-session -- ports/linux/capture "$backend" \
            "$out/$backend-$scale" "$PWD/target/debug/examples/linux_glass" || exit 1
    done
done
python3 ports/linux/verify.py "$out" --scale 1.25 --scale 1.5 --scale 1.75 \
    --activation-native evidence/macos/activation/light --save "$out/report"
```

For dark windows set `GLASS_APPEARANCE=dark` alongside `GLASS_SCALE` and replace the activation argument with `--native evidence/macos/dark --activation-native evidence/macos/activation/dark`. The verifier compares client pixels across X11 and Wayland, including clipping, overlap, focus changes and resize. It matches GPUI’s adapter to `vulkaninfo --summary`. For an optional physical GPU run outside UTM, remove `./scripts/ubuntu-software-vulkan` and pass `--require-hardware` to the verifier. Both window systems use virtual displays. Moving a window between physical monitors requires a separate check.

### Linux desktop preferences

The development renderer shares one desktop settings listener across the windows on an X11 or Wayland connection. It requests the initial color scheme, motion and contrast preferences concurrently, with a shared 100 ms deadline. The first draw can use the theme and contrast settings while a motion request is still pending. If the portal itself is slow or missing, a fresh process can start in light mode at standard contrast. Late replies and live changes refresh open windows automatically.

The Linux port follows the XDG Settings portal’s `org.freedesktop.appearance contrast` preference. Read `window.increased_contrast()` for the value used by the current frame. Glass surfaces, joined groups and lifted thumbs automatically use the high-contrast finish. When the window loses focus the surface becomes diffuse. Inactive Clear keeps the same diffuse response in either contrast mode. Your profile keeps its rim width, reflection and saturation edits and shows them again when standard contrast returns. A missing contrast preference leaves standard contrast in effect.

On desktops that expose the GTK portal’s `org.gnome.desktop.interface enable-animations` setting, disabling animations makes `cx.reduce_motion()` return `true`. Call `cx.set_reduce_motion(true)` to suppress decorative motion throughout your app. Calling it with `false` clears only the app request. A control’s `.reduce_motion(true)` still takes precedence. The renderer leaves the desktop setting alone.

In the Linux glass lab press **D** to compare the continuous default shape with a circular-ended capsule. Press **I** to set the inactive refraction scale to zero, or **U** to turn off refraction for the surface. Press the same key again to restore the previous setting. These three shortcuts apply to the single surface. Press **G** to inspect the joined layouts.

Run `./scripts/compare-linux --preferences` to [check focus changes, joined surfaces and live preferences during a drag](research.md#linux-desktop-contrast). Run `./scripts/compare-linux --menu --appearance` for the startup and live theme cases. Use `./scripts/compare-linux --indicators --system-motion` in both appearances to [check motion and accessibility](research.md#linux-desktop-motion).

## Check Clear reflections

### Read a glass comparison

In the [material comparison](https://glassloom.cloakyard.com/#compare), select Clear and then Regular. Drag the divider across the 248 × 76 pt capsule on the 2× contour chart. Follow the orange line across the top edge and compare how much detail remains visible under the label. The [Orbit film](https://glassloom.cloakyard.com/#film) shows the same material in motion over a forest lake.

| Light appearance | Interior | Outer 2 pt | Interior on the shifted chart | Rim on the shifted chart |
| --- | ---: | ---: | ---: | ---: |
| Clear | 5.00 | 16.37 | 5.30 | 15.44 |
| Regular | 6.37 | 16.02 | 6.18 | 16.10 |

These are mean absolute differences per RGB channel from the active SwiftUI reference, out of 255. Lower is closer. The interior excludes the label and rim. Moving the chart tests a different part of the backdrop. Compare the original captures before compression, with the same scale, appearance and accessibility settings. Frosted uses a custom composition and intermediate strengths have no direct SwiftUI reference.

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

Windows uses opaque surfaces by default. Use the MSVC Rust toolchain with Visual Studio C++ build tools and the Windows SDK. See [desktop prerequisites](#choose-your-desktop) for the Git Bash checks. A missing `link.exe` usually means the C++ tools are absent or the wrong Rust host is active.

### Validate on Windows 11 ARM64

Windows contrast themes override standard material fills and both text roles with the system window and text colors. Read `window.increased_contrast()` and `window.reduced_transparency()` for the active preferences. When Windows disables overlapped content, Glassloom uses solid faces even in a D3D11 build. The [Windows display replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-preferences/windows/display/README.md) covers notifications, reactivation and startup.

For 0.3 we use Windows 11 ARM64 in UTM as the Windows validation target. The [desktop build guide](../ports/windows/arm64.md) produces standalone GPUI apps on macOS. With LLVM-MinGW on the Mac's path, run the following commands.

```sh
rustup target add aarch64-pc-windows-gnullvm
scripts/build-windows-arm64
```

To inspect the [recorded Windows runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md) without starting the VM, install NumPy and Pillow in a Python environment and run `python3 scripts/verify-windows-arm64.py` from the repository root. It compares the saved captures, UI Automation states and callbacks and reports process handle changes separately.

Transfer `target/Glassloom-Windows-ARM64.zip` to Windows, verify its SHA-256 and extract it into a fresh folder. Start `surface.exe` and `opaque.exe` separately to compare the same scene, then open `ranges.exe` to try the linked controls. These debug apps include the shaders and a per-monitor DPI manifest. The [live window test](../ports/windows/live-window.md) exercises clipping, order, resizing and device recreation independently of the controls.

The [portable D3D11 test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md#reproduce-from-a-mac) runs the production shader, clipped draws and snapshot planning without installing development tools in the guest. Build it on the Mac with the standalone [test manifest](../ports/windows/Cargo.toml) and LLVM-MinGW. Copy the resulting ZIP to the guest and extract to a new directory. Run `.\Run-Glassloom.cmd` for WARP and `.\Run-Glassloom.cmd adapter` for the system adapter. The second command leaves adapter failures visible. Check the printed adapter name and architecture before interpreting timings.

To test a packaged browser app, run the [Edge harness](../ports/windows/edge/README.md) in a signed-in desktop session. It uses a temporary profile. The [recorded UTM run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md#edge-controls) exercised WebGL 2 over VirtIO and SwiftShader. Check WebGPU availability separately. Add `-Touch` to test contact, reversal, cancellation and reduced motion at four emulated scales. Run each profile separately.

### Enable glass in the Windows starter

After the first run of the [Windows starter](#windows-03), close the window. In the generated app directory, enable the feature forwarded by the app.

```sh
cargo run --locked --features windows-glass
```

Drag the slider to Clear and compare the backdrop with the same position in `cargo run --locked`. If it stays opaque, run `cargo tree -e features -i glassloom --features windows-glass` and check that the dependency receives the feature. See [Windows renderer tests](#reproduce-the-windows-renderer-tests) for the software and hardware checks.

### Enable D3D11 in a Cargo app

After [installing the 0.3 library](#integrate-03-into-a-rust-app) under `vendor/glassloom`, run these commands from the directory containing your app’s `Cargo.toml`.

```sh
cargo add --path vendor/glassloom --features windows-glass
cargo run
```

The [Windows comparisons](research.md#native-windows-readback) cover WARP and six matched material captures in light and dark appearances.

### Reproduce the Windows renderer tests

For contributors working on the renderer, run these fixtures in the development workspace.

```sh
cargo test --locked -p glassloom --features windows-glass --test d3d11
cargo run --locked -p glassloom --features windows-glass --example surface
```

In the development checkout, native Windows builds with `windows-glass` compile the shared glass HLSL during the build. Cargo picks up changes to both the generated shader and the compiler helper. Cross-compiling for Windows from another OS keeps a runtime compiler and reuses the first shader pair across windows and resizes. [First menu measurements](research.md#first-menu-opening-on-windows)

The Windows suite tests shared copy planning, shader reuse, clipping, opacity, overlapping paint, light and dark color charts, moving button reflections and [backdrop sharing](research.md#windows-backdrop-copies). The readbacks use Direct3D WARP at feature level 10.1. A shader failure fails the test even if the app could recover with a solid fill. Other hosts skip the suite.

In the example, look for the orange stripe bending through the capsule behind “Soundings”. Resize the window and move it between displays. Run again without `--features windows-glass` for the opaque control. Record the adapter, display scale and any shader errors with the captures. The hosted Windows workflow also compares the two live builds across resize and replays 13 Settings states against SwiftUI. It uses the Microsoft Basic Render Driver at 100% display scaling. [Windows workflow](https://github.com/cloakyard/glassloom/blob/dev/.github/workflows/windows-glass.yml)

To grade the 34 crops, moving button strips and backdrop comparisons, run these commands in Git Bash from the development checkout. The optical grader needs Pillow and NumPy.

```sh
export GLASSLOOM_WARP_OUTPUT="$PWD/target/windows-study/warp"
cargo test --locked -p glassloom --features windows-glass --test d3d11
python scripts/verify-windows.py target/windows-study/warp --warp --contrast --web-capsules
python scripts/button_optics.py target/windows-study/warp/motion
python scripts/verify-windows-snapshots.py target/windows-study/warp/snapshots.json
```

`summary.json` covers the 18 tonal-step and inactive crops. `capsules.json` compares eight of those steps and 16 additional color charts with [both SwiftUI and WebGPU](research.md#cross-platform-capsule-audit). The last command compares nine layouts with the saved Metal copy counts and areas, then checks both paint orders. Its timings include upload and readback on the software renderer. Measure presentation separately on Windows hardware.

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

### Replay Windows layout and range controls

Use a Windows test desktop in Light mode at 100% display scaling. Start in the prepared checkout with Git Bash. The [replay](../ports/windows/components.py) moves the real pointer, sends keys and temporarily changes app appearance. Leave the foreground windows unobstructed until it restores the original appearance.

```sh
python -m pip install -r ports/windows/requirements.txt
cargo build --locked -p glassloom --features windows-glass --example collections --example adaptive --example paths --example splits --example stepper --example slider
python ports/windows/components.py target/debug/examples target/components
python scripts/verify-windows-components.py --capture target/components
```

Use `python3 scripts/verify-windows-components.py --check-recorded` on any desktop with Pillow and NumPy to regrade the [archived results](research.md#windows-layout-and-range-controls). Add `--study splits` to isolate one example. The [workflow](../.github/workflows/windows-components.yml) also saves the desktop and compiler versions.

The stepper, slider and both dividers expose numeric values, limits, orientation and small changes through UI Automation. Use `RangeValue.SetValue` for an absolute change. Read the value back after the redraw because the control can snap or clamp it. The Windows dividers expose a writable slider with the role description `splitter`. Its orientation is the direction of travel. For example, the divider between columns moves horizontally.

### Use a Windows touchscreen

Follow the [Windows touchscreen setup](../README.md#windows-touchscreen-example) to try the standalone slider with or without D3D11 refraction.

Leave `WM_POINTER` delivery to GPUI. Translating those contacts into extra mouse messages in the host can activate a control twice.

An [open menu](#add-a-glass-menu) takes the contact immediately. Elsewhere a stationary contact becomes a left-button press and release when the finger lifts. Once movement exceeds 8 logical pixels, the slider, switch or divider under the starting point can claim a drag along its axis. Otherwise, the enclosing view receives pixel scrolling along the dominant axis. The first scroll includes the distance already travelled. A second finger cancels the gesture until all contacts lift.

The pen tip uses the same drag handlers with a two-pixel threshold in logical coordinates. Pen contact takes over a finger preview and rolls it back. A finger landing during a stroke cannot take over that edit. Windows keeps handling hover and strokes started with a barrel button, inverted pen or eraser. Pressing the barrel button during a tip drag restores the previous value. Lift the tip before starting a new edit. A mouse press, lost pointer capture, window deactivation or a DPI change interrupts the direct edit. Hold a row for 500 ms to request its context menu. A fast swipe in a [scroll view](#scroll-with-direct-touch) can continue after lift. Pinch gestures remain open. See [the linked range replay](#replay-linked-range-input) for the Windows test procedure.

To exercise the [switch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/switch/toggle.json), [split panes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/splits/ranges.json), [menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/menu/observations.json), [calendar](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/calendar/calendar.json), [playback controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/touch_targets/touch_targets.json), [text selection](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/touch_edit/ranges.json) and [Field Recordings example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/rows/rows.json), use the same [Windows test desktop](#replay-windows-layout-and-range-controls). Leave it idle while the driver injects touch, pointer and keyboard input and reads UI Automation.

```sh
cargo build --locked -p glassloom --features windows-glass --example splits --example switch --example menu --example calendar --example rows --example touch_targets --example touch_edit
python ports/windows/control_touch.py target/debug/examples target/components/touch
python ports/windows/control_touch.py target/debug/examples target/components/pen --pen
```

The pen study places the editor near the upper left of the screen to leave room below it for system input panels. Keep both study windows unobscured while they run. The driver checks the foreground window and hit target before each sample. To check only the [saved pen run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/pen/environment.json), use `python3 ports/windows/touch_checks.py --pen`. Append `target/components/pen` to check your own recording.

On any platform with Pillow, run `python3 ports/windows/touch_checks.py` to check visible rows, selection, column widths, calendar focus, menu items, thumb and divider positions against accessible state and committed callbacks. Pass a directory such as `target/components/touch` to check a fresh run.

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

On translucent glass this helper follows the window appearance.

Radius and bounds are in logical pixels. The crate clamps the radius to half the short side. `GlassSurface` reads the current window appearance as it paints. Dark and vibrant-dark windows use the Dark Aqua calibration. In the Metal and Linux wgpu previews, GPUI also redraws glass when window focus changes. An inactive window softens the backdrop, suppresses the bright rim and keeps the app’s selected strength. Returning focus restores the active treatment.

Use `.opaque(true)` for a solid fill. On macOS the patched window follows Reduce Transparency automatically, even while idle. On other platforms the host supplies this preference. A renderer without the backdrop operation uses an appearance-based solid fill. The host remains responsible for keyboard, focus, action and accessibility behavior.

### Choose label contrast on desktop

With the [0.3 development build](#try-glassloom-03), call `with_foreground_over` when you know the color behind the label. Pass the same opaque sRGB color you paint and use both returned values on each render.

```rust
use glassloom::{
    gpui::{App, Window, div, prelude::*, px, rgb},
    GlassMaterial, GlassSurface,
};

fn title(window: &Window, cx: &App) -> impl IntoElement {
    let backdrop = rgb(0x193342);
    let (surface, ink) = GlassSurface::new(GlassMaterial::Clear, px(38.))
        .with_foreground_over(backdrop, window, cx);
    div()
        .relative()
        .w(px(220.)).h(px(76.))
        .bg(backdrop)
        .flex().items_center().justify_center()
        .child(surface)
        .child(div().text_color(ink).child("Soundings"))
}
```

The [surface example](../crates/glassloom/examples/surface.rs) applies both values. Glassloom estimates the interior fill using the material strength, content backing, active profile and window state. It picks black or white in linear light without reading the screen. Solid fallbacks retain their existing color pairs. Groups and invalid or translucent hints use the default policy.

For mixed artwork, use `with_foreground_over_samples` in place of the single-color call. Include the darkest and brightest colors behind the text and saturated details that blur together. Update the samples when the content or label moves.

```rust
let (surface, ink) = GlassSurface::new(GlassMaterial::Clear, px(38.))
    .with_foreground_over_samples(&[rgb(0x193342), rgb(0x72bab1)], window, cx);
```

If one ink cannot cover the range, Glassloom increases the backing behind the surface. A requested `content_backing` is a minimum. Even with one color, a partial backing can increase. Mixed and partially backed fields target an estimated 5.5∶1 to allow for variation near the edge. Empty samples retain the default policy.

**Let the material follow scrolling content.** In 0.3, call `GlassAdaptiveMaterial::Enabled.apply(cx)` once at app startup to opt in for controls with known backgrounds. The default is `Disabled`. Store one `GlassMaterialHistory::default()` per moving surface in your view. Each frame, pass evenly spaced opaque sRGB samples from your own content under the control.

```rust
use glassloom::{
    gpui::{App, Rgba, Window, div, prelude::*, px},
    GlassAdaptiveMaterial, GlassMaterial, GlassMaterialHistory, GlassSurface,
};

fn configure(cx: &mut App) {
    GlassAdaptiveMaterial::Enabled.apply(cx);
}

fn hud(history: &mut GlassMaterialHistory, samples: &[Rgba], window: &Window, cx: &App)
    -> impl IntoElement
{
    let (face, ink) = GlassSurface::new(GlassMaterial::Regular, px(22.))
        .with_material_over_samples(samples, history, window, cx);
    div().relative().w(px(140.)).h(px(44.))
        .flex().items_center().justify_center()
        .child(face)
        .child(div().text_color(ink).child("Soundings"))
}
```

The mean luminance selects a dark or light material. History holds the previous choice near the crossover to avoid flicker. Use `.adaptive_material(true)` or `.adaptive_material(false)` before resolving a surface to override the app setting. Standalone glass text buttons and menus accept the same override, take a uniform color through `.opaque_backdrop(color)` and retain history by control ID. Omit the hint if the background is unknown. Solid fallbacks and Reduce Transparency take precedence.

For a label crossing an edge, sample both sides. With global adaptation enabled, [Metal tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/metal/README.md#global-adaptation-and-local-opt-out) measured at least 5.03∶1 on all 2,700 split fields supplied with both colors. Supplying just the left color put 482 labels below 4.5∶1. Inspect fine details and the rim, especially if you cannot describe the whole backdrop. Use an opaque treatment when needed. On the Web, [opt in per label](#try-automatic-label-contrast) to sample the rendered glass directly.

## Choose a standard material

In a browser, pass `materialLayer(panel, "regular")` before any glass buttons in the surface's layer list. Give the panel the `gl-material` class, one CSS corner radius and `gl-material-secondary` on secondary text. The [Web profiles](../ports/web/material.mjs) choose the ink and solid fallback for the current appearance. [Tune the five thicknesses](../site/src/pages/showcase/materials.astro) and [compare live blur and ink against SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-finish/README.md).

Use a standard material for a flat, blurred background. The five choices in `GlassMaterialThickness` run from `UltraThin` through `Thin`, `Regular`, `Thick` and `UltraThick`. Thicker materials hide more detail behind the content. Use `GlassSurface` when you want the refracting edges and highlights of Liquid Glass.

```rust
use glassloom::{
    GlassMaterialSurface, GlassMaterialThickness,
    gpui::{Window, div, prelude::*, px},
};

fn summary(window: &Window) -> impl IntoElement {
    let surface = GlassMaterialSurface::new(GlassMaterialThickness::Thick, px(16.));
    let ink = surface.foreground(window);
    div().relative().w(px(300.)).h(px(96.))
        .child(surface)
        .child(div().p_4()
            .child(div().text_color(ink.primary).child("Island guide"))
            .child(div().text_color(ink.secondary).child("Eight stops")))
}
```

Text opacity varies with thickness and appearance. Check both text roles on the brightest and darkest parts of your actual backdrop. On the [dark Ultra Thin test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-finish/README.md), secondary text over a light band measured 3.68∶1. With [small-text protection](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-balance/README.md), that same secondary sample reached 4.83∶1. In the Web photo and boundary test, all 1,000 protected labels stayed above 4.5∶1 at their fully covered pixels.

For small text, configure the material before resolving its foreground. In Rust, call `.protect_text(true)` on `GlassMaterialSurface`. On the Web, set `layer.protectText = true` on the result of `materialLayer`. Call `surface.invalidate()` after changing the setting on a mounted layer. Try **Protect small text** in the [material studio](../site/src/pages/showcase/materials.astro) or press **G** in the desktop Material example.

The option targets 4.5∶1 for both supplied text colors on the fully covered face. It limits the live backdrop contribution, so light plates may brighten and dark plates may darken. Solid fallback preserves the face and primary ink and adjusts secondary ink on three light materials. Keep text away from rounded edges. Test your own labels if you use custom ink, partial opacity, or another layer between text and material.

Resolve the foreground after configuring the surface on each render. On macOS, the renderer and text use the same window contrast setting. Refresh your text colors when rendering again after a settings change. The [moving label test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-motion/metal/README.md) covers all five thicknesses with contrast and transparency changes. The default appearance follows the window. Use `.appearance(WindowAppearance::Dark)` for a local dark background. The same override selects the matching profile and text colors. Use `.opaque(true)` to request a solid treatment. macOS Reduce Transparency and Windows builds without `windows-glass` also select the solid palette.

For increased contrast, call `.increased_contrast(true)` on the surface before reading its foreground. On the Web, pass `increaseContrast: true` to `mountSurface`. You can also provide a callback and call `surface.invalidate()` after its result changes. A system request takes priority when the host exposes it. This preference selects five distinct solid fills with separate primary and secondary ink, even when Reduce Transparency is also active.

For a sheet, call `.material(GlassMaterialThickness::Regular)` on the presentation. The content callback receives the appropriate primary foreground. Calling `.strength(...)` switches back to Liquid Glass. For a pinned bar, pass `GlassScrollEdgeStyle::Material(GlassMaterialThickness::Thin)` to `edge_style`. The surface appears when content scrolls behind the bar.

### Tune a material profile

Use the same `GlassProfiles` you install for controls. The following settings adjust only flat materials and leave the solid palettes intact. The saturation control maps 0 to grayscale, 1.3 to the calibrated boost and 2 to maximum saturation. For a custom appearance, check both foregrounds against the darkest and brightest parts of your artwork.

| GlassParameter | Saved key | Default | Range |
| --- | --- | --- | --- |
| MaterialBlurScale | `material.blur.scale` | 1 | 0 to 2 |
| MaterialTintScale | `material.tint.scale` | 1 | 0 to 2 |
| MaterialBrightness | `material.brightness` | 0 | −64 to 64 in 8-bit channel levels |
| MaterialSaturation | `material.saturation` | 1.3 | 0 to 2 |

```rust
use glassloom::{GlassParameter, GlassProfiles, gpui::App};

fn soften_dark_backgrounds(cx: &mut App) -> Result<(), String> {
    let mut profiles = *GlassProfiles::current(cx);
    profiles.dark.set(GlassParameter::MaterialBlurScale, 1.2)?;
    profiles.dark.set(GlassParameter::MaterialSaturation, 1.05)?;
    profiles.apply(cx);
    Ok(())
}
```

Run the [material chart](../crates/glassloom/examples/material/scene.rs) with `cargo run --locked --manifest-path ports/linux/Cargo.toml --example material` on Linux, or `cargo run --locked -p glassloom --example material` on Mac. On Windows add `--features windows-glass` for live backgrounds. Press B for the bare chart, S to swap colors, D for appearance, O for solid fills and H for increased contrast. Press C to remove color, T to halve tint opacity, P to change brightness or U to remove blur. R restores the profiles. Check text over your actual backdrop, especially after lowering tint opacity.

[Compare recorded materials](research.md#standard-material-thicknesses) for the SwiftUI references, live blur and foreground measurements, and remaining visual differences.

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

### Style a field inside a card

With the [0.3 development build](#try-glassloom-03), use `placeholder_color` to match the card’s secondary text. The focus ring is on by default. Disable it only if the card already draws a visible keyboard focus indicator for this field. The caret, text selection and Tab order stay active.

```rust
use glassloom::{GlassTextField, gpui::{Context, Hsla, Window}};

fn card_field(window: &mut Window, cx: &mut Context<GlassTextField>, secondary: Hsla)
    -> GlassTextField
{
    GlassTextField::new("Enter name", window, cx)
        .placeholder_color(secondary)
        .focus_ring(false)
}
```

Choose a color with at least 4.5∶1 contrast against the composited background in each appearance. Glassloom uses the supplied alpha. When the background changes, call `field.set_placeholder_color(Some(secondary), cx)` on the existing entity. Restore the defaults with `field.set_placeholder_color(None, cx)` and `field.set_focus_ring(true, cx)`. The same methods work on `GlassSecureField`, `GlassTextEditor` and `GlassSearch`.

Try the [two-card example](../crates/glassloom/examples/field_cards/scene.rs) on Mac with `cargo run --locked -p glassloom --example field_cards` or on Linux with `cargo run --locked --manifest-path ports/linux/Cargo.toml --example field_cards`. Click Track title, then press Tab and Shift–Tab. Only the focused card should gain a blue outline. The example reserves space for the outline and updates the prompt color on appearance changes without replacing either field.

### Handle field input

The [example view](../crates/glassloom/examples/fields/scene.rs) subscribes to `GlassFieldSubmit` on each field. The event carries no value. Read the name with `self.name.read(cx).text()`. Both controls support `set_text`, `select_all` and `selection_utf16`. Keyboard movement and deletion work in grapheme clusters. Platform selections use UTF-16 offsets. Tabs and line breaks in inserted text become spaces.

To move by word in Name or search, use Option–Left or Option–Right on Mac and Ctrl–Left or Ctrl–Right on Linux. Hold Shift to extend the selection. Use the same modifier with Backspace or Delete to delete toward the previous word start or the next word end. In a masked field, these shortcuts treat the entire value as one unit to avoid disclosing word boundaries.

`GlassTextField`, `GlassTextEditor` and `GlassSearch` handle direct touches automatically. Tap to position the caret on lift. Hold for half a second to select a word, then drag to extend the selection. Reverse across the word to extend the other end. Swipe before the hold to scroll a long note.

After lifting, drag either blue handle to adjust the selection. Moving one handle past the other reverses the selection. To select beyond the visible text, keep your finger near the left or right edge of a single-line field or search box. In a multiline editor, use the top or bottom edge. Moving farther into the edge speeds up scrolling. Bring the finger back into the middle or lift to stop.

In text that mixes writing directions, a single selection can highlight several separate parts of a line. For example, in “A אבג B” the start handle for the Hebrew word sits on its right. Tap either side of the word to place the caret there. Left and Right follow the letters on screen. Shift selection, word commands and deletion use text order. Up and Down in a note remember the horizontal position, even when a shorter line intervenes.

A second finger cancels an active selection drag and restores the prior range and scroll position. A keyboard command or an input method can take over before lift. A late release cannot move the new caret. A hold on `GlassSecureField` selects the entire value. It has no handles that might disclose word boundaries.

Try the [Trail notes example](../crates/glassloom/examples/touch_edit/scene.rs) in a prepared checkout. Hold “Visible” and drag to the end of the next line. Start another hold, then touch the screen with a second finger. The original two-line selection should return.

```sh
# macOS or Windows
cargo run --locked -p glassloom --example touch_edit

# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example touch_edit
```

Repeat the [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-touch.json) or [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/x11-touch.json) study with `scripts/compare-touch-wayland --edit` or `scripts/compare-touch-x11 --edit`. The [AppKit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) and [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/touch_edit/ranges.json) recordings cover the same 54 samples, including handle drags and reversal.

Pass `--mixed` to Trail notes to start with “A אבג B” in both the title and the note. The note includes a paragraph that wraps, a combining accent and a final line below the viewport. Select the last word to bring it into view. In a note, try a long Hebrew paragraph with an English word at the beginning of the next visual row. Left enters that word at its right edge. Arrow movement follows the painted letters even when a row begins in a different writing direction from the surrounding paragraph. Copying the selection returns the original text in document order.

For a [repeatable check](research.md#wrapping-and-accessibility-in-mixed-text), run `scripts/compare-touch-wayland --direction` or `scripts/compare-touch-x11 --direction` on Linux. Each runs in an isolated session and writes JSON to standard output. In `atspi.geometry`, each scale has character and range bounds in physical pixels relative to the window. Each rectangle lists the left edge, top edge, width and height. The offsets count Unicode scalars. A soft wrap adds no characters. Point `ATSPI_PYTHON` at a Python interpreter with PyGObject and the AT-SPI bindings if your default interpreter lacks them. On macOS and Windows, [prepare the desktop renderer](../README.md#development), then run `cargo run --locked -p glassloom --example touch_edit -- --check-text` to exercise the platform text layout in a window.

The desktop editor uses the resolved font’s ligature carets where available. The direction check loads a [small test font](../scripts/make-caret-font.py) and checks the system font as well. For the installed Noto Sans 2.004 comparison, prefix either Linux direction command with `GLASSLOOM_CHECK_NOTO=1`. Other versions can have different metrics.

While an input method is composing, text may change several times before the user commits it. Committing a replacement creates one undo entry. Cancelling restores the displaced selection, including its formatting. On a prepared Linux host with [Fcitx and XIM](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#reproduce), Sway, grim, jq and wtype, run `scripts/compare-edit-composition-linux` to replay both input paths. It prints the directory containing the new recordings. Run `python3 scripts/verify-edit-composition.py` with Pillow and NumPy to check the saved Linux, Windows and macOS recordings without a display.

The Wayland run uses Fcitx 5 with its Wayland input method, Pinyin and Classic UI modules. Install `fcitx5-remote` alongside the server. The script starts a private session with two headless Sway outputs. It keeps a conversion open while moving the editor from 1× to 2× and back, then checks commit, Undo, cancellation and Redo. The [panel recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-panel/tree.json) include each output scale, the committed cursor rectangle and the popup’s relative rectangle. A separate [Japanese replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/linux/wayland-ime/2/reflow.json) exercises a soft wrap, selects a character inside the conversion and checks that a request to hide the caret leaves the underline and text in place.

On macOS, build the example and run these commands in an interactive session. The [external client](../reference/interaction/TextAX.swift) needs Accessibility permission to query the example. It reads the keyboard measurements from `direction.json` alongside its output.

```sh
cargo build --locked -p glassloom --example touch_edit
python3 scripts/compare-edit-direction target/debug/examples/touch_edit target/appkit-touch/direction.json
xcrun swiftc reference/interaction/TextAX.swift -o target/text-ax
target/text-ax target/debug/examples/touch_edit target/appkit-touch/text-ax.json
```

Run `./scripts/compare-edit-appkit` on a Mac with Xcode to compare the text input client’s first rectangle and UTF-16 range with Accessibility. The script links the test client into its own build of the example and saves seven measurements in `target/appkit-touch/text-input.json`. To check that file on any platform, pass its path to `python3 scripts/verify-edit-composition.py --appkit`.

On a prepared Windows desktop at 100% scaling, leave the example in front and run the following commands from the repository root.

```powershell
python -m pip install -r ports/windows/requirements.txt
cargo build --locked -p glassloom --features windows-glass --example touch_edit
python ports/windows/edit_ime.py target/components/ime --example target/debug/examples/touch_edit.exe
```

The replay supplies Japanese text, sends composition and DPI messages to the example and reads the placement requests back from Windows. It leaves the desktop scaling and keyboard layout unchanged. Run `python3 ports/windows/edit_ime.py evidence/interaction/edit/windows/ime` to check just the [saved Windows session](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/ime/environment.json). To check the visible candidate window, use a separate desktop session with Apple Pinyin – Simplified on macOS or Microsoft Pinyin in Chinese mode on Windows. Select the source before starting. Each command launches the example and types `zhongguo` in two controls. Keep the example in front and leave the keyboard and pointer idle.

- On macOS, run `./scripts/compare-edit-pinyin` from the repository root. Only the GitHub-hosted Mac job can temporarily enable the bundled Pinyin mode. It restores the previous source on completion. To check the saved field and document conversions along with the other recorded desktop composition tests, run `python3 scripts/verify-edit-composition.py`.
- On Windows, use the same example build as above and run `python ports/windows/edit_pinyin.py target/debug/examples/touch_edit.exe target/components/pinyin`.

Check `pinyin.json` under `target/appkit-touch` or `target/components/pinyin`. A result of `unavailable` means the session did not measure a panel. Run `python3 scripts/candidate_panels.py` with the path to the JSON file to verify a completed recording. The check looks for one window beside each marked range that appears during conversion and disappears after Space commits 中国.

Run `python3 ports/windows/direction_access.py --check-recorded evidence/interaction/edit/windows/mixed-text` with NumPy and Pillow to compare [six field selections](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/selections.json) and [five document selections](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/mixed-text/document/selections.json) with the screenshots on any platform. Windows records rectangles relative to the control and selection offsets in UTF-16 units. To capture fresh selections on Windows, install `ports/windows/requirements.txt`, build the example and run `python ports/windows/direction_access.py target/debug/examples/touch_edit.exe target/mixed-text`. Leave the example window in front.

To [check scale changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/edit/windows/text-dpi/environment.json) on any platform, run `python3 ports/windows/direction_access.py --dpi --check-recorded evidence/interaction/edit/windows/text-dpi`. To record them on a Windows desktop at 100% scaling, run `python ports/windows/direction_access.py --dpi target/debug/examples/touch_edit.exe target/text-dpi`. The example receives DPI change messages at 125%, 150%, 200% and 100%. The desktop setting stays unchanged. The client checks the previous selection before making another one.

In plain fields and search, drag inside the field to select text, Shift-click to extend the selection, double-click for a word or triple-click for the line. Double-clicking masked text selects the whole value.

Use Command–Z on Mac or Ctrl–Z elsewhere to undo. Add Shift to redo. Ctrl–Y also redoes on Linux and Windows. Consecutive typing and repeated deletions form groups. Undo restores replaced or deleted text and selects it. Editing after Undo discards the redo branch. See the [pointer and undo study](research.md#pointer-selection-and-undo).

Plain editors keep up to 100 groups and 1 MiB of inserted and removed text combined. Calling `set_text` or `set_query` resets history. Masked fields keep no undo history.

Linux fields and search shape text at 12 pt when GPUI resolves the default regular system font to DejaVu Sans. An explicit font family keeps the usual 13 pt size. Selection, caret placement and clicks all use the resulting glyph positions. The [width comparison](research.md#linux-field-typography) includes samples where the difference grew.

On macOS, the pinned GPUI renderer exposes `GlassTextField`, `GlassSearch` and `GlassTextEditor` through AppKit. Use the prompt to identify the field. Accessibility ranges count UTF-16 units. Setting `AXSelectedTextRange` selects the range and setting `AXSelectedText` replaces it. Read `AXBoundsForRange` for the visible portion in screen coordinates. A range crossing a line break or a change in direction can enclose an unselected gap. Query individual graphemes for precise placement. `GlassSecureField` exposes its label and secure role without copying the secret into the accessibility view.

On Linux, `GlassTextField` exposes plain text, caret and selection over AT-SPI. A client can change the caret or select a range across changes in writing direction. AT-SPI counts Unicode code points, while `selection_utf16()` counts UTF-16 units. The password field exposes its role and label without a readable text value.

On Windows, `GlassTextField` exposes the document, caret, selection and range rectangles through UI Automation’s Text pattern. A client can select a word or move by character. In mixed text, a single selection can return multiple rectangles. Read all of them when placing a highlight. An ordinary typed key replaces the selected range and Ctrl–Z restores it. `GlassSecureField` exposes a named password control. Keep the prompts meaningful for both fields. [Windows text ranges](research.md#windows-text-ranges)

**Masked input is experimental.** Use synthetic values while evaluating it. The secure field paints one dot per grapheme, blocks Copy and Cut and declines platform text-range reads. It accepts Paste. The host can read the original with `expose_secret()`. Values live in ordinary memory without guaranteed erasure. OS secure keyboard entry, password manager support, input methods and screen reader disclosure still need work and testing.

The default clipboard belongs to the system. Pass `.private_clipboard(board.clone())` to each constructor's result with a shared `GlassFieldClipboard::default()` to keep transfers inside your app. The [comparison](research.md#single-line-fields) uses this option on Mac.

## Edit a styled note

Keep a `GlassTextEditor` entity for each open note. It shares input handling, the clipboard and undo with text fields. Return inserts a paragraph. Tab moves to the next control. The editor wraps long lines and scrolls within the height you give it.

```rust
use glassloom::{
    GlassFieldClipboard, GlassTextEditor, GlassTextFormattingCommand as Format,
    GlassTextInputBorderShape, gpui::{Context, Window, px},
};

fn make_note(
    window: &mut Window,
    cx: &mut Context<GlassTextEditor>,
    board: GlassFieldClipboard,
) -> GlassTextEditor {
    let mut note = GlassTextEditor::new("Notes", window, cx)
        .height(px(216.))
        .border_shape(GlassTextInputBorderShape::RoundedRectangle(px(12.)))
        .strength(0.5)
        .private_clipboard(board);
    note.set_text("North pier\nBlue ink", cx);
    note.select_utf16(0..10, cx);
    note.format(Format::Bold, cx);
    note
}
```

Create the entity with `cx.new(|cx| make_note(window, cx, board.clone()))`. Read `command_state(Format::Bold)` when drawing the toolbar. Applying Bold to a mixed selection makes the whole selection bold. Bold, Italic, Underline and Clear need selected text. Alignment applies to the whole document. Use Command on Mac or Ctrl on Linux and Windows with B, I or U.

Use `find_next("Blue", false, cx)` to search forward from the selection, or pass `true` to search backward. Search wraps and matches literal, case-sensitive text. `replace_all("Blue", "Gold", cx)` returns the match count. One Undo reverses all replacements and restores the styles between them. The editor defers these commands while an input method owns a marked range.

### Save and reopen a note

Call `document()` to get an owned `GlassTextDocument`. Store its `text()`, `spans()` and `alignment()` together. Reconstruct it with `GlassTextDocument::new(text, spans, alignment)?` before calling `set_document(document, cx)`. Opening resets history and places the caret at the end. Use `set_text` to discard all styles.

Selection offsets count UTF-16 units. Each `GlassTextSpan::bytes` range indexes the UTF-8 string directly. For example, 🌊 takes two selection units and four bytes. Use LF line breaks and ordered, nonempty ranges that do not overlap. Invalid offsets fail validation before the editor changes.

Two editors that share a `GlassFieldClipboard` transfer the selected styles and keep the receiving document’s alignment. Single-line fields and the system clipboard transfer plain text. Masked fields still block Copy and Cut.

### Tune the note layout

Call `.metrics(GlassTextEditorMetrics::desktop())` for 14 pt text, 17 pt rows, a 5 pt horizontal inset, no vertical padding and a 10 pt scrollbar. The default keeps 20 pt rows, 11 pt horizontal and 8 pt vertical padding, and a 3 pt scrollbar. Customize any of those five fields with a struct update.

For an open document, call `editor.set_metrics(Some(metrics), cx)` in the entity update. Pass `None` to restore the default. Painting, wrapping, caret travel, pointer hit testing and input method bounds all use the same resolved metrics. Changing them preserves the text, selection and undo history. A selection can move to another visual row after reflow.

### Change the surface during editing

`GlassTextEditor`, `GlassTextField` and `GlassSecureField` accept the same `border_shape` and `strength` builders. Use `set_strength(Some(value), cx)` to adjust the shared glass from 0 for Clear to 1 for Frosted. Pass `None` for the standard fill. Use `set_border_shape(shape, cx)` to change the outline and focus ring without recreating the field. The [Quill example](../crates/glassloom/examples/quill/scene.rs) applies one strength to the note and two search controls. Its Capsule option rounds the short inputs fully and gives the note a 24 pt radius.

Run `cargo run --locked -p glassloom --example quill` on Mac. Add `--features windows-glass` on Windows. On Linux use `cargo run --locked --manifest-path ports/linux/Cargo.toml --example quill`. [Compare recorded edits](research.md#editing-in-quill) across desktops.

## Open a searchable library window

Run `cargo run --locked -p glassloom --example library` in the macOS development workspace. Select a place, resize the window, then press Command-F and type “p”. Choose Next to select Pine. New Window opens a fresh list with Lake selected. Close it to return to Pine. The Linux and Windows examples use Ctrl-F.

A `GlassList` with one section uses its nonblank title as the accessible name on Mac, Windows and Linux. Choose a title that describes the whole list. After filtering, Tab announces “Places tree” and Down announces “Pine” in the [Linux Orca replay](research.md#orca-speech-in-the-place-library). Lists with multiple sections keep their individual headings.

On Mac, the list presents an AppKit outline. Use a stable ID for each folder, even when its position changes. AppKit can request a range of folders in the expanded tree through `AXRows`, including folders outside the viewport. Insertion and reordering preserve the identity of a retained folder. Expanding a folder uses the same host callback as clicking its disclosure arrow. When a branch closes, a hidden selection stays in the model and the outline takes focus until the selection belongs to the expanded tree again. Simply scrolling a selected row out of view leaves it in `AXSelectedRows`.

For a Linux speech replay, run `./scripts/compare-linux --library --orca x11` and repeat with `wayland`. Both record the reader’s speech requests, audio and focused controls at 1× and 2×. The Wayland fixture keeps one US keyboard attached to headless Sway while Orca uses the shared Xwayland display. Add `--settings-button` to activate the accessible Open Settings button instead of pressing Ctrl-comma. A missing key echo still fails the test, even when Settings passes. [Listen to the comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/keymap/README.md) or [review the controls](research.md#wayland-keyboard-mapping-and-echo).

To compare Linux display backends from a development checkout, run `cargo run --locked --manifest-path ports/linux/Cargo.toml --example library` and repeat with `-- --x11` when an X display is available. The flag selects GPUI’s X11 backend for the example only. Without the flag GPUI keeps its normal display selection.

Add `--delivery` to either Orca replay to compare the app and reader connections, then test Ctrl-W and Ctrl-F. Closing Settings should announce the Place Library window. Find should select and read the original query. [Compare key echo and restored focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-speech/delivery/README.md). On the tested Sway desktop, switching only the app to XWayland left the missing echo unchanged.

The [Linux port](../ports/linux/Cargo.lock) uses AccessKit 0.25.2 and its Unix adapter 0.24.2. The [AT-SPI replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/atspi/README.md) checks the enabled and sensitive flags separately from the click action for toolbar buttons, Route and the Layers menu. The `--delivery` replay also checks the structure of cache messages sent by the library. Applications keep their existing keyboard handling.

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

In [0.3 from source](#try-glassloom-03), moving focus to another control closes the menu on that same frame. A release over a command after focus changes cannot invoke it. Keyboard navigation also cancels an earlier mouse press, so releasing the button leaves the keyboard selection intact. [Replay a context menu](agent-inspection.md#inspect-a-context-menu) to check the command, focus and image together.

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

The [Mac example](../crates/glassloom/examples/library/settings.rs) lets AppKit draw the window background. Choose `gpui::WindowBackgroundAppearance::Transparent` on Mac and call `glassloom::use_system_window_background(window)` in the window factory after configuring appearance. Keep the root transparent if it returns true and paint a fallback otherwise. AppKit supplies the color, including desktop tint, after Metal renders. For glass directly over that background, call `glassloom::window_backdrop(window)` during render and paint the returned color behind the interactive row. This gives the glass a source to sample inside the drawable. Leave rows over images or other painted content alone. The [Settings replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/settings/README.md) checks both appearances, closing and returning to the requesting window. With Keyboard Navigation off, clicking a switch or segmented picker and dragging a slider lets the current Glassloom editor keep the insertion point. The replay types into the field immediately after releasing the slider.

Run `cargo run --locked -p glassloom --example library` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example library` on Linux. On Windows use `cargo run --locked -p glassloom --features windows-glass --example library`. Press Command–comma or Ctrl–comma, or choose Open Settings. Type a profile, switch off previews, choose Large and drag the strength slider. The library applies the strength to its navigation buttons. Close Settings with Command–W or Ctrl–W. Find resumes search, and New Window inherits the edited preferences. The example keeps these changes for the current app session. [Example and command bindings](../crates/glassloom/examples/library/settings.rs) · [Native comparison](research.md#the-settings-window)

On Windows, give each switch, segmented picker and slider a name in its constructor. Store the value in the host and update it in the control’s callback. A UI Automation client can toggle the switch, read the picker’s selected item and set the slider through the standard range pattern. For example, a slider with range `0.0..=1.0` and `.step(0.05)` accepts `0.75` and advances to `0.80` on Right. In a form without its own Tab binding, attach `.on_key_down(GlassButton::handle_tab)` to the common container. The picker is one Tab stop. Left and Right move focus between segments and Space commits the focused segment. [Settings comparison](research.md#assistive-editing-in-settings)

### Manage document and utility windows

Create each presenter once and keep it in application state. Clone it into commands and views. Calling `show(cx)` twice while the window opens creates one view. `is_open()` includes a pending opening and a minimized window. Use `handle()` when you need a constructed window. Closing the launcher leaves open editors intact.

Build the launcher with `drafts.launch_scene(launcher_options, build_desk)`. The factory receives the same group, the window and the app. Keep that group in your desk view. The [Writing Desk example](../crates/glassloom/examples/studio/scene.rs) uses a regular `GlassButton` for creation. Its `prepare` function checks whether creation is allowed and returns an optional document key. Returning `None` keeps the launcher available for a retry. Run the same check in the New command so a shortcut respects a disabled button.

```rust
// Set up the presenters once.
let tools = GlassWindow::utility(tool_options, build_tools);
let drafts = GlassDocumentGroup::new(draft_options, build_editor);
let desk = drafts.launch_scene(launcher_options, build_desk);
desk.show(cx);

// In the desk view's render method
let data = self.data.read(cx);
let records = self.data.clone();
let docs = self.docs.clone();
let new_draft = GlassButton::new("new", "New Draft", move |_, cx| {
    if let Some(key) = prepare(&records, cx) {
        docs.open(key, cx);
    }
})
.disabled(data.locked)
.track_focus(&self.focus)
.strength(data.strength);
let toggle = self.panel.visibility_toggle("tools", "Tools").strength(data.strength);
```

- Use `GlassWindow::new` for one ordinary window. On macOS, `GlassWindow::utility` floats above ordinary windows, hides when the app deactivates and can take keyboard focus. Other window managers decide stacking and activation. On Wayland, give related windows the same app ID and request activation while the initiating input surface is alive.
- Build `visibility_toggle` on each render. A minimized scene stays open (`is_open()`) and its button offers Show (`!is_shown()`). Showing it restores the same window and its edits. AppKit, Win32 and X11 report minimization independently of occlusion. On compositors without a minimization signal, including Wayland, the button follows the last requested state. Store settings such as glass strength outside a utility window so closing it and reopening it preserves the value.
- Use `drafts.open(key, cx)` to return to an existing editor. Both factories receive the key by reference. Keep saved contents in the model and undo history in the editor. Resolve file aliases and unsaved changes in the app before dismissing. Each close discards that editor’s view.
- Use `GlassAlertScene::new(title, message, confirm, respond)` for a standalone modeless confirmation. Its callback receives a `SheetAction` and the app on release. Return accepts a normal action. Set `.destructive(true)` to require an explicit choice. Pass the current `.strength(value)` before showing a new alert. For a parent-bound prompt, use `GlassSheet`.

Run the [Writing Desk example](../crates/glassloom/examples/studio/scene.rs) with `cargo run --locked -p glassloom --example studio` from the development checkout. Cut North from Draft 1, create a second draft, paste and save. Switch back to the first draft and undo. Change Glass strength in Tools and reopen the panel. The saved titles and strength last for this session. [Compare recorded windows](research.md#writing-desk-windows).

### Import and organize documents

The [Folio example](../crates/glassloom/examples/folio/scene.rs) uses a fresh sample folder on each launch. Select Plan, export it, then rename or move the file. Choose Browse… to open the host's chooser. The other actions use the app's own picker. Both paths use the same file operations.

```rust
let launch = documents.launch_scene(options, |group, window, cx| {
    cx.new(|cx| Library::new(group, window, cx))
});
launch.show(cx);

// In the launch window's render method
let view = GlassDocumentLaunchView::new("Recent", preview)
    .edit_control(GlassButton::edit("edit", editing, change_mode))
    .recent(open_last)
    .template(new_note)
    .strength(0.65);
```

Keep the scene and the recent-file model in app state. The view applies one glass strength to its recent, template and edit buttons. Pass the same setting to controls inside your preview. A `GlassRenameButton` entity selects the current name on entry. Handle `GlassRenameEvent::Submitted` by validating the new name and updating the model after a successful rename. Return and Escape both restore button focus. For app-local paste, disable an ordinary button when `board.has_text()` is false. Read `board.text()` again in its handler so a changed or empty clipboard cannot paste stale text. Render again when the clipboard changes.

```rust
let import = GlassFileImporter::new(["txt", "md"]).multiple(true).prompt(cx);
let export = GlassFileExporter::new(shelf, "Plan.txt")?.prompt(bytes, cx);
let relocate = GlassFileMover::new(source).prompt(cx);
```

Start one task from its corresponding action. Await it and distinguish `Ok(Some(value))`, `Ok(None)` for cancellation and `Err(error)`. With a custom picker call the synchronous `finish` on a worker. Pass selected paths to the importer, a destination path and bytes to the exporter, or a directory to the mover. Use `rename` for a single filename in the current folder.

- Import checks extensions after selection. It rejects the whole batch for a directory, a file symlink or an unsupported extension. Validate the contents in your app.
- Export stages the bytes beside the destination. It adds the suggested extension if missing and rejects a conflicting extension. An existing file stays intact even if the chooser offers to replace it.
- Move and rename require the same filesystem and a free destination name. Report failures and keep the old model intact.

[Compare file operations](research.md#file-operations-in-folio) across the recorded desktops.

## Search a collection

Try [Place search](../site/src/pages/showcase/search.astro) on the Web. The [browser controller](../ports/web/search.mjs) takes a native text input, an empty listbox with a unique ID and a synchronous matching function. Use the optional radio group to narrow results. Each selection calls the host once. The same editor stays mounted while the page resizes. Tab to the scope and use Left or Right if the browser reserves Control + Page Up and Page Down for switching tabs.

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

For a standalone search bar, mount the entity with `.child(self.search.clone())`. Give it the full toolbar width and let the suggestion panel overlap the results. The field is right-aligned. The toolbar occupies 52 pt plus 36 pt when scopes are visible. Use `cx.observe` to rerender your results from `.query()` and `.scope()`. Subscribe to `GlassSearchSubmit` for an explicit search action. The [working scene](../crates/glassloom/examples/search/scene.rs) shows both callbacks and uses `GlassContentUnavailableView::search(query)` when no rows match.

Use a descriptive prompt such as “Find places”. It names the field for accessibility clients on macOS, Windows and Linux. The scopes act as radio buttons. Clients can activate a scope or a completion while the same editor keeps the query.

Call `.set_scope(index, cx)` when another view changes the filter. It returns `true` for a new, valid index and leaves keyboard focus where it is. Passing the current scope or an out-of-range index preserves the selected suggestion.

To customize a row, add `.render_suggestion(|label, selected| …)` to the builder. Return a fresh, noninteractive element that fits the 24 pt row. Use `selected` to keep the text legible over the keyboard highlight. The provider’s original string supplies the accessible name and the submitted value. A press that outlives its suggestion will not activate the replacement.

Glassloom displays up to eight suggestions. Call `.refresh(cx)` when the underlying data changes. `.set_query(text, cx)` replaces the text and closes suggestions without submitting. Keep expensive lookups outside the render path.

- **Ctrl+Page Down** and **Ctrl+Page Up** cycle forward and backward through the scopes, wrap at either end and refresh suggestions for the current query.
- **Down** starts at the first suggestion. **Up** starts at the last. The selected row scrolls into view. Moving the pointer over a different row leaves the keyboard selection intact.
- **Return** submits the selected completion or the typed query if no completion is selected. A click or an accessibility action submits that specific row. Each activation emits one `GlassSearchSubmit`. The [SwiftUI comparison](research.md#search-and-completion) records an extra callback in the native fixture.

To put search next to commands, pass the same entity to [an adaptive toolbar](#adapt-a-toolbar-to-available-width). Both arrangements use GPUI’s input handler. Read `.selection_utf16()` for a half-open range in UTF-16 code units. For example, `2..6` selects `Lake` in `🌊Lake`. While an input method is composing text, the field leaves navigation keys to the input method and pauses suggestions. The [resize and accessibility study](research.md#search-composition-and-accessibility) covers AppKit, Wayland, X11 with Fcitx Pinyin and Linux speech. On Linux, use the prepared GPUI tree so the input method receives updated coordinates after the field scrolls or changes width. Full grapheme editing and clipboard comparisons remain open.

## Navigate between views

Run the [navigation example](../crates/glassloom/examples/navigation.rs) with `cargo run --locked -p glassloom --example navigation` on Mac, `cargo run --locked -p glassloom --features windows-glass --example navigation` on Windows, or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example navigation` on Linux. Open an album and a photo, choose Home, then Restore. Switch to Folders, select Favorites and hide the sidebar. Return to Library to find the same photo.

For the experimental Web port, try [Photo navigation](../site/src/pages/showcase/navigation.astro). The [JavaScript controllers](../ports/web/navigation.mjs) keep tabs, path and folder selection independent. The host can save each snapshot in browser history and restore it silently on Back, Forward or reload. See the [browser guide](../ports/web/README.md) for the markup and the [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/navigation.json) for keyboard and compact behavior.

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

The [two-tab example](../crates/glassloom/examples/navigation/scene.rs) keeps the selected tab, folder and path in the host. Pass the selected key to `GlassTabView::new`, update it in the callback and call `cx.notify()`. Add each page with `.tab(GlassTab::new(key, title, build))`. Use unique, stable keys. On macOS the flat tab bar exposes a [native accessibility group](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tabs/README.md#mac-accessibility) with named items, selected values and AXPress. Reordering preserves the identity of each key. On Windows, UI Automation clients can read the selected tab and use `SelectionItem.Select()` to switch pages. Selecting the current tab keeps the path and does not call the selection handler again. Only the selected builder runs. When activating a focused `GlassNavigationLink` removes it from the page, Glassloom moves focus through the remaining tab order. Give distinct controls stable IDs and keep Back mounted when it survives the page change. In a flat view a missing tab key leaves the body empty. Keep any state you need after switching tabs in the host or a retained entity.

### Tune the tab lens

In [0.3 from source](#try-glassloom-03), both desktop tab layouts use `GlassTabLens`. Drag across unequal labels to see the lens resize. Slide a finger past either end and the bar stretches toward it, then compresses on return. The page changes only on release over a tab. A gap or cancellation returns the lens to the host selection.

Leave the lens unset for automatic sizing. A mouse adds 3 points per edge and magnifies the label under the center up to 1.14×. The label returns to its normal size at the tab boundary. A steady touch adds up to 11 points on each side and 10 points above and below, with up to 1.17× magnification. On small tabs each side is limited to one sixth of the width and each vertical inset to one third of the height. Hit targets stay fixed.

Choose the response separately from the input device. `GlassTabMotion::Automatic` follows the device on each press. Set `.tab_motion(GlassTabMotion::Touch)` on `GlassTabView` to give a mouse or trackpad the elastic touch response. Choose `GlassTabMotion::Pointer` for closer tracking on every device. Both the flat row and the sectioned dock keep the original hit targets and cancellation rules. Reduce Motion takes precedence.

From a [desktop checkout](#try-glassloom-03), run `cargo run --locked -p glassloom --example atlas -- --touch-motion` on Mac. Hold Notes, slide across Weather, reverse over Route and release. Repeat with `--pointer-motion` to compare.

Use `.tab_lens(GlassTabLens { magnification: 1.10, ..Default::default() })` to set one size and timing for both input methods. Passing `GlassTabLens::default()` explicitly adds 21% to the width and 37% to the height with a 350 ms spring period. Set `duration` to `Duration::ZERO` for instant placement. The [Web equivalent](../ports/web/README.md#magnify-labels-under-a-moving-tab) uses two layers on one surface.

Call `.tab_elasticity(GlassTabElasticity { plate_travel: px(0.), ..Default::default() })` to keep the backing still while the lens moves. By default the bar can grow up to 3 logical pixels taller on press or wider on pull. The lens can travel another 2.75 logical pixels past an end tab’s center. Set `edge_travel` to zero to disable the pull while keeping the press.

`GlassTabElasticity::follow_duration` controls the touch trail (215 ms) and `duration` controls resizing and rebound (300 ms). The lens period caps both. For sparse moves the trail can span up to 12 pt or 15% of the lens width, whichever is smaller. At speed that limit grows to 44 pt or 60% of the width, whichever is smaller. Mouse tracking stays direct.

On touch, the lens widens in either direction. Its velocity retains the direction of travel through a reversal. `GlassTabElasticity::sweep` sets the maximum fractional width change (default 0.10, range 0–0.25). Zero keeps only the small shoulder movement. Use `..Default::default()` in existing struct literals or supply `sweep` explicitly.

Lift during a flick and the rim stays raised while the backing settles. At an end tab the remaining motion can briefly widen the rim. With automatic sizing the sides can settle while the top and bottom stay raised. The raised rim can also shift toward the physical end of the bar within its extra padding. Setting `edge_travel` to zero disables that shift.

When you sweep quickly across unequal labels, the automatically sized rim takes longer to fit the next slot. Repeated updates at the same target width leave that transition running. Pause before lifting and the rim settles like a held selection as the stored speed decays. Shorter slots give the raised rim a longer descent. The backing still returns on its own schedule. A second touch catches both axes at their current depth. A layout change discards the old pulse.

At a moving release the rim can continue toward an end even after the sides start to close. This [outward motion](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/return/README.md) peaks halfway through the lens period, travels at most 1.75 pt and respects a smaller `edge_travel` setting. The hit targets stay fixed. Automatic sizing also reduces vertical compression when there is room for the glass to widen.

### Size split views

Give the view a bounded parent. Set `GlassNavigationSplitView::new(sidebar, detail).sidebar_width(px(176.))` to reserve a column. Pass `.detail_only(true)` to remove it and let the detail fill the view. See the [SwiftUI comparison](research.md#navigation-and-restoration) for the two-column baseline.

The [Waypoints example](../crates/glassloom/examples/waypoints.rs) adds a middle pane with `.content(pages)` and gives the dividers stable identities with `.resizable("journals", on_resize)`. Run `cargo run --locked -p glassloom --example waypoints` or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example waypoints` on Linux. Narrow the window and use 1, 2 and 3 to switch destinations. Press R to mirror the layout and 0 to reset both widths.

To keep pane sizes between launches, set `GLASSLOOM_WAYPOINTS_DIR` to an existing private directory and run the example twice. Resize a column, quit and reopen. The [example’s preferences](../crates/glassloom/examples/waypoints/layout.rs) write only a format version and two logical widths to `waypoints-layout.json`. Press 0 to save the defaults. Without a directory, edits last for the session. Use one writer per directory. A malformed or unknown layout at startup leaves the file untouched and the controls usable.

- Supply the current parent width and a `GlassNavigationColumn` to `.adaptive(width, preferred)`. Without this call the view keeps its requested columns. The default minimum widths are 144, 180 and 240 points. Change them with `.minimum_widths(sidebar, content, detail)`.
- Keep the preferred destination with your selection. With room for two columns the view shows content and detail. Requesting the sidebar shows sidebar and content so the user can go back. Below the pair's minimum only the preferred destination remains. Read `.visible_columns()` for the logical order when building navigation actions.
- `GlassNavigationVisibility::DoubleColumn` hides the sidebar of a three-column view. `DetailOnly` always shows the detail. Mirroring with `.layout_direction(...)` changes the physical order and arrow keys.
- The resize callback receives the column, width, window and app. Save each width in your view and pass it to `.sidebar_width(...)` or `.content_width(...)` on every render. The host can replace either preference while the view stays mounted. Widths include the one-point rule. The splitter exposes the pane alone to accessibility clients. Use `.resize_labels(...)` to name both dividers. Linux exposes the live numeric range during a drag and announces the pane size when a change commits. Use a distinct label for each pane so the user can identify a change made without moving focus.
- Pass `.resize_revision(reset_number)` to the navigation view and increment the number when restoring or resetting a layout. Both dividers discard any pending drag, even when the saved widths equal the current preferences. Keep the number stable during ordinary renders and resize callbacks.
- To return focus to the selected page, keep a stable focus handle on its button and register it with `.focus_target(GlassNavigationColumn::Content, &selected_page)`. Register the corresponding control in each destination. Fixed columns need `.focus_scope("journals")`. Resizable columns already have a scope.
- If a layout change removes the focused control, the view tries the preferred visible column or, if hidden, the last visible column. When the target is absent or outside the tab order, normal traversal takes over. A surviving control keeps focus. The view also respects focus moved by the host.

## Add a status item

Keep one `GlassMenuBarExtra` on the view. Mount its trigger in the toolbar and add its overlay last in the full-size root. By default both the desktop entry and the trigger open at this anchor in the owning window.

```rust
use glassloom::{
    GlassCommand, GlassCommandGroup, GlassCommandMenu, GlassMenuBarExtra,
    gpui::{self, App, px, size},
};

gpui::actions!(capture, [TakePhoto, ScanDocument, AddSketch]);

fn capture(cx: &mut App) -> GlassMenuBarExtra {
    let devices = GlassCommandGroup::new("devices")
        .item(GlassCommand::new("Take Photo", TakePhoto))
        .item(GlassCommand::new("Scan Document", ScanDocument))
        .item(GlassCommand::new("Add Sketch", AddSketch));
    let menu = GlassCommandMenu::new("Capture").group(devices);
    GlassMenuBarExtra::new("Capture", menu, size(px(288.), px(162.)), cx)
        .strength(0.68)
        .content_backing(0.72)
}
```

Call `extra.install(w, cx)` once, await the task and store the returned `GlassStatusItem` on the view. Dropping it removes the registration. Keep `extra.trigger("status")` available if the desktop lacks a status area. In the window activation observer, call `extra.dismiss(w, cx)` only when `!w.is_window_active() && extra.is_presented_in(w, cx)`. This keeps an owner losing focus from closing a newly opened detached panel.

Register handlers for these app-defined actions on the active view only when the source supports them. The menu checks availability before moving focus. A scanner can offer just Scan Document. With no handlers all three commands are disabled. Your application manages device discovery, permissions, cancellation and the imported data. The example uses local sample images.

In Rust, call `extra.invalidate_commands(cx)` before replacing the provider or changing its capabilities. Update the owning view and call `cx.notify()`. This cancels an outstanding press even if the same device returns between frames. An open menu stays open. In-window commands are disabled until the next owner paint installs its handlers. Keep those handlers on the owning view so they remain available when the menu takes focus. A custom panel keeps its own input state.

Switch to `extra.set_style(GlassMenuBarStyle::Panel, w, cx)` for a custom view. Build it in `extra.overlay("capture-layer", || self.panel(cx))` and track `extra.panel_focus()` on its first enabled control. Adjust `.strength()` for the trigger and presentation together. Use `.content_backing()` to improve panel contrast over artwork.

For a [Mac status menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-mac/motion/README.md), a user can hold the system item, drag into a command and release it. A lift on the opener leaves the menu open. The detached menu appears immediately. Custom panels and in-window point menus keep their own transitions.

On Web, call `extra.invalidateCommands()` when a device disconnects, reconnects or changes identity, even between two renders. This closes an open command menu and cancels pending activation without closing a custom panel. Pass `false` to keep focus elsewhere. See the [Web status example](../ports/web/README.md) and [input replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/motion/README.md).

On macOS, use `extra.install_with_panel(w, cx, Self::panel)` in place of `install` to open a [detached menu or panel below the status item](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-mac/README.md) while another app stays active. Pass the same builder to both presentations. Notify the owner when its data changes to refresh the detached panel. Toolbar clicks and shortcuts still use the owning window. Call `cx.notify()` on the owning view when command availability changes. The open menu refreshes after the owner paints. A disabled selection clears, and a held press stays cancelled even if the command becomes available again before release. Dispatch rechecks the original owner, focus and availability. If you dismiss on window deactivation, guard the call with `extra.is_presented_in(w, cx)` so a toolbar losing focus leaves its detached status window open.

```rust
#[cfg(target_os = "macos")]
let registration = extra.install_with_panel(w, cx, Self::panel);
#[cfg(not(target_os = "macos"))]
let registration = extra.install(w, cx);
```

On Web, an embedded editor on another origin receives Escape inside its own document. If you control the outer page, app and editor, connect them with the [optional frame example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/bridge/README.md). Register each exact origin, let the editor consume its own shortcuts first and make its caption inert while hidden. Keep a visible close control for independent frames and for input before the connection opens.

Use `GlassToolbar::default_item` to add a Sidebar, Inspector or Customize action from `GlassDefaultToolbarItem`. Move it with `.place_default(Sidebar, GlassToolbarPlacement::Trailing)`, hide it with `.remove_default(Sidebar)` or provide your own element with `.replace_default(Sidebar, button)`. Keep the layout and action handlers on the host. These roles belong to the Glassloom toolbar.

Try the [Lightbox example](../crates/glassloom/examples/lightbox/scene.rs) or [compare desktop controls](research.md#desktop-controls-in-lightbox).

## Share a postcard

Keep a `GlassShareLink` on the view for each opener. Create it once with `GlassShareLink::new(cx)`. Supply the current item to its button during render. Place the overlay last in the same bounded root so it can cover the content and restore focus on dismissal.

```rust
use glassloom::{
    GlassImage, GlassShareItem, GlassShareLink, GlassSharePreview,
    gpui::{div, prelude::*},
};

fn postcard(link: &GlassShareLink, image: GlassImage, icon: GlassImage) -> impl IntoElement + use<> {
    let preview = GlassSharePreview::new("Evening on the bay")
        .image(image)
        .icon(icon);
    let item = GlassShareItem::url("https://example.org/trails?bay=west")
        .unwrap()
        .preview(preview);

    div().relative().size_full()
        .child(link.button("post", "Share", item).prominent(true))
        .child(link.overlay("review"))
}
```

Use `GlassShareItem::text` for a nonblank selection or `GlassShareItem::url` for an HTTP or HTTPS link without credentials. Both return `None` for invalid input. Review and copy use the same canonical URL. Text keeps its original whitespace on the clipboard. The compact row condenses whitespace and truncates long values. Show the full content in the host when users need to inspect it before sharing.

The 64 pt preview prefers a fitted icon, then a cropped image, then a text or URL marker. The order of the builder calls does not change that choice. Neither bitmap travels with the item. Use `item.review()` for an inline copy of the row. The sheet follows the shared glass profile and supports `.strength()`, `.material()` and `.opaque()`.

Opening the sheet captures the item, destination and completion handler together. An active review or pending handoff blocks another presentation on the same link. Use `.on_finish()` to handle `Cancelled`, `Copied`, `HandedOff`, `Unavailable` or `Failed`. Escape, Cancel and a click outside the sheet dismiss the review. Use `.destination(label, callback)` to supply an app chooser returning a GPUI task.

The fixed-height review slides up from the bottom. Escape, Cancel and backdrop dismissal reverse the current movement. The review stays active until focus returns. Calling `dismiss()` directly, copying or handing off to a service closes it immediately. The [window replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/postcard-preview/motion/README.md) shows an interrupted opening. Reduce Motion skips the travel.

On macOS the [system picker](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-mac/README.md) attaches to the visible Share button when the review closes. A request without a mounted opener uses the window center. Selecting a service reports `HandedOff` even if the user later discards the draft. Escape reports `Cancelled`.

[Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-windows/README.md) waits for the system share to complete or be cancelled. The tested Windows 11 ARM64 flyout stayed open on both injected and virtual keyboard Escape. Use its Close button to cancel. A [local receiver](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-windows/README.md#local-delivery-and-return-to-share) got both the original text and the typed WebLink for a URL. Wait for completion or cancellation before restoring focus. Copy link inside the flyout leaves it open. Closing it after copying still reports `Cancelled` for the share. Use the review's own Copy action for an explicit `Copied` result. If Windows lacks the completion or cancellation interface, `HandedOff` only confirms that the shell requested the data. A missing data request after 30 seconds or a missing terminal event after five minutes reports `Failed`. A link that Windows would rewrite is offered as the original reviewed text.

Linux asks the OpenURI portal to choose a handler for a recipient-free email draft. On X11 the chooser belongs to the window that requested it. Wayland requests currently omit the parent. [Ubuntu tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-linux/README.md) cover local drafts, cancellation and portal refusal. Installed handlers and portal support vary. A handoff can still be cancelled in the receiving app. Never use it as a delivery receipt.

Try the [Postcard example](../crates/glassloom/examples/postcard/scene.rs) or [compare the recorded reviews](research.md#sharing-in-postcard).

## Swipe rows and present details

A sheet slides in at the selected height. [Grab its handle](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dispatch-replay/motion/README.md) during entry or while changing heights to take over where the handle is drawn. A stationary release resumes the selected stop. Drag and release to select the nearest stop. Press Escape once to cancel a drag and again to close. Reduce Motion skips the automatic travel. Calling `dismiss()` closes immediately.

Give each item a stable ID and a retained focus handle. Put passive content in a bounded row. Keep the model and the presentation in the host, so a change in row order or glass strength preserves the open sheet.

```rust
use glassloom::{
    GlassPresentation, GlassPresentationDetent::Height, GlassSwipeAction, GlassSwipeActions,
    gpui::{App, FocusHandle, Window, div, prelude::*, px, rgb},
};

fn details() -> GlassPresentation {
    GlassPresentation::sheet("Trip details", [176., 350., 456.].map(|h| Height(px(h))))
}

fn message(
    id: usize,
    title: &'static str,
    focus: &FocusHandle,
    sheet: &GlassPresentation,
    strength: f32,
    archive: impl Fn(&mut Window, &mut App) + 'static,
) -> GlassSwipeActions {
    let opener = focus.clone();
    let details = sheet.clone();
    GlassSwipeActions::new(("message", id), title, div().child(title))
        .track_focus(focus)
        .strength(strength)
        .on_activate(move |w, cx| details.present(&opener, w, cx))
        .trailing(GlassSwipeAction::new("Archive", archive).tint(rgb(0xb13d40)))
}
```

Left and Right reveal the physical edges. Set `layout_direction` to swap the leading and trailing actions. Tab visits visible buttons. Return activates the closed row or the first revealed action. Escape closes the actions. Choose dark tints for the white labels. To opt into firing the first action on release, add `.allows_full_swipe(true)` to that action. If it removes the row, move focus to a surviving row or a fallback control in the callback.

Render the overlay last in a bounded, relative container. Use the same strength for the row and the sheet. The sheet reserves space for its grip and supplies a foreground color for the resolved glass. Adjust `content_backing` between 0 and 1 to control how much of the background shows through. A sheet defaults to 0.85. A plain `GlassSurface` defaults to 0.

```rust
let details = sheet.clone().strength(strength).overlay("details", |layout| {
    div()
        .w(layout.content.width)
        .h(layout.content.height)
        .text_color(layout.foreground)
        .child("Trip details")
});
div().relative().size_full().child(inbox).child(details)
```

Use `Height` for points, `Fraction` for a share of the host, or `Medium` and `Large` for half and full height. The sheet resolves stops again on resize. Put scrollable content inside the supplied content area. At the scroll boundary the sheet can take the next wheel event. Use `select` to change the stop from code and `on_change` to observe committed changes.

Dragging the handle previews the height. With the handle focused, Home selects the lowest stop and End selects the highest. During a drag, either key ends the preview and commits that stop. Releasing it commits the selected stop. Escape while dragging cancels the preview and keeps the sheet open. A programmatic selection supersedes the drag. If the host presents the sheet again, the new handle needs a fresh press. See the [sheet and refresh checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/pending-selection/README.md#sheet-handles-and-pull-to-refresh).

A `GlassPresentation::full_screen_cover("Trip reader")` fills its host and leaves the desktop window mode alone. Render it after the sheet. Pass the opening button’s focus handle to `present` and call `dismiss` on the cover to restore that button. With `.interactive_dismissal(false)`, supply an explicit way to close the presentation.

See the [Dispatch example](../crates/glassloom/examples/dispatch/scene.rs) for a working inbox with a scrollable itinerary and nested reader. [Compare recorded actions](research.md#swipe-actions-and-sheets-in-dispatch).

## Group tabs and arrange panes

Try [Atlas in a browser](../site/src/pages/showcase/atlas.astro). The [Web dock](../ports/web/navigation.mjs) keeps the selected key while a section is hidden. Switching the accessory between expanded and inline preserves its button and focus. The [pane controller](../ports/web/panes.mjs) uses both minimum sizes, the gap and the available aspect ratio to choose columns, rows or an overlay. Resize or mirror the chart without rebuilding the journal.

Use a section or bottom accessory to give a tab view a shared glass bar. Keep the selected key and any long-lived entities in the host. In the [Atlas example](../crates/glassloom/examples/atlas/scene.rs), Notes keeps its selection and undo history even while Route fills the content area.

```rust
use glassloom::{
    GlassTab, GlassTabAccessoryPlacement, GlassTabBarMetrics, GlassTabSection, GlassTabView,
    gpui::{App, Window, div, prelude::*, px},
};

fn destinations(
    selected: usize,
    select: impl Fn(usize, &mut Window, &mut App) + 'static,
    compact: bool,
    saved_order: &[usize],
    strength: f32,
) -> GlassTabView<usize> {
    let journal = GlassTabSection::new("Logbook")
        .tab(GlassTab::new(1, "Notes", || div().child("North pier")))
        .tab(GlassTab::new(2, "Route", || div().child("Coastal walk")))
        .order(saved_order);
    GlassTabView::new("walk", selected, select)
        .section(journal)
        .section(GlassTabSection::new("Forecast")
            .tab(GlassTab::new(3, "Tides", || div().child("High water"))))
        .bar_metrics(GlassTabBarMetrics {
            tab_height: px(36.),
            ..Default::default()
        })
        .strength(strength)
        .minimized(compact)
        .bottom_accessory(|placement| {
            div().child(match placement {
                GlassTabAccessoryPlacement::Expanded => "Next stop · Blue cove",
                GlassTabAccessoryPlacement::Inline => "2/3",
            })
        })
}
```

Update the selected key and notify the host in `select`. The bar is one keyboard stop. Left and Right wrap through visible tabs across sections. Home and End jump to the ends. Use `.visible(false)` on a tab or section to hide it. With a bottom bar, `.visible_selection()` falls back to the first visible key without changing the host's selection. Showing the hidden section restores its key unless the user chose another one. Saved order ignores unknown keys and appends new destinations in declaration order.

When the bar has keyboard focus, Escape cancels a held tab preview. Moving focus away or pressing a navigation key also cancels the preview, even when Home keeps the first tab selected. The late mouse or touch release cannot move focus back or trigger a second selection. If the bar has no active gesture, Escape remains available to the host. The [paired tab replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tab-focus/README.md) show what to check before and after the next paint.

### Measure the bar

Call `.bar_layout()` before placing the view to read the bar height, bottom content inset, header height and accessory placement. The tab view already reserves the inset for its own body. Use the value to align a separate overlay or neighboring view. The query leaves the destination and accessory builders untouched.

With default metrics, section labels and an accessory, the expanded bar measures 106 pt and the inline bar 44 pt. Both reserve another 8 pt above the glass. The host sets `.minimized(true)` when it wants the compact layout. The last visible tab disappearing moves the accessory to its own row. An empty bar without an accessory reserves zero space. Use `GlassTabBarMetrics` to tune padding, gaps, row heights and the three corner radii. The panel resolves one `GlassSurface` and its foreground for all groups. Pass the same strength to any adjacent glass.

### Adapt the content area

```rust
use glassloom::{GlassArrangementView, gpui::{IntoElement, px, size}};

fn route(map: impl IntoElement, detail: impl IntoElement, rtl: bool) -> GlassArrangementView {
    GlassArrangementView::new(map, detail)
        .minimum_sizes(size(px(300.), px(158.)), size(px(160.), px(92.)))
        .secondary_fraction(0.32)
        .gap(px(12.))
        .right_to_left(rtl)
}
```

Give the arrangement a bounded parent. At 472 × 282 pt both splits fit, so the wider axis wins. At 471 × 282 pt the panes stack. Below both minimums the detail overlays the trailing or bottom edge. Use `.overlay(true)` to force this behavior. Right-to-left placement mirrors horizontal frames. The secondary view intercepts pointer events within its bounds. Inspect `.frames(available)` for the same local bounds and placement the renderer will use.

Use `.axis(glassloom::gpui::Axis::Horizontal)` to keep the detail beside the primary pane, or `.axis(glassloom::gpui::Axis::Vertical)` to place it below. If the panes cannot fit in that direction, the detail overlays the primary along the same axis. Pass the host’s compact size class to `.compact(is_compact)` to give the primary the entire area. While compact, the detail has no hit targets or accessibility nodes. Keep its persistent state in the host so reopening it can restore the user’s work.

Run `cargo run --locked -p glassloom --example atlas` on Mac. Add `--features windows-glass` on Windows. On Linux run `cargo run --locked --manifest-path ports/linux/Cargo.toml --example atlas`. [Compare recorded layouts](research.md#adaptive-tabs-in-atlas) and follow the note through two edits and a change of pane size.

## Build a settings form

Use `GlassForm::columns()` when several rows should share a label column. By default the form measures the widest label each time you render. A standalone `GlassLabeledContent` centers the pair in its frame. Pass a switch or another GPUI element as the value and keep its state in the host.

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
        .row(GlassSwitch::new("sounds", "Play sounds", sounds, changed).labeled());

    div().w(px(360.)).text_size(px(13.)).line_height(px(16.))
        .child(GlassGroupBox::new("Notifications")
            .child(div().w_full().p(px(12.)).child(rows)))
}
```

Column rows align along the bottom by default. Use `.centered()` for a tall control. If a label has a subtitle, use `.first_baseline(label, value)` on the pair to keep the field aligned with the first line. Both arguments measure the distance from the top of that element to its first text baseline. For example, `.first_baseline(px(13.), px(17.))` moves the label down 4 pt.

For an editable row, import `glassloom::gpui::Focusable` and pass the enabled field’s focus handle to `.focus_value(&handle)`. Pressing the label or its caption focuses the field without adding a Tab stop. A child can prevent the default press to handle its own interaction.

```rust
use glassloom::{GlassLabeledContent, GlassText, GlassTextField};
use glassloom::gpui::{App, Entity, Focusable};

fn destination(field: Entity<GlassTextField>, cx: &App) -> GlassLabeledContent {
    let handle = field.focus_handle(cx);
    GlassLabeledContent::new(GlassText::new("destination", "Destination"), field)
        .focus_value(&handle)
}
```

When you know the column width, `GlassForm::columns().label_width(px(120.))` lets labels wrap and skips the measurement pass. Reserve another 8 pt for the gap plus the width of the widest control. Switch to `GlassForm::stacked()` when a narrow pane or large text leaves too little room. Stacked rows place each label above its value and ignore baseline guides. Call `.mirrored()` on the form, each box and standalone pairs for right-to-left layout.

A `GlassGroupBox` adds a heading and subtle fill that deepens when nested. Use `GlassGroupBox::untitled()` to omit the heading and its spacing. To share modifiers without adding a layout container, pass `GlassGroup::new().child(a).child(b).each(|item| div().px(px(4.)).child(item))` to the parent’s `.children(...)`. The parent still controls spacing between those siblings.

Run the [Notifications example](../crates/glassloom/examples/forms.rs) with `cargo run --locked -p glassloom --example forms` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example forms` on Linux. On Windows run `cargo run --locked -p glassloom --features windows-glass --example forms`. Click Play sounds, or Tab to the switch and press Space. Press C to inspect the [layout probes](../crates/glassloom/examples/forms/scene.rs) and [SwiftUI measurements](research.md#settings-forms).

For a resizable [trip editor](../crates/glassloom/examples/forms/trip.rs), append `-- --trip --de` to the same Cargo command. Click a German label to focus its field and resize the pane. Replace `--de` with `--ar` for mirrored Arabic labels. Add `--large` to try 200% label text with standard-size editors.

### Group controls into sections

Use `GlassForm::grouped()` for a settings pane that can change width. Each section has a heading, a rounded body with dividers and an optional note. The controls stay mounted as the layout changes. Calling `.labeled()` on a switch, stepper, segmented picker or slider uses the same string for its visible label and accessible name.

```rust
use glassloom::{
    GlassForm, GlassFormSection, GlassLabeledContent, GlassMaterialSurface,
    GlassMaterialThickness, GlassScrollReader, GlassSlider, GlassSwitch,
};
use glassloom::gpui::{prelude::*, px, size};

fn preferences(
    previews: GlassSwitch,
    volume: GlassSlider,
    reader: &GlassScrollReader,
) -> impl IntoElement {
    GlassForm::grouped()
        .material(GlassMaterialSurface::new(GlassMaterialThickness::Thin, px(11.)))
        .section(GlassFormSection::new("Notifications")
            .inline(previews.labeled())
            .row(GlassLabeledContent::text("Delivery", "Immediately"))
            .footer("Hidden previews still show the sender."))
        .section(GlassFormSection::new("Sound")
            .stacked(volume.labeled()))
        .scrollable("preferences", reader, size(px(500.), px(192.)))
}
```

Choose the row according to how the control should fit.

| Method | When the section gets narrow |
| --- | --- |
| `.inline(row)` | Reserve the control's width and wrap the label beside it. Works well for switches and steppers. |
| `.row(row)` or `.rows(rows)` | Move the value below its label when they no longer fit side by side. Use for a picker or a read-only value. |
| `.stacked(row)` | Always place the value below the label and give it the full content width. Use for a slider or text field. |

Allow 20 pt on each side of the form and another 10 pt inside each section. A fixed-size control still needs to fit within that content width. Keep the control values and stable IDs in your view. Call `.mirrored()` on the form to reverse the row positions while preserving the focus order. Omit `.material(...)` for a plain tinted section. The standard material uses the shared appearance profile and honors Reduce Transparency.

For a short pane, store one `GlassScrollReader::new()` per form in your view. Pass it to `.scrollable()` with the available width and height in logical pixels. Reuse the reader and ID when resizing. If the pane sometimes fits all its rows, keep the same scrolling container at both sizes. Removing and recreating the container can replace accessible controls while they have focus. Omit this last call when the parent already handles scrolling.

The form keeps every row mounted. When focus moves, the pane scrolls just enough to show the label, control and focus ring. If the label takes too much space, the control gets priority. When a stacked value is taller than the viewport, the form follows the focused Glassloom editor inside it. [Try the two-editor example](../crates/glassloom/examples/form_focus.rs) on Mac. Custom controls use the bounds of the whole value. Changing the text size or width can move the focused row and bring it into view again. You can still scroll away with the wheel. Page Up and Page Down scroll a pane when the focused control leaves them unused. A focused slider uses those keys to change its value. For large collections of equal-height cells, use `GlassScrollView::items` for virtualization and index jumps.

On Mac, enable Keyboard Navigation in System Settings to include the form controls when tabbing. Tab visits the sound picker once. The arrow keys move focus between options. Space selects the focused option. Use the selection callback to persist that choice.

Run the [Preferences example](../crates/glassloom/examples/preferences/scene.rs) with `cargo run --locked -p glassloom --example preferences` on Mac. Add `--features windows-glass` on Windows. On Linux use `cargo run --locked --manifest-path ports/linux/Cargo.toml --example preferences`. Press **N** to change width, **R** to mirror, **L** for larger labels, **M** to change the material and **G** for layout markers. Keys **1** through **4** focus the four controls. Press **S** for a scrolling pane, then **4** to reach the slider. Use **H** to change the height and **1** to return to the switch. [Compare grouped settings](research.md#grouped-settings) across desktops.

## Lay out a glass panel

For the Web port, try [Glass layout](../site/src/pages/showcase/layout.astro). Load [layout.css](../ports/web/layout.css) from the same versioned folder as the browser modules. Use `.gl-row` and `.gl-column` for stacks, `.gl-spacer` for flexible space, `.gl-divider` for a separator and `.gl-layers` for overlapping controls. The [surface host](../ports/web/surface.mjs) exports `shapeLayer` to read a control’s CSS radius and apply it to the shared shader. [Browser measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/layout.json) cover the wide and narrow layouts, clipped hits and shape boundaries.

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

Reproduce the [stack comparison](research.md#stack-spacing-and-layer-order) with `./scripts/compare-stacks` on a 2× Mac using standard contrast and transparency. Run `./scripts/compare-linux --stacks` on Linux or in Docker and repeat with `GLASS_APPEARANCE=dark`. The Linux grader reads the archived SwiftUI reference. Check the saved Mac and Linux results together with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

## Resize two panes

In the [Web workspace](../site/src/pages/showcase/splits.astro), an outer split sets the width of the view list. An inner split controls the preview height. Use [mountSplitPanes](../ports/web/panes.mjs) on a bounded box with two children. Save the preferred size after a user change so a temporary clamp in a narrow parent cannot replace it. The inspector uses the same pointer capture and keyboard behavior. During a touch drag, an arrow key discards the provisional width and steps from the saved one. Lifting the finger afterwards has no effect.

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

Use `.controlled_size(size)` when the host owns the leading pane size. In `.on_resize(...)`, save each accepted size and request a render. Pass that size back on each render. Use `.controlled_size(None)` to return to equal sharing while mounted. A host can keep an `Option<Pixels>` per axis and pass it straight through. A changed host preference cancels a drag on that divider without sending a callback, even if the user releases the pointer later. A smaller window can temporarily constrain the pane without overwriting its preferred size. Both size methods exclude the one-point divider. To interrupt a drag even when the host restores the same size, change `.resize_revision(reset_number)` on that split.

Pass `.layout_direction(GlassLayoutDirection::RightToLeft)` to place the leading pane on the right. Its saved width moves with it. A physical Left arrow moves the rule left, so the right pane grows. An accessibility increment always grows the leading pane. A vertical split keeps the preview above the notes in either direction. Press **R** in the [nested example](../crates/glassloom/examples/splits.rs) to try it. **E** returns both axes to equal shares. **0** sets the library to 170 pt and lets the other two panes share the height.

The nested example and the [inspector host](../crates/glassloom/examples/scroll_bars.rs) use session sizes by default. To try a relaunch, point `GLASSLOOM_PANES_DIR` at an existing private directory and run the same example twice. The [example storage code](../crates/glassloom/examples/support/pane_file.rs) writes `splits-layout.json` and `inspector-layout.json` separately. Each file holds a format version and logical dimensions. A null dimension means equal shares. The examples leave malformed or newer files alone and use session sizes. Use one writer per file. The background writer checks for intervening edits before replacement but takes no lock.

During a drag the view previews the new size. The `.on_resize` callback fires once on release if the displayed size changed. Escape, focus loss, contact cancellation or a change to the axis, layout direction or limits discards the preview. Keyboard and accessibility changes commit immediately.

**On 0.3 development builds**, a new left press [cancels an unfinished mouse drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/lost-release/README.md) before the next target handles the press. This also protects table rows from committing on an unrelated release. Moving or resizing the split view on either axis also cancels the drag. For example, mirroring a sidebar can move a nested horizontal divider sideways while its height stays the same. Releasing the pointer keeps the previous preference, including equal sharing. In 0.2, only changes along the resize axis cancel the drag.

The development build restores the saved size on the frame when focus moves away. A release before that frame also leaves the preference unchanged. A finger tap can focus the rule. Small movements that the recognizer treats as a tap neither resize the pane nor end a physical mouse drag. Run `python3 scripts/inspect-macos.py suite native/split --capture frames` and compare the [recorded divider positions and callbacks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/split-focus/README.md) with your own.

On a Mac with Xcode, Rust and Python 3, run `./scripts/compare-split-access` from a graphical session with Accessibility permission. Keep the windows in front. A separate client operates the [nested dividers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/macos/accessibility/splits.json) and [resizable inspector](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/macos/accessibility/scroll_bars.json) through the system Accessibility API. It checks focus, range limits, grip positions and notifications. Run `./scripts/compare-split-access --check-recorded` on any desktop to check the saved observations.

On macOS, Windows and the Linux preview, the divider has a 44 × 44 pt touch target at the center of the 1 pt rule. The 7 pt mouse target stays narrow. Drag along the resize axis to adjust the split. Swipe parallel to the rule to scroll the enclosing view. A second contact cancels the drag.

On macOS, the divider exposes the size of the leading pane and its limits through `AXSplitter`. Its orientation describes the rule. A vertical rule between columns adjusts width. Accessible increment and decrement change the size by 8 pt. Setting a value outside the range selects the nearest limit.

Drag the divider or use the arrow keys along its axis in 8 pt steps. Home and End go to the limits. Attach `GlassButton::handle_tab` to the enclosing focus scope for Tab traversal. Run `cargo run --locked -p glassloom --example splits`. The [comparison](research.md#resizable-split-views) covers pointer input on Mac and Linux and extra keyboard and accessibility checks on Linux. The [AppKit study](#handle-direct-touches-in-appkit) checks both divider frames, values and actions.

## Adapt to available space

Try [Adaptive layout](../site/src/pages/showcase/adaptive.astro) in the browser. The [Web layout module](../ports/web/adaptive.mjs) measures each alternative inside a wrapper. It keeps rejected alternatives inert and transfers focus between controls with the same `data-fit-focus` value. Use `readGeometry(element)` for a snapshot or `mountGeometryReader` to follow size and scroll changes. The glass renderer uses the same measurements for its layers.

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

For a layout with known dimensions, `.fixed(size(px(348.), px(24.)), move || build_row())` tests the size before calling its builder. Construct the row **inside** the closure to skip that work when it loses. Use `.size_full()` on its root to fill the fixed frame. You can mix these alternatives with `.child(...)` for content that must be measured, such as translated text.

Keep editable fields in the parent and clone their entity handles into each layout. In the [two-field example](../crates/glassloom/examples/adaptive/editors.rs), type in the first field to stack both fields, press Tab, then type in the second to restore the row. Run it with `cargo run --locked -p glassloom --example adaptive -- --focus-study`. Press F2 to switch the control presentation while editing.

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

### Animate a mesh behind a control

The [Daybreak example](../crates/glassloom/examples/daybreak/scene.rs) combines a sky, a moving sun and an image with a transparent background. A `GlassSurface` sits above the scenery. Its phase label and the glass buttons read the same strength. Use Clear and Frost to compare both ends of the range.

```rust
use glassloom::{GlassColor, GlassMeshGradient, gpui::point};

let sky = GlassMeshGradient::new(2, 2, [
    (point(0., 0.), GlassColor::rgb(0x192955)),
    (point(1., 0.), GlassColor::rgb(0x3979a3)),
    (point(0., 1.), GlassColor::rgb(0xff907a)),
    (point(1., 1.), GlassColor::rgb(0xffda8c)),
]).expect("convex mesh").max_raster_edge(256);
```

Supply points in row order. Keep the outer edges on the unit square. With three or more rows and columns you can move the interior points. The constructor rejects folded cells. The optional raster limit trades detail for less CPU work while moving. A repeated border keeps magnified pixels from picking up another image in the GPU atlas.

### Play and interrupt a timeline

Keep one clock in view state. Start it in an action with `clock.play(Instant::now())` and notify the view. Call `clock.tick(reduce, window, cx)` once per render. Sample every track with that frame’s `elapsed` time.

```rust
use glassloom::{GlassInterpolation::Smooth, GlassKeyframeAnimator,
    GlassPhaseAnimator, GlassTimelineView};
use std::time::Duration;

let half = Duration::from_millis(600);
let path = GlassKeyframeAnimator::new([112., 158.])
    .then([352., 80.], half, Smooth)
    .then([592., 158.], half, Smooth);
let phases = GlassPhaseAnimator::new("Rising", half).then("Setting", half);
let mut clock = GlassTimelineView::new(path.duration());
clock.set_interval(Some(Duration::from_millis(50)));
```

The clock skips missed ticks. Pausing stores the elapsed time. Seeking while paused lets people inspect intermediate frames even with Reduce Motion. Automatic playback settles at the last frame when motion is reduced. For a reversal use `path.retarget(frame.elapsed, destination, duration, Smooth)`. Start the returned track at zero with its own duration. Its first value is the previous position. The new easing curve starts at zero velocity.

[Compare Daybreak frames](research.md#daybreak-playback) for the paused position, reversal and final redraw.

## Draw a bitmap behind glass

For Web, try [Images and gradients](../site/src/pages/showcase/drawing.astro). The [Canvas helpers](../ports/web/drawing.mjs) use logical bounds, an independent source scale and a normalized alignment point. The [drawing replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/drawing.json) measures both the artwork and the lens over it.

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

### Prepare glass before its first reveal

For a control that will probably show a glass overlay, keep a sized, relative host in the window. Pass the current visibility to `reveal_when` each time you render. The surface stays behind the content that follows it.

```rust
use glassloom::{GlassMaterial, GlassSurface};
use glassloom::gpui::{Div, div, prelude::*, px};

fn overlay(show_glass: bool) -> Div {
    div().relative().w(px(120.)).h(px(44.))
        .child(GlassSurface::new(GlassMaterial::Clear, px(22.)).reveal_when(show_glass))
}
```

When the value is false, the surface draws nothing. On Linux software Vulkan, a visible host can request a background draw after presentation. Eligible surfaces in the window share the pipeline. An opaque surface, a group or a fully clipped host skips this work. On other renderers the flag just controls visibility. The host still owns input, accessibility and any animation.

Preparation costs CPU time even if the user never opens the overlay. Keep ordinary conditional mounting for rarely used overlays. The [Linux comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/reveal/README.md) measures a first interaction after a one-second pause.

If the overlay opens during software Vulkan preparation, Glassloom fits a temporary tint to the current material and backing. It follows the host bounds and radius. Refraction and continuous corners arrive with the live surface. If you use a Glassloom foreground pair, apply its returned ink so the temporary fill can preserve contrast. Keep updating the same visibility and strength values during preparation. The window refreshes once using the latest state. A dismissed overlay stays hidden.

To try this in the chart, press C twice quickly after it opens, or press C followed by Escape. The [early input tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/reveal/early/README.md) measure key handling, first feedback and completed glass separately. When the first temporary tint reaches the window, the [Linux worker](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/reveal/priority/README.md) gives the next frame up to 33 ms to present before submitting its private draw. This lets a rapid change or cancellation appear first. The worker can finish that wait early, but it cannot interrupt a driver submission already under way.

### Load and refresh an image

Create `cx.new(|_| GlassAsyncImage::default())` once. Render the entity to fit the image in its parent, or observe it and read `phase()`, `image()` and `error()` to show your own states.

```rust
artwork.update(cx, |image, cx| {
    image.load(async move {
        let bytes = std::fs::read(path)?;
        GlassImageData::from_encoded(&bytes, 1.)
    }, cx);
});
```

The future runs on the background executor. Encoded input uses the image formats enabled in the application and accepts the first frame up to 4096 pixels on each axis. For generated content use `GlassImageData::from_rgba8`. Keep network policy, timeouts and source caching in the app.

- Use `load` to replace the current request and clear the previous image. An obsolete result cannot overwrite the new one.
- Use `refresh` to keep the last good image visible. It returns false while busy. Failure and cancellation leave that image intact.
- Wrap the viewport with `GlassRefreshable::new(id, content, refresh)`. The content closure receives pull progress from zero to one. Enable the gesture only at the top of the scroll range while idle. Direct downward pulls can start over a swipe row. A tap or horizontal swipe stays with the row, and an upward pan can scroll. Releasing below the 64-point default threshold or outside the viewport cancels. Route an accessible button to the same action.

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
    let reflection = path.transformed([-1., 0., 0., 1., 180., 0.]).unwrap();
    let dashes = reflection.dashed(&[px(8.), px(4.)], px(2.)).unwrap();
    div().w(px(180.)).h(px(96.)).child(GlassCanvas::new(move |draw, _| {
        draw.fill(&path, rgb(0x1ba8bb), FillRule::NonZero);
        draw.stroke(&dashes, rgb(0x89e2da), px(2.));
    }))
}
```

The example mirrors the wave around its horizontal midpoint and strokes that copy with an 8 pt dash, a 4 pt gap and a 2 pt phase. Build reusable paths outside the paint closure. The affine coefficients `[a, b, c, d, tx, ty]` map `(x, y)` to `(a*x + c*y + tx, b*x + d*y + ty)`. Apply the transform before dashing to keep lengths in display points. Each contour restarts at the same phase. Odd patterns repeat twice. With runtime input, handle `None` for invalid transforms, nonpositive dash lengths, nonfinite arguments or excessive output. Try `-- --drawing-study` on the wave example and press Next to see rotation, reflection, clipping and phase changes.

The canvas fills and clips to its parent. Use `draw.clipped(bounds, |layer| ...)` for a rectangular clip or `draw.translated(offset, |layer| ...)` to move a group. Both restore the previous drawing state after the closure. Place a glass surface after the canvas so the renderer can sample the drawing.

To test a hit, convert the pointer to local coordinates and call `path.contains(local, rule)` with the same rule as the fill. With `FillRule::EvenOdd`, a second contour cuts a hole regardless of direction. With `FillRule::NonZero`, reverse the inner contour to cut a hole. Curves are approximated for hit testing. The host owns gestures, focus and accessible names.

### Match a child to its container

Wrap the padded parent in `GlassCornerScope` to give its descendants a shared corner radius. The closest scope wins. A 38 pt parent with 8 pt of padding gives the child a 30 pt radius.

```rust
use glassloom::{GlassCornerScope, GlassMaterial, GlassShape};
use glassloom::gpui::{div, prelude::*, px};

fn inset_lens() -> impl IntoElement {
    GlassCornerScope::new(
        px(38.),
        div().size_full().p(px(8.)).child(
            GlassShape::concentric_glass(GlassMaterial::Regular, px(12.)),
        ),
    )
}
```

Place the result in a sized parent over a painted backdrop. Each corner subtracts the larger of its two adjacent insets. The 12 pt minimum applies where space permits and becomes the radius if there is no scope. The scope reads in-app layout. It cannot read the operating system’s window corners.

For a moving surface, update the scope radius on each animation frame. Add `.direction(GlassLayoutDirection::RightToLeft)` to the scope for mirrored insets. Inside a custom canvas, resolve `GlassShape::concentric(bounds, px(12.), window)` during prepaint and save that shape and its bounds for both painting and hit testing.

If your app already measures the parent, use `GlassContainerShape::new(g, px(38.))` with its `GlassGeometry`. Call `.mirrored()` before resolving a right-to-left layout. Choose `.relative(color)` for a circular corner based on the smallest gap, `.concentric(color)` for a continuous fill, or `.concentric_shape(child_bounds, px(12.))` for an explicit outline.

On the Web, set `data-gl-container` and a CSS border radius on the parent. Pass `concentricLayer(button, () => ({}), {minimum: 12})` in the `layers` array of `mountSurface`. The layer follows the closest marked container or `.gl-window` through wrappers and shadow slots. It falls back to the direct parent. Keep the button in the DOM for keyboard and pointer input. See the [Web motion checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/concentric-web/README.md).

Run `cargo run --locked -p glassloom --example shapes -- --inherited-study` to compare solid and live corners. Press C to step through nested and mirrored layouts or M to animate the reversal.

Run the [wave example](../crates/glassloom/examples/paths.rs) with `cargo run --locked -p glassloom --example paths` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example paths` on Linux. Drag the slider to change the waves behind glass. Append `-- --study` and press C to cycle through the [SwiftUI comparison](research.md#nested-corners-and-vector-paths).

## Draw shapes

Use `GlassShape` for a rectangle, rounded rectangle, uneven rounded rectangle, circle, ellipse or capsule. A circle stays centered and fits the shorter side. An ellipse stretches to both edges. The fill and inside stroke take the size of their parent.

```rust
use glassloom::{GlassMaterial, GlassShape, GlassSurface};
use glassloom::gpui::{div, prelude::*, px, rgb};

fn shapes() -> impl IntoElement {
    let circle = GlassShape::Circle.glass(GlassMaterial::Regular);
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

Every shape returns a canvas directly from `.glass(material)`. For a lens that follows both dimensions, use `GlassShape::Ellipse.glass(GlassMaterial::Clear)`. For four independent continuous corners use `GlassShape::ContinuousRoundedRectangle([px(30.), px(4.), px(14.), px(0.)])`. The array runs clockwise from the top left. The same contour applies to the solid fallback when transparency is reduced.

Use `.fill(rgb(0x2981fa))` for a solid face. An independent circular corner can extend past the midpoint if adjacent arcs fit. When they collide, each radius is capped at half the shorter side. Continuous corners always use this cap. Uneven corners use physical positions. Call `.mirrored()` to swap left and right for a right-to-left layout. Call `shape.contains(frame, event.position)` with both arguments in the same coordinates to test the filled contour, including the interior of a stroked shape. The host handles gestures, focus, clipping and accessibility.

Run the [example](../crates/glassloom/examples/shapes.rs) with `cargo run --locked -p glassloom --example shapes` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example shapes` on Linux. Press C to cycle through wide fills, tall mirrored corners, inside borders, continuous corners on three colors and the matching circular controls. Keep pressing C to move three color boundaries behind the glass in 20 pt steps. Watch the top two rows as the boundaries cross each lens. The bottom row stays on three fixed gray tones. Each sequence returns to its starting point before switching from continuous to circular corners or back to the original grid. Click the upper six shapes and check the terminal for the target. For glass ellipses and nested corners, append `-- --shapes-study`. Press C to cycle through the live masks, solid fills and two stripe positions. Click within the silhouettes or use the named buttons below them. The [scene](../crates/glassloom/examples/shapes/scene.rs) shares its geometry with the [SwiftUI comparison](research.md#shape-outlines-and-glass).

To clip a glass panel, give the lens its full size inside a smaller parent. Paint a foreground element after the clipped parent to keep its color independent of the glass. Here the rightmost 24 pt of a 128 pt lens are clipped.

```rust
let lens = div().w(px(128.)).h(px(64.)).flex_none()
    .child(GlassSurface::new(GlassMaterial::Regular, px(16.)).continuous_corners(true));
let clipped = div().w(px(104.)).h(px(64.)).overflow_hidden().child(lens);
```

Run the shapes example with `-- --motion` and press C to move the background. Run `./scripts/compare-shapes --motion` for the Mac recording or `./scripts/compare-linux --shape-motion` in both appearances for settled X11 and Wayland captures. Add `--buffers` after `--motion` in the Mac comparison to replay two and three Metal drawables in both launch orders. The studies page includes the rectangular clip, foreground stripe and timing plot.

## Build a sidebar

Try the [Web folder browser](../site/src/pages/showcase/folders.astro). The [collection controllers](../ports/web/collections.mjs) key rows by stable string IDs. Reversing Favorites preserves each draft and its selection. Hiding a selected descendant moves the keyboard cursor to a visible ancestor until the branch reopens. [Browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/folders.json)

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

Click a row to focus the list. Up and Down skip headings. Right opens a branch and Left closes it or moves to the parent. The chevron toggles a branch independently of selection. The list flattens open branches and renders a virtualized viewport with 32 pt rows by default. It currently supports single selection. The Linux disclosure button announces its next action by name. The expanded flag and Mac assistive navigation remain open.

Import `glassloom::GlassRowSize` and call `.row_size(GlassRowSize::Touch)` on a `GlassList` or `GlassTable`. Touch spacing reserves 44 pt for each row and widens the disclosure control. List headings have the same height as rows. Use `GlassRowSize::Desktop` to restore 32 pt list rows and 24 pt table rows. The host chooses when to change spacing. Switching from touch to a mouse or keyboard keeps the layout in place.

A tap must start and finish on the same row or disclosure control. If a filter puts a different row under a held finger, lifting it leaves selection unchanged. Drag vertically to scroll. Try both layouts in the [Field Recordings example](../crates/glassloom/examples/rows.rs) and its [list and table view](../crates/glassloom/examples/rows/scene.rs).

Attach `on_context_menu` to either control to offer actions on a held row. Glassloom passes the stable row ID and the window point to the same handler as a right-click. Open `GlassMenu::open_at` in that callback for 44 pt commands. The selection stays put until your app changes it. Lifting over a command leaves the menu open. Tap again to run it, or tap outside to dismiss. A disclosure button keeps its own tap and a move grip can still start a drag after a pause.

Run the [sidebar example](../crates/glassloom/examples/sidebar.rs) with `cargo run --locked -p glassloom --example sidebar` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example sidebar` on Linux. Select Saved, reverse the favorites and add Shared. Saved stays selected as its row moves. The [scene](../crates/glassloom/examples/sidebar/scene.rs) also shows how to handle removal.

On Windows run `cargo run --locked -p glassloom --features windows-glass --example sidebar`. Click Saved and press Down to cross into Library. Right opens a branch. For a short window add `-- --study --height=192`. Continue down to Projects, then back up to Inbox. The list keeps the selected row in view. Both visible section titles are available to Windows UI Automation. [Keyboard scrolling comparison](research.md#keyboard-scrolling-between-sections)

For the [native sidebar comparison](research.md#sidebar-selection-and-disclosure), run `./scripts/compare-sidebar` on a 2× Mac. Run `./scripts/compare-linux --sidebar` on the Docker host and repeat with `GLASS_APPEARANCE=dark`. Regrade the saved evidence with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

## Build a table

Try the [music library](../site/src/pages/showcase/table.astro) in a browser. Open Albums, sort by Tracks and switch to Manual order to move rows. The [Web table guide](../ports/web/README.md#edit-a-table) covers custom cells and how the app accepts or rejects a move.

For `mountTable`, load `layout.css` and give the host a definite height. With the default `density: "auto"`, rows are at least 44 CSS px tall when the browser detects a coarse pointer and 24 px otherwise. Use `table.setDensity("comfortable")` to request the larger spacing on any device. All rows grow together as text enlarges. Labels stay on one line, so set column minimums and allow horizontal scrolling when space is tight. The [Web table measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/table/README.md) show how to check focus, draft text, keyboard paging and scroll position during resizing.

Keep the data and interaction state separate so a scroll or selection change can reuse the same rows. Retain `GlassTableData` and `GlassTableState` in the desktop app. Selection and expansion sets are [shared between snapshots](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/table-snapshots/README.md). Cloning a state for a column drag leaves the original unchanged. On Mac the accessibility peer reuses selected row positions until selection or display order changes. Use stable row IDs across a reload and reconcile the state when rows are removed.

```rust
use glassloom::{
    GlassTable, GlassTableColumn, GlassTableData, GlassTableRow, GlassTableState,
    GlassDisclosureTableRow,
    gpui::{Context, Render, Window, prelude::*, px},
};

struct Releases {
    data: GlassTableData,
    state: GlassTableState,
}

impl Releases {
    fn new() -> Self {
        let albums = GlassDisclosureTableRow::new(
            GlassTableRow::new(1).text("title", "Albums"),
            [GlassTableRow::new(2).text("title", "Echo").number("tracks", 7)],
        );
        let data = GlassTableData::new(
            [
                GlassTableColumn::new("title", "Title", px(260.)).min_width(px(120.)),
                GlassTableColumn::new("tracks", "Tracks", px(96.)).trailing(true),
            ],
            [albums.into(), GlassTableRow::new(3).text("title", "Cascade").number("tracks", 12)],
        );
        let mut state = GlassTableState::default();
        state.set_expanded(1, true);
        Self { data, state }
    }
}

impl Render for Releases {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        let editor = cx.weak_entity();
        GlassTable::new("library", "Releases", &self.data, &self.state, move |next, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.state = next;
                cx.notify();
            });
        })
        .on_move_rows(move |request, _, cx| {
            let _ = editor.update(cx, |view, cx| {
                if view.data.move_rows(request) {
                    cx.notify();
                }
            });
        })
        .size(px(480.), px(264.))
        .multiple_selection(true)
        .position_editor(true)
        .width_editor(true)
        .reorderable_columns(true)
    }
}
```

Give every row a permanent integer ID, including children of collapsed rows. Use column keys that stay the same when titles are translated. When replacing a snapshot, call `new_data.reconcile(&mut state)` to drop removed rows from the selection. Closing a branch preserves selection inside it. `visible_rows` returns the expanded order, including offscreen rows. Only cells that intersect the viewport run their builders.

Click a header to sort siblings. Numbers sort numerically and missing values stay last. A custom cell’s label supplies its accessible name and text sort key. Drag a divider to resize, or press Escape during a drag to cancel. Use `min_width` and `max_width` to bound each column.

To show or hide a column, pass the full table width. The remaining columns share the difference until each reaches its limit. Call `data.toggle_column(&mut state, "tracks", px(480.))` to share whole logical points. To follow the display grid as the [Mac table](../crates/glassloom/examples/table/scene.rs) does, use `data.toggle_column_at_scale(&mut state, "tracks", px(480.), window.scale_factor())`. Two columns can then share an odd point evenly on a 2× screen. The stored widths still use logical points. Read the fitted widths with `table.column_widths()`. Use `state.set_column_visible` for initial preferences and `state.reset_widths()` to discard saved sizes. Keep enough room for the visible column minimums plus 37 points of horizontal insets. Narrower tables clip the trailing content.

### Enter a column width

Enable `.width_editor(true)` independently of column reordering. Press F6 to reach the headings, choose a column with the arrow keys and press F2. You can also right-click a heading, press and hold it on a touchscreen or tap the divider after it. The last visible column has no trailing divider. A fixed divider cannot open the editor.

The panel selects the fitted width in points and shows the available range. Type a whole or fractional value with a decimal point or comma. Apply and Return commit a valid change once. An incomplete, unchanged or out-of-range value keeps Apply disabled. Escape cancels the draft. Focus returns to the edited heading. Its accessible name includes the column position and the fitted width, so the user can check the result after Apply or Cancel. Press Escape again to return to the rows.

For a custom control, use the full table width passed to `.size(...)`. For example, a host can apply a saved width to the live layout with the following check.

```rust
let table_width = px(480.);
if let Some(range) = data.column_width_range(&state, "title", table_width) {
    let proposed = px(218.5);
    if (range.min..=range.max).contains(&proposed) {
        data.resize_column(&mut state, "title", proposed, table_width);
    }
}
```

The range accounts for the current order and how much space columns to the right can give up or absorb. `resize_column` returns `false` without changing state if no divider exists, the width is unchanged or the requested value cannot fit. Use `state.set_width` for an initial preference. It does not redistribute space during a live edit. Changing the data, state or fitted layout while the field is open discards the draft.

### Move columns

With `.reorderable_columns(true)`, drag the heading past a neighboring heading’s midpoint. The insertion line shows the destination. Release inside the header to commit, or press Escape to cancel. A tap on a sortable heading still sorts. The outline disclosure stays in the first visible column from the declaration, even if you move that column to the right.

Press F6 from a row to focus the sorted heading or the first visible heading. Use Left, Right, Home or End to navigate. Hold Alt with those keys to move the focused column. Space or Return sorts it. Escape, Down or F6 returns to the rows. The row selection stays intact.

To move a column programmatically, call `data.move_column(&mut state, "tracks", 1)`. Positions count visible columns from one. The method returns `false` for a hidden or unknown column, an invalid position or a no-op. Store `data.column_order(&state)` with your app’s preferences, including hidden keys. Use `data.restore_column_order(&mut state, keys)` to ignore duplicates and removed keys and append new columns in declaration order. Call `state.reset_column_order()` to restore that order and keep widths, visibility and sorting. Save preferred widths separately by key.

### Use touch in a table

To try touch input, run `cargo run --locked -p glassloom --example rows` on macOS or Windows. On Linux, use `cargo run --locked --manifest-path ports/linux/Cargo.toml --example rows`. Open Clip 01 and select Clip 02. Drag the striped grip on Clip 01 below Clip 03. Both rows move together and Clip 02 stays selected. Tap Seconds to sort, scroll the rows and toggle Touch spacing. The visible area stays anchored to the first row until it reaches an edge.

Drag horizontally near a column divider to preview new widths. The table accepts a touch up to 12 pt on either side, limited to half the adjacent column. The host gets one change on release if the fitted widths changed. Escape, a second finger or a replacement snapshot discards the preview.

With `GlassRowSize::Touch` and `on_move`, a 44 pt grip appears on rows that have siblings. It needs at least 88 pt in the last visible column. Drag the grip vertically to move a row. Hold it near the top or bottom of the table to scroll. Release over a valid gap to send one move request. Cancelling restores the starting scroll position. Swipe anywhere else on the row to scroll normally. Sorting hides the grips.

In [0.3 development](#try-glassloom-03), moving or resizing the table cancels a held drag. A row move restores the original scroll position. Touch resizing discards the preview. Mouse resizing keeps the last width the app accepted. Retain the same `GlassTableData` snapshot until content changes. Replacing it or setting a new column width ends the mouse resize, so a late release cannot overwrite your update.

### Select and move rows

Use Left and Right for disclosure and Up and Down to move through the expanded rows. With multiple selection enabled, Shift extends a range and Command-click toggles a row on Mac. Use Control-click on Linux and Windows. Attach `on_context_menu` to handle a hold or right-click on a row, or Shift-F10 on the current visible row.

When a branch closes, `state.current()` retains the selected child. Use `data.visible_current(&state)` to locate its visible ancestor for keyboard navigation or accessibility. Reopening the branch reveals the original selection.

When deleting rows, keep the previous data until you have called `next.reconcile_after_removal(&previous, &mut state)`. A surviving selection wins. If the last selected row disappears, the table searches for the next sibling in the old display order, then the previous sibling, then the parent. For ordinary data refreshes, `next.reconcile(&mut state)` removes stale IDs without choosing a new row.

Try `cargo run --locked -p glassloom --example table -- --nested` on Mac. Select Shore, close Live and reopen it. Press Delete to select Pine, then Delete again to return to Live. F4 restores the sample records.

Use `GlassTableData::select_row` inside the command callback. Pass the current data and the ID captured when the menu opened. The command returns false if that row disappeared or its parent closed. Notify the view after changing the host state.

```rust
use glassloom::{GlassTableData, GlassTableSelection, GlassTableState};

fn select_range(data: &GlassTableData, state: &mut GlassTableState, target: usize) -> bool {
    data.select_row(state, target, GlassTableSelection::Range)
}
```

`Replace`, `Add`, `Remove` and `Toggle` set the anchor. Use `Range` to replace the selection or `AddRange` to retain other selections. Both follow the current sort and disclosure order, including rows outside the viewport. A hidden anchor starts a fresh range at the target. `current()` tracks the cursor even after removing that row from the selection. Read `selection()` for membership and call `state.select(None)` to clear it. The [Field Recordings example](../crates/glassloom/examples/rows/scene.rs) exposes these actions through a row menu.

Combine `multiple_selection(true)` with `on_move_rows` to move selected siblings together. Drag a selected row with the mouse or use its grip in the touch layout. A plain click still selects just that row. The host gets one `GlassTableGroupMove` with `rows` in manual order, `parent` and the first unmoved sibling to insert `before`. Apply it once with `move_rows` and keep the existing state so the cursor and range anchor follow the same IDs. Each selected folder keeps its descendants.

With `.position_editor(true)` and `.on_move_rows(...)`, select rows in manual order and press Return. The popover selects the current starting position for replacement. Scattered rows start with an empty field. For two of thirteen siblings, enter 12 to place them last. Move stays disabled for 13, fractional values and unchanged positions. Tab and Shift-Tab cycle through available controls. Return submits the field or activates the focused button. Escape, Cancel and a press outside the panel discard the draft. Changing the host snapshot or selection also closes it.

For a touch or mouse command, give the table a stable `FocusHandle` with `.track_focus(&focus)`. In a button callback call `focus.dispatch_action(&EditTablePosition, window, cx)`. Import `EditTablePosition` from `glassloom`. The [Music Library toolbar](../crates/glassloom/examples/table/scene.rs) switches from Manual order to Move… and reserves a 44 pt tap target on the shared glass surface. Closing the editor returns focus to the table. Accept the request with `data.move_rows(request)` and notify the view. The table reveals the whole moved selection when it fits. If its height, including expanded descendants between the rows, exceeds the viewport, the table reveals the cursor instead.

To report an accepted move, give `GlassText` a stable ID and set `.announce_changes(true)` on committed status updates. Keep that option off when previewing input. The example derives the displayed position from the updated sibling order. A single-line `GlassTextField` accepts `.height(px(44.))` to give the editor a larger hit area.

Alt-Up and Alt-Down shift a contiguous selection one place. To gather scattered rows, drag them or offer a position control. Read `data.selection_position(&state)` for the one-based range `1..=max_start`. A scattered selection has no `current` position. Pass the desired first position to `data.selection_move_to(&state, position)`. For example, moving rows two and four of five to position three gives the order 1, 3, 2, 4, 5. The [Music Library](../crates/glassloom/examples/table/scene.rs) uses the same API for its top and bottom commands and `adjacent_selection_move` for single steps.

Disable the command if the request is absent. Sorting, different parents, hidden or missing members and selecting every sibling prevent a group move. The table never silently drops a member. Rows outside the viewport remain eligible. Use either `on_move_rows` or `on_move`. Installing a handler replaces the previous one.

With `on_move` installed, drag a row with the mouse above or below a sibling or press Alt-Up or Alt-Down with a single row selected. A folder takes its subtree with it. The callback receives a `GlassTableMove` containing a row ID, its parent ID and the sibling to insert before. A missing parent means the root. A missing destination means append. The host can apply, persist or reject this request. Escape and drops outside the table or across parents leave the order unchanged. Clear the active sort with `state.clear_sort()` to resume manual ordering.

Hold a dragged row near the top or bottom of the body to scroll. The insertion line follows the rows under the pointer. Release to send a single request, or press Escape to return to the starting scroll position. Losing focus or replacing the data during the drag also cancels the move and restores the scroll position. The header and scrollbar stay outside the drop area.

For an accessible alternative, use `data.adjacent_move(&state, row, GlassTableMoveDirection::Up)` and `GlassTableMoveDirection::Down` to build the same requests as the keyboard shortcuts. A missing request means the row is unknown, the table is sorted or there is no sibling in that direction. Use `GlassMenu::disabled_item` in that case. Resolve the request again when activating a command if the host can change the data while the menu is open.

### Inspect table accessibility

On Mac, AppKit exposes the table name, sort direction, visible cells, selection and disclosure state. Give custom cells a readable label. The first visible column supplies the row name. Hide a column through the table state so its cells disappear from both the layout and the accessibility tree.

Both tables and lists expose the full expanded order through `AXRows`. Use `AXVisibleRows` for rows that intersect the viewport. Only those rows have painted bounds and cells. A client can request `AXScrollToVisible` without changing the selection. Pressing a row selects it and scrolls it into view. Use stable IDs across edits so an action on a retained row follows that item when it moves. A reference to a deleted row or a child of a collapsed branch can no longer act on its old position.

In the example, right-click Cascade and choose **Move to top** to switch from title sorting to manual order. Press Shift-F10 and choose **Move down**, then **Move up** from the same menu. Drag Cascade below Dawn, then press Alt-Up. Use Shift-F10 and **Hide Genre** to see how the widths redistribute. Both the menu and the toolbar use Glassloom’s shared material.

Run the [table example](../crates/glassloom/examples/table.rs) with `cargo run --locked -p glassloom --example table` on Mac. Add `--features windows-glass` on Windows. On Linux run `cargo run --locked --manifest-path ports/linux/Cargo.toml --example table`. The [library scene](../crates/glassloom/examples/table/scene.rs) puts a shared glass toolbar above a solid table so the selected text remains legible. [Compare desktop recordings](research.md#table-selection-and-column-resizing)

## Scroll through a collection

Try the [Web color browser](../site/src/pages/showcase/collections.astro). The [collection controllers](../ports/web/collections.mjs) use stable string IDs for edits, selection and jumps. Give the viewport a bounded size. Use `mountLazyCollection` for custom cells or `mountLazyPicker` for a single selection with arrow keys. Both use native scrolling. A fixed cell size lets the reader position an offscreen item without building the intervening rows.

Keep one `GlassScrollReader` in your view for each viewport. Pass it to `GlassScrollView::vertical` or `GlassScrollView::horizontal` with a stable ID and the viewport length. One lane makes a stack. More lanes give you columns in a vertical grid or rows in a horizontal grid.

With a precise, phased gesture, the outermost scrollable view on each axis stretches at its limits. Nested views pass excess travel to their parent. The reader stays within bounds during the return. Set `.scroll_bounce(false)` on the outer view to disable the effect. Reduce Motion also disables it. Line wheels and keyboard jumps stay within bounds.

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

For a long collection of **different row heights or column widths**, store a `GlassTrackSizes` index beside the reader. Give it the length of each row in a vertical view or each column in a horizontal view, without gaps. In the following example, the seventh item sits alone in the third row. The grid is 304 pt wide and the final row is 80 pt high.

```rust
use glassloom::{GlassScrollAnchor, GlassScrollReader, GlassScrollView, GlassTrackSizes};
use glassloom::gpui::{App, div, prelude::*, px};

fn measure_rows() -> GlassTrackSizes {
    GlassTrackSizes::new([48., 72., 80.].map(px))
}

fn notes(reader: &GlassScrollReader, rows: &GlassTrackSizes) -> impl IntoElement {
    GlassScrollView::vertical("notes", reader, px(160.))
        .lanes(3)
        .gap(px(8.))
        .variable_items(7, px(96.), rows.clone(), |index, _, _| {
            div().size_full().child(format!("Note {}", index + 1))
        })
}

fn reveal_last_note(reader: &GlassScrollReader, cx: &App) {
    reader.scroll_to_animated(6, GlassScrollAnchor::Nearest, cx);
}
```

Call `measure_rows()` when you establish the layout. Cloning the index shares its measurements. Rebuild it if lengths change or items move between rows. The number of measurements must equal `item_count.div_ceil(lanes)`, including a partial final row. A mismatch panics. With one lane, supply one length per item. The second argument to `variable_items` gives each column’s width in a vertical view or each row’s height in a horizontal view.

Call `reveal_last_note` once from a handler and notify the host view. `Nearest` moves only far enough to clear the pinned bars. After resizing an editor grid, resolve the focused item’s new index and use `scroll_to(index, GlassScrollAnchor::Nearest)` to keep it visible on the next render. The animated variant uses a smooth 350 ms spring response and jumps immediately when Reduce Motion is on at launch. A pointer press, wheel scroll, key in the collection or replacement jump interrupts the spring. Call `reader.stop()` to cancel it explicitly.

For short tables, `GlassGrid::new(3)` accepts explicit rows such as `GlassGridRow::new().span(2, "Title").cell("Value")`. Set the grid width and gap with GPUI styling. Columns have equal widths. A row may omit trailing cells. Adding cells beyond the declared width panics.

Run the [swatch browser](../crates/glassloom/examples/collections.rs) with `cargo run --locked -p glassloom --example collections` on Mac or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example collections` on Linux. Click a color or use the arrows, Home and End. First and Last move the viewport while Selected brings the current choice back. Append `-- --study` and press C to cycle through the [reference layouts](../crates/glassloom/examples/collections/scene.rs).

Run `./scripts/compare-collections` on a 2× Mac. Repeat `./scripts/compare-linux --collections` in light and with `GLASS_APPEARANCE=dark` on the Docker host. The [collection study](research.md#scrolling-and-grid-placement) describes the measured states and remaining gaps.

### Pin controls and show an inspector

In [Glass at the scroll edge](../site/src/pages/showcase/scroll-bars.astro), the Web collection measures the pinned bars before aligning jumps. The [surface](../ports/web/surface.mjs) draws visible samples and fades before its glass pass. The [inspector](../ports/web/navigation.mjs) keeps the preferred width through dismissal, mirrors the divider under right-to-left layout and stacks below the content in narrow windows.

Give a scroll view a `GlassSafeAreaBar` at either end. Each bar takes its extent and any GPUI element. A vertical view reserves height at the top and bottom. A horizontal view reserves width on the left and right.

```rust
use glassloom::{
    GlassSafeAreaBar, GlassScrollEdgeStyle, GlassScrollReader, GlassScrollView,
    gpui::{div, prelude::*, px, size},
};

fn palette(reader: &GlassScrollReader, details: impl IntoElement,
           top: impl IntoElement, strength: f32) -> impl IntoElement {
    GlassScrollView::vertical("samples", reader, px(400.))
        .start_bar(GlassSafeAreaBar::new(px(56.), details).strength(strength))
        .end_bar(GlassSafeAreaBar::new(px(44.), top)
            .edge_style(GlassScrollEdgeStyle::Hard)
            .strength(strength))
        .items(48, size(px(320.), px(40.)), |index, _, _| {
            div().child(format!("Sample {}", index + 1))
        })
}
```

Here the first item starts at 56 pt. A centered jump targets 206 pt, halfway through the remaining 300 pt. Rows pass under the controls while scrolling. The bar receives clicks and lets wheel events reach the viewport. These insets also work with `content` for variable-sized children.

For a horizontal `GlassScrollView`, set `.layout_direction(GlassLayoutDirection::RightToLeft)` to put the start bar on the right and the end bar on the left. The first item starts on the right. After scrolling, changing bar widths preserves the offset from the physical left unless you request a jump to a named item. With `.items(...)` or `.variable_items(...)`, Glassloom mirrors the item order for you. When passing a custom row to `.content(...)`, arrange that row with `.flex_row_reverse()` too.

For vertical scrolling, `GlassScrollEdgeStyle::Soft` keeps the fade stationary as rows move underneath it. It extends up to 10 pt beyond the bar on desktop and 36 pt in the touch presentation, limited by the available space. Use `GlassControlPresentation::Touch.apply(cx)` for the application or `.presentation(GlassControlPresentation::Touch)` on one `GlassSafeAreaBar`. Pass `GlassControlPresentation::Desktop` to keep the shorter fade in a touch app. `Hard` blurs the area under the bar using the window’s material calibration and draws a one-device-pixel separator. The separator stays visible at rest when there’s room. Both styles adjust their tint for the [selected presentation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/safe-area/visibility/README.md). Neither style tints horizontal content by default. For a background on a horizontal bar, choose `Material(...)` or set `.opaque(true)`.

`Hidden` keeps the controls and insets while removing the edge background. On Mac, Reduce Transparency suppresses the automatic edge effect and glass controls supply their own solid faces. Use `.opaque(true)` on a visible edge for an explicit solid background. Pass the same strength to the bar and its glass controls to tune them together.

Keep a `GlassInspector` in the window’s view state. Configure it once with `.column_width(px(164.), px(200.), px(280.))` for the minimum, initial and maximum widths. Call `inspector.view("details", main, || panel)` on each render. The closure runs only while the panel is open. Use `GlassGeometryReader` for content that depends on the remaining width.

Call `inspector.present(&opener, &initial, window, cx)` with focus handles for the opening button and a control in the pane. Drag the divider or use Left and Right while it has focus. Home and End choose the width limits. The inspector keeps the chosen width on reopening. Set `.layout_direction(GlassLayoutDirection::RightToLeft)` to place it on the left. An unhandled Escape or `inspector.dismiss(window, cx)` closes the pane and restores focus.

Register `.on_resize(|width, window, cx| { /* save width */ })` for committed changes. Call `inspector.restore_width(width, window)` to apply a saved size while open or closed. It returns false for a nonfinite or out-of-range width. An accepted restore cancels a pending drag, even at the current width, without moving focus or calling the handler. In the example, **0** restores 200 pt and **R** mirrors the inspector.

To adapt to narrow windows, set `.content_minimum(px(160.))` and pass the parent's current width to `inspector.clone().adaptive(available_width)` on each render. Use `window.viewport_size().width` only for a full-window host. With a 164 pt panel minimum and a 1 pt rule, `.is_compact()` becomes true below 325 pt. An open panel then fills the region. Provide a **Done** button, keep the opener’s focus handle alive and keep main content state outside the temporary view. Widening the parent brings the main view back and reapplies the preferred width within the available space.

Run the [palette example](../crates/glassloom/examples/scroll_bars/scene.rs) with `cargo run --locked -p glassloom --example scroll_bars`. Press **M** to center Sample 17, **E** to jump to the end or **T** to return to the start. Choose a row and open **Details** to adjust the glass. **S**, **H** and **V** select soft, hard and hidden edges. **A** changes the axis and **G** switches between lazy and eager content. The index shortcuts apply to lazy rows. [Compare the recorded positions](research.md#pinned-bars-and-inspector-resizing).

### Anchor a popover and edit a color

Try the [Web tint studio](../site/src/pages/showcase/palette.astro). The [browser controller](../ports/web/popover.mjs) opens a native dialog. Use `onChange` for live previews and `onCommit` to save the color on Done. If the browser cancels a channel drag, the preview returns to the value before that drag. Cancel or an outside tap discards the whole edit. Calling `picker.setValue(rgba)` during a drag closes the panel and keeps the replacement color after release. [Interrupted edits](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/color-picker/web/README.md) · [Web composites over white and black](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/palette.json)

Keep one `GlassColorPicker` in the view that owns the selection. Create it with `GlassColorPicker::new("Tint", initial, cx)` and register the callbacks there. Render the trigger inside your layout and the overlay last in a full-window relative container. Putting the overlay outside a scroll view lets it follow a moving button without inheriting the row’s clipping rectangle.

```rust
use glassloom::{GlassColorPicker, GlassPopoverEdge};
use glassloom::gpui::{div, prelude::*};

fn editor(tint: &GlassColorPicker, strength: f32) -> impl IntoElement {
    let picker = tint.clone().edge(GlassPopoverEdge::Top).strength(strength);
    div().relative().size_full()
        .child(picker.button("tint"))
        .child(picker.overlay("tint-editor"))
}
```

Use `.on_change` for live previews and `.on_commit` for persistence. Done commits once. Cancel, Escape, a click outside or a disappearing anchor revert the preview. An outside click closes the panel without activating the button underneath. `set_color(color, window)` replaces the model value and updates the rollback point without calling either callback. `.supports_opacity(false)` hides the alpha control and preserves the existing opacity.

For custom content, keep a `GlassPopover::new(size(px(264.), px(216.)))` and two focus handles. Wrap the trigger in `.anchor(trigger)`, call `.present(&opener, &initial, window, cx)` from its action and mount `.overlay("details", || content)` after the page. Give the initial control the matching focus handle. Tab and Shift+Tab cycle within the popover. An outside press or Escape reverses the [opening animation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-routing/motion/README.md). Present the same popover during that exit to resume it. Use `.reduce_motion(true)` to skip the animation or `.dismiss(window, cx)` for immediate closure. Leading and trailing follow `.layout_direction(...)`. The panel can flip to another side or scroll its content when the window is too small.

Run the [Tint studio example](../crates/glassloom/examples/palette/scene.rs) with `cargo run --locked -p glassloom --example palette`. Open Details and press **M** to move it, **T** to place it above, **R** or **L** to place it beside the button and **B** to return. Adjust Glass strength, close the panel and open Tint. The picker, buttons and sliders share that strength. Press **A** with the picker closed to toggle opacity editing. [Compare positions and colors](research.md#anchored-popovers-and-live-color).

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

For a column, pass the viewport height to `vertical`, the viewport width to `content`, and a `flex_col()` child. Both forms lay out the entire subtree. For long collections, use [virtualized cells](#scroll-through-a-collection) with `items` for equal sizes or `variable_items` for measured rows or columns. Both support index jumps.

Run the [scroll example](../crates/glassloom/examples/scroll_glass.rs) with `cargo run --locked -p glassloom --example scroll_glass` on Mac, `cargo run --locked -p glassloom --features windows-glass --example scroll_glass` on Windows, or `cargo run --locked --manifest-path ports/linux/Cargo.toml --example scroll_glass` on Linux. Scroll horizontally over the upper capsules and vertically over the lower ones. The [scene](../crates/glassloom/examples/scroll_glass/scene.rs) shows how to hold glass in place while content moves underneath. The [wheel study](research.md#wheel-input-behind-glass) measures direction, timing and the three materials.

Give each nested viewport its own reader and stable element ID. With either `content` or `items`, a child consumes an aligned wheel event whenever it can move, including the step that reaches its edge. The next event in that direction can move the parent. When the pointer is over a perpendicular child and the dominant axis of a precise diagonal matches the parent, the parent moves by twice that component, up to its scroll limit. Equal components select the vertical axis.

Append `-- --nested` to the scroll example for a vertical page, or `-- --horizontal-page` for a horizontal page. Scroll over the left capsule (vertical column), the right capsule (horizontal row) and the exposed page at the right. Compare the resulting offsets with the [SwiftUI wheel study](research.md#nested-wheel-routing).

### Scroll with direct touch

Keep the reader alive across renders and use a different reader for each child. Lists, tables and lazy grids use the same routing as ordinary content. A vertical drag over a horizontal strip can scroll the page. A drag along the strip stays horizontal even if the finger crosses into a different control.

A gesture stays with the scroll views under the initial contact. Keep the same reader when repainting a page. Give a replacement page its own reader, even if it uses the same element ID. This stops a drag or fling when the old view closes. A child that stays mounted can still hand scrolling to its original parent at an edge.

A fast swipe can coast after lift. A touch during motion stops the page without activating the control under the finger. A new tap after the page stops activates it normally. Pause briefly before lifting for a precise stop. Using the wheel, pressing a key or resizing the window interrupts momentum. Leave the operating system in charge of trackpad momentum.

Run `scripts/compare-touch-wayland --nested` and `scripts/compare-touch-x11 --nested` to check the [painted positions](research.md#touch-momentum-and-nested-scrolling). The replays need Sway or Xvfb respectively and a working Vulkan device. The AppKit and Windows procedures use the [Field Recordings example](../crates/glassloom/examples/rows.rs) to check which rows remain visible after a fling. Windows also compares the scrollbar with UI Automation.

## Size controls for touch

Use a larger touch target when people can alternate between a touchscreen and a mouse. The [playback settings example](../crates/glassloom/examples/touch_targets/scene.rs) reserves space around each control and keeps the face compact. To try it in a prepared checkout, choose the command for your platform.

```sh
# macOS or Windows
cargo run --locked -p glassloom --example touch_targets

# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example touch_targets
```

Import `size` and `px` from `glassloom::gpui`. Apply the target after setting the label, state and availability.

| Control | Last builder call | Behavior |
| --- | --- | --- |
| Button or checkbox | `.in_touch_target(size(px(170.), px(44.)))` | Center the entire control, including its label. Allow enough room for the longest translation. |
| Switch | `.in_touch_target(size(px(80.), px(44.)))` | Start a horizontal drag in the padding or tap to toggle. A vertical swipe can still scroll the parent. |
| Stepper | `.in_touch_target(size(px(44.), px(88.)))` | Give each arrow 44 × 44 pt. By default a hold changes the value once on release. The midpoint belongs to the lower arrow. Set `.touch_repeat(true)` before sizing to accelerate. |
| Segmented picker | `.touch_targets(size(px(80.), px(44.)))` | Set the minimum for **each** option. All options grow together to fit the longest label. |

A tap must start and finish on the same enabled action. A horizontal picker drag can start in the padding, cross disabled options and preview another enabled choice. Only lifting over a different enabled option commits. Reversing to the original choice, lifting outside, cancelling or adding a second finger leaves the selection unchanged. A vertical swipe can still scroll the parent.

Mouse clicks in the extra padding do nothing. Keyboard focus and accessibility follow the visible controls.

To check the boundary, tap the upper half of the stepper near its right edge. The count should increase even outside the arrow. Press there again just above the midpoint and lift just below it. The count should stay put. Try the same point with a mouse.

Compare the [AppKit frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/macos/touch.json) and [Windows accessibility states](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/touch/windows/touch_targets/touch_targets.json). On Linux use `scripts/compare-touch-wayland --targets` or `scripts/compare-touch-x11 --targets` to repeat the [Wayland](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/targets/linux/wayland-touch.json) and [X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/targets/linux/x11-touch.json) tests with touch, mouse and keyboard.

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

Use `button.in_touch_target(size(px(132.), px(44.)))` as the last builder step to [reserve a larger tap area](#size-controls-for-touch).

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

On macOS the helper wakes GPUI’s existing display queue once the event handler returns. Pass `&Window` after calling `cx.notify()`. A true result means that the queue accepted the request or combined it with an outstanding one. The next draw uses the latest pending state. Multiple changes can share a frame. Keep this call out of render, layout and paint callbacks.

Use a visible key window with [two or three Metal drawables](#choose-metal-buffering) and standard pacing. During a frame callback or live resize, with confirmed redraws or on other platforms the helper returns false. A callback that updates state can rely on the current draw. GPUI still handles the change because you called `cx.notify()`. Keep the normal display clock running.

On this path, Glassloom keeps the receipt for the last input scene. When Metal confirms the image reached the display, GPUI skips redundant presentations until the scene changes. If the first drawable never appears, the same scene can be retried. A new input does not wait for the old receipt. Run `./scripts/prepare` before rebuilding the [0.3 preview](#try-glassloom-03).

The [Mac comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/confirmed-input/README.md) checks reversals and new input after idle. The [1080p and 4K trials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-repeats/README.md) reached 120 distinct updates per second at 120 Hz. Each update still took several refresh periods to reach the display. Measure both throughput and latency on your target display.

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

For a guide, convert the same link into a circular Help button. The title becomes its accessible name. Set the optional `on_open` handler before conversion to route the URL within your app.

```rust
use glassloom::GlassLink;

let guide = GlassLink::new("calendar-guide", "Calendar help", "https://example.org/calendar")
    .into_help()
    .strength(0.65);
```

When the toolbar has a known solid background, pass its current sRGB color to `GlassHelpLink::opaque_backdrop` on each render. Use the same color you paint under the button. The control pairs the glyph with the surface and checks contrast during a press. It follows the global `GlassAdaptiveMaterial` preference. Use `.adaptive_material(true)` or `.adaptive_material(false)` on an individual link to override it. Omit the backdrop for unknown or moving content. See [Almanac](../crates/glassloom/examples/almanac/scene.rs) and the [dark appearance measurement](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-routing/motion/windows/face/README.md).

The desktop Help button is 24 pt across. The global touch presentation increases it to 44 pt. Use `GlassHelpLink::new` for a local action such as opening a popover. Text links and URL-based Help buttons cancel a held press if you replace or disable the destination, even if you restore it before release. Updating the label alone keeps the press active when the hit area stays in place.

On macOS, open an [indexed Help Book topic](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-routing/book/README.md) from a bundled app. Set `CFBundleHelpBookFolder` and `CFBundleHelpBookName` in the app's Info.plist, then pass the literal anchor name without a leading `#`.

```rust
#[cfg(target_os = "macos")]
let help = glassloom::GlassHelpLink::anchor("arrival", "Arrival help", "arrival", None)
    .expect("valid Help Book anchor");
```

`None` uses the app's default book. To name a registered book, pass `Some("org.example.travel.help".into())`. The constructor rejects empty or blank names and embedded NUL characters. Check that the book actually contains the topic when packaging the app. AppKit resolves it on activation without reporting whether navigation succeeded.

On Windows, a link exposes its title as the UI Automation name and its destination as a read-only value. To try the three label styles, run `cargo run --locked -p glassloom --example button_sizes -- --links`. In the Windows example, Tab to Field notes and press Space. Press 2 to disable it, then click the background and press 7 to give the same link its replacement URL. The example intercepts every URL locally. See the [native comparison](research.md#links-and-labels) for focus, cancellation and the accessible names.

For Web, keep a real anchor and use Enter to activate it. Apply `.gl-link` to opt into the measured colors and focus outline. For a standalone link, set `draggable="false"` so a pointer can leave the control and return during a press. Import `setLinkDestination` from the [development Web package](#get-the-development-web-package). Call `setLinkDestination(anchor, null)` to disable it and release focus, then pass a trusted URL to restore navigation. Use `mountHelpLink` for a guide or `mountGlassButton` for a text anchor when the destination can change during a press. Both [cancel a stale press](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-web/README.md) if the URL or target changes, even when it changes back before release. A plain anchor with only `setLinkDestination` keeps native browser behavior. See the [comparison with SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/links/README.md) for keyboard and accessibility differences.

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

## Adapt a toolbar to available width

Try the [Web toolbar](../site/src/pages/showcase/toolbar.astro). The [toolbar controller](../ports/web/toolbar.mjs) reads groups in document order. Set `data-spacer="flexible"` or specify a fixed gap in CSS pixels on the following group. Set `data-priority` to keep a group visible for longer. When the browser moves a focused command into More, widening the toolbar returns focus to that command.

In [0.3 development](#try-glassloom-03), open `toolbar.html` from the [offline demos](../ports/web/README.md#take-the-demos-offline). Move the width slider to its minimum and choose **More → Organize → Pin**. Switch to **Right to left** and try **More → Navigation → Next**. To hide a command in your app, set `hidden` on its button and call `toolbar.refresh()`. Glassloom manages the group’s visibility.

Use `GlassToolbar::titled` for a window title, `GlassToolbar::search` for an editable search field or `GlassToolbar::adaptive` for other leading content. All three keep commands reachable as a pane narrows. Define each command once with a stable ID, a label, an icon and an action. The icon appears in the row. The label supplies its accessible name and its text in the More menu.

```rust
use glassloom::{
    GlassAdaptiveToolbar, GlassControlGroup, GlassToolbar, GlassToolbarAction,
    GlassToolbarSpacer, gpui::{App, Window},
};

fn tools(
    can_go_back: bool,
    back: impl Fn(&mut Window, &mut App) + 'static,
    next: impl Fn(&mut Window, &mut App) + 'static,
    add: impl Fn(&mut Window, &mut App) + 'static,
) -> GlassAdaptiveToolbar {
    let navigation = GlassControlGroup::new("navigation")
        .priority(1)
        .action(GlassToolbarAction::new("back", "Previous", "‹", back)
            .disabled(!can_go_back))
        .action(GlassToolbarAction::new("next", "Next", "›", next));
    let create = GlassControlGroup::new("create")
        .action(GlassToolbarAction::new("new", "Add", "+", add));

    GlassToolbar::titled("tools", "Places")
        .trailing()
        .group(navigation)
        .spacer(GlassToolbarSpacer::Flexible)
        .group(create)
        .strength(0.5)
}
```

Use a bounded parent at least one button diameter wide. By default the buttons are 36 pt wide and the bar is 52 pt high. Use unique command IDs across all groups. Each group shares one glass capsule. The toolbar's `.strength(...)` and `.opaque(true)` apply to the capsules, trigger and menu panels together.

The single-line title uses a 232 pt budget when deciding which groups fit. Long titles shorten with an ellipsis. With `.trailing()`, the title can grow into free space at wide sizes. While More is visible, extra space goes before it so the remaining groups stay in place. For a different budget or a custom element, use `GlassToolbar::adaptive("tools", leading, px(120.))`.

To keep an edit alive as commands move into More, create the [search entity](#search-a-collection) once in your view constructor. Pass it to the toolbar on each render. This example takes the same command group used above.

```rust
use glassloom::{GlassAdaptiveToolbar, GlassControlGroup, GlassSearch, GlassToolbar};
use glassloom::gpui::{Entity, px};

fn tools(search: &Entity<GlassSearch>, commands: GlassControlGroup) -> GlassAdaptiveToolbar {
    GlassToolbar::search("tools", search, px(232.))
        .trailing()
        .group(commands)
        .strength(0.5)
}
```

The 232 pt budget reserves room for the editor before admitting command groups. The field can shrink once all groups are in More. Below 112 pt it drops the magnifier. Below 72 pt it drops the clear button too. The field shares the toolbar’s glass strength, opaque fallback and button diameter. Scopes and up to eight completions open over the content below. Down scrolls the highlighted suggestion into view and Return submits it.

Try the Places example with `-- --search-study`. Type `lake`, hold Shift and press Left twice. F6, F5 and F8 narrow the pane to 520, 360 and 240 pt. F7 restores the full width. Type `g` to replace the selected letters. You should see `lag`. Press Down and F1 to see the same selection at 132 pt. Return chooses Lagoon. Tab reaches More and Shift-Tab returns to the editor. The [SwiftUI comparison](research.md#editing-search-during-toolbar-resizing) explains why focus differs in a native window toolbar.

To tune the glass while the app runs, try the [search toolbar sampler](../crates/glassloom/examples/search_toolbar.rs). Type `s`, press Down twice and press Return to choose Sunrise. Drag the slider between Clear and Frosted and watch the stripes behind the editor and arrows. Turn on Opaque background and narrow the window. More now uses the same solid face as the editor and inline commands. The disabled slider retains its setting. Turn opacity off to restore it. The [X11 and Wayland recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/adaptive-toolbar/search/README.md#shared-material) compare five strength settings at both widths.

```sh
# macOS
cargo run --locked -p glassloom --example search_toolbar
# Windows
cargo run --locked -p glassloom --features windows-glass --example search_toolbar
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example search_toolbar
```

Set `.strength(value)` on the adaptive toolbar to override the strength of every inline group, the field, More and its menu. Without this override, groups keep their own strength. The field and overflow use Regular. Setting `.opaque(true)` on either the toolbar or a group keeps that group opaque. The menu panel retains its own corner radius and shadow.

The leading inset defaults to zero. If your content runs under window controls, use `.leading_inset(px(96.))` to reserve part of the budget for them. The example value leaves 136 pt for text and puts it at x=108 after the standard 12 pt margin. Choose the value for your own window. A separate system titlebar usually needs no inset.

Use `GlassToolbarMetrics` to tune layout separately from the glass material. The same dimensions control which groups fit, the painted capsules, the button targets and More. This example makes a 48 pt bar with 32 pt buttons. Import `GlassToolbarMetrics` from `glassloom` and apply the settings with `.metrics(metrics)` on the adaptive toolbar.

```rust
let metrics = GlassToolbarMetrics {
    diameter: px(32.),
    action_gap: px(6.),
    restore_margin: px(8.),
    live_restore_margin: px(0.),
    ..Default::default()
};
```

`group_gap` and `flexible_gap` set the default group separation and minimum flexible space. `overflow_gap` and `flexible_overflow_gap` apply next to More. A fixed spacer still controls the gap between its inline groups. The two return margins control when the last command leaves More and becomes an inline button again.

- `restore_margin` defaults to 12 pt for a pane changing inside a fixed window or a width requested with `Window::resize`. This keeps a command from switching back and forth near the boundary.
- `live_restore_margin` defaults to zero for window-manager resizing. The button returns as soon as it fits. This includes dragging a border and tiling the window.

The toolbar compares its own width with the window width on each change. When both change and the delivered width differs from the app's request, it uses the live margin. A platform that clamps an app request can also take this route. Use equal margins if your app wants identical behavior in both cases. When updating an exhaustive `GlassToolbarMetrics` literal, add the new field or use `..Default::default()`. Rerun the platform preparation script for the matching GPUI changes.

The [edge drag measurements](research.md#dragging-the-window-edge) show why the defaults differ. Run the example with `-- --edge-study` to start with Share focused and print each painted width. Drag the right border below 530 pt and back. The example observes the window and leaves resizing to the desktop.

To keep a command in More even at full width, pass its group to `.overflow_group(...)`. For example, change `.group(create)` above to `.overflow_group(create)` to keep Add in More. When the window narrows, any displaced navigation commands appear first in the same menu. An empty group leaves the layout unchanged. On the Web, use [`data-overflow-only`](../ports/web/README.md#group-commands-in-a-toolbar).

Higher priorities stay inline longer. For ties the last group moves first. A single command moves directly into More. Multiple commands move together into a submenu named after their labels. Use `.overflow_label(...)` on a group to localize its submenu title, or on the toolbar to name More. Changing the order of hidden commands dismisses the menu. A resize that keeps the same hidden commands preserves the selection and repositions the submenu.

Give an action a stable host handle with `.track_focus(&next_focus)` when the application needs to focus that button programmatically. Use the handle while the button is inline. When the focused command moves into overflow, More receives focus. Expanding the toolbar restores the selected command by ID, including a different command chosen with the arrow keys. Moving focus outside the toolbar cancels that return. Removing a focused inline action uses the shared button traversal policy.

Use `.track_overflow_focus(&more_focus)` with a stable handle to observe or focus More while it is visible. To leave focus in the window when the command disappears, supply `.focus_on_collapse(&window_root)`. Attach the handle to a persistent ancestor with `.track_focus(&window_root)`. A root created with `cx.focus_handle().tab_stop(false)` can receive shortcuts without joining Tab traversal. Widening the window leaves focus there. If the supplied target is unavailable at collapse, the toolbar uses More.

To try [live caption changes](research.md#localized-toolbar-titles-and-menus), run the example with `-- --caption-study`. Press Space, Down, Right and Down. The selection skips disabled Copy and reaches Share. F1 switches between English and German while the menu is open. Changing labels preserves focus when command IDs and order stay the same. The shared menu lays out neighboring panels side by side and keeps the full accessible name even when the visible text is shortened.

Try `-- --focus-study` with the example below. Press F5, Space, Right and Down to select Next in the submenu. Press F6 to widen the pane, then Space to invoke Next inline. See [the focus comparison](research.md#focus-during-toolbar-resizing) for the macOS accessibility difference.

`GlassToolbarSpacer::Fixed(px(16.))` reserves a specific gap before the next group. Flexible spacers share extra space. Use `.trailing()` to keep primary actions together at the trailing edge. A flexible space before a collapsed trailing group can still expand up to More.

Set `.layout_direction(GlassLayoutDirection::RightToLeft)` on the adaptive toolbar to put the title on the right. The leading inset moves with the title. The toolbar supplies the direction to its groups, buttons, More trigger and overflow menu. Keep actions in reading order and keep their IDs stable across direction changes.

```rust
use glassloom::{GlassAdaptiveToolbar, GlassControlGroup, GlassLayoutDirection, GlassToolbar};

fn places(navigation: GlassControlGroup) -> GlassAdaptiveToolbar {
    GlassToolbar::titled("places", "Places")
        .layout_direction(GlassLayoutDirection::RightToLeft)
        .leading_inset(glassloom::gpui::px(96.))
        .trailing()
        .group(navigation)
}
```

The direction defaults to `LeftToRight`. Standalone `GlassControlGroup`, `GlassToolbarGroup`, `GlassToolbar` and `GlassMenu` also accept `.layout_direction(...)`. Supply localized strings and any directional artwork in the app. A plain toolbar places its children in reading order. Set the direction on any custom children that need their own layout.

Try the [direction replay](research.md#right-to-left-toolbars) with `-- --direction-study`. Press F5 to narrow the pane and Space to open More. Press Down, Left and Down to reach Share, skipping disabled Copy. Press F1 twice to switch directions while the submenu remains open. F7 returns Share to the toolbar with focus.

Pass translated strings in logical reading order. Keep each command ID the same across languages. Glassloom measures the shaped title, cuts at a grapheme boundary and keeps the full title available as static text. A mixed title such as `بيروت Paris 24` starts with the city on the right. The Latin name and digits read left to right. In a longer title the ellipsis belongs at the left edge.

Try the [Arabic and Hebrew replay](research.md#mixed-script-toolbar-text) with `-- --bidi-study`. F2, F3 and F4 show the city, the Latin name with digits and the combined title. F5 restores the long title. Press Space, Down, Left and Down to select Share. F1 changes the language while Share remains selected. Return invokes the same command in either language.

Resize the [Places example](https://github.com/cloakyard/glassloom/blob/dev/crates/glassloom/examples/adaptive_toolbar/scene.rs) and try the same action in both locations. Add `-- --study` for the fixed pane widths used in the [desktop comparison](research.md#adaptive-toolbar-commands). Add `-- --resize-study` to resize the example window automatically, print each sampled toolbar and exit. Use a desktop that permits the window to request its client size at 1× scale.

```sh
# macOS
cargo run --locked -p glassloom --example adaptive_toolbar
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example adaptive_toolbar
# Windows
cargo run --locked -p glassloom --features windows-glass --example adaptive_toolbar
```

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

Run the eight-button example to see the same surface expand and contract. Each number sets the gap in points. On a Mac with Accessibility access the [accessibility check](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/toolbar-group/ax.json) focuses and presses each button and measures the seven distances between their reported bounds.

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

With the [0.3 development build](#try-glassloom-03), pass one `GlassPairSpring` to multiple pairs to share motion settings. The default response period is 350 ms. Settling can take longer. Use `Duration::ZERO` for immediate placement. The reversal impulse defaults to 0.16 of the fastest return that avoids overshoot. Glassloom clamps it to 0–1. Set it to zero to reverse from rest.

```rust
use glassloom::{GlassPairMotion, GlassPairSpring, gpui::px};
use std::time::Duration;

let spring = GlassPairSpring {
    duration: Duration::from_millis(420),
    reversal_impulse: 0.12,
};
let motion = GlassPairMotion::with_spring(px(8.), spring);
```

Changing the target starts at the last displayed gap. A shorter step in the same direction keeps as much speed as the new distance allows without overshooting. The helper requests frames until the gap settles. It jumps to the target when macOS Reduce Motion is enabled or when the [Linux desktop or app](#linux-desktop-preferences) requests reduced motion. Call `finish()` after setting the target for an immediate layout change. [Animated example](../crates/glassloom/examples/toolbar.rs) · [Motion implementation](../crates/glassloom/src/pair_motion.rs)

### Retarget a custom spring

On `dev`, [`GlassSpring`](../crates/glassloom/src/spring.rs) samples a single value at the elapsed time since the last command. For a new target, sample the old trajectory at the time of interruption and carry **both** values into the next one. This example turns back after 93 ms and samples the return 16 ms later.

```rust
use glassloom::GlassSpring;
use std::time::Duration;

let spring = GlassSpring::new(Duration::from_millis(350), 0.15).unwrap();
let turn = spring.sample(0., 32., 0., Duration::from_millis(93));
let next = spring.sample(turn.value, 0., turn.velocity, Duration::from_millis(16));
```

Velocity is in units per second. Bounce ranges from zero (critical damping) to just below one. Use `GlassSpring::smooth(duration)` for zero bounce. Unlike a constrained toolbar gap, a free spring can coast past a target. The sampler reads no system preferences. For reduced motion, use `Duration::ZERO` and skip scheduling frames. The [Web sampler](../ports/web/README.md#configure-an-editor) takes milliseconds.

Use `./scripts/compare-groups --motion` under the same conditions as the settled comparison. With the desktop preference off, `--reduced` exercises an app-level request for immediate changes in both windows. With macOS Reduce Motion already enabled, `--system-reduced` checks the system preference and the SwiftUI environment. Set `PYTHON` to an environment with NumPy and Pillow with WebP support. To grade the saved frames again, run `python3 scripts/verify-group-motion.py evidence/interaction/group-motion/retarget`. Run `python3 scripts/verify-group-motion.py evidence/interaction/group-motion/reduced-system --system-reduced` to check the saved system replay without changing any settings. Add `--video` to regenerate the quarter-speed clips with FFmpeg and a recent Pillow version. [Motion measurements](research.md#toolbar-motion-and-interruption)

## Choose calendar dates

Use `GlassDatePicker` for one required date. Use `GlassMultiDatePicker` for a set that can span months. Both show a Gregorian month on one glass surface. The day buttons share the surface, so you can tune the whole grid with `.strength(fraction)` or request a solid background with `.opaque(true)`.

In a view with an `arrival: GlassDate` field, keep the control’s ID stable and store the new date in the callback. A `GlassDate` is a civil day in years 1 through 9999. Its constructor returns `None` for invalid dates.

```rust
use glassloom::{GlassCalendarSize, GlassDate, GlassDatePicker, GlassDateRange};

let day = |n| GlassDate::new(2024, 2, n).unwrap();
let open = GlassDateRange::new(day(1)..=day(29)).excluding([day(14), day(28)]);
let view = cx.weak_entity();
let arrival = GlassDatePicker::new("arrival", self.arrival, move |date, _, cx| {
    let _ = view.update(cx, |view, cx| {
        view.arrival = date;
        cx.notify();
    });
})
.range(open)
.size(GlassCalendarSize::Desktop)
.first_weekday(1)
.today(day(12))
.strength(0.65);
```

For several dates, store a `BTreeSet<GlassDate>`. The second argument is a starting day. Keep it stable to retain the page while the selection changes. Change it to reveal another month. The callback receives the entire updated set, including choices on other pages.

```rust
use glassloom::GlassMultiDatePicker;

let view = cx.weak_entity();
let sessions = GlassMultiDatePicker::new(
    "sessions", day(6), self.sessions.clone(),
    move |dates, _, cx| {
        let _ = view.update(cx, |view, cx| {
            view.sessions = dates;
            cx.notify();
        });
    },
);
```

Choose a layout with `.size(...)`. The default is `GlassCalendarSize::Large`. Use `GlassCalendarSize::Touch` for 44 pt day cells and paging arrows. Call `size.extent()` on a `GlassCalendarSize` to reserve space before rendering. If you match all variants in an existing app, add an arm for `Touch`.

| Layout | Picker size | Day tap area | Visible day button |
| --- | --- | --- | --- |
| Desktop | 138 × 148 pt | 18.5 × 18 pt | 16 pt |
| Large | 308 × 328 pt | 40 × 38 pt | 30 pt |
| Touch | 336 × 366 pt | 44 × 44 pt | 30 pt |

The three layouts share selection and focus handling. On touch, the full cell accepts the tap. An unavailable day keeps its own space. In Desktop, neighboring dates provide context only. Supply a local date with `.today(date)` to mark it. The dot between the Desktop month arrows moves focus to that date if available. The host owns time zone conversion and decides what to retain when a range shrinks.

Tab visits one day in the grid. Arrow keys move by day or week, skipping unavailable dates. Home and End go to the first and last available dates in the month. Page Up and Page Down change months. Hold Shift to change years. Space or Return commits the focused day. January 31 can page through February and back to a 31-day month without losing the preferred day.

Swipe horizontally across the day grid to page one month on release. Swipe left to advance in a left-to-right calendar and right to advance in a right-to-left calendar. This moves focus without changing the selection. Return to the starting point or add a second finger to cancel. Vertical motion scrolls the parent. Use `.swipe_to_page(false)` on either picker to leave both axes to the enclosing view.

Pass `GlassCalendarLabels` to `.labels(...)` for translated month names, abbreviated headings, weekday labels and navigation actions. Supply weekdays in Sunday-first order, even with `.first_weekday(1)` for Monday. Use `.layout_direction(GlassLayoutDirection::RightToLeft)` to reverse the columns, arrows and horizontal keys together.

Run `cargo run --locked -p glassloom --example calendar` on macOS or Windows. On Linux, use `cargo run --locked --manifest-path ports/linux/Cargo.toml --example calendar`. The [calendar example](../crates/glassloom/examples/calendar.rs) opens on January 31. Swipe twice to reach March 31 without changing the arrival date. Use Mirror to reverse paging or Sessions to try the compact multi-date picker, where February 29 is unavailable.

The [Almanac example](../crates/glassloom/examples/almanac/scene.rs) uses `GlassMenu::toolbar_title` to change terms and `GlassHelpLink::new` to open a popover. Give Help a descriptive name such as “Calendar help” and track the opener’s focus so dismissal can return to it. [Compare calendar selections](research.md#calendar-selection-in-almanac) for Large and Desktop against SwiftUI.

In a browser, try [Almanac](../site/src/pages/showcase/almanac.astro). Import `mountDatePicker` and `mountMultiDatePicker` from the Web package and load its `layout.css`. Supply civil dates as `YYYY-MM-DD` strings. Pass one `value` for arrival, or an `anchor` and an array of dates for sessions. Both expose `cursor` separately from `value`. Set `swipe: false` to leave horizontal gestures to the browser. Use `picker.layer(profile)` for each calendar in one shared surface. The [browser measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/almanac.json) compare the selected days with the desktop recordings.

Keep the [Web calendar](../ports/web/README.md#choose-calendar-dates) at its default `size: "large"` for touch. Allow at least 308 CSS px inside the host for seven 44 px day targets and let the month heading wrap. Reserve `size: "desktop"` for compact pointer layouts. Supply `locale` for dates, `labels` for navigation and `dir` for reading direction. The [calendar checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/calendar/README.md) cover localized labels, narrow layouts and larger browser text.

## Add a segmented picker

Keep the committed selection separate from the keyboard or drag preview. If an option becomes disabled before activation, Glassloom discards that activation. Escape cancels a drag, including the following release. See the [Web keyboard cases](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker/README.md) and the [difference from the Mac SwiftUI control](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-mac/README.md).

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

Use `.disabled_option(1, is_mid_unavailable)` to keep Mid visible while making it unavailable. Indices start at zero. You can call the method for several options. The whole-picker setting `.disabled(true)` takes precedence. An out-of-range selection leaves every segment unselected.

Left and Right move the ring through available choices and wrap. Space commits. Escape cancels a pending arrow-key choice or a press while the picker has focus. A drag commits on release over an available option. Releasing outside or over a disabled option cancels it.

If the selected option becomes unavailable, the app keeps its stored index. The picker dims the selected face and puts the ring on an available choice. No change callback fires until the user commits a different choice. When every choice is unavailable, Tab skips the picker. Disabling the focused picker or switch hands focus to the next available control.

Try this in [Preferences](../crates/glassloom/examples/preferences/scene.rs). Press **3** to focus the sound picker, **Right** to preview Drop and **D** to toggle its availability. **A** locks the sound picker, **V** locks previews and **B** locks both notification controls. Press the same key again to unlock. [Compare a cancelled edit](https://glassloom.cloakyard.com/showcase/studies/#preferences).

For a picker inside an existing glass plate, use [Aperture’s material selector](../crates/glassloom/examples/aperture.rs) as an example of `.on_shared_surface(...)`. Drag a choice partway across its slot, lift and press the capsule again while it returns. The next drag [continues from the last painted position](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-native/README.md#catching-a-moving-capsule), even over the adjoining choice. The index still changes only on release over an available option.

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

In [0.3 from source](#try-glassloom-03), pass the same opaque sRGB color to `GlassButton::opaque_backdrop` and the parent’s `.bg(background)` on a uniform background. Omit the hint over artwork. A regular-size glass text action or unselected toggle uses the color to adjust the live glass and choose black or white lettering together. The lettering stays stable while pressed. This requires no pixel readback.

On macOS 26, the same hint lets a regular-size prominent text button with the standard blue accent brighten on press over black and darken over white. This applies to live glass in either appearance. A custom accent keeps its own treatment.

The hint also tints the default unaccented solid face with Reduce Transparency on macOS or `.opaque(true)` on desktop. A custom strength, increased contrast or an invalid or translucent color skips the adjustment.

Use the Boolean passed to the callback as the next value. Two activations can arrive before your next render. [Switches, checkboxes and toggle buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/queued-toggles/README.md) base each new command on the latest request until that render. Render the previous value to decline a request. Accepting a change preserves a later press already in progress. An unrelated edit from a shortcut or another view cancels that press.

```sh
cargo run --locked -p glassloom --example checkbox -- --button
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example checkbox -- --button
```

The [example](../crates/glassloom/examples/checkbox.rs) starts with one of two options selected. Click Soundings to select both, then press and drag away to cancel the next change. Use `./scripts/compare-checkbox --button` on a 2× Mac with the checkbox replay setup. Run `./scripts/compare-linux --checkbox --button` in both appearances to exercise the Linux example.

To compare backgrounds, add `--study` after `--button`. Keys 1–7 select black, gray, white, amber, blue, teal and plum in that order. Press N to clear the selection or A to select both. Add `--opaque` to compare the solid face.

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

Click or press Space while focused to toggle. During a mouse drag, crossing the midpoint changes the preview. The callback runs on release if the value changed. Dragging back to the original side cancels the change. Releasing past the far end can still commit. Allow room around the 54 × 24 pt track for the lifted thumb, which extends outside the hit area.

The switch processes each midpoint crossing when the input arrives, including multiple turns between paints. Only release can commit the drag. The mouse position at release decides which side wins, even if the last movement event pointed the other way. Escape leaves a held mouse drag active. Removing the switch cancels it, even when you put it back with the same ID before release.

**Direct touch in 0.3.** A drag on the thumb keeps the original distance between the finger and the thumb center. The thumb center decides the preview and the value at lift. In the [short switch replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/switch/README.md), the finger starts 12 pt left of center and moves 10 pt right. It stops 2 pt short of the midpoint, but the thumb crosses it and the switch turns on. A thumb drag that reaches the midpoint exactly previews the opposite setting from either side. The preview leaves your value unchanged until lift. The [simulator study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/boundary/README.md) records the outcomes of 8, 9 and 10 pt inward movements.

On macOS, Windows and Linux, tap the switch to toggle it or drag horizontally to preview a side. Reversing the drag back to its starting side leaves the value alone. Escape, a second contact or an interrupted touch cancels the preview. Space or an accessibility activation during a touch drag toggles the committed setting once. Lifting the finger afterward has no effect. A vertical swipe goes to the scrolling parent. X11 selects enabled direct-touch devices individually and retains pointer input when a subscription fails. Trackpads keep their existing gesture handling.

Disabling the switch cancels a pending gesture by default. To follow the [Mac switch during a temporary interruption](research.md#switch-release-and-interruption), use `.finish_drag_when_disabled(true)`. A drag that already began can then request a change on release **even while disabled**. The thumb turns white on the preview side while disabled and lifts again if you re-enable it before release. New presses, Space and accessibility clicks stay blocked. Keep the default when disabling must prevent any further callback.

The thumb uses Clear by default. Pass your app’s fraction to `.strength(fraction)` for the continuous Clear–Regular–Frosted scale. Use `.opaque(true)` for reduced transparency, `.accent(color)` for a custom tint and `.disabled(true)` to block interaction. Supply a stable `.track_focus(&handle)` if your view needs to focus the switch.

On macOS, system Reduce Motion keeps the white thumb and lets it slide without lifting or stretching. Windows and Linux skip travel too. Use `.reduce_motion(true)` to disable animation locally. Passing `false` still respects the system setting. In the development build the track responds to a press immediately when motion is reduced.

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

Each panel inherits the same glass strength, window calibration, accent and opaque fallback. The active row uses the accent. Ancestor rows turn gray so you can follow the path back.

Pause on a submenu with the arrow keys or type its prefix to preview the child. The default delay is 200 ms. Use `.submenu_delay(Some(std::time::Duration::from_millis(150)))` to change it, or `.submenu_delay(None)` to require explicit keyboard entry. While previewing, Down moves to the next available sibling. In left-to-right layouts, Right enters the child and Left returns one level. With `.layout_direction(GlassLayoutDirection::RightToLeft)`, Left enters and Right returns. The keys follow reading direction even when the panel must open on the opposite side to fit the window. Return enters the child and selects the first available command. Escape returns one level without immediately previewing the branch again. Selecting a command closes every panel before the action runs.

Hover opens a branch immediately. With a mouse, you can hold the trigger, move through the open panels and release over a command. When moving diagonally toward an open panel, you can cross adjacent rows without closing the panel. Pause over another row to select it.

On desktop, touching the trigger shows its pressed state without a keyboard focus ring. Lift to open 44 pt command rows or swipe away to cancel. Open with the mouse or keyboard for compact 24 pt rows. The row height stays fixed until dismissal, so switching input does not move a command under your finger. Tap a branch to enter it. Lift on the original enabled row to run its command. Tapping outside dismisses the menu and consumes the tap.

Drag vertically to scroll a long panel. Moving more than 8 logical pixels cancels the tap even if you return to the starting point. A second finger, a change in keyboard selection or a renamed row also prevents a stale release from choosing a command. In the [Linux menu replay](research.md#touch-in-desktop-menus), try these sequences with `./scripts/compare-touch-wayland --menu` under Sway or `./scripts/compare-touch-x11 --menu` with Xvfb.

Type a prefix in the active panel to highlight a command. Repeating the initial cycles through matches. A pause longer than 750 ms starts a new prefix. Home and End select the first and last available commands. Try the [three-level example](research.md#nested-menu-commands) by appending `-- --submenus` to a command below.

Pass a stable `.track_focus(&handle)` to focus the trigger from your view. With macOS Keyboard Navigation off, opening the menu by mouse gives the popup temporary keyboard focus and leaves the trigger ring hidden. Closing it restores the previous focus when that control is still present. The popup stays inside the GPUI window and can scroll when space is limited. Use `.strength(fraction)` on the panel for Clear (0), Regular (0.5, the default) or Frosted (1), including intermediate values. Set `.opaque(true)` for a solid fallback, `.accent(color)` for the highlight or `.disabled(true)` to disable the trigger.

```sh
# macOS
cargo run --locked -p glassloom --example menu
# Windows
cargo run --locked -p glassloom --features windows-glass --example menu
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example menu
```

When the menu opens over a uniform color, pass that same opaque sRGB value to `.opaque_backdrop()`. The trigger and every panel use the hint when Reduce Transparency is on or you choose `.opaque(true)`. The hint leaves live glass enabled under normal settings. Missing, translucent or invalid hints give a neutral panel and trigger. The enabled label and arrow use black or white ink chosen for contrast against the trigger fill. The solid path never samples pixels behind the window.

```rust
use glassloom::{GlassMenu, gpui::{div, prelude::*, rgb}};

let background = rgb(0x388fa3);
div().size_full().bg(background).child(
    GlassMenu::new("layers", "Layers")
        .opaque_backdrop(background)
        .item("Depth contours", |_, _| println!("Toggle contours"))
        .item("Soundings", |_, _| println!("Toggle soundings"))
)
```

In [0.3 from source](#try-glassloom-03), mouse and keyboard triggers present the full command list immediately. A touch menu expands from its trigger, a context menu from the contact point and a branch from its parent row. These reveals take 400 ms including settling. Command labels fade in as the expanding panel makes room for them. Keyboard focus and scroll bounds are available immediately. To set one opening time for all inputs, pass `GlassMenuSurface::default().reveal_duration(duration)` to `.surface(...)`. Use `Duration::ZERO` to skip the reveal. Reduce Motion takes priority. Closing removes the commands immediately.

If you press where a command will appear, holding until it appears does not select it. Press again once the label begins to show. A mouse drag that starts on the visible trigger can release on a visible command during settling. [Replay the menu reveal](agent-inspection.md#inspect-a-menu-during-reveal) to check both cases.

Use `GlassMenuSurface` when a custom popover or material preview needs to share the menu’s glass, corners and shadow. Its `element` returns a GPUI div. Size it or supply children. The element draws the material only. Use `GlassMenu` for commands, submenus, keyboard tracking and accessibility.

```rust
use glassloom::{GlassMenu, GlassMenuSurface, gpui::{prelude::*, px, rgb}};

let panel = GlassMenuSurface::default().strength(0.5);
let preview = panel.element(window, cx).w(px(157.)).h(px(165.));
let commands = GlassMenu::new("layers", "Layers")
    .surface(panel)
    .opaque_trigger_backdrop(rgb(0x388fa3))
    .item("Soundings", |_, _| println!("Toggle soundings"));
```

For a toolbar above an image, `.opaque_trigger_backdrop(toolbar_color)` lets the trigger keep its own host color. This override takes precedence over the shared hint. If your app owns the image, you can give `panel.opaque_backdrop(mean_color)` a representative sRGB color from the expected panel area. Cache it when the source or crop changes. The [texture example](../crates/glassloom/examples/calibration/menu_texture.rs) does this only for solid rendering. Omit the panel hint when the background is unknown. Every submenu inherits the same style and hint. A panel that opens over a different part of the image may need a different tint.

Try the [solid menu study](research.md#opaque-menu-colors) by appending `-- --submenus --opaque` to the example command. To repeat the background sweep on a 1× Mac with Reduce Motion and Reduce Transparency on, Increase Contrast and Keyboard Navigation off, run `./scripts/compare-menu --tones`. The command leaves desktop settings untouched. For Linux, use `./scripts/compare-linux --menu --tree --opaque` in each appearance.

Use `./scripts/compare-menu --textures` under the 2× conditions below to measure [textured backgrounds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/textures/README.md). Add `--calibration target/glassloom.calibration` to apply your saved profile to Glassloom. The script keeps a copy alongside the paired captures. Pass `--textures --reduced` on the 1× host with the same settings as the solid sweep. Inspect host error independently of face, rim, corner and full-panel errors. Only the 2× run with transparency enabled measures live refraction.

For a [native comparison](research.md#desktop-glass-menu), use a 2× Mac with Keyboard Navigation on, blue accent and standard contrast, motion and transparency. Run `./scripts/compare-menu` with the button replay’s recording permissions. Keep the test windows in front. The optional `--keyboard-navigation` flag uses Accessibility permission to enable the desktop preference temporarily and restore it after both SwiftUI and GPUI have finished or on early exit. The default leaves system settings alone.

For the three-level variant, run `./scripts/compare-menu --tree` under the same conditions. The replay opens Style and Weight, returns to the parent, reopens Weight, skips Medium and chooses Heavy. It reopens Layers, types “so” and presses Escape. The [grader](../scripts/verify-menu-native-tree.py) saves each application's action counts, visible focus ring, highlight bounds and image differences in `results.json` before reporting any mismatches. For the separate [1× opaque comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/tree/previews/README.md), enable Reduce Motion and Reduce Transparency, leave Increase Contrast and Keyboard Navigation off and run `./scripts/compare-menu --tree --reduced`. Both keyboard comparisons use the US layout. The scripts check the recorded settings. The reduced run leaves desktop preferences untouched.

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

### Route application commands

Use one command set for keyboard shortcuts, a window’s glass menus and the macOS menu bar. Keep the application state in the window or editor that handles the action. For example, a note can be archived only while pinned.

```rust
use glassloom::{GlassCommand, GlassCommandGroup, GlassCommandMenu, GlassCommands, gpui};

gpui::actions!(notes, [PinNote, ArchiveCopy]);

fn note_commands() -> GlassCommands {
    let notebook = GlassCommandMenu::new("Notebook").group(
        GlassCommandGroup::new("note")
            .item(GlassCommand::shortcut("Pin Note", PinNote, "shift-cmd-p", "ctrl-shift-p"))
            .item(GlassCommand::shortcut("Archive Copy", ArchiveCopy, "shift-cmd-k", "ctrl-shift-k")),
    );
    GlassCommands::new([notebook, GlassCommandMenu::edit(), GlassCommandMenu::view()]).unwrap()
}
```

Call `commands.bind_keys(cx)` once at startup. Use one valid GPUI keystroke per platform family. The command set rejects repeated menu titles, repeated group IDs within a menu and duplicate keys on the current platform. Keep a clone of the set for each window. Render each menu with `menu.trigger(("command", index)).strength(strength)`. The triggers and panels use the existing `GlassMenu` implementation. On macOS, append each `menu.native_menu()` to the host’s application menus, then pass the entire list to `cx.set_menus`. Keep the application menu with Quit first.

When the pin changes, call `commands.set_title(&PinNote, if pinned { "Unpin Note" } else { "Pin Note" })` on that window’s copy. The method returns `true` when a caption changes. It preserves shortcuts and group IDs. Use the same pattern with `commands::ToggleSidebar` to offer Hide Sidebar or Show Sidebar.

On macOS, call `commands.sync_native_titles(window, cx)` after a caption changes and when the window becomes active. The [notebook](../crates/glassloom/examples/notebook/scene.rs) uses `cx.observe_window_activation` for the latter. Only the active window can update the installed menu items. Keep menu installation and key binding out of the render loop.

Attach `.on_action` listeners on the focused path. Register the Archive Copy listener only when the note is pinned. Notify after changing the pin so the next menu opening sees the new handlers. The glass menu takes a snapshot of availability when it opens. A pointer opening from a field preserves its focus handle. Choosing a command restores the rendered target and checks availability again before dispatch. Moving focus to the trigger itself first changes the target.

- Use `.place(anchor, GlassCommandPlacement::After, group)` to extend a menu. `Before` and `Replace` use the same anchor. Replacement preserves the anchor ID and removes the old bindings from the new definition. Finish composing before binding keys.
- Handle `commands::ToggleSidebar`, `ToggleInspector`, `ToggleToolbar` and `CustomizeToolbar` in the view that owns those controls. Use `GlassCommandMenu::view()` for the standard groups. For a custom menu, compose `GlassCommandGroup::new` with `GlassCommand` entries.
- The Edit menu routes Undo, Redo, Cut, Copy, Paste and Select All to the focused field or search control. Marked text suspends these handlers. Masked input never exports text or stores undo history. Paste checks the clipboard on activation.

Run the [Field Notes example](../crates/glassloom/examples/notebook/scene.rs) with `cargo run --locked -p glassloom --example notebook` from the development checkout. The two fields share a private clipboard. Try selecting the title, cutting it from Edit and pressing Command+Z on Mac or Ctrl+Z elsewhere. Open the inspector and adjust Glass strength to change the menu and toolbar controls together. [Compare recorded commands](research.md#commands-in-field-notes)

### Customize Field Notes

Choose **View → Customize Toolbar**. **Move** switches the inspector between the leading and trailing edges. **Hide** removes the button and **Show** returns it to the same position. **System** replaces Details with the built-in Inspector action. **Reset** restores the original buttons. Closing the inspector returns to the field you were editing.

Desktop choices normally last for the current window. To keep them between launches, supply a writable JSON file dedicated to these preferences. The example replaces that file when a choice changes.

```sh
cargo run --locked -p glassloom --example notebook -- --layout target/field-notes-toolbar.json
```

The [Web example](../site/src/pages/showcase/notebook.astro) saves only the toolbar choices in local storage. If storage is unavailable, it keeps them in memory for the page session. Test the [three-launch sequence](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/notebook-layout/README.md) with and without the inspector button.

## Present a confirmation sheet

The [Web folder browser](../site/src/pages/showcase/folders.astro) uses a native modal dialog. Its [confirmation controller](../ports/web/controls.mjs) focuses Cancel on entry and restores the opener on exit. The example opts into Return to reset the view. Space activates the focused button.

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

Use `./scripts/compare-sheet --pointer-motion` on a 1× or 2× Mac for two default sheets and one explicit glass sheet in both appearances. The replay clicks Cancel and Reset, then presses Escape. It checks the committed actions and recorded frame counts without requiring Keyboard Navigation. The raw crops and host timestamps are in `target/sheet-comparison.*/`. Use the keyboard study below for focus timing.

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

For the [4 pt tracks measured on iPhone and iPad](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/indicators/compact/README.md), call `.compact_linear()` on either control. A 288 pt track shows 72 pt of fill at 25% and 216 pt at 75%. The track blends with the backing in light and dark mode. A custom `.tint(...)` still controls the fill. Select one style per indicator. If you chain styles, the last call wins.

Run `cargo run --locked -p glassloom --example indicators -- --compact` to try both bars alongside the rings. On a 2× Mac, `scripts/compare-indicators --compact` checks the rendered sizes, colors and accessibility values on grouped and plain backgrounds.

In the 0.3 development build, a linear progress bar shows its first value immediately. Later changes ease over 500 ms. A new destination preserves forward motion and a reversal starts at the current edge. Set `.animation_duration(std::time::Duration::from_millis(250))` to shorten the transition or use `Duration::ZERO` for a host that already animates its values. App and system Reduce Motion take priority. Accessibility clients receive the new value immediately. Gauges, rings and timers keep their own behavior.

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

## Link a slider, stepper and gauge

In the development checkout, give the controls a single `GlassValueRange` and keep the value in the host view. For example, a 0–100 setting can use steps of five. The same normalized value sets the material strength on the slider thumb, stepper and preview.

```rust
use glassloom::{GlassGauge, GlassSlider, GlassStepper, GlassSurface, GlassValueRange};
use glassloom::gpui::{App, Window, px};

let range = GlassValueRange::new(0.0..=100.).step(5.);
let strength = range.fraction(self.value);
let view = cx.weak_entity();
let change = move |value, _: &mut Window, cx: &mut App| {
    let _ = view.update(cx, |host, cx| {
        host.value = value;
        cx.notify();
    });
};
let slider = GlassSlider::new("slider", "Glass strength", range, self.value, change.clone())
    .strength(strength);
let stepper = GlassStepper::new("stepper", "Fine adjustment", range, self.value, change)
    .touch_repeat(true)
    .strength(strength);
let gauge = GlassGauge::new("gauge", "Current strength", range, self.value);
let preview = GlassSurface::at_strength(strength, px(22.));
```

Place the preview in a sized, positioned container over visible content. The [complete example](https://github.com/cloakyard/glassloom/blob/dev/crates/glassloom/examples/ranges.rs) uses two colored stripes. Tab moves between inputs. Press D to toggle the slider or S to toggle the stepper. Disabling the focused input ends the gesture and moves focus to the next available tab stop. Re-enabling the stepper while the pointer is down cannot resume an old repeat. If the last input is disabled, focus the host so its shortcuts keep working. The example uses a root focus handle outside the tab order for this case.

Use `range.snap(raw)` when importing a value from another source. The step starts at the lower bound. Both endpoints are reachable even with a short last interval, and a midpoint rounds up. `fraction` snaps first and returns a number from 0 to 1. For decimal steps such as `0.1`, the range uses integral units when the lower bound and step round-trip at a safe decimal scale. A host value of `0.6` and six steps from zero then agree exactly. Other ranges retain floating-point arithmetic. Passing a plain inclusive range still works. Without a specified step the slider and gauge remain continuous and the stepper uses increments of one, capped at the span.

```sh
# macOS
cargo run --locked -p glassloom --example ranges
# Windows
cargo run --locked -p glassloom --features windows-glass --example ranges
# Linux
cargo run --locked --manifest-path ports/linux/Cargo.toml --example ranges
```

### Replay linked range input

Use the [recorded comparison](https://github.com/cloakyard/glassloom/blob/dev/docs/research.md#linked-range-controls) on any desktop with NumPy and Pillow. This checks the [Windows touch sequence](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ranges/windows/touch/touch.json) alongside the Windows and X11 mouse and keyboard runs.

```sh
python3 scripts/verify-ranges.py --check-recorded
```

For a live X11 run, use `./scripts/compare-ranges-linux` with the Linux port prerequisites, Xvfb, xauth, xdotool, ImageMagick, D-Bus, AT-SPI and Python GObject bindings for Atspi 2.0. Set `ATSPI_PYTHON` if the bindings need a different interpreter. Each scale starts a fresh virtual display.

On an isolated Windows test desktop at 100% scaling, use the [Windows replay prerequisites](#replay-windows-layout-and-range-controls). The driver changes the application appearance temporarily, takes over the pointer and injects touch contacts with `InjectTouchInput`. The example accepts synthetic DPI changes only with `--study`, which the driver supplies.

```sh
cargo build --locked -p glassloom --features windows-glass --example ranges
python ports/windows/ranges.py target/debug/examples/ranges.exe target/ranges
python scripts/verify-ranges.py --windows target/ranges
python ports/windows/ranges_pen.py target/debug/examples/ranges.exe target/ranges/pen
```

The touch pass compares all three UI Automation values during a vertical swipe, a cancelled preview, a stepper tap, keyboard and mouse edits and a drag at simulated 192 DPI. It also sends an arrow key and UI Automation writes during live drags. The log must contain one end callback per edit, even when an assistive write confirms the preview. Inspect `target/ranges/touch/ranges.json`, `app.log` and `touch.json` together. The pen pass uses `InjectSyntheticPointerInput`. It sends `WM_CANCELMODE` during a preview and checks for rollback before the tip lifts. It also requests a cancelled release in a separate stroke. The debug build records the pointer flags received in `target/ranges/pen/pen.json`. Check physical touch, pen and display transitions separately.

## Add a stepper

Desktop uses a vertical arrow pair. On Web, leave room for two adjacent 47 × 44 CSS pixel targets even though the visible face is only 93 × 32. At a range limit the unavailable symbol dims and the keyboard outline stays visible. See the [desktop and browser measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stepper/README.md).

On Web, pass `touchRepeat: true` to `mountStepper` for a hold that can reverse across the divider. Use a numeric step such as `0.125`. A tap still commits on release. [Both simulator replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stepper/work/README.md#iphone-and-ipad-simulator-input) reached each bound, reversed without lifting and accepted another tap.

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

Add `stepper` as a child of your layout. The default increment is one. A positive step starts at the lower bound and the final step can be shorter. Each arrow stops at its own limit. Use `.disabled(true)` to block both.

A mouse press changes the value immediately. Holding repeats after half a second, then about every 100 ms. Drag outside to pause, return to resume or cross to the other arrow to reverse on the next repeat. Missed steps never accumulate. Releasing outside keeps earlier changes. A direct touch commits once on release by default.

With `.touch_repeat(true)`, direct touch follows the [SwiftUI stepper clock](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/stepper/README.md). The first five steps are 502 ms apart, the next fifteen 102 ms apart and later steps 52 ms apart. A short tap still commits once. Crossing the seam redirects the next tick without resetting the count. Leaving the group ends the hold, and lifting after a repeat adds no extra step. The host must keep the value up to date. Changing the range or supplying a different value ends the hold.

When the contact begins on a scroll route, the opt-in GPUI stepper gives the viewport the first 150 ms to take a vertical drag. Its first repeat is due at 652 ms. The remaining intervals stay the same. Once the stepper owns the drag, leaving it ends the edit without scrolling. Outside scrolling content, a seam crossing can take over immediately. The [simulator measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/handoff/README.md) bound the handoff time. The 150 ms delay is a model choice. Web gesture ownership and physical touch timing remain separate checks.

On `dev`, a keyboard adjustment or accessibility action ends repeat for either input, even if the value stays the same. Escape stops a focused stepper’s hold and keeps the steps already applied. Press again to start another hold.

The default stepper measures 20 × 26 pt on macOS 26 and 20 × 24 pt on other desktop targets. Use `.strength(fraction)` for a live Clear–Regular–Frosted background or `.opaque(true)` for a solid one. The native comparison covers the default face. With focus, Up and Down change the value and Home and End choose the bounds. Use `.track_focus(&handle)` for a host-owned focus handle. The example routes Tab at the root.

```sh
cargo run --locked -p glassloom --example stepper
# Linux development workspace
cargo run --locked --manifest-path ports/linux/Cargo.toml --example stepper
```

[Complete example](../crates/glassloom/examples/stepper.rs) · [Native comparison](research.md#desktop-stepper)

When copying the entire example into a standalone app, replace each `gpui_accesskit` condition with `target_os = "linux"`. The repository sets that flag in its Linux build script. Follow [Integrate 0.3 into a Rust app](#integrate-03-into-a-rust-app) for the Linux platform dependency.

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

Add `slider` as a child of a container with room for a 26 pt row. Here the thumb’s material follows the value from Clear through Regular to Frosted. To update a separate panel, give `GlassSurface::at_strength` the same normalized value. Omit `.step(5.)` for continuous dragging. A positive step snaps from the lower bound and keeps both endpoints reachable.

In the development build, the filled rail reacts on contact, even at the current stop. A stationary touch can show that cue before a drag starts an edit. Use `.ticks(true)` to show dots below the rail when they fit or `.ticks(false)` to hide them. On Mac, stepped sliders show ticks by default. With both motion and transparency reduced on macOS 26, the rail still responds and the thumb keeps its resting size.

On macOS 27 the track extends to both edges. Thumb centers and ticks use the width between two 10 pt insets. For an automated pointer target, pass the control bounds and the normalized fraction from `GlassValueRange::fraction` to `GlassSlider::thumb_center`. The returned x coordinate follows the host geometry and excludes any transient tracking lag. Run `scripts/compare-slider-motion --geometry` on a 2× Mac to compare the [settled controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-geometry/README.md) at three widths.

**Thumb pickup in 0.3.** For a continuous desktop slider, omit `.step(5.)` and add `.touch_pickup(true)`. The value starts at the original thumb position even when the finger lands off center. Small movements take up the grip before the value changes. On a compact rail, a 33 pt drag from an interior grip usually moves the thumb 23 pt. A reversal eases back through the starting value. A grip near an endpoint still reaches the end. The [recorded strokes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/scrubbing.md) show how pickup affects a sequence of edits.

Pickup and momentum are independent and both default to off. Add `.touch_pickup(true).touch_momentum(true)` for both. Keep pickup alone for a precise stop at lift. Rail presses, mouse drags and stepped ranges keep direct tracking. The separate `.smooth_tracking(true)` option affects how changes are drawn.

**Touch momentum in 0.3.** For a continuous control, omit `.step(5.)` and add `.touch_momentum(true)` to the builder above. Keep the value from the callback at full precision and round only its displayed label. A drag that starts on the thumb can continue after lift. A slow release briefly moves forward and returns to the lift value. A quick release can carry up to 48 pt farther, within the range. Stepped controls, drags that start on the rail, mouse input and Reduce Motion retain precise release. The default is precise release.

Use `.on_editing_change(...)` to group the drag and its release into one undo entry. The edit ends when the release settles or another interaction takes over. Escape during the glide restores the pre-drag value. A new grip or an arrow key starts from the current value. Resizing or disabling the control, losing activation or rendering a corrected value stops the glide. The host’s correction wins.

The desktop ports use sample times from the patched GPUI renderer. Refresh an existing development checkout with `./scripts/prepare` on macOS, `./scripts/prepare-linux` on Linux or the [Windows setup](#windows-setup) on Windows. For a vendored app, refresh the library and renderer together. Run the [28 timeline cases](agent-inspection.md#inspect-a-slider-after-lift) on a Mac or replay the [iOS and iPadOS release measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/momentum/README.md#rust-release-comparison) with Python and Rust. Physical touch and live Windows and Linux delivery still need verification.

If you round a continuous value before storing it, holding the pointer still will not keep sending the same fractional edit. A new press can request that value again.

Add `.smooth_tracking(true)` to ease the thumb and filled track during a pointer drag. Keep `.step(5.)` for a discrete control. Its callback receives each snapped value immediately and the thumb can move between those positions on screen. Omit the step for continuous input. Keep `cx.notify()` in the callback. See the [stepped](research.md#stepped-slider-travel) and [continuous](research.md#continuous-slider-travel) comparisons.

In a [two-buffer Metal window](#choose-metal-buffering), a smooth drag can wake GPUI’s display link early. Once Metal has a frame in flight, another edit still updates the binding and dirties the window. At most one animation tick can merge with the pending frame. Confirmed redraws retain their normal schedule. Direct drags and the public `request_glass_frame` helper can also wake the display queue with two buffers.

Smooth tracking works on macOS, Windows and Linux, including a two-buffer Metal window. A reversal starts from the eased position at the time of the edit. The visual gap is capped at 6 pt and ends within 40 ms of the last drag update. Reduce Motion uses direct tracking. For direct tracking, leave smoothing off. On Mac, the slider now [requests a frame automatically](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-depth/README.md) after the callback publishes a changed drag value. Keep updating the binding and calling `cx.notify()`. An existing call to `request_glass_frame` in that callback can share the same redraw.

Arrow keys change the value by one step, or 1% of a continuous range. Page Up and Page Down move ten increments. Home and End select the limits. The example routes Tab at the window root. Use `.track_focus(&self.focus)` to supply a focus handle. Use `.on_editing_change(...)` to observe the start and end of tracking. When the slider has keyboard focus, Escape ends a mouse drag and keeps the last published value. On Mac, a field can keep keyboard focus during a mouse drag. In that case the field receives Escape and pointer tracking continues. Dragging past either end clamps the value.

On macOS, Windows or Linux with Wayland or XInput 2.2 and newer, tap the track or drag horizontally. Vertical swipes pass through to a scrolling parent. A drag sends each new value to the host. Escape, focus loss or contact cancellation sends the starting value back if the gesture still owns the preview. Rendering a different value or range ends the gesture and preserves the app’s update. An arrow key starts from the displayed value and ends touch tracking.

In [0.3 development](#try-glassloom-03), moving or resizing the track restores a touch preview to its starting value and keeps the last live mouse value. Keyboard and accessibility actions take over from either input. Later movement and release from the old gesture have no effect. A stepped slider also stops tracking if the app selects a different stop. See the [Wayland input replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/wayland-touch.json) and [X11 input replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/splits/linux/x11-touch.json).

If keyboard focus leaves the slider during a drag, the rail clears its pressed tint immediately. The slider keeps the last mouse value. For touch, apply the rollback callback to the binding and call `cx.notify()`. GPUI can deliver blur after painting the previous preview. A late release before that paint also triggers rollback and leaves keyboard focus with the new control. See [how to inspect both event orders](agent-inspection.md#inspect-focus-transfer-before-paint).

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

If the pointer stops while still pressed, the thumb narrows, holds its narrowest shape from 170 to 210 ms after the last move and returns to its held width by 380 ms. During a reversal, opposing movements cancel part of the stretch while both contribute to the recoil. A release interrupts this motion at the current width and velocity. See the [Mac stroke and re-grip measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-recoil/README.md).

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

For a quick numerical check, use `./scripts/compare-slider-motion --tracking --rows` for direct edits or `./scripts/compare-slider-motion --travel --rows` to include smooth tracking. The [compact archive](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-grace/README.md#faster-local-grading) keeps all scored pixels and the final still. The raw capture remains available. Keep the left side of the display clear for the fixture.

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

Run `./scripts/compare-button --scroll-contrast` and repeat with `--reverse` to compare the two GPUI schedules in both orders. The report includes SwiftUI, normal GPUI and GPUI with the input hint. Older recordings used an AppKit layer request. The archived first run also includes a build with the previous shader. The command saves both appearances and exits unsuccessfully if a photo misses any limit. The earlier Camera recording misses several limits. The revised shader passed the later Camera replay. Check the saved evidence without changing it with these commands.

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

Check both archived runs offline with the commands below. Each must reproduce the recorded results, including any misses. The report separates event handling, view updates, stream timestamps and the time spent inside the optional redraw request. Add `--video` to regenerate the half-speed clips with FFmpeg.

```sh
study=evidence/interaction/button/scroll/input
python3 scripts/verify-button-scroll.py "$study" --input --check-recorded
python3 scripts/verify-button-scroll.py "$study/repeat" --input --check-recorded
```

To check actual Metal presentation on a 2× Mac, run `./scripts/compare-button --presentation` and then `./scripts/compare-button --presentation --reverse`. The script builds the probe with the optional `presentation-trace` feature. Keep the fixture in front with standard display settings and Keyboard Navigation off. Each run compares four 48 pt Brick reversals per appearance in SwiftUI, GPUI and GPUI with the shared input hint. Only the two GPUI paths report Metal timestamps. A zero presentation timestamp marks a skipped drawable. Repeated drawables can contain the same position.

```sh
for app in button button-reverse; do
    root=evidence/interaction/apple-27/ordered-input/$app
    python3 scripts/verify-button-presentation.py "$root" --check-recorded
    python3 scripts/button_order.py "$root" --queue-only --check-recorded
done
```

Use `python3 scripts/button_order.py "$capture" --queue-only` on each new capture directory. Inspect both the number of sampled steps and their order. Two different steps with the same Metal timestamp leave their order unresolved. The `layer` directory retains the original fixture name. It now contains the input hint on GPUI’s display queue. To reproduce the earlier transaction path, pass `--legacy-layer` to `--presentation`. Omit `--queue-only` when inspecting a historical run.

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

For the [queued scroll after idle](research.md#queued-scrolling-after-idle), run `./scripts/compare-button --isolated --restart --queued` and repeat with `--reverse`. Keep the fixture in front throughout. The live check retains both streams and exits nonzero for timing or pixel differences. Compare the first step in each stream with the first positively timestamped Metal step. Inspect `pixel_variants` for every unequal crop at the same offset. Reproduce both saved results with [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview).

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

To check the public input hint after a pause, run the [ordered comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/confirmed-input/README.md). Each fresh process starts with 384 wheel events. The test then waits at least two seconds before each single event or pair. Look for the first visible position and the final position separately. The two events may share a frame.

```sh
./scripts/compare-button --isolated --pulses --ordered
study=evidence/interaction/apple-27/confirmed-input
python3 scripts/verify-button-presentation.py "$study/pulses" --pulses --ordered --check-recorded
```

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

To reproduce the [moving button comparison](research.md#button-exposure-under-moving-stripes) and the [sustained wheel study](research.md#moving-grayscale-stripes-and-display-cadence), keep the same Mac settings and run `./scripts/compare-button --stripes`, then `./scripts/compare-button --stripes --reverse`. The second command reverses both the 60 and 120 Hz requests and the two GPUI schedules. Check `display_link.delivered_hz` for the actual input cadence. A request cannot force the panel to a particular rate. The live commands save measurements before reporting any missed limits with a nonzero exit status. Keep `request_glass_frame` optional. A separate dark Brick replay stopped one point short despite receiving the last event. Verify the final settled position as well as intermediate frames.

The exposure adjustment is automatic for active buttons at standard contrast. The foreground and strength APIs stay the same. Use `./scripts/compare-button --input` for Camera and Brick. On Linux, run `./scripts/compare-linux --button-stripes` and repeat with `GLASS_APPEARANCE=dark`. These captures use the same pattern and a scripted return trip.

Run `python3 scripts/verify-button-exposure.py` to regrade both orders, the photographs, the out-of-order Brick recording and both Linux appearances offline. This checks reproducibility, including the remaining side motion and light capture discrepancies. To compare a new sweep against a previous build, pass `--stripes --baseline PREVIOUS_RUN` to `scripts/verify-button-scroll.py NEW_RUN`. Add `--video` to render the three columns with FFmpeg. Each run needs the same stripe pattern, scale and OS build.

The [new side reflection](research.md#reflection-at-the-button-edge) follows the shared `GlassParameter::HighlightScale` setting. Try 0, 1 and 2 over a neutral pattern at standard contrast. At zero the outside sample stops contributing. The button still refracts its background. This adjustment applies to an active standalone button and leaves the Clear and Frosted endpoints unchanged.

Use the following commands to regrade the stored Windows and Linux captures and render the current portable lens against the same SwiftUI positions. The first command requires NumPy and Pillow. The other commands use the WebGPU setup below.

```sh
python3 scripts/verify-button-reflection.py
python3 scripts/check_wgsl.py evidence/macos
python3 scripts/check_wgsl.py evidence/macos/dark
```

Append `--hlsl` to either shader command to test translated HLSL. The Windows workflow also runs the material directly on D3D11 WARP. Those comparisons exclude the label. Use the paired live Mac capture below for label response, missed positions and timing.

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

To compare the [spring solvers](../scripts/check-springs) with SwiftUI, run `./scripts/check-springs` on a Mac with Xcode, Rust 2024 edition support and Node.js. Pass the UDID of a booted iPhone or iPad simulator running 27.x to sample that runtime instead. Find the UDID with `xcrun simctl list devices booted`. This checks position and velocity at fixed times, including 60 and 120 Hz. It does not measure screen refresh or touch latency.

For a first pass through the inventory, use the [native catalog](../reference/catalog/README.md). It captures both appearances and generates an offline iPhone and iPad review. The [27.3 results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/README.md) distinguish page coverage from directed contacts.

For actual control motion, run `./scripts/compare-touch` with XcodeGen, FFmpeg (including ffprobe), the same Python dependencies and a 27.x simulator runtime installed. The script uses the newest installed 27.x runtime and a disposable iPhone 17 Pro by default. For iPad, copy the device type identifier from `xcrun simctl list devicetypes | grep iPad` and run `GLASS_IOS_DEVICE_TYPE="<identifier>" ./scripts/compare-touch`. It records standard and reduced motion, keeps the contact traces, video timestamps and XCTest results under `target/`, then deletes the simulator. Verify timing on hardware separately.

For a standalone glass button, run `./scripts/compare-touch --buttons iPhone` and repeat with `iPad`. The [button study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/README.md) compares three widths during press, hold, drag and release. Run `node site/scripts/replay-button-input.mjs` against the archived measurements. A raised face can remain visible after leaving the control. Check the action count independently. For [single, double and triple taps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/README.md#earlier-rapid-re-grips), use `--retaps` instead of `--buttons` and run `node site/scripts/replay-button-input.mjs --retaps` against the repeat recordings.

On desktop, a standalone glass button keeps its lift if the first movement beyond the drag threshold lands inside the visible target. The finger can leave and return. Release inside to activate. Scrollable ancestors keep priority.

If the first movement skips the edge, Glassloom can still keep the button raised. After 200 ms the finger may land up to 64 pt beyond either side at the height of the button. A first movement above or below the button needs 500 ms and must stay within 60 pt of the box on each axis. Earlier or farther exits yield to panning. These allowances affect feedback only.

Run `python3 scripts/inspect-macos.py suite native/command --capture frames` to compare the [face and action counter](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/command/README.md). Use `./scripts/compare-touch --button-exits iPhone` and repeat with `iPad` for the [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/exits/README.md). Both simulators kept the plate raised through 64 pt. Only the phone activated on the tested outside releases.

For independent holds, run `./scripts/compare-touch --dwell iPhone` and repeat with `iPad`. Six requested durations from 50 to 500 ms cover each width. Use `node site/scripts/replay-button-input.mjs --dwell` to replay the delivered contact times. For the [second comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/README.md#return-during-a-rising-press), use `./scripts/compare-touch --transitions iPhone` and repeat with `iPad`. The six durations from 75 to 205 ms are interleaved. Replay the archived data with `node site/scripts/replay-button-input.mjs --dwell evidence/interaction/apple-27/buttons/transitions`. The [cross-platform check](../scripts/check-springs) compares Rust and Web plate expansion at 10,105 archived timestamps, including 1,290 from the side exits. The Web face scales with its label. Rust scales only the plate. The original target continues to own the input.

Run `./scripts/compare-touch --stepper iPhone` and repeat with `iPad`. Compare the [binding timestamps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/stepper/README.md) while holding still, crossing the center and leaving the group. A stationary finger can generate many edits between two delivered touch events. Set `touchRepeat: true` on Web or `.touch_repeat(true)` in Rust. Run `scripts/compare-touch-appkit --stepper` to exercise this mode against the Mac accessibility values. By default, a short touch or hold commits once on release.

Run `scripts/compare-touch --handoff iPhone` and repeat with `iPad` for a fixed button, an identical button inside a scroll view and a repeating stepper. The [recording guide](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/handoff/README.md) describes the native tap counts, callback logs and movie frames. Run `scripts/compare-touch-appkit --scroll-stepper` to check the corresponding GPUI handoff with simulated Mac contacts.

Use `./scripts/compare-touch --study iPhone` or `./scripts/compare-touch --study iPad` for the glass button, segmented picker, slider and switch. Each appearance has 16 contact files. The slider test reads the current grip before each 66 pt drag and lifts immediately. XCTest requests 120 and 320 pt/s. The contact timestamps give the actual speed.

Set `capture` to the recording directory containing the light and dark folders. With the site dependencies and Playwright Chromium installed, run `node site/scripts/replay-control-input.mjs "$capture"`. To use another installed Playwright browser, append `webkit` or `firefox`. Replay checks the packaged controls at 15, 30 and 60 Hz. When release samples are available it compares [both slider momentum modes](../ports/web/README.md#let-a-slider-coast-after-lift) during the first 125 ms, over the full release and at rest. These measurements are diagnostics. The command still fails if the default precise slider differs from SwiftUI by 0.5 pt or more at lift, at rest or at the next press.

To test delivered pickup and momentum together, run `node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders webkit --delivered-landings`. The [27.3 replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/sliders/README.md) checks the settled position and next press against the same 0.5 pt tolerance. It reports lift separately. Fast strokes can continue beyond lift in SwiftUI, while the default precise slider stops there.

For a quick return stroke, configure `mountMediaSlider` with `touch: {thumbOnly: true, dragThreshold: "delivered", momentum: {sampling: "delivered"}}`. The [Web slider guide](../ports/web/README.md#let-a-slider-coast-after-lift) explains when to choose this mode. With Playwright Chromium, Firefox and WebKit installed, replay the [recorded packets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-returns-0.3/README.md) in order. Use `--repeat` for the independent recording. These checks compare the settled SwiftUI label after each gesture and the Web input and commit events. They cannot establish the exact frame at which the thumb picked up.

```sh
node site/scripts/replay-slider-returns.mjs
node site/scripts/replay-slider-returns.mjs --repeat
```

For [repeated contacts on the same thumb](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-retaps/README.md), use `--retaps`. This replays all four native recordings in each browser with a virtual clock. It checks that the thumb stays raised across immediate contacts, settles during the longer gaps and leaves the value unchanged. Use the second command to remeasure one archived appearance. For new SwiftUI recordings, run `./scripts/compare-touch --slider-retaps iPhone` and `./scripts/compare-touch --slider-retaps iPad` with Xcode and the simulator runtime installed.

```sh
node site/scripts/replay-slider-returns.mjs --retaps
python3 scripts/measure-slider-retaps.py evidence/interaction/apple-27/slider-retaps/iPhone-light --check
```

To inspect the video, run `python3 scripts/sample-touch.py "$capture/light.mp4" "$capture/light"` and repeat with `dark` in both paths. The reader pairs the visible drags with their numbered input logs and writes control crops and `timeline.json`. Use only the frames listed for that gesture. The reader flags a backwards clock or marker drift over 100 ms. The [iPad A16 study](https://github.com/cloakyard/glassloom/actions/runs/51636406045) uses iPadOS 26.5. These exploratory runs remain separate from the 27.x timing check.

To inspect a SwiftUI menu in light and dark mode, run `./scripts/compare-touch --menus iPhone` or `./scripts/compare-touch --menus iPad`. Each run records taps and slides from the button and from an open row. It includes a disabled command, a lift beyond the last row and a quick release. Check `device.txt` and the video timestamps before comparing frames.

With the site dependencies and Playwright installed, run `node site/scripts/replay-menu-input.mjs "$capture"` on the capture directory. Append `webkit` or `firefox` to change the default Chromium engine. The replay checks the selected command, callback count and whether the menu remained open **before** the separate outside tap. For a smaller download, use the `menu-contacts` artifact. It contains the gesture files, conditions and XCTest logs needed for replay. See the [menu measurements](research.md#sliding-from-a-touch-menu-button) for limitations.

Use `./scripts/compare-touch --tabs iPhone` or `./scripts/compare-touch --tabs iPad` for a SwiftUI `TabView`. In each appearance the fixture taps and holds Routes, drags to Saved and back to Map, then taps and pulls outward at each end. Compare the moving lens with the stationary stripes. The bar can appear at different edges on phone and tablet.

Read `bindings.selection` on delivered events and `afterRelease.bindings.selection` on the final sample when available. Map is 0, Routes is 1 and Saved is 2. Check the settled page in the `Tab result` lines of the XCTest log. An icon changing tint during the drag does not establish when the page changed.

Extract the tab artifact with both appearance folders and their XCTest logs. Run `node site/scripts/replay-tab-input.mjs "$capture" webkit` from the repository root. Substitute `chromium` or `firefox` for the other engines. The replay checks the settled destination, callback count and whether Web committed before release. Use the movies for optical and timing comparisons.

Use `./scripts/compare-touch --sliders iPhone` or `./scripts/compare-touch --sliders iPad` for two 252 pt tracks. The continuous slider starts at halfway. The second has five stops. Match the numbered contact files to the holds, end pull, return, rail presses and stepped drags in the test log. Each `Slider result` reports the continuous value in thousandths and the step from 0 to 4.

Set `capture` to the extracted folder containing `light.mp4` and `light/`. Install FFmpeg, ffprobe, Pillow and NumPy. Run the two checks independently from the repository root. For dark mode replace `light` with `dark` in both paths.

```sh
python3 scripts/sample-touch.py --slider-hold "$capture/light.mp4" "$capture/light"
python3 scripts/sample-touch.py "$capture/light.mp4" "$capture/light"
```

The first command checks the resting cap, visible rail, transmitted stripes, upper rim and released cap. Inspect `hold-rest.png`, `hold-lifted.png` and `hold-released.png` at native scale. Even one held frame can show the optics. The second command measures the four drags. Use only the poses listed in `timeline.json`. Missing markers, a backwards clock or drift over 100 ms can prevent timing comparisons.

Use `./scripts/compare-touch --presentations iPhone` or `./scripts/compare-touch --presentations iPad` to compare a sheet, an alert and a full-screen cover. Watch the stepper change the progress indicator, then check the partial pull and release. The test verifies that the value survives dismissal, cancellation and the cover before Reset clears it.

[SwiftUI simulator captures](https://github.com/cloakyard/glassloom/actions/runs/51584271733) used XCTest touch on build 23F77. With the same 260 pt detent, SwiftUI chose different visible bounds.

| Simulator | Viewport (pt) | Sheet (pt) | Bottom gap (pt) |
|---|---|---|---|
| iPhone 17 · iOS 26.5 | 402 × 874 | 386 × 282 | 8 |
| iPad (A16) · iPadOS 26.5 | 820 × 1180 | 580 × 260 | 270 |

Pulling the title down 42–42.5 pt moved both sheets about 31 pt. The title returned to its original position on release. Treat these as geometry samples. The recording clock can jump between frames. Some contacts belong to a system window, so check the movie and test log alongside the host view’s contact files. [Web sheet detents](../ports/web/README.md#swipe-a-row-and-resize-a-sheet) specify the full visible height, including safe-area padding.

The exploratory studies accept a 26.x simulator when 27.x is unavailable. With XCTest touch input on an iPhone 17 simulator running iOS 26.5, the four-command menu measured about 250 × 208 pt. The raised middle tab measured about 116 × 73 pt on a 274 pt bar. Compare at the same bar width and screen scale. Gaps in the recording can hide the first frames of a tap. Only the dedicated 27.x run counts towards release verification.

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

Use a `GlassCalibration` profile to tune the rendering of every glass surface in one GPUI app. Keep the user’s chosen material strength on the surface or control.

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

- Frost interpolates between Clear, Regular and Frosted, with separate stops for inactive windows. The global refraction scale applies to all lenses. An active pull sheet bypasses frost while refracting. The [group refraction scale](#measure-group-refraction) applies only to multi-member surfaces. A standalone surface keeps a shorter edge ray as its inactive material gets stronger. At the default settings a large surface samples up to 45 pt inward on Clear, 30 pt on Regular and 22.5 pt on Frosted. The reach is capped at 62.5% of the shorter side. Inactive groups, buttons, menus and lifted thumbs keep refraction off.
- Adjust **Inactive refraction scale** with `GlassParameter::InactiveRefractionScale` or the profile key `inactive.refraction.scale`. It multiplies the inactive surface displacement from 0× to 2× and defaults to 1× in older profiles. After scaling, displacement is capped at 62.5% of the shorter side. Inactive groups, buttons, menus and thumbs stay flat. Set it to zero to restore the unbent diffuse treatment without changing active glass. Use `.refraction(false)` to opt out in both window states.
- Surface refraction displaces the backdrop inward. Slider and switch refraction use positive magnitudes for the opposite direction on lift. Zero displacement also leaves the shader’s minifying path. Lengths are in logical points. Brightness is an additive channel offset divided by 255.

**Color separation and pull sheets** use the same [profile settings on Rust and Web](#share-a-glass-profile-between-rust-and-web).

- Set `lift.dispersion` (`GlassParameter::LiftDispersion`) to control the maximum red-to-blue separation on a raised thumb or tab lens. It defaults to 0.2 pt at full lift. Use `surface.dispersion` (`GlassParameter::SurfaceDispersion`) for a single panel, menu or button. It defaults to zero. Both accept 0–1 pt. The split follows the backdrop gradient at curved edges and fades toward the face. A uniform backdrop, a group, an inactive window, Increase Contrast or disabled refraction gives no split. The desktop filter needs a nonzero frost radius.
- Use `GlassSurface::pull_sheet(px(56.))` for a clear sheet moving over live content. Translate the full-size surface inside a clip and keep foreground controls above it. The host owns the drag and outside dimming. The centre stays sharp. The quadratic bend reaches up to `sheet.depth` (`GlassParameter::SheetDepth`, default 25 pt), capped at 1/16 of the width and 1/4 of the height. In the outer quarter, `sheet.dispersion` (`GlassParameter::SheetDispersion`, default 0.8) offsets red and blue from green by a fraction of the bend, including on straight edges. Zero or Increase Contrast removes the colour split. An inactive sheet stays unbent.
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

To try this [paired profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/filter/paired.calibration), load a copy in the [workbench](#try-the-calibration-workbench). Choose **Layers** and switch the system appearance. The inspector shows **32 / 255** in [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/filter/light-load.png) and **255 / 255** in [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/filter/dark-auto.png). The [nine filter settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#filter-by-appearance) show how a softer edge affects overlapping toolbars. These are experimental values. Both controls still default to zero.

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

For a quick comparison, start the [showcase](https://github.com/cloakyard/glassloom/tree/dev/site) with `npm --prefix site run dev` and open `/showcase/calibration/`. The browser uses the same profile keys as Rust. Choose a material and compare the interior, rim and shoulders on tonal steps. Turn on **Increase contrast** to compare against the matching SwiftUI capture. The workbench keeps your finish edits while the system controls saturation, rim width, highlight and halo. **Save profiles** exports both appearances. You can load the result directly in your app.

```rust
use glassloom::{GlassProfiles, gpui::App};

fn load_profiles(text: &str, cx: &mut App) -> Result<(), String> {
    text.parse::<GlassProfiles>()?.apply(cx);
    Ok(())
}
```

To try those edits in the desktop workbench, copy the saved file to `target/glassloom.calibration` and press **L**. Keep a copy of any previous edits first. The browser needs WebGPU or WebGL 2 for live measurements. It can still read and save profiles on an opaque surface.

[Build the calibration workbench for your desktop](https://github.com/cloakyard/glassloom/blob/dev/docs/research.md#build-the-calibration-workbench) from a development checkout. It reads the original macOS captures from the repository.

Compare the recorded SwiftUI capsule above the live Glassloom surface. Select a material, then press **T** to switch between contours and tonal steps. Drag a parameter or use its arrow keys for finer adjustments. Hold the sample button, open the menu and drag the slider and switch to check the control responses. Move focus to another window to see inactive frost. The recorded reference is an active 2× window. For visual checks use the same appearance at 2× with standard contrast and transparency.

Select **Menus** or press **U** to [compare solid menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/menu/finish/README.md). Choose one of six backgrounds or press **T** to cycle. The left image is the SwiftUI window at 1×. Open **Layers** on the right to inspect a real menu. The readings show the face, outer rim and both trigger fills even while the menu is closed. Use **B** to compare with defaults without discarding edits. Press Escape before using workbench shortcuts. Material and variation selectors for the other studies are in the inspector.

In **Menus**, choose **Textures** or press **V**. The left panel stays visible while you drag a parameter. The right side opens a real menu using the same `GlassMenuSurface`. Press **T** to move through stripes, a 7 pt shift, coffee and rasterized text. The preview uses the 157 × 165 pt Mac menu bounds. The interactive menu sizes itself to the local font. With Reduce Transparency on, both use the solid fallback.

| Parameter | Profile key | Default | Effect |
| --- | --- | --- | --- |
| `MenuOpaqueTint` | `menu.opaque.tint` | 1 | Move the panel from neutral at 0 to its measured color response at 1. |
| `MenuOpaqueRim` | `menu.opaque.rim` | 1 | Move both edges from the face color at 0 to the measured highlight at 1. |
| `MenuOpaqueClosed` | `menu.opaque.closed` | 19/255 | Blend the resting trigger toward black in light mode or white in dark mode. |
| `MenuOpaqueOpen` | `menu.opaque.open` | 42/255 | Set the blend while the menu is open. Both trigger settings accept 0 through 1. |
| `MenuPanelRadius` | `menu.panel.radius` | 13 pt | Set a radius from 0 to 16 pt for solid and live panels and their shadows at every depth. |
| `MenuFrostScale` | `menu.frost.scale` | 1 | Multiply the shared frost radius for menus by 0 through 2. |
| `MenuRefractionScale` | `menu.refraction.scale` | 1 | Multiply active menu displacement by 0 through 2. Inactive windows keep displacement off. |
| `MenuSaturationScale` | `menu.saturation.scale` | 1 | Multiply shared saturation by 0 through 2. The result caps at 2. |
| `MenuShadowOpacity` | `menu.shadow.opacity` | 41/255 | Set shadow opacity from 0 to 1 for live and solid panels. |

Use **Textures** for the three optical scales and the current appearance’s `menu.light.brightness` or `menu.dark.brightness`. Brightness offsets compensate for the popup shadow, which darkens the sampled backdrop. Both modes expose radius and shadow. Older profiles use the defaults for omitted settings. Enter fractions as decimals in the profile file. The four opaque settings leave live glass unchanged.

To match a custom accessory, resolve colors from the same window profile. The foreground includes its alpha. Draw it over the returned fill.

```rust
let profiles = GlassProfiles::current(cx);
let appearance = window.appearance();
let [face, rim] = profiles.opaque_menu_colors(appearance, Some(background));
let [fill, foreground] =
    profiles.opaque_menu_trigger_colors(appearance, Some(background), is_open);
```

Under **Apply edits to**, select **Both** to change a parameter in both appearances, or **Light** or **Dark** to edit just the current appearance. The latter follows the window. A suffix on a parameter marks a value that differs across appearances. **R** resets all parameters in the selected scope.

**B** toggles the defaults without losing edits. **S** saves both edited profiles to `target/glassloom.calibration` even while comparing defaults. **L** reloads the file and selects the current appearance for editing if the profiles differ, or **Both** if they match. Append `-- path/to/file` to select a different save and reload path. The app starts with defaults. A failed reload leaves the previous profile intact.

To try an exaggerated reflection, copy the [sample profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/finish.calibration) to the workbench’s save path and press **L**. Compare with the [2× dark appearance capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/finish.png). Keep a separate copy of any edits you want to retain.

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

# WebGPU and WebGL 2 with Playwright Chromium
python3 scripts/verify-web-glass.py --calibration target/glassloom.calibration --report target/web-results.json
```

#### Replay slider motion

For an offline comparison of [60 Mac recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-depth/README.md), run `python3 evidence/interaction/apple-27/ordered-depth/review.py` with NumPy and Pillow installed. Open `target/slider-response.html`. **Redraw** compares the same callback before and after automatic frame requests. **Tracking** compares a direct drag with `.smooth_tracking(true)`. Change the queue depth to inspect both smooth runs. The slider under the menus moves all three recordings to the same time relative to the selected command.

In the [workbench](#try-the-calibration-workbench), press **M** or choose **Slider**. Pick **Fast drag** from the phase menu, then press **P** to play or pause. Playback starts at ¼×. Use **[** and **]** to step through SwiftUI frames or drag the timeline to a specific millisecond. Seeking pauses playback.

Pause during a reversal and adjust `thumb.stretch` or `slider.growth`. The live thumb carries its current stretch and the rate of change into a turn or release. The value still follows the pointer. Press **B** to compare the same instant with the defaults. The [edited example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/motion/edited.png) exaggerates both settings to make the change easy to see.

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
- **Rim** measures the span between the dark edges of the lifted glass. **White** measures the solid thumb across its middle. The workbench reports differences only when both recordings show the same feature. The live box describes geometry. The [paused captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#switch-motion-playback) show how that differs from the visible pixels.

For a color comparison, pause late in **Lift** before the first drag. The 2× reference uses a 52 × 32 pt lens. Keep that geometry and vary the finish. Save the client area without resizing. The `--held` check measures the upper and lower arcs, flanks and interior against SwiftUI. Omit it for moving frames. The macOS 26 fit uses a 50 × 30 pt lens and has separate stationary captures in the [control replay](research.md#desktop-pointer-tracking).

```sh
python3 scripts/verify-calibration-motion.py --capture target/held.png --study switch --held
python3 scripts/verify-calibration-motion.py --capture target/turn.png --study reduced-switch --appearance dark
```

For custom timelines, start with `GlassSwitchThumb::new(checked, time)`. Pass the committed value to `press_at`, the preview side to `drag_at` and the resulting value to `release_at`. Each takes a Boolean, an `Instant` and a `GlassSwitchMotion`. Use `Glass` for the lifted lens, `Slide` for macOS reduced travel with a white thumb and `Instant` for an immediate jump. Save a copy after each input. Calling `sample_at(time)` on a saved state returns a `GlassSwitchFrame` with `size(&profile)`, `offset()` and `paint(center, window, &profile)`. The center argument is the track center. Use `GlassSwitch` for interactive input, focus and accessibility.

#### Measure group refraction

Press **G** or choose **Stripes** in the [workbench](#try-the-calibration-workbench). The live specimen uses a `GlassToolbarGroup` with two 44 pt circular buttons, an 8 pt gap and 32 pt joining spacing. The [Mac recordings](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refraction/scroll-repeat) move the stripes 64 pt forward and back. Playback matches the stripe position visible above the glass in each window. **P** pauses or resumes, **[** and **]** step by SwiftUI frame, and the phase menu jumps to each 32 pt period. Use this view to compare the bend as a stripe crosses an edge. Each run has its own presentation clock.

Adjust **Group refraction scale** or set `GlassParameter::GroupRefractionScale` in your profile. A surface with two or more members multiplies `surface.refraction` by `refraction.scale` and `group.refraction.scale`. The group multiplier accepts 0 to 2 and defaults to 1, including in older profiles. Set it to zero to check the group without refraction. Single surfaces, standalone buttons, menus and lifted thumbs keep their previous values.

Tune a shared toolbar separately with **Group highlight scale** and **Group rim width scale**. The first multiplies `highlight.scale` and controls the directional crest, including color reflected from beyond the rim. The second multiplies `rim.width.scale` and controls how far that reflection extends inward. The combined values stay within 0–2 and 0.25–2 respectively. Both multipliers default to 1, including when reading older profiles. The edits affect active groups. Standalone buttons and other controls keep their shared finish.

To tune [color through overlapping groups](research.md#color-through-overlapping-toolbars), choose **Layers** and adjust the three group multipliers below. They affect active groups and default to 1. The product with the shared setting stays within 0 to 2. Loading an older profile keeps its shared values.

| Workbench control | Profile key | Rust parameter | Effect |
| --- | --- | --- | --- |
| Group frost scale | `group.frost.scale` | `GroupFrostScale` | Scales the blur radius from the material curve and `frost.scale`. |
| Group saturation scale | `group.saturation.scale` | `GroupSaturationScale` | Scales `saturation`. At zero the face loses its color. |
| Group halo scale | `group.halo.scale` | `GroupHaloScale` | Scales `halo.scale` independently of the narrow highlight. |

For example, these settings soften the highlight and broaden the rim in dark windows. Load them in the workbench or use `GlassParameter::GroupHighlightScale` and `GlassParameter::GroupRimWidthScale` on `profiles.dark`.

```text
glassloom-calibration-v2
dark.group.highlight.scale=0.75
dark.group.rim.width.scale=1.25
```

Setting the group highlight to zero leaves the broad glow and the refracted face. Switching refraction off removes the outward color sample. The directional crest still responds to the highlight control. Increase Contrast keeps the system finish.

For finer control, keep the group scale at 1 and try the [edge profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/group-edge/tuned.calibration). Pass a copy of the file as the workbench path and press **L**. **B** compares with the original rendering at the same position. The four group settings below range from 0 to 1 and default to 0. Older profiles inherit those defaults.

| Parameter | Profile key | Effect at 1 |
| --- | --- | --- |
| `GroupEdgeFalloff` | `group.edge.falloff` | Changes how displacement decays near the edge. Mixed circles share part of the largest radius at the outermost edge. |
| `GroupEdgeFilter` | `group.edge.filter` | Softens fine detail where the ray changes fastest. The filter fades out 2 pt inside the glass. |
| `GroupEdgeDiffusion` | `group.edge.diffusion` | Softens the refracted detail and spreads the outward reflection up to 2 pt inside the rim. |
| `GroupShadow` | `group.shadow` | Casts a soft shadow below the group. It fades to zero within 10 pt of the contour, even on a vertical toolbar. |

The inspector adjusts each setting in steps of 1/255. The effects peak at Regular and fade toward Clear and Frosted. Inactive windows, opaque surfaces and increased contrast suppress them. Falloff, filtering and diffusion require refraction. The [edge measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-edge-control) cover pairs and mixed trios.

To compare moving highlights, load the [diffusion profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/diffusion/diffusion.calibration) with **L** and press **A** for Layers. Use **B** to compare the upper arcs with the original. In your app, `profile.set(GlassParameter::GroupEdgeDiffusion, 1.)?` applies to grouped glass using that profile. To limit it to dark mode, use `dark.group.edge.diffusion=1` in a paired profile. [Motion and overlap measurements](research.md#diffusion-at-the-group-edge) explain why it stays off by default.

To isolate the shadow, load the [shadow profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/shadow/shadow.calibration) and press **A** for Layers. Compare the area below the right pair with **B**. In your app, use `profile.set(GlassParameter::GroupShadow, 1.)?`. The shadow works with `.refraction(false)` and respects the parent clip. Allow 10 pt of clearance around the group to see the entire effect. The [photo comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-shadow) also shows how a later group picks up this shadow.

If you construct a patched `gpui::GlassLens` directly, use `group_edge: Default::default()` for the original behavior. For custom values, use `gpui::GlassGroupEdge::new(falloff, filtering).with_diffusion(spread).with_shadow(amount)`. The two-argument constructor keeps both diffusion and shadow off. Direct `GlassGroupEdge` literals need `diffusion: 0` and `shadow: 0` to retain their previous appearance.

Press **T** for **Sweep**. Read left to right across the rows. Each sample moves the background by 2 pt. The last sample returns to the starting stripe pattern. Use **B** to compare defaults and **S** to save your edits. For measurement, keep the window active at 2× with standard contrast and transparency. Move the pointer off the glass and save the full client area as a PNG at its original resolution, without color conversion.

```sh
python3 scripts/verify-calibration-stripes.py --capture target/sweep.png --appearance light
python3 scripts/verify-calibration-stripes.py --check-recorded
```

Use `--appearance dark` for the dark reference. The [measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#group-refraction) report the left and right edges separately, starting 0.25 pt inside each edge and moving inward in 0.5 pt steps. A positive value means an inward shift. Check the mean and maximum displacement errors alongside the face and rim color errors. The change scores compare neighboring positions. They do not measure frame timing.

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

With the bundled recordings, the SwiftUI row appears only for matching photographs at an 8 pt gap and a shift of 0, 32 or 64 pt. The [workbench capture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/layers/workbench.png) shows both orders. The source Mac captures are converted to sRGB for display and measurement. To add reference images for text and other gaps, [capture a native layer sweep](#capture-a-native-layer-sweep). The [layer measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#overlapping-toolbars) separate single groups, intersections and the effect of swapping the order.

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

The first command writes `layer-sweep-linux.json` alongside the Mac captures. It compares the original, fully filtered, paired and shadow-only profiles. The shadow score measures each renderer’s change from its own bare backdrop, 1 to 10 pt outside the lower arcs. In the workbench press **A** for Layers, **T** for the gap sweep and **N** for each stop. **D** changes the backdrop. The reference row appears only at the captured step and gap. Without `GLASSLOOM_LAYER_REFERENCE` the workbench uses the bundled photo references. See the [Linux measurements and capture instructions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/calibration/README.md#paired-layer-sweep).

### Replay the preference comparison

Run `./scripts/compare-preferences --paired` on a 2× Mac with the same OS build as the recorded reference, standard contrast, Reduce Transparency off and Reduce Motion off. It captures the app’s opaque setting across 21 strengths on two backgrounds in each appearance. The desktop settings stay unchanged. Keep the window in front. Regrade the saved comparison with `python3 scripts/verify-paired-opaque.py evidence/macos/preferences/paired --check-recorded`.

Run `python3 scripts/verify-preferences.py evidence/macos/preferences --check-recorded` with Pillow and NumPy for an offline comparison. The [recorded results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/preferences/results.json) include all three native styles, the neutral steps, the rim and idle recovery.

The optional live command `./scripts/compare-preferences --change-system-settings` temporarily changes the desktop-wide Liquid Glass tint and Reduce Transparency. Use a 2× English macOS 27 session with standard contrast, Reduce Motion and Reduce Transparency off, Xcode, Accessibility and window capture permissions. Leave the windows undisturbed. The runner records the original settings, restores and reads them back on exit, then grades the new captures. After a forced shutdown check the original values in `target/glass-preferences.*/settings.json`.

## Test surface recovery

The patched renderers automatically handle a replacement backing layer on Metal and a lost surface on Linux. Keep your view state in the application.

Run the [surface recovery study](research.md#drawing-surface-recovery) from the checkout. Use a 2× Mac with the same capture permissions as the native comparisons, standard contrast and transparency, and Pillow and NumPy installed. The Linux commands use the Docker window environment.

```sh
./scripts/compare-recovery
./scripts/compare-linux --surface-loss
GLASS_APPEARANCE=dark ./scripts/compare-linux --surface-loss
```

Each command prints the capture directory. The [verification script](../scripts/verify-recovery.py) compares two chart positions before and after replacement, repeats at a larger size and checks the return to the original dimensions. The Mac test requests new Metal layers and records native SwiftUI alongside GPUI. The Linux fixture injects a loss into the next acquisition and checks the real replacement surface.

In [0.3 development](#try-glassloom-03), Linux also injects `Outdated` and `Suboptimal`. Set `GLASS_SURFACE_ROUNDS=6 ./scripts/compare-linux --surface-loss` for 108 checks per backend and scale. The replay waits for presentation and reads each recovered image once. Run [the archived replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview) to regrade the 60 archived replacement comparisons. GPU device loss and hardware Vulkan still need separate tests.

## Platform support

Use this matrix to choose a preview backend. Follow the setup instructions for [macOS](#prepare-the-macos-metal-preview), [Windows](#try-windows-d3d11), [Linux](#use-the-linux-wgpu-port) or [Web](#run-the-web-preview). The archived checks cover the configurations listed here. The [component inventory](components.md) tracks individual SwiftUI behaviors.

| Platform | Rendering and appearance | Input and accessibility | Performance |
| --- | --- | --- | --- |
| macOS Metal | Live glass, Clear, Regular and composed Frosted. SwiftUI comparisons on an M2 Max at 2×. | Pointer, keyboard and selected accessibility actions, including AXSlider. Screen reader announcements remain open. | [32 runs at 1080p and 4K](research.md#metal-frame-times). No idle submissions. All runs exceeded the p95 latency budget. |
| Linux wgpu | Cargo selects the Linux renderer. X11 and Wayland on Mesa llvmpipe at 1× and 2× in light and dark. | Keyboard, AT-SPI actions and slider interruption checked. Check spoken feedback in the guest. | [Ubuntu ARM64 in UTM](#ubuntu-arm64-in-utm) with lavapipe is the 0.3 target. Physical GPU timing, touchscreens and monitor changes are follow-ups. |
| Windows | Opaque by default. Opt-in D3D11 glass passed [18 WARP readbacks](https://github.com/cloakyard/glassloom/actions/runs/49068128200) against SwiftUI, including high contrast and inactive windows. | The 96 DPI light Settings replay matched 13 SwiftUI states. Keyboard and selected [UI Automation checks](#windows-assistive-controls) cover focus and text. Screen reader and physical input checks remain open. | Physical GPU timing remains open. |
| Web prototype | [Glass in motion](../site/src/pages/showcase/layers.astro), [Place Library](../site/src/pages/showcase/library.astro) and [Settings](../site/src/pages/showcase/web.astro) with an app-provided backdrop, WebGPU, a WebGL 2 fallback and an opaque mode. The Web module ships separately from the desktop crates. | Keyboard, pointer and [emulated touch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/library.json) in Chromium, Firefox and WebKit. [Orca and zoom](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/access.json) cover the Library on X11. [Pinyin](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/ime.json) covers Chromium and Firefox. Physical touch remains open. | Chromium software comparisons cover [WebGPU capsules](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json), [WebGL 2 capsules](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/webgl/results.json) and [scrolling, overlap and scaling](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/motion/results.json). [M2 Max](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/README.md) covers Chromium and WebKit queue timing and recovery. Mobile hardware remains open. |

### Recheck the archived comparisons

A development checkout contains source, runnable examples and the small set of fixtures needed by the workbench and active checks. For routine checks, use Node.js with the site dependencies installed, Python 3.11 or later, Pillow and NumPy. Run from the repository root.

```sh
python3 -m venv target/glass-python
target/glass-python/bin/python -m pip install 'Pillow>=10.1' numpy
PYTHON=target/glass-python/bin/python ./scripts/check-preview
```

The preview suite covers component status, API contracts, motion and renderer behavior. To reproduce a historical measurement, follow the linked report at its pinned revision. For commands in this guide that refer to an `evidence/` path, restore only the named files or study directory first. For example, to inspect the first display movement after an idle period, run the following commands.

```sh
python3 scripts/restore-study.py --fetch evidence/performance/metal/paired-photo/live/reverse-chelsea-120.json
python3 scripts/presentation_trace.py evidence/performance/metal/paired-photo/live/reverse-chelsea-120.json --step 73
```

The helper uses local Git objects when available. In a shallow clone, `--fetch` allows a temporary filtered download. Existing files with different contents stop the restore. Delete the restored files after review. Older commands such as `--check-recorded` may require additional inputs listed in the study. The [original full replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/scripts/check-preview) belongs to the archived revision.

For a fresh comparison, use the [SwiftUI setup](#compare-a-change-against-swiftui) and run `./scripts/compare-native`, `./scripts/compare-pointer` and `./scripts/check-slider-access` on a Mac with the necessary capture and accessibility access. For Linux, run `./scripts/compare-linux` and `./scripts/compare-linux --slider` in Docker, then repeat each with `GLASS_APPEARANCE=dark`. See [the Linux setup](#use-the-linux-wgpu-port) for the separate dependency and platform requirements.

### Where the backdrop comes from

Both experimental desktop previews sample content that GPUI has already painted into the window. Neither asks the compositor to blur what is behind the app.

On Linux, the wgpu renderer limits backdrop copies to the control bounds and [draws directly into the window](research.md#direct-linux-rendering) on readable Vulkan surfaces. On Windows, opaque surfaces stay the default; with the `windows-glass` feature the D3D11 pass copies the window backdrop under the same sampling rules. WARP readbacks and copy counts already match Metal, so the remaining parity work is hardware verification - optics, clipping, resize, display scaling and presentation latency - not GPUI surface access or backdrop permissions. See the [Windows readbacks](research.md#native-windows-readback), [backdrop copies](research.md#windows-backdrop-copies) and [platform evidence](roadmap.md#platform-evidence).

### Replay the Metal shader

The development renderer shares backdrop copies between independent controls. The [Metal backdrop study](research.md#sharing-metal-backdrops) compares it with a separate crop for each lens and with full-window copies. To repeat it in a development checkout, use a Mac with Metal, Xcode and Rust, plus a Python environment with NumPy and Pillow. No display recording permission is needed.

```sh
./scripts/replay-metal target/metal-motion
```

The command builds the GPUI probe, checks the generated bindings and renders [moving button and toolbar backdrops](research.md#replaying-the-metal-shader-on-moving-backdrops) at 2×. Inspect `results.json` for button scores, `toolbar.json` for the face, rim, reflection and shadow, and `regions.json` for the earlier per-lens copies. The `batches.json` report records the new copy sizes, pass counts, paired GPU samples and pixel differences from both ordered references. These GPU samples exclude presentation. Keep using the frame study below for latency and dropped updates.

To check the live renderer, leave the test window in front and Increase Contrast off. The probe respects the current Reduce Transparency setting for the component tests. Run these commands from the same checkout after the replay.

```sh
python3 scripts/metal-window.py target/metal-motion --capture "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe"
python3 scripts/metal-window.py target/metal-motion
```

The probe opens four 960 × 540 pt windows in turn. The first three show the same moving photo and 24 labeled controls with opaque backgrounds, independent glass or a shared group per row. With Reduce Transparency on, all three should record zero glass copies. The fourth window submits explicit GPUI lenses to exercise the renderer even on a virtual Mac that always requests a solid background. This fixture leaves the system setting and component policy unchanged.

Each drawable records lens count, copies and source pixels. The check compares the GPUI lenses to the offscreen plan at the same backing scale and rejects submissions in the last second at rest. Use the [release build on a physical Mac](#measure-frame-times) for presentation timing.

Compare `shadow.json` with `toolbar.json` to see the effect of setting `GlassParameter::GroupShadow` to 1. The lossless `*-shadow.webp` files store the decrease in each RGB channel. Subtract them from the corresponding toolbar strips to recover the shaded frames.

Inspect `layers.json` for the two isolated pairs and both paint orders, with and without the shadow. The host draws the first pair’s symbols before the next pair samples the scene. The `stripes.json` report measures displacement, rim color and motion in four layouts along both axes.

On any supported host, run `python3 scripts/verify-button-reflection.py` to regrade the earlier Metal and Windows captures and verify the Linux motion recordings. Run `python3 scripts/verify-toolbar-reflection.py` to reconstruct and regrade the [group reflection comparison](research.md#reflections-on-grouped-controls), including every crop in the viewer. The archive keeps the previous Metal samples and lossless per-channel XOR differences for the revised shader.

The [overlapping toolbar replay](research.md#both-paint-orders-in-motion) draws the glass, symbols and foreground mark in one GPU submission per view. Read `travel.json` to inspect the change at the crossing as the gap varies. The top half of each `*-travel.webp` contains the 33 positions in both orders. The lower half stores the differences needed to recover the shadow pass with a bitwise XOR.

Run `python3 scripts/verify-layer-color.py` to regrade the Metal captures against SwiftUI and check the moving crossings. The [portable shader commands](#measure-moving-button-exposure) also check the same crossings against Metal. Use `--hlsl` to include the generated Windows shader.

## Measure frame times

[Group toolbar buttons](#group-two-toolbar-buttons) when their edges should merge. Each button keeps its action and hit area. Use separate surfaces when a later button should refract an earlier one.

### Read the toolbar comparison

On an Apple M2 Max running macOS 27.3.1, sharing one surface per row of eight buttons reduced p95 GPU time from **2.67 to 2.15 ms**. The corresponding p95 times to screen were **40.37 and 37.44 ms**. Both layouts drew 24 buttons over a moving photo at 4K with 120 Hz requested.

- **GPU time** covers Metal command execution. At p95, 95% of measured submissions finished within the reported time.
- **Time to screen** starts at the scene update and ends at its first reported presentation. It includes scheduling and presentation delay. A 120 Hz request gives a one-refresh target of 8.33 ms. Both layouts missed it.

Each layout ran once after 24 warm-up updates. The 4K window extended past the display edges with all controls visible. [Change the workload](https://glassloom.cloakyard.com/#performance) or [inspect the recorded runs](research.md#metal-frame-times).

### Run the Web study on dev

From a full checkout of `dev` with Node.js LTS, build into a new directory. To test an extracted development ZIP, skip the build and replace `../frame-preview` with the path to its `glassloom-web` directory. The [browser study](../site/scripts/measure-frames.mjs) moves the same photo one CSS pixel per update behind 1, 8 and 24 controls at 2×. It compares opaque buttons, individual glass and shared rows at 1080p and 4K.

```sh
npm ci --prefix site
node site/node_modules/playwright/cli.js install chromium
node ports/web/build.mjs ../frame-preview
node site/scripts/measure-editor.mjs ../frame-preview --frames=24 --software
```

Repeat the last command with `--full` to compare full-frame rendering with the default overlay. Keep the adapter and update count the same. Omit `--software` to try Chromium’s default adapter. Choose 1 to 144 updates per layout. With at least 20 updates the report includes p95 alongside the median.

Omit `--frames` for the [editor study](../ports/web/README.md#measure-the-editor) at 390 × 740. It measures artwork uploads, editor changes and idle work. To compare motion with the SwiftUI recordings, run the [dock spring study](research.md#spring-travel-in-the-web-dock) separately.

The study allows up to three outstanding frames. `backpressureMs` measures time waiting for a free slot before starting the next update. Read `scheduleMs` from that update to the start of backdrop painting. `paintMs` covers the canvas call and `encodeSubmitMs` covers the remaining host work through submission.

`updateToCompletionMs` ends when JavaScript observes the WebGPU queue or WebGL 2 fence completing. `completionDelayMs` includes queueing and callback delay after submission. `intervalMs` measures animation callback spacing. These browser signals cannot establish when pixels reached the screen. Check `idleDraws` and `idlePaints` for zero over 32 idle callbacks.

### Run the Metal study

Use a full Glassloom checkout on a 2× Mac with a 120 Hz capable display, Xcode and a graphical session. The probe lives in the repository, outside the starter app. From the checkout root, run the following commands. Leave the 32 test windows active and uncovered as they open in sequence.

```sh
./scripts/prepare
cargo build --locked --release --features presentation-trace
python3 scripts/frame_study.py target/my-frame-study --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/frame_study.py target/my-frame-study --check-recorded
```

Use a new output directory for each capture. To verify the saved results on any platform, run `python3 scripts/frame_study.py evidence/performance/metal/27.3.1 --check-recorded` from a full checkout. Use `python` on Windows. Expect `Verified 32 Metal frame studies`.

### Check Metal paths and Web materials

For path-heavy scenes on Mac, run `./scripts/prepare` before rebuilding 0.3. On supported Apple silicon GPUs the renderer uses tile memory for the 4× multisample attachment. It keeps the resolved texture available for subsequent draws. Other devices keep the private attachment. The [allocation comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transient-paths/README.md) tests reuse and resizing. The [upload comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/path-upload/README.md) checks clipping, overlaps and buffer growth.

The [chart comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/path-scenes/README.md) adds a clipped vector chart beneath 24 controls and records both the time to encode the path pass and the time to display. Regrade the saved runs on any platform with Python 3. Open `target/path-performance.html` to compare [compact geometry](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/compact-paths/README.md), direct uploads and tile storage. The compact layout stores the color and clip once per path. Pick a drawable size, requested rate, launch order and layout, then scrub through the 120 updates.

```sh
python3 scripts/path_frames.py evidence/performance/metal/path-scenes --check-recorded
python3 scripts/path_frames.py evidence/performance/metal/path-scenes/targets --check-recorded
python3 scripts/path_frames.py evidence/performance/metal/path-scenes/uploads --check-recorded
python3 scripts/compact_frames.py evidence/performance/metal/compact-paths --check-recorded
python3 evidence/performance/metal/compact-paths/check.py
python3 evidence/performance/metal/path-scenes/review.py
```

To compare [Web material preparation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-materials/README.md) from a full checkout with the site dependencies and Playwright installed, run `node site/scripts/test-material-preparation.mjs c42ee5a58`. Add `--time` to measure CPU work on a quiet host. Use the [Web frame study](#measure-frame-times) separately for rendering costs.

### Compare Mac display links

Build the optimized probe using the [Metal study instructions](#run-the-metal-study). Quit other demanding apps and let the foreground windows run without typing or scrolling. Each capture needs a fresh output directory. Use the same binary throughout, an active 2× light window, standard pacing and three synchronized drawables. Regrade the [recorded clocks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/display-links/README.md) and [rejected layer experiment](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/layer-reuse/README.md) on any host.

```sh
python3 scripts/metal_link.py evidence/performance/metal/display-links --check-recorded
study=evidence/performance/metal/layer-reuse
python3 "$study/review.py" | diff -u "$study/summary.json" -
```

To compare redraw work after input, set `BEFORE` and `AFTER` to absolute paths to two separately built probes with presentation tracing enabled. The [32-trial study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-repeats/README.md) uses both launch orders. It checks every measured image, records the GPU cost of repeats and reports the delay from event enqueue to first presentation.

```sh
python3 scripts/ordered_wheel.py evidence/performance/metal/ordered-repeats --check-recorded
python3 scripts/ordered_wheel.py target/wheel-comparison --capture "$BEFORE" "$AFTER"
```

For new captures, run the clock series first. The subsequent layer experiment intentionally exercises a known failure. Its strict check exits with an error if any measured scene never reaches the display, timestamps conflict or the last second includes an idle submission. Keep failed traces for diagnosis. The recorded layer experiment failed this check in both launch orders.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/metal_link.py target/my-links/driver --capture "$probe"
python3 scripts/metal_link.py target/my-links/driver --check-recorded
for order in forward reverse; do
    root="target/my-links/$order"
    set --
    if [ "$order" = reverse ]; then set -- --reverse; fi
    python3 scripts/check-layer-reuse.py "$root/reuse-60.json" "$root/reuse-120.json" \
        --before "$root/recreate-60.json" "$root/recreate-120.json" \
        --capture "$probe" "$@" --output "$root/results.json"
done
```

The clock experiment requires macOS 14 or later. It compares the normal GPUI clock with two [Core Animation frame latency preferences](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/preferredframelatency). These are requests. Use the drawable presentation times to check actual latency. The probe records which submissions consumed the callback's drawable and counts any ordinary acquisitions separately. The 48 windows cover 1080p and 4K, independent and shared lenses, 60 and 120 Hz requests and both launch orders. The experimental driver exists only in builds with `presentation-trace`. It does not change the clock in a consumer app.

The layer experiment sends 144 local wheel events per window under 24 independent controls at 1080p. It counts accepted redraw hints, actual AppKit callbacks and display-link creation and disposal. The comparison keeps the display link running during transaction presentation for half the windows. This path is restricted to the probe. The grader requires all 120 measured updates to appear in order and checks the last second for idle submissions.

The [queued variant](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/layer-reuse/queued/README.md) keeps the link and changes how the drawable reaches the display. Use `--queued` without `--before` for this separate experiment. It displayed every measured update on this Mac, but the 120 Hz trials produced only 59.5–60 updates per second. Check the rate alongside the number of distinct displayed scenes.

Use `--ordered` to measure the [0.3 preview input path](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-input/README.md). For the opposite launch order, add `--reverse` and choose a new directory. Compare the actual displayed rate with input-to-display latency. A complete sequence can still arrive late. The optional `--min-rate-percent 95` check fails when either the update rate or the rate of distinct displayed images falls below 95% of the request. The [recorded slow case](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-input/held-callbacks/forward/results.json) presented every change at only 40 Hz.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
root=target/my-links/ordered
python3 scripts/check-layer-reuse.py "$root/60.json" "$root/120.json" --ordered --min-rate-percent 95 --capture "$probe" --output "$root/results.json"
```

### Check a resized window

Use two release probes with the same presentation instrumentation. The frame probe at `e11186388` accepts intermediate widths and still uses the earlier snapshot planner. The planner changed in `1d67098a4`. Use separate build directories and run `./scripts/prepare` in each checkout.

```sh
python3 scripts/resize_study.py target/my-resize-study --capture "$BEFORE_PROBE" "$AFTER_PROBE"
python3 scripts/resize_study.py evidence/performance/metal/resize --check-recorded
```

The 16 captures compare 24 independent buttons at 1920 × 1080 and 1918 × 1078 in both launch orders at 60 and 120 Hz. Keep the probe windows active. The grader checks actual drawable sizes, copied pixels, callback order and idle submissions. To check the order of overlapping lenses on a moving striped backdrop, run `./scripts/replay-metal` and inspect the `resize-` entries in `batches.json`.

### Measure Metal backdrop transfers

The [paired study](research.md#copying-only-the-pixels-a-lens-can-read) compares two ways of refreshing the same texture. Run the first two commands on any host to recheck the archived results. For a fresh run, use a Mac with Xcode, Rust, NumPy and Pillow. The offscreen test leaves other apps in focus.

```sh
python3 scripts/transfer_report.py evidence/performance/metal/transfers --check-recorded
python3 scripts/transfer_report.py evidence/performance/metal/transfers/repeat --check-recorded
./scripts/replay-metal target/my-transfers --transfers-only
python3 scripts/transfer_report.py target/my-transfers
```

Inspect `margins.json` for stale pixels and `transfers.json` for individual GPU timings. The report groups the medians by which path ran first. Each measured pair uses the same backdrop position. A passing replay requires exact RGB and unchanged transfer sizes on the aligned 4K control. Timing gains can vary.

To measure presentation separately, build release probes from `9abdc983e` and `5f03e3e6a` in separate checkouts, following [the Metal build steps](#run-the-metal-study). These revisions isolate the transfer change from the animation queue change. Run the following commands with both executable paths set and the display free for 64 foreground windows. Keep the active window uncovered. A focus interruption stops the study.

```sh
python3 scripts/blit_study.py target/my-live-transfers --capture "$BEFORE_PROBE" "$AFTER_PROBE"
python3 scripts/blit_study.py target/my-live-transfers --check-recorded
python3 scripts/blit_report.py target/my-live-transfers --offscreen target/my-transfers
```

To regrade the [saved display study](research.md#copying-only-the-pixels-a-lens-can-read) without launching a window, run the following from the checkout root. It verifies the captures and launch order, then compares each transfer size with both offscreen runs.

```sh
d=evidence/performance/metal/transfers
python3 scripts/blit_report.py "$d/live" --offscreen "$d" --offscreen "$d/repeat" --check-recorded
```

Check the direction in each order before describing a speedup. Report GPU p95 and update-to-screen p95 separately. Check the number of presented updates, idle submissions and missing callbacks even when a timing improves.

To check the frame queue on its own, run `python3 evidence/performance/animation-requests/measure.py` after `./scripts/prepare` and `cargo fetch --locked`. The replay uses a temporary Cargo project, the locked version of SmallVec and the queue methods from the prepared development source.

### Compare presentation policies

Use the same Mac setup for the next run. Each capture uses synchronized triple buffering and records the time spent waiting for a drawable. Compare the same resolution, number of controls, grouping and requested rate.

```sh
python3 scripts/frame_study.py target/confirmed-study --pacing confirmed --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/frame_study.py target/confirmed-study --pacing confirmed --check-recorded
python3 scripts/frame_study.py target/confirmed-study --pacing confirmed --check-recorded --compare-standard target/my-frame-study --require-budget
```

The last command rechecks both sets of traces and writes `target/confirmed-study/comparison.json`. Each delta is confirmed minus standard, in milliseconds. Negative values mean lower p95 latency, GPU time or drawable wait for that case. Use fresh recordings from the same setup.

The budget check uses the unrounded samples. It exits unsuccessfully if any confirmed case misses the one-refresh p95 budget, loses an update, lacks a measured presentation callback or submits work in the idle second. A repeat of an older scene after a newer one is a replay error even without this flag. Both [macOS 27.3.1 policies](research.md#waiting-for-presentation-confirmation) missed the latency budget. Regrade the matching traces, including drawable wait, with the following commands.

```sh
python3 scripts/frame_study.py evidence/performance/metal/27.3.1 --check-recorded
python3 scripts/frame_study.py evidence/performance/metal/27.3.1-confirmed --pacing confirmed --check-recorded
python3 scripts/frame_study.py evidence/performance/metal/27.3.1-reverse/confirmed --pacing confirmed --check-recorded
python3 scripts/frame_study.py evidence/performance/metal/27.3.1-reverse/standard --check-recorded
python3 scripts/wheel_pacing.py evidence/performance/metal/wheel --check-recorded
```

The last command checks [synthetic AppKit wheel input](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/wheel/README.md) in both launch orders. It compares the current confirmed policy with an experimental change kept outside the renderer. Inspect the gaps between distinct presentations, including `interval_p95_ms`, alongside delivery rate and latency. All measured updates reached the screen even when the gaps grew.

To try the policy in an app, apply it after opening the window, outside render, layout and paint.

```rust
use glassloom::GlassFramePacing;

let supported = handle.update(cx, |_, window, _| {
    GlassFramePacing::Confirmed.apply(window)
})?;
```

On Metal, a positive presentation timestamp stops speculative redraws of the unchanged scene. A new scene, drawable resize or replacement layer invalidates the confirmation. Explicit presentations and dirty frames still draw. Missing or zero timestamps keep the usual GPUI fallback. This policy disables the early `request_glass_frame` hint. Use `GlassFramePacing::Standard` to restore the default. Other backends return `false` and keep their scheduler.

## Choose Metal buffering

GPUI uses three drawables by default. Keep that setting for general use. For windows with a small number of shared surfaces, test `GlassBuffering::Double` to see whether a shorter queue reduces the time to presentation. The setting applies to every element in that window. With standard pacing, `request_glass_frame` works with either drawable count. Smooth slider tracking has a separate limit on queued animation ticks. On unsupported backends `apply` returns false and leaves the window alone.

```rust
use glassloom::GlassBuffering;

// After cx.open_window returns a handle
let enabled = handle.update(cx, |_, window, _| {
    GlassBuffering::Double.apply(window)
})?;
```

Call this outside render, layout and paint. `GlassBuffering::Triple.apply(window)` restores the pinned GPUI default. Both settings preserve display synchronization.

The [ordered input study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-depth/README.md) compared 24 independent and grouped lenses at 1080p and 4K. At 120 Hz, two drawables reduced median trial p95 from event enqueue to Metal presentation from 48.82 to 40.43 ms. At 60 Hz the estimated missed refresh slots rose from 82 to 169. Both depths showed every change. In an [earlier continuous drawing test](research.md#metal-buffering) the shorter queue cut throughput to 70–73 updates per second for 24 independent surfaces. Check both rates in your own scene before opting in.

The [fixed-depth repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/fixed-depth/README.md) measured the rate of actual enqueues as well as presentations. At 120 Hz, two drawables shortened median p95 from 42.4 to 32.3 ms, yet one first position was lost and one window slowed to 110.7 presentations/s. At 60 Hz every pair showed more long gaps with two drawables. Start with three. Check your own scene for skipped warmup positions, presentation rate and p95 from input together. You can capture the comparison with the standard trace-enabled probe.

To recheck both queue depths and the [recorded slider edits](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-depth/README.md), run these commands from the repository root.

```sh
python3 scripts/ordered_depth.py evidence/performance/metal/ordered-depth --check-recorded
python3 scripts/ordered_depth.py evidence/performance/metal/fixed-depth --fixed --check-recorded
python3 scripts/verify-slider-tracking.py evidence/interaction/apple-27/ordered-depth/automatic --check-recorded
```

```sh
cargo run --locked -p glassloom --example toolbar -- --eight --double-buffered
cargo build --locked --release --features presentation-trace
python3 scripts/buffering.py target/my-buffer-study --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/buffering.py evidence/performance/buffering --check-recorded
```

The replay uses the same Mac display setup as the frame study. It opens 48 fixture windows in sequence using standard pacing. New traces split update-to-encoding time into drawable acquisition and the remaining work before GPU submission. The grader subtracts the wait per delivered frame before computing percentiles. Compare both the p95 update-to-screen time and the rate of distinct presented updates.

### Compare wheel input after pauses

Build two release probes with `--features presentation-trace` and the same backdrop planner. Set `BEFORE_PROBE` and `AFTER_PROBE` to their executable paths. Leave the test windows active on a 2× Mac. Use a fresh directory for each comparison.

```sh
python3 scripts/idle_frames.py target/pauses --resumes --capture "$BEFORE_PROBE" "$AFTER_PROBE"
python3 scripts/idle_frames.py target/pauses --resumes --check-recorded
```

The probe pauses after each 24 changes for 125, 250, 500, 750 and 1,500 ms. Check the first visible step after each pause, repeat draws, GPU time and the final idle interval. Replace `--resumes` with `--ordered-resumes` in both commands to test the ordered wheel hint. Omit the flag in both commands for continuous input. The grader rejects a change in backdrop workload inside a window or between builds.

To isolate scheduling from a change of binary, run the same release probe with ordinary and ordered wheel input. Set `PROBE` to the executable above. This diagnostic prints each run independently. The two-build release checks still require different executables.

```sh
PYTHONPATH=scripts python3 - "$PROBE" "$(mktemp -d target/wheel.XXXXXX)" <<'PYTHON'
import json, sys
from pathlib import Path
from idle_frames import capture_run, measure, sequence
from paired_frames import check_focus

probe, out = map(Path, sys.argv[1:])
pauses = False  # Set True to measure the five restarts.
for name, order, width, mode, hz, arm in sequence():
    path, ordered = out / name, arm == "after"
    capture_run(path, probe, width, mode, hz, holds=pauses, ordered=ordered)
    check_focus(path)
    r = measure(json.loads(path.read_text()), width, mode, hz, resumes=pauses, ordered=ordered)
    print(name, r["queue_to_screen_p95_ms"], r["presented"], r["idle_submissions"], r["within_budget"])
PYTHON
```

### Inspect Metal startup and input latency

Run `./scripts/prepare` and rebuild to pick up the current Metal scheduler. With standard pacing, the first repeat during active input stays cheap for a 60 Hz app on a 120 Hz display. On a second unchanged repeat, Metal requests confirmation. A positive presentation timestamp suppresses further speculative copies. A missing or skipped presentation permits retries. After 50 ms without input, GPUI reserves one more refresh 850 ms into the quiet period, within its original one-second window. This also covers prolonged pointer movement over unchanged content.

Continue calling `cx.notify()` on visual changes. A new hover state, an animation step, a resize or a replacement layer invalidates the previous confirmation. Explicit presentation requests bypass the repeat guard.

During the first second after opening, a queued animation can briefly wait for Metal to confirm the most recent frame. From 900 to 950 ms, the wait is limited to one refresh and ends as soon as input arrives, the animation stops scheduling or the remaining time drops to 50 ms. The [startup comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/startup-grace/README.md) shows how to measure redundant draws separately from the time it takes an update to appear on screen.

An accepted [input hint](#choose-metal-buffering) can confirm the scene sooner. On a two-drawable window, a smooth slider and a host that both request a frame in the same input handler share one pending wake. The last request still selects the tracking behavior. The explicit `GlassFramePacing::Confirmed` option tracks every frame and disables input hints.

During active input the scheduler can [defer one more duplicate](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-grace/README.md) while an ordered frame awaits confirmation. Only a speculative copy of the unchanged scene may wait. The animation guard stays at two ticks, and after 50 ms without input the extra wait expires. A new input hint, a dirty scene or an explicit presentation request takes priority.

If Metal reports a skipped ordered frame, Glassloom can [retry it one tick earlier](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/input-retries/README.md). While that replacement is pending, the renderer can omit up to three speculative copies. A new edit still schedules a fresh draw. Let the scheduler handle retries so the application can stay idle when nothing changes.

To [inspect the saved trials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/startup/README.md), run the following commands with Python 3 in a full checkout. Use `python` on Windows.

```sh
python3 scripts/ordered_depth.py evidence/performance/metal/startup --startup --check-recorded
python3 scripts/ordered_wheel.py evidence/performance/metal/startup/product --check-recorded
python3 evidence/performance/metal/startup/review.py
```

Open `target/frame-delivery.html` locally. Choose **Combined build** to compare the two optimized probe builds. Select **Startup** to isolate the change at either queue depth. Move through the measured wheel events to see the wait before handling input, encoding, GPU execution and presentation for a single update. The two other modes are diagnostic. Disabling synchronization lost 17 updates. The default remains synchronized.

To inspect the [first visible change after a pause](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/cadence/README.md) and [GPU work after movement ends](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/README.md), run the following in the same checkout.

```sh
python3 evidence/performance/metal/cadence/review.py
```

Open `target/metal-pauses.html` in a browser. Select the same window, input rate and launch order for each comparison. Check the first 24 positions before interpreting p95 for the next 120. The final section compares the button backdrop on the same window-recording clock as SwiftUI. Only the launch order selector affects that comparison. The spacing and target-time experiments are diagnostic. Neither changes the default synchronized presentation path.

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

Use the same Mac, scale, and OS build for both runs, with Reduce Transparency off and Reduce Motion matched. The Metal preview reads Increase Contrast automatically at startup and when the setting changes. Existing `GlassSurface` calls pick up the material response at the app’s selected strength. The explicit `opaque(true)` setting continues to bypass the glass pass. The development [Linux port](#linux-desktop-preferences) follows the desktop contrast preference through the portal.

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

## Install from crates.io

Historical runs are available [on demand](#recheck-the-archived-comparisons). Restore the listed inputs before running examples that read from `evidence/`.

For **0.3.0**, [build from source](#try-glassloom-03). For the published crate, add [Glassloom](https://crates.io/crates/glassloom) in the directory containing your app’s `Cargo.toml`.

```sh
cargo add glassloom
```

For a new dependency, Cargo chooses the latest release compatible with your project and writes the version requirement to `Cargo.toml`. It selects the renderer for macOS, Windows or Linux. Import window and element types from `glassloom::gpui` to keep them compatible with the controls. [Build a standalone app](#start-a-standalone-app) · [Source starter](#try-glassloom-02) · [Platform checks](roadmap.md#cratesio-release)

## Start a standalone app

For 0.3.0, [run the development slider](#run-the-development-slider). The steps below use the published crate.

Install [Rust with rustup](https://rustup.rs/) and the tools for your platform. Release checks use stable Rust. Run `rustup update stable` to refresh an existing installation.

- **macOS** — [Check Xcode and the SDK](#prepare-the-macos-metal-preview).
- **Windows** — Use MSVC, Visual Studio C++ build tools and a Windows SDK. [Enable D3D11](#enable-d3d11-for-the-published-crate) after the first run.
- **Linux** — Install the [Vulkan and window system dependencies](#use-the-linux-wgpu-port).

Create a binary project. The slider moves the material from Clear through Regular to Frosted.

```sh
cargo new my-glassloom-app
cd my-glassloom-app
cargo add glassloom
```

Save the [standalone slider](https://glassloom.cloakyard.com/source/registry-slider.rs.txt) as `src/main.rs`, replacing Cargo’s Hello World example. Then run the app.

```sh
cargo run
```

Focus **Glass strength** and press Right to change 50% to 55%. Windows starts opaque. To enable refraction, follow the [published crate instructions](#enable-d3d11-for-the-published-crate). See [Try Windows D3D11](#try-windows-d3d11) for renderer checks. Commit the generated `Cargo.lock` with your app.

### Enable D3D11 for the published crate

Run these commands in `my-glassloom-app` on Windows.

```sh
cargo add glassloom --features windows-glass
cargo run
```

## Install into an existing app

For 0.3.0, [install from the development checkout](#integrate-03-into-a-rust-app). For the published crate, run this in the package that owns your GPUI window.

```sh
cargo add glassloom
```

From a workspace root, choose the member by name. Replace `my-app` with its package name.

```sh
cargo add --package my-app glassloom
```

Use `glassloom::gpui` for the window, entities and elements passed to Glassloom. On Linux the crate also exports `glassloom::gpui_linux` for platform startup. See the [standalone slider](https://glassloom.cloakyard.com/source/registry-slider.rs.txt) for conditional initialization and [the Cargo manifest entry](#add-the-crate-to-an-app) if you edit dependencies by hand.

## Add the crate to an app

Run `cargo add glassloom` to fill in `[dependencies]` in your app’s `Cargo.toml`. Commit `Cargo.lock` with the app to reproduce the resolved versions.

To refresh an existing install within the version range in `Cargo.toml`, run the following command.

```sh
cargo update -p glassloom
```

For the 0.3.0 preview, [use a local dependency](#integrate-03-into-a-rust-app). Check [what changed for existing apps](#what-changed-for-existing-apps) before updating your manifest.

Import GPUI using `glassloom::gpui` throughout code that exchanges elements, entities or window handles with Glassloom. Cargo selects the compatible renderer for the build target.

## Try Glassloom 0.2

This archived guide covers the tagged release. For the current preview, [start with Glassloom 0.3.0](#try-glassloom-03).

Build a native slider that changes a glass surface from Clear through Regular to Frosted. [Use the crate](#start-a-standalone-app) for a regular Cargo app. Follow the steps below to edit a local copy of Glassloom.

- **New app** — Check the [desktop prerequisites](#choose-your-desktop), then [get the tagged source](#get-the-source).
- **Existing app** — [Add a local dependency](#try-02-in-an-existing-app) or [upgrade to 0.2](#upgrade-to-02).
- **Browser** — [Run the Web preview](#run-the-web-preview) without Rust.

### Get the source

Run this once from a directory where `glassloom` and `glassloom-02` are both new names. The sparse checkout skips the capture archives. If you already have the full 0.2.0 checkout, go straight to [Run the source starter](#run-the-source-starter) from its root.

```sh
git clone --depth 1 --branch v0.2.0 --filter=blob:none --sparse https://github.com/cloakyard/glassloom.git
cd glassloom
git sparse-checkout set crates/glassloom licenses patches ports/linux ports/windows/renderer scripts shaders
```

The `v0.2.0` tag pins the source used for this release. For an existing project, [install the library only](#try-02-in-an-existing-app).

### Run the source starter

Start in the `glassloom` checkout. Run **one** block for your platform. It creates a sibling directory called `glassloom-02` and changes into it.

**macOS or Linux**

```sh
python3 scripts/install ../glassloom-02
cd ../glassloom-02
cargo run
```

**Windows in Git Bash**

```sh
python scripts/install ../glassloom-02
cd ../glassloom-02
cargo run
```

### Check the slider

1. In **Glass slider**, press Tab to focus **Glass strength**. Press Right, then Left. The readout should go from **50% to 55% and back to 50%**.
2. Drag to both ends. With glass enabled, watch the orange stripe behind the label. At 0% the surface is Clear, at 50% it is Regular and at 100% it is Frosted. On Windows, the first run stays opaque.
3. Close the window before running another command. On macOS, quit the app if it is still running.

**Windows only** — From `glassloom-02`, enable refraction and compare the same stripe with the opaque first run.

```sh
cargo run --locked --features windows-glass
```

The starter forwards this feature to Glassloom. If the result stays opaque, [check the D3D11 feature](#enable-glass-in-the-windows-starter).

Here’s the starter on Linux at 50%. The blue outline shows keyboard focus.

<img src="../site/public/media/slider-linux.png" width="360" height="200" loading="lazy" alt="Glass strength at 50% with the orange stripe behind the word Clear." />

### Make your first edit

Open `glassloom-02/src/main.rs`. In `slider_scene`, find the orange stripe’s `.left(px(58.))` and replace just that line with the following.

```rust
.left(px(8. + 2.56 * value as f32))
```

Save and run `cargo run --locked` from `glassloom-02`. On Windows use `cargo run --locked --features windows-glass`. The stripe now travels with the slider. At 50% it sits in the center of the 280 px panel.

<img src="../site/public/media/slider-linux-edited.png" width="360" height="200" loading="lazy" alt="After the edit, the stripe sits below the slider thumb behind the word Regular." />

The stripe is 8 px wide. Leaving 8 px at each end gives it 256 px to travel, or 2.56 px per percentage point.

The app paints the stripe first, then `GlassSurface::at_strength`, then the label. That order lets the glass bend the stripe while the text stays sharp. [Put glass behind your own content](#put-glass-behind-content) to try a different backdrop.

### Run the starter again

From the generated `glassloom-02` directory, use `cargo run --locked` or the Windows feature command above. Commit the `Cargo.lock` produced by the first build. Generate the [API reference](https://glassloom.cloakyard.com/docs/rust-api/) for your local copy with the following command.

```sh
cargo doc --locked --package glassloom --no-deps --open
```

### Fix a first run

| Symptom | What to do |
| --- | --- |
| `destination already exists` | The installer leaves existing paths alone. To reopen the app, enter `glassloom-02` and run Cargo. To try another revision or platform, choose a fresh destination. |
| Cargo shows an unexpected app version | Run `cargo tree --depth 1` in the app. Check the dependency line for `glassloom v0.2.0` under `vendor/glassloom`. The app has its own version. |
| Cargo can’t find an example or a package | Run the slider in `glassloom-02`. Commands with `--example` in the control guides use the [development checkout](https://github.com/cloakyard/glassloom#development) instead. |
| Windows can’t find `link.exe` | Check the [MSVC host and C++ build tools](#windows-setup). |
| Linux builds but opens no window | Check the [desktop session and Vulkan device](#linux-setup) in the terminal that launched the app. |
| The glass looks solid | On Windows, [enable D3D11](#enable-glass-in-the-windows-starter). On macOS, Glassloom follows the system’s Reduce Transparency setting. |

### Try 0.2 in an existing app

Start in the [Glassloom checkout](#get-the-source). Replace `my-app` with the sibling directory containing your project’s root `Cargo.toml`. For a workspace, use the **workspace root**, even if your app lives in `apps/player`.

The installer creates a new directory for the current platform. It leaves your manifest and source files alone.

**macOS or Linux**

```sh
python3 scripts/install --library-only ../my-app/vendor/glassloom
```

**Windows in Git Bash**

```sh
python scripts/install --library-only ../my-app/vendor/glassloom
```

For a single package, add **one** block below under `[dependencies]` in `my-app/Cargo.toml`. Replace any existing Glassloom entry. For a workspace, put that block under `[workspace.dependencies]` in the root manifest and [connect the app](#use-a-cargo-workspace). If you used a different vendor folder, change every matching path below.

**macOS with Metal or Windows with opaque controls**

```toml
glassloom = { path = "vendor/glassloom" }
```

**Windows with D3D11 glass**

```toml
glassloom = { path = "vendor/glassloom", features = ["windows-glass"] }
```

On macOS and Windows, start with `glassloom::gpui::Application::new()`. When the dependency enables D3D11, use `cargo run`. The starter’s `--features windows-glass` flag requires the app to forward that feature.

**Linux with wgpu**

```toml
glassloom = { path = "vendor/glassloom" }
gpui_linux = { path = "vendor/glassloom/zed-linux/crates/gpui_linux" }
```

For the Linux source build, start the app with `glassloom::gpui::Application::with_platform(gpui_linux::current_platform(false))`. When moving back to a packaged crate, remove the direct `gpui_linux` dependency and use `glassloom::gpui_linux::current_platform(false)`.

Use `glassloom::gpui` for the window and element types you pass to Glassloom. Once the dependency is in place, run `cargo check` from the app directory and review the updated lockfile.

### Upgrade to 0.2

- **Cargo.** Set `glassloom = "0.2"` and keep `windows-glass` if your app uses it. Cargo will only update within the version range in your manifest.
- **Renderer types.** Import window and element types from `glassloom::gpui`. Linux uses wgpu 31.0.1. If your app uses wgpu directly, run `cargo tree -d` and check which version owns the types you pass across the boundary.
- **Custom HTTP clients.** On macOS and Windows, remove `type_name` from implementations of `gpui::http_client::HttpClient` for `gpui_http_client` 0.3.0. If you used its old `Result` re-export, import `anyhow::Result` from a direct dependency. The default client needs no change.
- **Split views.** [Pane resizing](#resize-two-panes) now previews the size during a drag and calls `.on_resize` once on release when the displayed size changed. Check a cancelled drag and a keyboard resize before persisting widths.
- **Material settings.** Keep existing strengths. Clear, Regular and Frosted still use 0, 0.5 and 1. [Calibrate a shared glass profile](#calibrate-a-shared-glass-profile) to adjust the appearance across controls.

### What to try first

| Goal | Check in your app |
| --- | --- |
| [Adaptive toolbar](#adapt-a-toolbar-to-available-width) | Shrink the window until an action moves into overflow. Invoke it and widen the window. Check that both presentations share state. |
| [Editable table](#build-a-table) | Sort, move a column and restore its width by key after changing the data. |
| [Touch targets](#size-controls-for-touch) | Cancel a drag, scroll through the control and repeat the edit from the keyboard. Check for a second activation. |

The [packaged desktop checks](../release/0.2.0/verification.md) include software-rendered Windows and Linux runs. Touch hardware, screen readers and display timing still need checks on the target device. The [Web preview](#run-the-web-preview) ships separately and uses an app-provided backdrop.
