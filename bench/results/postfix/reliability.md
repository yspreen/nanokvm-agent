# Synthetic click reliability

1646 of 3692 trials

## Same tasks for every started method

| Method | Trials | Hits | Wrong control | Other miss | Refused | Hit / attempt | Wrong / click | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| guarded-sonnet | 15 | 5 | 0 | 0 | 10 | 33.3% | 0.0% | 4.12 |
| guarded-terra | 15 | 5 | 0 | 0 | 10 | 33.3% | 0.0% | 5.94 |
| direct | 15 | 11 | 1 | 0 | 3 | 73.3% | 8.3% | 1.99 |
| ocr_text | 15 | 1 | 0 | 0 | 14 | 6.7% | 0.0% | 0.01 |
| ocr_pick | 15 | 9 | 3 | 0 | 3 | 60.0% | 25.0% | 3.42 |
| som | 15 | 10 | 2 | 0 | 3 | 66.7% | 16.7% | 3.58 |
| cursor | 15 | 11 | 1 | 0 | 3 | 73.3% | 8.3% | 6.28 |
| refine | 15 | 12 | 0 | 0 | 3 | 80.0% | 0.0% | 3.62 |
| zoomclick | 15 | 12 | 2 | 0 | 1 | 80.0% | 14.3% | 4.20 |
| vote | 15 | 12 | 0 | 0 | 3 | 80.0% | 0.0% | 2.19 |
| grid | 15 | 11 | 4 | 0 | 0 | 73.3% | 26.7% | 10.50 |
| quadrant | 15 | 8 | 6 | 1 | 0 | 53.3% | 46.7% | 14.46 |
| tiles | 15 | 9 | 5 | 0 | 1 | 60.0% | 35.7% | 4.93 |

## All completed trials (unequal samples)

| Method | Trials | Hits | Wrong control | Other miss | Refused | Hit / attempt | Wrong / click | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| guarded-sonnet | 234 | 35 | 1 | 0 | 198 | 15.0% | 2.8% | 2.88 |
| guarded-terra | 112 | 44 | 0 | 0 | 68 | 39.3% | 0.0% | 9.08 |
| direct | 284 | 218 | 12 | 9 | 45 | 76.8% | 8.8% | 2.01 |
| ocr_text | 284 | 2 | 2 | 5 | 275 | 0.7% | 77.8% | 0.00 |
| ocr_pick | 233 | 154 | 31 | 10 | 38 | 66.1% | 21.0% | 3.09 |
| som | 180 | 103 | 29 | 14 | 34 | 57.2% | 29.5% | 4.63 |
| cursor | 27 | 22 | 1 | 0 | 4 | 81.5% | 4.3% | 4.43 |
| refine | 165 | 128 | 9 | 6 | 22 | 77.6% | 10.5% | 3.91 |
| zoomclick | 40 | 35 | 2 | 0 | 3 | 87.5% | 5.4% | 4.33 |
| vote | 15 | 12 | 0 | 0 | 3 | 80.0% | 0.0% | 2.19 |
| grid | 15 | 11 | 4 | 0 | 0 | 73.3% | 26.7% | 10.50 |
| quadrant | 16 | 8 | 7 | 1 | 0 | 50.0% | 50.0% | 15.53 |
| tiles | 41 | 27 | 10 | 1 | 3 | 65.9% | 28.9% | 4.89 |

Wrong / click includes any dispatched miss. Hit / attempt includes refusals in the denominator. Times include localization and guarded recapture, excluding initial capture and dispatch. All model methods use Sonnet except guarded-terra. OCR text uses no model. Tasks start at the initial viewport, including 43 scroll tasks. No provider errors counted as clicks.

Recommendation: use guarded mode for reversible actions only. Require independent confirmation for consequential actions. Even 0 wrong in 284 dispatched clicks gives a one-sided 95% binomial upper bound of about 1.05% under independent representative sampling. These fixtures do not establish that assumption.
