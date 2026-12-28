"""No model: pull the label out of the instruction, OCR the screen, fuzzy-match, click the matched text.

Answers only when exactly one OCR line matches well; otherwise {"x": None} so a router can fall back.
Declines instructions that point at a non-text thing (icon, toggle, arrow...) or need spatial reasoning,
unless they quote a label that is the target itself (not a landmark: "the row whose note says 'late PO'").
"""
import re
from rapidfuzz import fuzz
from kvm.ground.elements import frac_in, texts

QUOTE = re.compile(r"[\"'‘“]([^\"'’”]{2,60})[\"'’”]")
CONTROL = re.compile(r"\b(icon|toggle|switch|checkbox|check box|radio|arrow|chevron|slider|avatar|logo|image|thumbnail|"
                     r"x\b|close|minimi[sz]e|maximi[sz]e|dot|star|heart|bell|gear|kebab|hamburger|menu button)\b", re.I)
SPATIAL = re.compile(r"\b(first|second|third|fourth|fifth|last|\d+(st|nd|rd|th)|row|column|above|below|under|left of|right of|"
                     r"next to|beside|between|behind|inside|within|group|section)\b", re.I)
SCOPE = re.compile(r"\b(behind|inside|within|group|section)\b", re.I)  # "the 'CTA button' layer inside the Footer group": duplicates
VERB = re.compile(r"^\s*(please\s+)?(click( on)?|press|tap|open|select|choose|go to|launch|switch to)\s+", re.I)
# verbs whose target is a control beside the label (toggle, eye, chevron, trash), not the label itself
ACTION = re.compile(r"^\s*(hide|show|turn|enable|disable|toggle|delete|remove|copy|expand|collapse|check|tick|uncheck|untick|"
                    r"restore|reset|mute|unmute|drag|pin|unpin|star|edit|rename|download|sort|filter)\b", re.I)
FILLER = re.compile(r"\b(the|a|an|button|link|tab|item|entry|option|label|text|field|menu|submenu|view|page|chip|"
                    r"labeled|labelled|called|named|that says|which says)\b", re.I)
RELATION = re.compile(r"\b(whose|says|saying|containing|row|line|column|cell|next to|beside|for)\b", re.I)  # quote is a landmark
MIN_SCORE = 88


def query(instruction):
    """(label, quoted?) or (None, False) when the instruction is not simply "click this visible label"."""
    if CONTROL.search(instruction) or ACTION.search(instruction):
        return None, False
    q = QUOTE.search(instruction)
    if q and not (RELATION.search(instruction[:q.start()]) or SCOPE.search(instruction)):
        return q[1], True
    if SPATIAL.search(instruction):
        return None, False
    # keep only the head phrase: "open the Advanced tab of Preferences" -> "Advanced"
    head = re.split(r",|\b(?:in|on|at|of|from|for|to|with|under|inside|within)\b", VERB.sub("", instruction), maxsplit=1, flags=re.I)[0]
    label = re.sub(r"\s+", " ", FILLER.sub(" ", head)).strip(" .,:")
    return (label, False) if len(norm(label)) >= 4 else (None, False)  # "new", "add": too generic to trust


def norm(s):
    return " ".join(re.sub(r"[^\w]+", " ", s.lower()).split())


def spans(img):
    """Every run of neighbouring text pieces on one OCR line (pieces are cut finer than labels)."""
    lines = {}
    for p in texts(img):
        lines.setdefault(p["line"], []).append(p)
    out = []
    for ps in lines.values():
        for i in range(len(ps)):
            if not ps[i]["text"]:
                continue
            for j in range(i, len(ps)):
                if not ps[j]["text"]:
                    continue
                t = " ".join(p["text"] for p in ps[i:j + 1] if p["text"])
                x0, y0 = ps[i]["box"][:2]
                box = (x0, y0, ps[j]["box"][0] + ps[j]["box"][2] - x0, ps[i]["box"][3])
                out.append((t, box))
    return out


def locate(img, instruction, ctx=None):
    label, quoted = query(instruction)
    if not label or len(norm(label)) < 2:
        return {"x": None, "why": "no label"}
    lab = norm(label)
    scored = []
    for t, box in spans(img):
        t = norm(t)  # OCR drops/garbles punctuation ("Save & Exit" -> "Save Exit"): compare words only
        if len(t) < 2:
            continue
        al = fuzz.partial_ratio_alignment(lab, t)  # the label (or most of it) inside the OCR text
        if al.score >= MIN_SCORE and (al.dest_end - al.dest_start) >= 0.8 * len(lab):
            scored.append((al.score + 0.1 * fuzz.ratio(lab, t), t, box, al))
    if not scored:
        return {"x": None, "why": f"no match for {label!r}"}
    scored.sort(key=lambda s: -s[0])
    best = scored[0]
    rivals = [s for s in scored[1:] if s[3].score >= best[3].score - 5 and not frac_in(s[2], best[2]) and not frac_in(best[2], s[2])]
    if rivals:
        return {"x": None, "why": f"ambiguous {label!r}: {[best[1]] + [s[1] for s in rivals[:2]]}"}
    _, t, (x, y, w, h), al = best
    cx = x + w * (al.dest_start + al.dest_end) / 2 / len(t)  # aim at the label's characters inside a longer text
    return {"x": round(cx), "y": round(y + h / 2), "label": label, "matched": t}
