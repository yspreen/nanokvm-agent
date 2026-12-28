import threading, time, queue, unittest
import av
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from kvm.scan import Scanner, small, step, verify

DOC = np.random.default_rng(3).integers(0, 255, (1500, 160), dtype=np.uint8).repeat(2, 0).repeat(2, 1)[:1500, :160]
VIEW = 300


def text_doc(lines, pitch, width=900, size=0.7, ink=30):
    """Dark text on white, like the Windows apps where scanning once failed."""
    img = Image.new("L", (width, pitch * len(lines) + 40), 255)
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=pitch * size)
    for i, line in enumerate(lines):
        draw.text((12, 20 + i * pitch), line, fill=ink, font=font)
    return np.asarray(img)


def java_file(n=320):
    """Windows editor: long runs of near-identical import lines, blank lines, comments."""
    rng = np.random.default_rng(7)
    pkgs = "application.web.basket dao.basket dto.model.basket foundation.core.message base.spec.payment".split()
    names = "OrderInitializeLayout BasketOrderDisplay BasketInputInitCleanup PaymentService RefundPayment".split()
    out = []
    for i in range(n):
        r = rng.random()
        out.append("" if r < 0.12 else "// ******** edit by [ABC_1-1234] start 2020/01/01 ****//" if r < 0.2
                   else f"import com.example_store.app.sa.{rng.choice(pkgs)}.{rng.choice(names)}{rng.choice(['Model', 'Object', 'Dao', ''])};")
    return text_doc(out, 22)


