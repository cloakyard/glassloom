# Intermittent cached backdrop redraw

On macOS 27.3.1, headless Chromium 161.0.8219.4 using the SwiftShader flags from [the Web consumer](../../../site/scripts/test-web-consumer.mjs) switched to the opaque fallback twice during [backdrop reuse](../../../site/scripts/check-backdrop-reuse.mjs). Both failures were in WebGL 2 on cached frame 14. The final pass reported `0x502` (`INVALID_OPERATION`) after the backdrop key changed. The renderer checks the completed pass, so these observations do not identify the failing WebGL call.

| Web version | Test | Observation |
| --- | --- | --- |
| `glassloom-5e6f4bd6f60890d1` | Full source run | Frame 14 failed |
| `glassloom-2c428c2279678393` | Full source run | Passed |
| `glassloom-2c428c2279678393` | First extracted preview run | Frame 14 failed |
| Same preview | Isolated backdrop check | Both backends matched all 150 frames |
| Same extracted files | Full run with driver warning collection | Passed |

The repeat left the initial failure unexplained. The test now prints relevant browser warnings on failure. Pixel comparisons, renderer choice and failure conditions remain unchanged. The earlier `glassloom-2c428c2279678393` preview had SHA-256 `6ef244d70c5db566333325ce94eed7d9e2f7704ffa3a68acaaaf63f169d5c167`.

To repeat with the unpacked preview, point `GLASSLOOM_WEB_PACKAGE` at its `glassloom-web` folder and run `npm --prefix site run test:web-consumer`. Keep the first failure, including browser warnings. A comparison on physical GPU hardware remains open.

## Follow-up on the framebuffer bindings

Chromium later reported a blit feedback loop during a full comparison. The read and draw framebuffers were the same. The original frame 14 log did not include that warning, so the original failure's cause remains uncertain.

Two [regression checks](../../../site/scripts/check-backdrop-reuse.mjs) now change one actual WebGL binding immediately after a canvas transfer. The first puts the snapshot on the draw side after uploading the backdrop. The second puts it on the read side after uploading foreground artwork. Each check requires a single transfer, the same live snapshot, and pixel equality with a fresh render. Both failed on `glassloom-2c428c2279678393` with the same blit feedback warning.

The [new transfer path](../../../ports/web/webgl.mjs) restores the active target and explicitly sets both sides before copying. No retry, error suppression or snapshot replacement is involved. On macOS 27.3.1, Chromium 161.0.8219.4 with SwiftShader passed both disturbed transfers, all 150 WebGL comparisons, 12 cycles of each restore path and 12 rotations on the isolated renderer build `glassloom-af2138ede909aadc`. The same run passed 170 overlay frames and three artwork revocations without stale draws. This establishes the repair for the reproduced binding faults. Other intermittent failures and physical graphics drivers require separate checks.

For `glassloom-f40039a51df5a9ef`, Chromium passed the full comparison twice, once from source and once from the extracted preview with SHA-256 `4fd6b1cd43c629ba27ff7a4f9538520fc937e4e6a663cd44b382f4044a2bf9f2`. Both runs included the disturbed transfers and cached frame 14.

The [consumer receipt](../consumer.json) for `glassloom-eac2c5c59403f4aa` includes the slotted contact and fast switch changes. The source and unpacked runs again passed the Chromium checks above, plus the standalone consumer checks in Firefox and WebKit. The React tests passed on the same extracted preview. Its SHA-256 is `3e3c0c70e4725db0bb9124a53d0c454d1252655454ab2fc668f85a4cf03cc9a6`.
