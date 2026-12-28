# Windows ARM64 probe after the lockfile update

On December 28, 2026 we built the [standalone D3D11 tests](../../../../ports/windows/Cargo.toml) at `73c0db3a2` with Rust 1.101.0, `aarch64-pc-windows-gnullvm`, LLVM-MinGW 20261215 and optimization level 1. The native ARM64 executable ran in UTM 5.0.9 on Windows 11 Pro 26H2 build 26300.10251. Both paths reported feature level 10.1. The VirtIO driver was 100.6.101.58000.

| Path | Tests passed | PNGs matching the prior SHA-256 digests | Fresh measurements |
| --- | ---: | ---: | --- |
| Microsoft WARP including CPU tests | [23](warp/tests.txt) | [40 of 40](../warp/sha256.json) | [WARP timings and errors](warp/snapshots.json) |
| Red Hat VirtIO GPU 3D controller | [5](virtio/tests.txt) | [40 of 40](../virtio/sha256.json) | [VirtIO timings and errors](virtio/snapshots.json) |

The comparisons include six motion sheets per path. Both paths passed the contrast, capsule, moving backdrop and ordered snapshot checks. These are scripted offscreen draws. This run did not repeat desktop interaction or device recovery.

## Backdrop copies

The table compares the median of six samples for full and planned backdrop copies in the same run with 24 lenses. Wall times include readback. The comparison measures scheduling within this build and cannot attribute a speed change to the dependency update.

| Size | VirtIO full → planned | WARP full → planned |
| --- | ---: | ---: |
| 1920 × 1080 | 7.39 → 5.82 ms | 201.64 → 21.53 ms |
| 3840 × 2160 | 31.74 → 25.48 ms | 836.27 → 42.72 ms |

All nine WARP grids ran faster with the planned copies. VirtIO took longer in five grids, with eight and 24 lenses at 960 × 540, one and eight at 1920 × 1080 and one at 3840 × 2160. Repeat the smaller workloads before changing the shared schedule.

## Reproduce

Follow the [Mac build and guest instructions](../README.md#reproduce-from-a-mac). Compare the complete relative PNG path set and its SHA-256 digests against the linked manifests, using the guest's `adapter` folder for VirtIO. These are the hashes of the files transferred for this run.

| File | SHA-256 |
| --- | --- |
| `Glassloom-ARM64.zip` | `e3e9e70fba5ce3aeecaa80997694a3f4775c870e16b118e926fb3973d15c2cb4` |
| `d3d11.exe` | `20b032b4f99525be35e8c08d766e679f5cadc491c22cbc56f8afa182afaf373b` |
