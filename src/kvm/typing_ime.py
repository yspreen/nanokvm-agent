"""Windows Japanese 106/109 keyboard, Microsoft IME in romaji mode."""

import re
import time
from functools import cache
import unicodedata
import numpy as np

# USB keyboard usages, indexed by physical key position on the JIS keyboard.
JIS = {chr(97 + i): (0, 4 + i) for i in range(26)}
JIS.update({chr(65 + i): (2, 4 + i) for i in range(26)})
for start, plain, shifted in (
    (30, "1234567890", "!\"#$%&'() "),
    (45, "-^", "=~"),
    (47, "@[]", "`{}"),
    (51, ";:", "+*"),
    (54, ",./", "<>?"),
    (135, "\\", "_"),
    (137, "\\", "|"),
):
    for index, (lower, upper) in enumerate(zip(plain, shifted, strict=True)):
        JIS[lower] = (0, start + index)
        if upper != " ":
            JIS[upper] = (2, start + index)
JIS[" "] = (0, 44)

ROMAJI = {}
for prefix, row in (
    ("", "あいうえお"),
    ("k", "かきくけこ"),
    ("g", "がぎぐげご"),
    ("s", "さしすせそ"),
    ("z", "ざじずぜぞ"),
    ("t", "たちつてと"),
    ("d", "だぢづでど"),
    ("n", "なにぬねの"),
    ("h", "はひふへほ"),
    ("b", "ばびぶべぼ"),
    ("p", "ぱぴぷぺぽ"),
    ("m", "まみむめも"),
    ("r", "らりるれろ"),
    ("x", "ぁぃぅぇぉ"),
):
    ROMAJI.update(zip(row, (prefix + v for v in "aiueo"), strict=True))
ROMAJI.update(
    や="ya",
    ゆ="yu",
    よ="yo",
    ゃ="xya",
    ゅ="xyu",
    ょ="xyo",
    っ="xtsu",
    ん="nn",
    わ="wa",
    を="wo",
    ゔ="vu",
    ゎ="xwa",
)
ROMAJI.update({"ー": "-", "、": ",", "。": ".", "！": "!", "？": "?", "・": "/"})

KANJI = re.compile("[一-鿿々]")


@cache
def dictionary():
    from pykakasi import kakasi

    return kakasi()


def plan(text, language, reading=None):
    """Validate the entire request before even changing modes."""
    if not isinstance(text, str) or not 1 <= len(text) <= 128:
        raise ValueError("expected 1–128 characters")
    if language == "english":
        if reading is not None or not all(c in JIS for c in text):
            raise ValueError("English requires printable ASCII and no reading")
        return [("english", [JIS[c] for c in text])], False
    if language != "japanese":
        raise ValueError("language must be english or japanese")
    text = unicodedata.normalize("NFC", text)
    convert = bool(KANJI.search(text))
    if reading is not None and (not convert or not reading or len(reading) > 128):
        raise ValueError("reading requires kanji and a nonempty kana reading")
    if not all(c in ROMAJI or "ァ" <= c <= "ヴ" or KANJI.fullmatch(c) for c in text):
        raise ValueError("expected kana, kanji or Japanese punctuation")
    if convert and reading is None:
        parts = dictionary().convert(text)
        if "".join(p["orig"] for p in parts) != text:
            raise ValueError("supply the complete kana reading")
        reading = "".join(
            p["hira"] if KANJI.search(p["orig"]) else p["orig"] for p in parts
        )

    runs = []
    target = "japanese"
    for c in unicodedata.normalize("NFC", reading or text):
        if "ァ" <= c <= "ヴ":
            target = "katakana"
            c = chr(ord(c) - 96)
        elif c not in "ー、。！？・":
            target = "japanese"
        if c not in ROMAJI:
            raise ValueError("unsupported kana, supply a kana reading")
        if not runs or runs[-1][0] != target:
            runs.append((target, []))
        runs[-1][1].extend(JIS[k] for k in ROMAJI[c])
    if sum(len(keys) for _, keys in runs) > 128:
        raise ValueError("split text into runs of at most 128 keystrokes")
    return runs, convert


