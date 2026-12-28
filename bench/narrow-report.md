# Narrowing benchmark review

Direct and unshifted cursor each hit 26 of 28 targets. Cursor took 4.59 s median versus 2.05 s for direct. Both missed ln_261. Cursor hit del_INV-4477 but missed row_11, so the equal totals hide different outcomes. Direct is the simpler choice on this subset. These separate runs cannot isolate the effect of nudging.

Historical Sonnet results from `results/narrow/sub-*.json` precede the fixes. Hits count rows with ok=true. Median seconds and mean calls come from the file summaries for runs without errors.

| File suffix | Hits / completed | HTTP 429 errors | Median s | Mean calls |
|---|---:|---:|---:|---:|
| cursor-cal40-25 | 9 / 12 | 16 | — | — |
| cursor | 26 / 28 | 0 | 4.59 | 2.5 |
| direct | 26 / 28 | 0 | 2.05 | 1 |
| grid-6x4-cell-L3 | — | 28 | — | — |
| grid-6x4-edge-L3 | — | 28 | — | — |
| openloop-cal40-25 | — | 28 | — | — |
| qch-ov15-L3-point | 5 / 28 | 0 | 8.36 | 4 |
| qctx-ov15-L3-point | 14 / 28 | 0 | 10.05 | 13.8 |
| qyn-ov0-L3-point | 20 / 28 | 0 | 9.18 | 13.8 |
| qyn-ov15-L3-point | 17 / 28 | 0 | 11.06 | 13.9 |
| qyn-ov15-L4-center | 5 / 28 | 0 | 12.55 | 17.7 |
| qyn-ov25-L3-point | 15 / 28 | 0 | 13.41 | 14.5 |
| tiles-3x3 | — | 28 | — | — |

The strongest quadrant run used yes/no, zero overlap, three levels and a final point query. Increasing overlap to 15% and 25% yielded 17 and 15 hits. The four-level center run changes both depth and finish, so it cannot isolate either effect. The subset is small and lacks repeated trials.

All 112 rows across both grids, tiles and shifted open-loop failed with rate limits. The shifted cursor completed only 12 rows. Its 9 hits cannot establish recovery against the missing baseline. Error-inclusive timing would mix successful calls with rejected requests.

## Offline checks and gaps

Run `.venv/bin/python -m unittest bench.test_narrow` from the repository root. Five synthetic tests cover both grid label styles and invalid rows, large quadrant bounds and invalid fallback choices, invalid tile candidates, cursor correction after clipping a simulated move, and point conversion at crop boundaries.

Grid previously indexed a two-item regex tuple as if it included the full match, which would fail on a valid cell. The recorded grid errors occurred before parsing. Crops now use actual image dimensions. Invalid grid and quadrant replies abstain, tiles reject out-of-bounds candidates, and cursor corrections account for clipped landings.

No new model, desktop or hardware runs were performed. Post-fix accuracy, pointer visibility, real HID behavior and latency remain unverified. A future comparison needs complete paired shifted runs and successful tile and grid trials.
