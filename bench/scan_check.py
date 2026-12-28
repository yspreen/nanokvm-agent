"""Hardware check for document capture: open a file of N numbered monospace lines full screen on the
target, then run `python bench/scan_check.py x,y,w,h N` (env KVM_URL, KVM_KEY, KVM_VIDEO_SESSION).
Passes when the stitched tiles hold exactly N text lines on a regular pitch: one seam error shifts
every later line, so a gap or repeat anywhere fails."""
import json, sys
import numpy as np
from PIL import Image
from kvm.client import KVM
from kvm.document import capture

region, n = tuple(map(int, sys.argv[1].split(","))), int(sys.argv[2])
res = capture(KVM(), region, max_scrolls=500, max_seconds=300, top=True)
print(json.dumps({k: res[k] for k in ("reason", "height", "scrolls", "capture_seconds")}))
img = np.vstack([np.asarray(Image.open(p).convert("L")) for p in res["tiles"]])
ink = (np.abs(img[:, :40].astype(int) - np.median(img)) > 60).mean(1) > 0.05  # first characters of each line
starts = np.flatnonzero(ink[1:] & ~ink[:-1]) + 1
pitch = (starts[-1] - starts[0]) / max(1, n - 1)
k = np.round((starts - starts[0]) / pitch)
ok = res["reason"] == "motion stopped" and len(starts) == n and len(set(k)) == n and np.abs(starts - starts[0] - k * pitch).max() < pitch / 4
print(f"lines {len(starts)}/{n} pitch {pitch:.2f} -> {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
