# Why we changed the first idle policy

Revision `2e034abd5` stopped speculative draws on the first confirmed idle repeat, starting 50 ms after input. We compared it with `28e02c9a5`. This version exposed a problem when movement resumed.

In [16 continuous runs](results.json) both builds displayed all 960 measured positions each. Across eight windows per build the last image was encoded 929 more times after display on the earlier build and 49 on the candidate. GPU time spent on those repeats fell from 1,405.09 to 74.13 ms. Median window p95 from enqueue to display stayed close at 37.42 and 37.46 ms.

In the [interrupted runs](resumes/results.json), both builds displayed all steps after pauses of 125, 250, 500 and 750 ms. After 1.5 seconds **all eight candidate windows missed the first step**. Metal skipped 17 positions in total. Median time from enqueue to the first visible movement rose from 32.72 to 70.69 ms. The earlier build missed no positions. The difference prompted a trial with one additional refresh within GPUI’s existing one-second interval.

These archives use the [same setup and grader](../README.md) as the follow-up. Regrade the original candidate without using a display.

```sh
d=evidence/performance/metal/idle/early
python3 scripts/idle_frames.py "$d" --check-recorded
python3 scripts/idle_frames.py "$d/resumes" --resumes --check-recorded
```
