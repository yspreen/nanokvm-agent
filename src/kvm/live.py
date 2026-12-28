"""On-demand NanoKVM direct video. Keep only the newest decoded frame."""
import os, time, threading
from pathlib import Path
from urllib.parse import urlsplit
from PIL import ImageChops


# {"username": ..., "password": ...} of the KVM web UI. A reboot rotates the KVM's token secret,
# so the saved session (KVM_VIDEO_SESSION) is renewed from this whenever the KVM answers 401.
LOGIN = Path(os.path.expanduser(os.getenv("KVM_WEB_LOGIN", "~/.config/kvm/web-login")))

# kbps, fps. Sharp enough to read a few frames after motion stops, and the KVM's
# Tailscale carries it without queueing (5 Mbps at 60 fps lags ~800 ms).
VIDEO = (4000, 30)

IDLE = 300  # seconds without a read before the stream closes; reopening costs about a second
WARM = 10  # frames before a new connection's clock offset is trusted


def login(host, session):
    """Log in like the web UI (CryptoJS AES with its fixed passphrase) and save the new token."""
    import base64, hashlib, json, httpx
    from urllib.parse import quote
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    creds = json.loads(LOGIN.read_text())
    salt, key = os.urandom(8), b""
    while len(key) < 48:  # OpenSSL EVP_BytesToKey(MD5), as CryptoJS does for a passphrase
        key += hashlib.md5(key[-16:] + b"nanokvm-sipeed-2024" + salt).digest()
    pad = padding.PKCS7(128).padder()
    enc = Cipher(algorithms.AES(key[:32]), modes.CBC(key[32:])).encryptor()
    data = enc.update(pad.update(creds["password"].encode()) + pad.finalize()) + enc.finalize()
    password = quote(base64.b64encode(b"Salted__" + salt + data).decode(), safe="-_.!~*'()")
    r = httpx.post(f"http://{host}/api/auth/login", json={"username": creds["username"], "password": password},
                   timeout=5, trust_env=False)
    body = r.json()
    token = r.cookies.get("nano-kvm-token") or (body.get("data") or {}).get("token")
    if body.get("code") != 0 or not token:
        raise RuntimeError("KVM web login failed: " + str(body.get("msg")))
    fd = os.open(session, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token)


