# The first visible movement after a pause

The first 24 events used to count only as warm-up. In this [24-window comparison](results.json) that would have hidden **36 missing positions**. Every event reached the handler. Metal reported zero presentation time for every submission of those positions. A repeated submission can recover an update, so the grader counts skipped drawables and missing positions separately.

With the usual 450 ms launch timer, the first wheel step reached the display in all eight windows, 20.58–26.64 ms after enqueue. With a 1.5 second timer the first visible change took 53.90–66.49 ms. All 16 delayed windows skipped one to four initial positions. None of the following 2,880 measured events across the 24 windows went missing.

## Timing and spacing

Each row combines four trials. Times are medians of the four window values. First movement starts at the first enqueue, even if a later event produced the first visible change. The p95 column times each event from its own enqueue to its first positive Metal presentation, using steps 25–144. Estimates of short, nominal and long gaps count intervals between consecutive visible positions at 60 Hz. The boundaries are 12.5 and 20.83 ms, halfway between one, two and three periods of a 120 Hz display. Variable refresh can change the physical scanout interval.

| Input | Timer and presentation policy | Missing warm-up steps / 96 | First movement, ms | p95, ms | Short / nominal / long |
| --- | --- | ---: | ---: | ---: | ---: |
| 120 Hz | 450 ms, default | 0 | 24.63 | 28.18 | — |
| 120 Hz | 1.5 s, default | 13 | 53.99 | 28.97 | — |
| 60 Hz | 450 ms, default | 0 | 24.69 | 28.97 | 38 / 398 / 40 |
| 60 Hz | 1.5 s, default | 8 | 64.17 | 29.03 | 32 / 412 / 32 |
| 60 Hz | 1.5 s, minimum duration of 12.5 ms | 7 | 61.24 | 41.58 | 0 / 474 / 2 |
| 60 Hz | 1.5 s, target 16.67 ms after scheduling | 8 | 62.37 | 32.47 | 73 / 331 / 72 |

**Keep the default presentation policy.** In the delayed 60 Hz control, 28 of 32 long gaps were adjacent to a short gap. A minimum duration made the motion more regular, but median window p95 after GPU completion rose from 24.92 to 37.63 ms. In the [reverse shared trial](reverse-3840-shared-60-3-spacing.json), enqueue-to-display p95 reached 65.65 ms. A fixed presentation target increased both uneven spacing and latency. Neither experiment recovered the first step reliably. Both remain confined to the diagnostic patch.

## Reproduce

The probe ran on December 27, 2026 with macOS 27.3.1 (26C91), Xcode 27.3 and an Apple M2 Max. It used a focused 2× light window on the built-in 3456 × 2234 display with a maximum of 120 Hz, three synchronized drawables, standard pacing and the ordered input hint. One photo moved under 24 controls in 1920 × 1080 individual and 3840 × 2160 shared layouts. The latter is a drawable size. The study used scripted local AppKit wheel input. It cannot establish physical touch latency or behavior on an external 4K panel.

In a disposable checkout at `28e02c9a5`, run `./scripts/prepare`, apply [the diagnostic patch](probe.patch) with `git apply --unidiff-zero "$study/probe.patch"` and run `cargo build --locked --release --features presentation-trace`. Use the absolute path of this directory as `study` and the resulting glassloom-probe executable as `probe`. Keep the window active. From the current checkout run the capture command with a fresh destination. The second command can regrade the archive on any host with Python 3.10 or later.

```sh
python3 scripts/ordered_depth.py target/cadence --cadence --capture "$probe"
python3 scripts/ordered_depth.py evidence/performance/metal/cadence --cadence --check-recorded
```

The timer runs after opening the window. The probe also records elapsed time from the first photo encode to the input epoch. It measured 461–513 ms and 1,581–1,620 ms respectively. Each launch includes a separate 2.5 s settling interval. The second pass reverses the order of the entire matrix. The [capture receipts](captures.json) pin the executable, launch order and raw traces.
