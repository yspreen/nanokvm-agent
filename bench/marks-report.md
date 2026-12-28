# OCR and set-of-marks review

Saved results only, before these changes. The raw result files are not in this repository. Each sample file under `bench/results/click/sample/` has 72 rows. Hits count true `ok` values. Abstentions count null x coordinates and can include invalid IDs.

| File stem | Hits | Abstentions |
|---|---:|---:|
| ocr_pick-haiku | 32 | 25 |
| ocr_pick_icons-haiku | 46 | 10 |
| som_outline_auto-haiku | 40 | 6 |
| som_badge_auto-haiku | 25 | 38 |
| ocr_pick-sonnet | 32 | 26 |
| ocr_pick_icons-sonnet | 46 | 7 |
| som_outline_auto-sonnet | 34 | 14 |

Adding unlabeled boxes coincided with 14 more hits for each model. Haiku outlines had 32 fewer abstentions than badges. In the separate `click/ocr_text.json` snapshot, 19 of 285 rows returned coordinates and all 19 hit. This indicates limited coverage. The sample and larger run have different denominators.

## Reply audit

Comparing the first digit sequence with the standalone final answer in saved raw replies, before range checks, changed 1 Sonnet text ID, 6 Sonnet icon-enabled IDs and 13 Sonnet outline IDs. Two of those 20 rows previously hit. No Haiku IDs changed. For example the Sonnet text reply about late PO mentioned y=734 before answering 198. The selectors now accept plain, bold or backtick-wrapped final IDs and reject malformed or out-of-range answers. Empty lists skip inference.

## Offline checks and gaps

Run `.venv/bin/python -m unittest discover -s tests -p test_marks.py`. Five synthetic tests cover reply handling, mocked text selection, odd-sized quadrant edges and pixel centers, duplicate and joined labels, and cache separation by geometry. Additional changes keep fallback tags within tile bounds when they fit, use the first direct quoted label and honor a zero candidate cap.

Saved replies alone cannot establish corrected click accuracy without the corresponding ordered boxes. No new model, desktop, device or real OCR runs. Dense tag collisions, split words, visually similar icons and multi-quote instructions still need evaluation. The tests do not measure tag readability or validate OCR quality.
