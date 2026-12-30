# Run Glassloom 0.3 desktop probes on Windows ARM64

On macOS, install stable Rust with rustup and put the ARM64 tools from
LLVM-MinGW on `PATH`. The build needs Python 3, Git and the usual Cargo
build tools. From the repository root run the following commands.

```sh
rustup target add aarch64-pc-windows-gnullvm
scripts/build-windows-arm64
```

The [builder](../../scripts/build-windows-arm64) prepares pinned GPUI, embeds
its per-monitor DPI manifest and checks each ARM64 executable. Its development
builds carry the shader source and compile it on Windows. The ZIP contains
`surface.exe`, its opaque fallback `opaque.exe`, `library.exe`, `slider.exe`,
`switch.exe` and `ranges.exe`. No Rust toolchain or shader files are needed
on the guest.

Example names replace the default set. Choose a new archive for each run.
Cargo reuses `target/windows-arm64` unless you set `CARGO_TARGET_DIR`.

```sh
scripts/build-windows-arm64 -o 'target/Interaction probes.zip' menu touch_edit rows
```

Transfer `target/Glassloom-Windows-ARM64.zip` to the signed-in guest. In
PowerShell, compare the printed SHA-256 with the builder's digest before
extracting to a fresh folder.

```powershell
Get-FileHash .\Glassloom-Windows-ARM64.zip -Algorithm SHA256
Expand-Archive .\Glassloom-Windows-ARM64.zip .\apps
.\apps\ranges.exe --study
```

Drag the slider and confirm the stepper and gauge agree. Keys 1 through 4
simulate 96, 120, 144 and 192 DPI for this window. Press D during a drag
to disable the slider. With `switch.exe --study`, try reversing a drag,
then disabling the switch before release.

To reproduce the [surface comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md),
use the default ZIP and a matching checkout on Windows. With the `apps`
folder in the checkout root, use a fresh PowerShell session on a desktop
that can give the probes foreground focus.

```powershell
python -m pip install -r ports/windows/requirements.txt
$env:GLASSLOOM_REPORT_GPU = '1'
python ports/windows/library.py --surface apps/surface.exe target/surface/glass
python ports/windows/library.py --surface apps/opaque.exe target/surface/opaque
python ports/windows/verify-surface.py target/surface
```

Record the Windows build, adapter, display scale and input method.
Simulated DPI changes and virtual adapters leave physical displays,
hardware acceleration and direct touchscreen input unverified.
