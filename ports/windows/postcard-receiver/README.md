# Test the Windows share destination

Use a disposable English Windows 11 ARM64 desktop. The [receiver](src/main.rs) accepts only the two Postcard test messages. It reads Text and, when present, WebLink through the [Windows share contract](https://learn.microsoft.com/en-us/windows/apps/develop/windows-integration/receive-shared-data). It writes a local receipt, reports completion to Windows and exits. Nothing is sent to a network service.

Build the non-publishable receiver separately from the SDK. From a Windows checkout with Rust, MSVC and MakeAppx on PATH, run the following in PowerShell. The test [manifest](AppxManifest.xml) uses the Windows 11 [unsigned test package](https://learn.microsoft.com/en-us/windows/msix/package/unsigned-package) publisher marker. Never distribute this package.

```powershell
$ErrorActionPreference = 'Stop'
$fixture = 'ports\windows\postcard-receiver'
cargo build --locked --manifest-path "$fixture\Cargo.toml" --target aarch64-pc-windows-msvc --release
if ($LASTEXITCODE) {throw 'Build failed'}
$stage = (New-Item -ItemType Directory 'target\receipt-stage').FullName
Copy-Item "$fixture\AppxManifest.xml" $stage
Copy-Item "$fixture\target\aarch64-pc-windows-msvc\release\postcard-receiver.exe" $stage
Copy-Item 'site\public\brand\apple-touch-icon.png' "$stage\Logo.png"
MakeAppx.exe pack /d $stage /p target\Receiver.msix
if ($LASTEXITCODE) {throw 'Packing failed'}
```

Build Postcard with Windows glass as described in the [flyout replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-windows/README.md). In an elevated PowerShell window under the same test account, check that this name is unused before registering the local package.

```powershell
if (Get-AppxPackage Glassloom.PostcardReceipt) {throw 'Test identity already registered'}
Add-AppxPackage -Path "$PWD\target\Receiver.msix" -AllowUnsigned
```

Use an ordinary interactive PowerShell process for the replay. Use a fresh output directory for each run. This is the only mode that invokes a destination. It requires the test package and exactly one enabled Postcard Receipt item. It clears the previous test receipt before every case.

```powershell
.\ports\windows\share-windows.ps1 -Executable .\target\debug\examples\postcard.exe -OutputDirectory .\target\delivery -TestReceiver
python scripts/verify-share-windows.py --delivery target/delivery/session.json
```

Remove the temporary receiver in the elevated test session even if a replay fails. Check its identity before removal.

```powershell
$app = Get-AppxPackage Glassloom.PostcardReceipt
if ($app.PackageFullName -cne 'Glassloom.PostcardReceipt_0.3.0.1_arm64__eqpb9k7x3mn58') {throw 'Unexpected identity'}
Remove-AppxPackage -Package $app.PackageFullName
if (Get-AppxPackage Glassloom.PostcardReceipt) {throw 'Receiver still installed'}
```

The recorded run cross-built the same Rust source on macOS with the `aarch64-pc-windows-gnullvm` target and LLVM-MinGW. The guest packed it with Windows SDK Build Tools 10.0.28000.3231. The native MSVC build above is an alternative for developers working on Windows.
