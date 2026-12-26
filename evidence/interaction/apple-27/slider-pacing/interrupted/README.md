# Interrupted dark reversal run

This was the final stepped trio in the paired comparison. Both builds ran with two drawables. SwiftUI ran between them. The new build's second leg reached the right center, but the last available held frame still showed a 24.5 pt thumb. It was 325.74 ms old at the end of the hold. The frame clock has a 441.07 ms gap and the next leg includes a 145.2 ms command interval, over the 60 ms limit. The released screenshot matched the final value. That cannot validate the interrupted motion.

The run overlapped other local validation work. The recordings do not identify the cause of the pause. These three captures are retained separately from the timed comparison. The [regression test](../../../../../scripts/test_stepped_trace.py) requires the held-frame check to reject the recording.
