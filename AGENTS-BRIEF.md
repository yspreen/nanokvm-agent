# Shared brief for agents working on this repo

Goal: let an AI agent (running in T3 Code on a machine on the same Tailscale account) control a remote computer
through a Sipeed **NanoKVM Lite** (LicheeRV Nano / SG2002, HDMI capture via LT6911,
USB HID gadget, EDID 1920x1080@60). It must: see the screen, OCR a region FAST,
click a coordinate, scroll and read, click an element described in words.

## The device API we target
NanoKVM app >= 2.5.0 has a native MCP endpoint `POST http(s)://<kvm>/api/mcp` (stateless JSON-RPC, `Authorization: Bearer <key>`),
tools: cube_screenshot (JPEG, quality clamped 51-60), cube_move_mouse / cube_click_mouse (absolute coords normalized 0..1),
cube_scroll_mouse (deltaY wheel notches, HID convention +=up), cube_type_text, cube_press_keys (KeyboardEvent.code names).
Source: https://github.com/sipeed/NanoKVM (server/service/mcp).

## What exists (read these first, they are short)
- src/kvm/client.py  `KVM(url)`: screenshot() -> PIL (1920x1080), click(x,y), move, scroll(notches>0 = down), type, keys. Pixels in, normalized out.
- src/kvm/sim.py     simulated NanoKVM: same MCP protocol, "target machine" = headless Chromium page 1920x1080, JPEG q55, draws the pointer.
                     Start your OWN instance on your OWN port: `uv run python -m kvm.sim about:blank <port> &`
                     Test-only: POST /sim/load {"url": file://...}, GET /sim/clicks (data-t of what each mousedown hit), GET /sim/boxes.
- src/kvm/ocr.py     Apple Vision OCR via ocrmac: ocr(img, region=(x,y,w,h), level='fast'|'accurate') -> [{text, conf, box}] in screen px.
- src/kvm/llm.py     ask(prompt, images, model='sonnet'|'haiku'|'opus') -> (text, secs): a bare `claude -p` call (no tools/settings/CLAUDE.md), ~1.7s.
- src/kvm/ground/    strategies: `locate(img, instruction, ctx) -> {"x","y",...}`; ctx.ask(...) counts model calls; ctx.kvm for closed loop.
                     ground/direct.py = baseline (one Sonnet call on a 1280-wide downscale) -> 7/7 on the easy seed scene, 1.7s.
- bench/run.py       closed-loop bench: `uv run python bench/run.py --strategy NAME --port <port> --tasks bench/tasks_hard.json [--model haiku] [--limit N]`
                     loads each scene in the sim, screenshots through the MCP protocol, runs locate, clicks through the protocol, checks the hit.
- bench/scenes/*.html scenes (1920x1080, every clickable target has a unique data-t), bench/tasks.json (seed), bench/tasks_hard.json (hard set, growing).

## Rules
- DO NOT touch this Mac: no computer-use on desktop apps, no real mouse/keyboard, no screen capture of the host. Everything runs against your own sim.
  The only allowed GUI use is web research in your OWN Safari window: rust-computer-use `open_browser_window` with a unique `name`,
  then app "Safari#<name>". Research through Google (google.com/search?q=...), and click into results to read the pages themselves.
  Don't let huge pages flood your context: read selectively.
- Only edit the files your brief says you own. Do not git commit (the lead commits). Do not change client.py/sim.py/llm.py/run.py;
  if you need a change there, describe it in your report.
- Model calls go through ctx.ask / kvm.llm.ask (they cost the user's subscription: be purposeful; use --limit while developing).
- Python: `uv run python ...` from the repo root. Keep code short; every line must earn its place.
- Final report (your last message): what you built (file paths), a results table (accuracy, median seconds, model calls per click,
  per task kind), what failed and why, and your recommendation. Numbers must come from runs you actually did.
