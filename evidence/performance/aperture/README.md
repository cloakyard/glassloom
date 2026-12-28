# Native Aperture movie scheduling

When the lens is stationary, a 30 fps movie can supply at most one new image for every four 120 Hz display ticks. The previous [Aperture example](../../../crates/glassloom/examples/aperture.rs) at `bcc9ab6a3` requested another full render on every tick while Whitewater was active, even when its image was still current.

The movie now asks for a wake at the next source frame or automatic material change, whichever comes first. At most one timer is pending. Changing scenes or starting automatic lens movement cancels it. During movement the lens still requests a frame on every display tick. Controls retain their own animation requests.

## Ten seconds with a stationary lens

| Source fps | Display Hz | Previous display polls | New scheduled draws | Reduction |
| ---: | ---: | ---: | ---: | ---: |
| 30 | 120 | 1,200 | 300 | 75% |
| 30 | 60 | 600 | 300 | 50% |
| 24 | 120 | 1,200 | 240 | 80% |
| 29.97 | 120 | 1,200 | 300 | 75% |
| 120 | 60 | 600 | 600 | 0% |

The Rust replay advances a virtual display clock for ten seconds. The previous column counts one poll per tick. The new column counts calls to the real movie scheduler at the first display opportunity at or after each deadline. The queue supplies synthetic single-pixel images. Each scheduled draw selected one image for upload. An independent integer clock checked the due source position at every display tick, including ticks the scheduler skipped. Computing positions from elapsed nanoseconds also avoids slipping one slot at exact boundaries such as 4.1 seconds at 30 fps.

Separate tests withhold the first decoded image, inject an early input render, jump ten seconds ahead with three queued images, and disconnect the decoder. An empty queue schedules a 16 ms retry. The next successful sample returns to the original timeline. The 1.5 fps test crosses the three-second material change between movie frames and verifies that a manual choice disables the automatic sequence.

## Reproduce

Run on a prepared Mac from the repository root.

```sh
cargo test --locked -p glassloom --example aperture -- --nocapture
```

All three tests passed on macOS 27.3.1 (26C91), Apple silicon, Rust 1.101.0. The counts describe scheduling opportunities with a ready decoder and no other movement. No window or video recording was used. Actual task wake times, decoder throughput, physical input, GPU submissions, frame latency, power use and playback on other operating systems remain unmeasured in this replay.
