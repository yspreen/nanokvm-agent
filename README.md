# NanoKVM agent

Let an AI agent see and control a computer through a [Sipeed NanoKVM Lite](https://wiki.sipeed.com/hardware/en/kvm/NanoKVM/introduction.html). It includes a CLI and an MCP server for screenshots, OCR, clicking, scrolling, typing, reading long documents, and finding elements by description. The controlled computer needs no software installed.

```text
agent machine (Mac or Linux) → Tailscale or LAN → NanoKVM → HDMI + USB → target computer
```

Only connect it to computers you own or have permission to control.

## Parts

These are the Amazon Japan listings used for this setup. Equivalent parts work.

| Part | Link |
|---|---|
| Sipeed NanoKVM Lite | [B0DR91CK4D](https://www.amazon.co.jp/dp/B0DR91CK4D) |
| microSD card, 8 GB, with SD adapter | [B0HNNPTT15](https://www.amazon.co.jp/dp/B0HNNPTT15) |
| USB-A to USB-C cable, 0.5 m, Ohm SMT-L05DAC-W | [B0F9FB2WY4](https://www.amazon.co.jp/dp/B0F9FB2WY4) |
| HDMI cable, 1 m, KC Security KC-12844AM | [B0FX34NFP3](https://www.amazon.co.jp/dp/B0FX34NFP3) |
| Ethernet cable, Cat6, 3 m, Buffalo BSLS6NU30GR2 | [B00G3BY588](https://www.amazon.co.jp/dp/B00G3BY588) |

- The Lite comes without a microSD card, cables or a case, and has no Wi-Fi.
- The USB cable must carry data. It also powers the KVM from the target computer.
- You also need a way to write the microSD card, and an adapter if the target has no HDMI output.

## Set up the NanoKVM

1. Flash the latest [NanoKVM image](https://github.com/sipeed/NanoKVM/releases) to the microSD card. Sipeed's [quick start](https://wiki.sipeed.com/hardware/en/kvm/NanoKVM/quick_start.html) has the details.
2. Insert the card. Connect Ethernet to your router, HDMI from the target's output, and USB-C to the target. Wait a couple of minutes.
3. Find the KVM's IP address in your router and open it in Chrome. Log in with `admin` / `admin` and **change the password**.
4. Update the application in the web UI. You need 2.5.0 or later for MCP. This setup was tested on 2.5.4.
5. For remote access, set up [Tailscale](https://wiki.sipeed.com/hardware/en/kvm/NanoKVM/network/tailscale.html) in the web UI and put the agent machine on the same tailnet. Disable key expiry for the KVM so it stays connected. Never expose the KVM to the public internet.
6. Enable the **MCP Service** in the web UI and copy its API key.

## Set up the agent machine

Install [uv](https://docs.astral.sh/uv/). To find elements by description you also need a signed-in [Claude Code](https://code.claude.com/docs/en/setup) or Codex CLI.

```sh
git clone https://github.com/yspreen/nanokvm-agent && cd nanokvm-agent
cp .env.example .env
cp web-login.example.json web-login.json
chmod 600 .env web-login.json
```

### Values you have to add

Everything personal was removed from this repository. Fill these in yourself:

| Value | Where it goes | Where it comes from |
|---|---|---|
| KVM address | `KVM_URL` in `.env` | Tailscale admin console or your router |
| MCP API key | `KVM_KEY` in `.env` | NanoKVM web UI, MCP Service |
| Web UI username and password | `web-login.json` | The login you set in step 3 |
| Path to `web-login.json` | `KVM_WEB_LOGIN` in `.env` | Absolute path on your machine |
| Path for the session token | `KVM_VIDEO_SESSION` in `.env` | Any private absolute path. The file is created below |
| Path to the Claude CLI | `KVM_CLAUDE` in `.env` | Only if `claude` is not on your `PATH` |
| Server, deploy and target details | `<PLACEHOLDERS>` in [AGENTS.md](AGENTS.md) | Your own machines |
| Display (EDID) and USB IDs | NanoKVM settings, optional | Stock values work. Custom ones used here were removed |
| Tailnet IPs and SSH target | `bench/latency/udp/*_run.py`, `KVM_SSH` and `KVM_REMOTE_DIR` | Only for the latency experiments |

`.env`, `web-login.json` and `video-session` are ignored by git. Keep it that way.

### Create the video session and test

Live video is needed for `script`, `document` and `type`. This logs in once. Later logins happen automatically, for example after the KVM reboots.

```sh
uv run --env-file .env --extra live python -c 'import os; from kvm.live import login; login(os.environ["KVM_URL"].split("://")[1], os.environ["KVM_VIDEO_SESSION"])'
uv run --env-file .env --extra live kvm shot screen.png
```

`screen.png` should show the target's screen.

### Connect an agent

For Claude Code, from the repository root:

```sh
claude mcp add --scope user kvm -- env -u CLAUDECODE uv run --directory "$PWD" --env-file "$PWD/.env" --extra live kvm-mcp
mkdir -p ~/.claude/skills/kvm && cp SKILL.md ~/.claude/skills/kvm/
```

Any other MCP client can start the same `uv run … kvm-mcp` command over stdio.

## Use

```sh
alias k='uv run --env-file .env --extra live kvm'
k ocr 100,200,500,150                          # x,y,width,height in screen pixels
k click 350 275
k document 300,140,884,720 --top               # capture a whole scrolling pane
k type english "hello"
k tap "Save button in the Settings window"
```

- `find`, `tap` and `click_element` send screenshots to the model provider. The default `guarded` strategy refuses when it is unsure. It can still be wrong, so confirm anything irreversible yourself.
- `type` is calibrated for Windows with a Japanese 106/109 keyboard, Microsoft IME, a light taskbar, 1920×1080 and 150% scaling. It refuses to type on other setups.
- OCR uses Apple Vision on macOS and the slower RapidOCR on Linux.
- [SKILL.md](SKILL.md) covers every command and its limits.

## Try it without hardware

```sh
uv run playwright install chromium
uv run python -m kvm.sim "file://$PWD/bench/scenes/seed_settings.html" 8765
```

In a second terminal, `uv run kvm shot` uses the simulator by default. Run the tests with `uv run --extra live python -m unittest discover -s tests`.

Benchmark notes are in [bench](bench). Raw result files and device logs are not included.
