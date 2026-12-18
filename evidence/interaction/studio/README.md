# Writing Desk

[Example](../../../crates/glassloom/examples/studio/scene.rs) · [Shared inputs](../../../ports/studio.steps) · [Regrade](../../../scripts/verify-studio.py)

Each of eight runs has 37 states. The recorder switches by application commands or clicks on the front window. The verifier checks its title, identity, window count, size and visible output. New, cut, paste, undo, redo, save, switch back, undo again and reopen check two independent histories and one shared private clipboard. The first editor still has an empty title when the second has saved North. The second reopens as North and Undo leaves the saved value alone.

Tools returns to 100% after a hide and reopen. Repeated show requests keep the same window. Cancel and Return update different counters. A destructive alert stays open on Return. The recorded input ends with Escape. Neither the destructive button nor OS title-bar close was exercised.

| Recording | Host and input |
| --- | --- |
| [Mac](mac/results.json) | [3d33dea2](https://github.com/cloakyard/glassloom/actions/runs/49328383349), macOS 26.7.3 on arm64, 1× Aqua with Reduce Transparency and Reduce Motion. GPUI dispatches actions through the active window. The recorder logs the GPUI window ID and includes 32 pt of native chrome. |
| [Windows](windows/results.json) | [362a2dc3](https://github.com/cloakyard/glassloom/actions/runs/49329330092), Windows Server 2022 at 96 DPI, foreground HWND, client pixels, system keys and pointer. Window handles can be recycled after close. |
| [Linux](linux/results.json) | 562a7018, isolated X11 and Sway at 1× and 2×, software Vulkan. Each state includes the active surface ID, window count and AT-SPI controls. The change after Windows affects only Linux activation. |

On Sway with activation set to focus, all four switches used the app's own activation requests. With the default policy the harness granted focus only to a surface marked urgent by the compositor. The previous and requested titles are saved for first, back, close and remaining. Both variants disable focus following the mouse. On X11 the harness checks the active window without switching it.

Run `python3 scripts/verify-studio.py` to regrade all 296 states. Use [the Linux runner](../../../scripts/compare-studio-linux) with the Linux study dependencies or the [desktop workflow](../../../.github/workflows/studio-runtime.yml) for new recordings. Inspect the JSON and raw PNGs before replacing a baseline. This study does not measure file coordination, recovery after relaunch, floating order over other apps, native modality, screen reader speech or optical parity.
