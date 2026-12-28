# Coordinate grounding

Keep direct as the baseline for visible targets. In the saved hard run it hit 270/277 (97.5%) without the scroll flag and 0/8 with it. Zooming the same screenshot cannot reveal offscreen controls. Three misses (btn_dlloc, chev_reset, r_newtab) hit navigation items instead. Five of the 15 misses have no recorded distance. The rows alone cannot establish whether the remaining errors came from recognition or localization.

## Historical evidence

Counts and medians below come from bench/results/direct-sonnet-hard.json, grouped by kind. These are pre-fix results from a saved task snapshot.

| Kind | Hits/tasks | Median seconds | Calls/task |
|---|---:|---:|---:|
| ambiguous | 37/37 | 1.89 | 1 |
| dense | 29/31 | 1.99 | 1 |
| icon | 59/61 | 2.08 | 1 |
| nonenglish | 15/15 | 1.88 | 1 |
| text | 56/64 | 1.97 | 1 |
| textmode | 27/27 | 2.05 | 1 |
| tiny | 47/50 | 1.95 | 1 |
| Overall | 270/285 (94.7%) | 1.98 | 1 |

direct-sonnet.json records 7/7 at 1.69 s median and narrow/sub-direct.json records 26/28 at 2.05 s, both one call per task. Do not pool these potentially overlapping samples.

## Offline checks and limits

Run `.venv/bin/python -m unittest bench.test_zoom` from the repository root. Five synthetic tests passed using in-memory PIL images and scripted replies. They check invalid and trailing answers, rounded resize height, normalized endpoints, bounding boxes, crop dimensions, odd screen edges, fallback after an empty refinement and clustered voting with oversized jitter.

The parser now requires a final coordinate tuple. Valid coordinates followed by prose may be dropped. ZoomClick still trusts the first responding tile if the global answer is absent and labels that path tile-fallback. A wrong initial guess can exclude the target from later crops.

No saved comparable ZoomClick, refine or vote runs were found. With current defaults on a 1920×1080 image, refine takes up to two calls, vote five parallel calls and ZoomClick five parallel calls followed by up to two sequential calls. These are code-derived budgets. Neither post-fix model accuracy nor latency was measured. A matched visible-target evaluation with raw replies would be needed to justify extra calls.