class Live:
    def __init__(self, url, session):
        self.host = urlsplit(url).netloc
        self.session = session
        self.cv = threading.Condition()
        self.thread = None
        self.frame = None
        self.at = self.est = self.used = self.retry = 0
        self.error = None
        self.subs = set()
        self.input = None

    def _connect(self, path):
        """Web UI websocket; on 401 log in once with the saved credentials and retry."""
        from websockets.sync.client import connect
        from websockets.exceptions import InvalidStatus
        for again in (True, False):
            headers = {"Cookie": "nano-kvm-token=" + Path(self.session).read_text().strip()}
            try:
                return connect("ws://" + self.host + path, additional_headers=headers, compression=None,
                               proxy=None, open_timeout=3, close_timeout=1, max_queue=None).__enter__(), headers
            except InvalidStatus as exc:
                if not (again and exc.response.status_code == 401):
                    raise
                if not LOGIN.exists():
                    raise RuntimeError(f"KVM web session expired (reboot?) and {LOGIN} is missing") from None
                login(self.host, self.session)

    def _run(self):
        try:
            import av, httpx
            opened, lag, n = time.monotonic(), None, 0
            ws, headers = self._connect("/api/stream/h264/direct")
            self.error = None
            with ws:
                with httpx.Client(trust_env=False,timeout=2,headers=headers) as client:
                    for kind,value in zip(("quality","fps"),VIDEO):
                        client.post("http://"+self.host+"/api/vm/screen",json={"type":kind,"value":value}).raise_for_status()
                decoder = av.CodecContext.create("h264","r")
                decoder.thread_count = 1
                while self.subs or time.monotonic()-self.used < IDLE:
                    try:
                        packet = ws.recv(timeout=2)
                    except TimeoutError:
                        continue  # no HDMI signal, the display is asleep; frames resume here when it wakes
                    if not isinstance(packet,bytes) or len(packet)<10:
                        continue
                    if not decoder.is_open and packet[0]!=1:
                        continue
                    captured = int.from_bytes(packet[1:9], "little") / 1e6  # KVM clock, seconds
                    arrival, n = time.monotonic(), n + 1
                    # Frames can arrive 300 ms late in bursts, so arrival says nothing about age. The
                    # least delayed frame maps the KVM's clock to ours; the creep follows clock drift.
                    lag = min(arrival - captured, lag + 1e-5 if lag else 1e18)
                    for frame in decoder.decode(av.Packet(packet[9:])):
                        with self.cv:
                            self.est,self.frame = captured + lag,frame
                            self.at = self.est if n > WARM else opened  # never claims to be newer than it is
                            for q in self.subs:
                                q.put_nowait((arrival, captured, frame))
                            self.cv.notify_all()
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__
            self.retry = time.monotonic()+2
        finally:
            with self.cv:
                self.frame = self.thread = None
                self.cv.notify_all()

    def subscribe(self):
        """Queue of every decoded (arrival, capture time, frame) from now on. Starts the stream if needed."""
        import queue
        if not self.get():
            raise RuntimeError("Live stream unavailable: " + str(self.error))
        q = queue.Queue(maxsize=600)
        with self.cv:
            self.subs.add(q)
        return q

    def unsubscribe(self, q):
        with self.cv:
            self.subs.discard(q)

    def wheel(self, x, y, size, notches, gap=0.004):
        """Absolute-pointer wheel reports over the web UI input socket, one line each. Zero notches only connects."""
        if self.input is None:
            self.input = self._connect("/api/ws")[0]
        ax, ay = (min(32767, int(32767 * v / n) + 1) for v, n in ((x, size[0]), (y, size[1])))
        report = bytes([2, 0, ax & 255, ax >> 8, ay & 255, ay >> 8, (-1 if notches > 0 else 1) & 255])
        try:
            for i in range(abs(notches)):
                if i:
                    time.sleep(gap)
                self.input.send(report)
        except Exception:
            self.input = None
            raise

    def get(self, after=0, timeout=4):
        """Newest (capture time, frame) captured after `after` (our monotonic clock), without waiting if we
        already have it. None if no such frame comes in time."""
        end = time.monotonic()+timeout
        with self.cv:
            while (now := time.monotonic()) < end:
                self.used = now
                if self.frame and self.at > after and self.est > now-.25:
                    return self.at,self.frame
                if self.thread is None and now >= self.retry:
                    self.thread = threading.Thread(target=self._run,daemon=True)
                    self.thread.start()
                self.cv.wait(min(end-now,.5))


def configured(url):
    path = os.getenv('KVM_VIDEO_SESSION')
    if path:
        return Live(url,path)


def scroll_frame(k, notches, region=None, timeout=0.8):
    """One input only. Pixel change is evidence of motion, not proof of its cause."""
    first=k.live.get(k.after) if k.live else None
    before=first[1] if first else k.screenshot()
    size=before.width,before.height
    x,y,w,h=region or (0,0,*size)
    if not (0<=x<x+w<=size[0] and 0<=y<y+h<=size[1] and 0<abs(notches)<=120):
        raise ValueError('invalid viewport or wheel amount')
    box=x,y,x+w,y+h
    def thumb(im):
        if hasattr(im,'planes'):
            from PIL import Image
            plane=im.planes[0]
            gray=Image.frombuffer('L', size, plane, 'raw', 'L', plane.line_size, 1)
        else:
            gray=im.convert('L')
        a=gray.crop(box)
        a.thumbnail((320,180),resample=0)
        return a
    base=thumb(before)
    start=time.monotonic()
    k.scroll(notches)
    after=start
    deadline=start+timeout
    img=before
    changed=False
    while time.monotonic()<deadline:
        got=k.live.get(after,timeout=max(.01,deadline-time.monotonic())) if first else None
        if got:
            after,img=got
        elif first:
            raise RuntimeError("Stream lost after scroll. Inspect without retrying input.")
        else:
            img=k.still()
        if (img.width,img.height)!=size:
            raise RuntimeError("resolution changed after scroll; inspect before further input")
        delta=ImageChops.difference(base,thumb(img))
        if sum(delta.histogram()[28:])>max(4,delta.width*delta.height*.005):
            changed=True
            break
    elapsed=round((time.monotonic()-start)*1000)
    if first:
        img=img.to_image()
    k.size,k.last=img.size,img
    return img.crop(box),changed,elapsed
