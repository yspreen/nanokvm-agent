# NanoKVM agent notes

Read [SKILL.md](SKILL.md) for agent commands and [README.md](README.md) for setup. Fill in every `<PLACEHOLDER>` in a private copy. Don't commit addresses, keys or captured screens to a public repository.

## How the machines connect

```text
Agent machine <SERVER_SSH>
  T3 / Claude Code → kvm-mcp (stdio) or kvm (CLI)
  → Tailscale <SERVER_TAILNET_IP> → <KVM_TAILNET_IP> (or <KVM_LAN_IP> on the same network)
                      ↓ NanoKVM Lite, <KVM_HOSTNAME>
Target computer HDMI out → NanoKVM HDMI in → captured video to controller
Target computer USB port ← NanoKVM USB HID ← keyboard, mouse and wheel reports
```

- The KVM runs Tailscale itself over wired Ethernet. The target computer needs no remote agent or Tailscale client.
- Use the tailnet address for `KVM_URL`. The LAN address may change. Do not expose KVM HTTP or WebSockets to the public internet.
- The target is whichever computer is physically wired to HDMI and USB, and the two can go to different hosts. Verify the actual screen before input.
- Tested on a Sipeed NanoKVM Lite, app 2.5.4, 1920×1080 capture. Night Shift on a source Mac can tint HDMI captures orange.
- An app update can reset custom USB descriptors. If you changed the EDID or USB IDs, back them up first and check them after every update, reboot and power cycle. A rewritten EDID only takes effect after a full power cycle.

## Runtime and credentials

- `.env` supplies the settings, see [.env.example](.env.example). Without a URL the client defaults to the local simulator. Without a video session it uses still captures. Restart running MCP processes after code updates.
- Model-based element finding can send screenshots to a provider. Confirm permission before sharing.
- A KVM reboot or power cycle rotates the device's JWT secret, so the stored token gets HTTP 401. [live.py](src/kvm/live.py) then logs in again from `KVM_WEB_LOGIN` and rewrites `KVM_VIDEO_SESSION` (mode 0600, only after a token arrives). The web login is `POST /api/auth/login` with the password AES-encrypted the way the web UI does it (CryptoJS passphrase format). The token comes back in the `nano-kvm-token` cookie. Never print, commit or copy secret contents into chat, logs or project files.

## Control and capture

- [client.py](src/kvm/client.py) calls the device's native `POST /api/mcp` for stills and input. This is separate from the agent-facing [MCP server](src/kvm/mcp_server.py). Native wheel calls can recenter the pointer and send only one notch regardless of requested magnitude.
- [live.py](src/kvm/live.py) uses `/api/stream/h264/direct` for H.264 and `/api/ws` for wheel bursts. It configures 4 Mbps at 30 fps via `/api/vm/screen`, a device-wide setting. Faster streams can back up over a tailnet. WebSocket input can temporarily block native input with “manual control is active”.
- [scan.py](src/kvm/scan.py) tracks movement and checks settled overlaps. [document.py](src/kvm/document.py) writes PNG tiles and a manifest in a private temporary directory on the executing machine. [script.py](src/kvm/script.py) runs bounded recipes. Use `scroll_document(x,y,w,h,from_top=True)` or `kvm document x,y,w,h --top --output images`. Measure the rectangle in original screenshot pixels, excluding fixed chrome and scrollbars.
- Before scrolling, verify the intended window is visible and unobstructed and the pointer will land inside its content. Stop if focus changes or the user takes over. Never send unrelated clicks or keys during scroll-only tests. Prefer a small disposable document. Close only test documents you created.
- Two stationary probes are evidence of a boundary. A blocked pane can look identical. Inspect the first and last tiles and any ambiguous seam. Use a known unique end marker when available. Preserve partial captures and never silently bridge gaps. Linux RapidOCR can be slow and lose spaces or characters. Prefer images and verify important text. Mac Vision and Linux OCR have different accuracy.

## Scanner notes

- macOS accelerates rapid wheel reports and merges queued events. Windows moves 3 lines per notch: about 66 px in one editor, which jumps instantly, and 129 px in Explorer, which eases out. The scanner starts with a 2-notch calibration burst and sizes later bursts from the measured motion.
- Known traps: look-alike rows such as sorted file lists or repeated code blocks can fool both the frame tracker and the overlap match. Explorer highlights the row under the pointer, and editors show an I-beam. The encoder output is soft for about 100 ms after motion. `verify` ignores the rows around the pointer, the scanner waits for a sharp, still frame, and a failed match waits again and then backs off. Each real failure has a matching synthetic test in [tests/test_scan.py](tests/test_scan.py).

## Debugging

- Each capture keeps its tiles and `manifest.json` in a private `kvm-document-*` temporary directory. The manifest's `reason` holds the overlap diagnostics (`expected`, `found`, `residual`, `runner_up`). Reproduce from these files and add a synthetic test before touching the target.
- Send no input to the target without its user's permission, because they may be using it.
- Screenshots pile up on a server. [purge.py](src/kvm/purge.py) deletes capture tiles and Claude Code `tool-results` images older than 1 h and strips images from transcripts idle for 1 h. It affects **all** Claude Code transcripts of that account, so try `--dry-run` first. Linux only. Hourly cron entry:

```cron
17 * * * * cd <REPO_DIR> && PYTHONPATH=src .venv/bin/python -m kvm.purge >> <LOG_FILE> 2>&1
```

## Checks

```sh
uv run --extra live python -m unittest discover -s tests
uv run --env-file .env --extra live kvm script "capture all" --region 300,140,884,720 --dry-run
```

Dry run checks syntax only. [bench/scan_check.py](bench/scan_check.py) sends real wheel input. Use it only with an authorized, visible numbered fixture and measured region. Its line grid checks spacing and count, not text identity. Earlier physical tests captured 2,000 lines in about 15.5 seconds locally and 19.6 seconds from a cloud server.
