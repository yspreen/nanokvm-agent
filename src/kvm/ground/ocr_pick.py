"""OCR -> numbered list of text boxes with coordinates -> ONE text-only model call picks the id (no image sent).

Env OCRPICK_ICONS=1 also lists the non-text boxes from elements.py (unlabeled, geometry only), so the model can
pick e.g. the box right of the "Bluetooth" row's "Off" label.
"""
import os
from kvm.ground.elements import selection_id, candidates, texts


def locate(img, instruction, ctx):
    icons = os.environ.get("OCRPICK_ICONS") == "1"
    items = candidates(img) if icons else [{"box": l["box"], "text": l["text"]} for l in texts(img) if l["text"]]
    if not items:
        return {"x": None, "n_items": 0}
    w, h = img.size
    lines = []
    for i, c in enumerate(items):
        x, y, bw, bh = c["box"]
        label = f'"{c["text"]}"' if c["text"] else "[non-text box]"
        lines.append(f"{i} {label} center=({x + bw // 2},{y + bh // 2}) size={bw}x{bh}")
    prompt = (f"A {w}x{h} screen was parsed into the elements below (OCR text lines"
              f"{' and unlabeled non-text boxes such as icons, toggles, buttons' if icons else ''}). "
              "Coordinates are pixels, origin top-left.\n\n" + "\n".join(lines) +
              f"\n\nWhich element should be clicked for: {instruction}\n"
              "Reply with only its id number, or `none` if no listed element is it.")
    txt = ctx.ask(prompt)
    idx = selection_id(txt, len(items))
    if idx is None:
        return {"x": None, "raw": txt, "n_items": len(items)}
    x, y, bw, bh = items[idx]["box"]
    return {"x": x + bw // 2, "y": y + bh // 2, "raw": txt, "n_items": len(items)}