def java_blocks(n=60):
    """Windows editor: one repeated 6-line check block (132 px period)."""
    names = "AccountCd UserCd LocaleId BasketNo ItemNo RegionCd ShopCd BuyerCd CatalogCd Currency".split()
    out = ["private BasketOrderViewObject loadDefaults(BasketOrderViewObject orderViewObject) {", ""]
    for i in range(n):
        f = names[i % len(names)] + ("" if i < len(names) else str(i // len(names)))
        out += [f"    // {f} input check", f"    if (ValueCheckOp.isNull(orderViewObject.get{f}())) {{",
                f"        // {f} is empty: take the default", f"        orderViewObject.set{f}(defaultsOp.get{f}());", "    }", ""]
    return text_doc(out, 22)


def explorer_list(n=60):
    """Explorer: thin text, sorted look-alike file names, mostly the same date."""
    words = "Order Destroy Execute Invoice Report Create Data Init Shipping Search Job Filter Check Reference Fix Basket".split()
    rng = np.random.default_rng(5)
    rows = sorted(f"{''.join(rng.choice(words, 3))}LogicImpl.java              2026/10/02 11:59          JAVA file          {rng.integers(5, 90)} KB"
                  for _ in range(n))
    return text_doc(rows, 43, 1010, 0.35, 70)


class FakeLive:
    """Scrolls a document under a viewport and streams frames. Wheel notches arrive after 60 ms;
    `animate` frames ease out each notch (1 = instant, like Windows editors). Optional parked
    I-beam pointer, Explorer's hover highlight on the row of that many px under the pointer,
    codec-like noise, `blur` seconds of soft frames after motion (the encoder catching up),
    and `clump`: a busy app handling queued notches together every that many seconds."""

    def __init__(self, doc=DOC, view=VIEW, pos=600, notch=30, animate=1, fps=60, cursor=None, noise=0, hover=0, clump=0, blur=0):
        self.doc, self.view, self.pos, self.notch, self.animate = doc, view, pos, notch, animate
        self.fps, self.cursor, self.noise, self.hover, self.clump, self.blur = fps, cursor, noise, hover, clump, blur
        self.pending, self.subs, self.run, self.moved = [], set(), True, 0
        self.rng = np.random.default_rng(1)
        threading.Thread(target=self.frames, daemon=True).start()

    def frames(self):
        while self.run:
            now = time.monotonic()
            for item in [p for p in self.pending if p[0] <= now]:
                self.pending.remove(item)
                pos = min(max(0, self.pos + item[1]), len(self.doc) - self.view)
                self.pos, self.moved = pos, now if pos != self.pos else self.moved
            view = self.doc[self.pos : self.pos + self.view].astype(np.int16)
            if self.cursor:
                x, y = self.cursor
                view[y - 9 : y + 10, x - 1 : x + 2] = 0  # I-beam parked over the pane
            if self.hover:
                top = (self.pos + y - 12) // self.hover * self.hover + 12 - self.pos
                view[max(0, top) : max(0, top + self.hover)] -= 12
            if self.noise:
                view += self.rng.integers(-self.noise, self.noise + 1, view.shape, dtype=np.int16)
            view = np.clip(view, 0, 255).astype(np.uint8)
            if now - self.moved < self.blur:
                view = cv2.GaussianBlur(view, (0, 0), 0.3 + 2 * (1 - (now - self.moved) / self.blur))
            rgb = np.repeat(view[:, :, None], 3, 2)
            frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb), format="rgb24").reformat(format="yuv420p")
            for q in list(self.subs):
                q.put((now, now, frame))
            time.sleep(1 / self.fps)

    def subscribe(self):
        q = queue.Queue()
        self.subs.add(q)
        return q

    def unsubscribe(self, q):
        self.subs.discard(q)

    def wheel(self, x, y, size, notches, gap=0):
        now, sign = time.monotonic(), 1 if notches > 0 else -1
        parts = np.diff(np.round(self.notch * (1 - 0.6 ** np.arange(self.animate + 1)) / (1 - 0.6 ** self.animate)))
        at = lambda t: -(-t // self.clump) * self.clump if self.clump else t
        self.pending += [(at(now + 0.06 + i * max(gap, 0.004)) + k / self.fps, sign * int(part))
                         for i in range(abs(notches)) for k, part in enumerate(parts)]


class Scan(unittest.TestCase):
    def capture(self, live, width, view):
        with Scanner(live, (0, 0, width, view), time.monotonic() + 60) as s:
            s.top()
            parts = [np.asarray(p.convert("L")) for p in s.down(200)]
        live.run = False
        self.assertEqual(s.reason, "motion stopped")
        return np.vstack(parts).astype(int)

    def test_top_then_down_is_exact(self):
        out = self.capture(FakeLive(), 160, VIEW)
        self.assertEqual(out.shape[0], len(DOC))
        self.assertLess(np.abs(out - DOC).mean(), 3)  # codec rounding only, no gaps or repeats

    def check_text(self, doc, out):
        self.assertEqual(out.shape[0], len(doc))
        # Ink row profiles must line up everywhere: a gap or repeat shifts every later line.
        ink = lambda a: (a < 128).mean(1)
        self.assertLess(np.abs(ink(out) - ink(doc)).max(), 0.05)

    def test_windows_editor_instant_scroll(self):
        """Windows editor, 3 lines (66 px) per notch, no animation, pointer parked."""
        doc = java_file()
        out = self.capture(FakeLive(doc, 815, pos=3000, notch=66, fps=30, cursor=(450, 407), noise=2), 900, 815)
        self.check_text(doc, out)

    def test_windows_explorer_list(self):
        """Explorer list of look-alike rows, smooth 3-row scroll."""
        doc = explorer_list()
        out = self.capture(FakeLive(doc, 460, pos=900, notch=129, animate=4, fps=30, cursor=(450, 230), noise=2), 900, 460)
        self.check_text(doc, out)

    def test_windows_editor_repeated_blocks(self):
        """6-line blocks repeat every 132 px; tracking took 528 for 660."""
        doc = java_blocks()
        out = self.capture(FakeLive(doc, 820, pos=2000, notch=66, fps=30, cursor=(450, 410), noise=2, clump=0.1), 900, 820)
        self.check_text(doc, out)

    def test_windows_explorer_short_list_hover(self):
        """22 files, 440 px view, pointer at the centre highlights its row."""
        doc = explorer_list(22)
        out = self.capture(FakeLive(doc, 440, pos=300, notch=129, animate=4, fps=30, cursor=(450, 220), noise=2, hover=43), 900, 440)
        self.check_text(doc, out)

    def test_step_and_verify(self):
        a = DOC[:VIEW]
        self.assertEqual(step(a, DOC[40 : 40 + VIEW]), 40)
        self.assertEqual(step(DOC[40 : 40 + VIEW], a), -40)
        self.assertEqual(verify(a, DOC[200 : 200 + VIEW], 199), 200)
        self.assertEqual(verify(a, DOC[200 : 200 + VIEW], 150), 200)  # a clear match overrules a tracking alias
        self.assertEqual(verify(a, DOC[200 : 200 + VIEW]), 200)  # untracked: searched directly
        tiled = np.tile(DOC[:20], (VIEW // 20, 1))
        self.assertIsNone(verify(tiled, np.roll(tiled, -40, 0), 40))  # repeated content never stitches

    def test_verify_windows_sessions(self):
        doc = java_blocks()
        # tracking aliased one 132 px block short (528); the views overlapped at 660.
        self.assertEqual(verify(doc[900:1720], doc[1560:2380], 528), 660)
        # Explorer highlights the row under the parked pointer in both views,
        # and the second view is still soft from the encoder.
        rows = explorer_list(22).astype(np.int16)
        a, b = rows[:440].copy(), rows[243:683].copy()
        a[200:243] -= 12
        b[184:227] -= 12
        a, b = a.astype(np.uint8), cv2.GaussianBlur(b.astype(np.uint8), (0, 0), 1)
        self.assertEqual(verify(small(a), small(b), None, 220), 243)