# Binary glyph masks for the taskbar icons at 150% display scale.
MASKS = {
    "katakana": [
        4096,
        6144,
        6144,
        6144,
        6144,
        6144,
        4194240,
        4194240,
        3151872,
        3151872,
        3151872,
        3151872,
        3147776,
        3147776,
        3148800,
        3148800,
        3147264,
        3147264,
        3146496,
        1049344,
        1048960,
        1573056,
        1015904,
        491520,
    ],
    "english": [
        0x003000,
        0x003000,
        0x003000,
        0x007800,
        0x004800,
        0x00CC00,
        0x00CC00,
        0x008400,
        0x018600,
        0x018600,
        0x010200,
        0x030300,
        0x020300,
        0x020100,
        0x060180,
        0x07FF80,
        0x0FFFC0,
        0x0C00C0,
        0x080040,
        0x180060,
        0x180060,
        0x100020,
        0x300030,
        0x200010,
    ],
    "japanese": [
        0x000200,
        0x000600,
        0x000200,
        0x0E0200,
        0x07FFF0,
        0x007FF8,
        0x000300,
        0x000300,
        0x008300,
        0x01FF00,
        0x07FF00,
        0x0CC3C0,
        0x184360,
        0x306230,
        0x302210,
        0x303218,
        0x301608,
        0x301E08,
        0x300C0C,
        0x180608,
        0x180318,
        0x0C01F0,
        0x07C060,
        0x01E000,
    ],
}


def detect(image):
    if image.size != (1920, 1080):
        return None
    tray = np.asarray(image.crop((1566, 1028, 1598, 1060)).convert("L"))
    # Judge only the letter and its light margin. Neighbouring icons change (wired, Wi-Fi, battery).
    if tray[:, :4].min() < 155:
        return None
    glyph = tray < 130
    for language, rows in MASKS.items():
        mask = (np.array(rows)[:, None] >> np.arange(24)) & 1
        if np.count_nonzero(glyph != np.pad(mask, 4)) <= 22:
            return language
    return None


def mode(live, warmup=0.35, expected=None):
    # Drain startup frames. Never substitute a cached still for a live frame.
    if not live or not live.get():
        raise RuntimeError("typing requires live Windows video")
    result = None
    for delay in [warmup] + [0.12] * (12 if expected else 1):
        frame = live.get(time.monotonic() + delay)
        current = detect(frame[1].to_image()) if frame else None
        if expected:
            if current == result == expected:
                return current
            result = current
            continue
        if not current or (result and result != current):
            raise RuntimeError("unknown or unstable Windows IME indicator")
        result = current
    if expected:
        raise RuntimeError("IME switch unconfirmed, inspect before continuing")
    return result


def type_text(live, text, language, reading=None):
    runs, convert = plan(text, language, reading)
    current = mode(live, 1.2)
    with live._connect("/api/ws")[0] as ws:

        def press(modifier, usage):
            try:
                ws.send(bytes([1, modifier, 0, usage, 0, 0, 0, 0, 0]))
                time.sleep(0.02)
            finally:
                ws.send(bytes([1] + [0] * 8))
            time.sleep(0.02)

        for target, reports in runs:
            if current != target:
                # JIS half-width/full-width, Hiragana and Shift+Hiragana.
                press(
                    *{"english": (0, 53), "japanese": (0, 136), "katakana": (2, 136)}[
                        target
                    ]
                )
                current = mode(live, 0.15, expected=target)
                if current != target:
                    raise RuntimeError(
                        "IME switch unconfirmed, inspect before continuing"
                    )
            for i, report in enumerate(reports):
                if i and i % 24 == 0 and mode(live, 0.04) != target:
                    raise RuntimeError("IME changed, partial text possible")
                press(*report)
        if mode(live, 0.12) != current:
            raise RuntimeError("IME changed, inspect partial text")
        if convert:
            press(
                0, 44
            )  # Space requests conversion. Never assume the top candidate is correct.
        time.sleep(0.6)
    if language == "english":
        return "sent, verify text"
    return "inspect IME result, verify exact text and underline before confirming"
