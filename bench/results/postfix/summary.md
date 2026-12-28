# Post-fix synthetic NanoKVM benchmark

1300 of 3124 trials recorded.


Sonnet via Claude CLI, except local ocr_text. Each task starts at the initial viewport. Scroll-flagged targets are scored separately. No automatic scrolling in the click test. Latency covers localization, excluding initial screenshot and final click. Concurrent workers share machine resources. Partial rows cover different prefixes and should not be ranked.

OCR pick includes icons. Grid, tiles and quadrant use point finishing, with zero overlap for tiles and quadrant. Provider errors are retried and excluded.

| Strategy | Completed | Hits | Unflagged | Scroll flagged | Median seconds | Calls |
|---|---:|---:|---:|---:|---:|---:|
| direct | 284 | 218/284 | 217/241 | 1/43 | 2.01 | 284 |
| ocr_text | 284 | 2/284 | 2/241 | 0/43 | 0.00 | 0 |
| ocr_pick | 233 | 154/233 | 154/202 | 0/31 | 3.09 | 233 |
| som | 180 | 103/180 | 103/156 | 0/24 | 4.63 | 180 |
| cursor | 27 | 22/27 | 22/23 | 0/4 | 4.43 | 66 |
| refine | 165 | 128/165 | 128/144 | 0/21 | 3.91 | 308 |
| zoomclick | 40 | 35/40 | 35/35 | 0/5 | 4.33 | 244 |
| vote | 15 | 12/15 | 12/12 | 0/3 | 2.19 | 75 |
| grid | 15 | 11/15 | 11/12 | 0/3 | 10.50 | 60 |
| quadrant | 16 | 8/16 | 8/12 | 0/4 | 15.53 | 234 |
| tiles | 41 | 27/41 | 27/36 | 0/5 | 4.89 | 407 |
