# Linux accessibility after the AccessKit update

The development build correctly identifies disabled controls on X11 and Wayland. The cache now sends structured arguments to assistive clients. Native Wayland key echo remains open on headless Sway.

## Disabled controls

The [control observations](controls.json) cover light and dark appearances at 1× and 2× on both backends. We read `ENABLED`, `SENSITIVE` and the available actions independently. An enabled button or command had both flags and a click action. A disabled one had neither flag and no click action.

| Control | Observations | Disabled | Incorrectly marked enabled before | Incorrectly marked enabled after |
| --- | ---: | ---: | ---: | ---: |
| [Previous, Next and New Window](../library/linux/light/results.json) | 312 | 88 | 88 | 0 |
| [Route during disablement and removal](../button/recovery/linux/light/results.json) | 136 | 48 | 48 | 0 |
| [Layers menu](../menu/linux/light/results.json) | 32 | 8 | 8 | 0 |

The earlier receipts recorded the enabled flag and available actions. Only the new runs recorded sensitivity. The Route count excludes six checkpoints per run where the button was absent. The new replays also checked focus, keyboard activation, settled pixels, window identity and the result of invoking Soundings. All eight menu runs selected Soundings once and dismissed the menu.

## Early frames

On X11, four library windows, two button grids and three menus first returned black frames. The capture retains those frames and waits for a visible window. For menu actions it waits for the panel region to change without sending another action. Both dark X11 menus still showed the closed state at the first opening sample. The settled menu pixels matched Wayland at each scale and appearance.

One of eight first disable samples still showed an enabled Route. The repeat at the same input state, after an additional 450 ms, showed the disabled face in all eight runs. These software-rendered captures measure settled behavior. They leave the initial presentation delay open.

| X11 at 2× | First sample | Settled |
| --- | --- | --- |
| Open Layers, dark | [Still closed](menu-first.png) | [Open](menu-open.png) |
| Disable Route, light | [Still enabled](route-first.png) | [Disabled](route-disabled.png) |

## Cache and speech

The [speech observations](speech.json) include the original 2× XWayland run and six runs after the upgrade. The probe subscribes to the library’s cache signals between finding its accessible application and completing the navigation replay. It counts signatures without unpacking node contents. Counts can vary with startup timing. Both operations must occur, and every message must carry one structured argument.

| Signal | Original signature | Required signature | Original count | Count across six new runs |
| --- | --- | --- | ---: | ---: |
| AddAccessible | `(so)(so)(so)iiassusau` | `((so)(so)(so)iiassusau)` | 31 | 114 |
| RemoveAccessible | `so` | `(so)` | 5 | 30 |

The original 36 signals produced 72 listener warnings. The six new runs produced zero. Orca announced the selected profile, the library after closing Settings and the restored filter in all six. X11 and paired XWayland passed all eight steps at both scales. Native Wayland passed seven at each scale and missed the typed “p”. The later selection announcement cannot satisfy the key echo check. [Earlier audio comparison](../library-speech/delivery/README.md)

## Reproduce

We built the Linux examples from the locked port, then ran the repository capture scripts on isolated Debian 13 desktops with Mesa llvmpipe, Xvfb or headless Sway, Orca 48.1 and AT-SPI 2.56.2. Each run used a fresh home directory. The [Linux dependency patch](../../../patches/zed-linux-accesskit-cache.patch) upgrades `accesskit_unix` from 0.22.1 to 0.24.2 and includes the upstream [cache](https://github.com/AccessKit/accesskit/pull/819) and [disabled state](https://github.com/AccessKit/accesskit/pull/788) fixes. This applies to source builds on the development branch. The published 0.1.0 package is unchanged.

```sh
./scripts/prepare-linux
for appearance in light dark; do
    GLASS_APPEARANCE=$appearance ./scripts/compare-linux --library
    GLASS_APPEARANCE=$appearance ./scripts/compare-linux --button-recovery
    GLASS_APPEARANCE=$appearance ./scripts/compare-linux --menu
done
./scripts/compare-linux --library --orca x11 --delivery
./scripts/compare-linux --library --orca wayland --delivery
```

The full delivery comparisons include additional reader configurations with known missing echoes. They return a failing status when a checkpoint fails. Run `python3 -m unittest scripts.test_library_speech` to regrade the saved cache and speech observations.
