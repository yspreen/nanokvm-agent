# Hard scene validation

On 2026-12-21, all 284 tasks across 40 scenes passed in local headless Chromium at 1920×1080. The manifest retained every scene from HEAD and included the three new files `excel_zoomed.html`, `rdp_fit.html` and `terminal_tiny.html` (22 tasks total). Include those untracked files when committing. The remaining HTML files are nine OCR fixtures and one seed scene. No scene had repeated task targets or repeated instructions. No merge or target repairs were needed.

## Evidence

From the repository root, start the simulator and run the validator in a second shell.

```sh
.venv/bin/python -m kvm.sim about:blank 19874
.venv/bin/python bench/validate.py --port 19874 --tasks bench/tasks_hard.json
```

Manifest SHA-256 was `d7f76655ff8749c1d29f8be850bac6aa7ece5e55be3dd44508b8cfad49fc8987`.

The validator reloaded each task, checked required fields and a unique target box, and confirmed that a center click through the simulated KVM hit the expected data-t element. All 241 ordinary tasks passed without scrolling. All 43 scroll-enabled tasks across 25 scenes passed with wheel input available. The shortest box side ranged from 6 to 163 px with a median of 20 px.

| Kind | Passed / tested |
|---|---:|
| dense | 92 / 92 |
| tiny | 60 / 60 |
| text | 41 / 41 |
| icon | 27 / 27 |
| textmode | 27 / 27 |
| ambiguous | 24 / 24 |
| nonenglish | 13 / 13 |

Difficulty 3 accounted for 251 tasks and difficulty 2 for 33.

## Gaps

The validator knows the target coordinates. It cannot establish whether the instruction identifies the intended control visually or whether every scroll-enabled task requires scrolling. It checks only referenced targets. No model calls, desktop interaction or live device tests were performed. Model accuracy and latency remain unmeasured.
