# Wheel-to-pixel trace, mirrored Mac, NanoKVM Lite 2.5.4, 1080p60

32 alternating relative HID wheel reports from a cloud server through the KVM terminal. Each toggled a 96×64 AppKit panel. ScreenCaptureKit watched an 8×8 crop only. All 32 transitions matched the expected polarity in decoded H.264. The input path is the direct HID prototype, not the production MCP scroll endpoint.


Mean dispatch to decoded pixel 163.68 ms. Same-request terminal acknowledgment averaged 78.00 ms, including HID write and terminal processing. Subtracting this proxy leaves 85.68 ms. The more familiar 71.8 ms ICMP baseline leaves 91.88 ms. Neither subtraction isolates software alone.

| Stage | Mean ms |
|---|---:|
| VM to pre-write on device, estimated | 38.16 |
| Device HID write | 0.28 |
| End write to macOS event timestamp | 1.52 |
| Event to AppKit handler | 0.95 |
| Handler to draw callback | 0.29 |
| Draw callback to ScreenCaptureKit presentation timestamp | 24.38 |
| Presentation to changed H.264 frame PTS | 33.71 |
| Frame PTS to VM packet arrival | 61.46 |
| Decode and luma sample | 2.93 |

The PTS-to-arrival interval includes encoder and network. In a separate 121-interrupt probe the median hardware encode was 11.719 ms and sampled interrupt minus latest received PTS was 22.503 ms. Independent LAN PTS-to-receipt median 22.174 ms across 125 frames. The two probes have millisecond uncertainty and cannot be added. The residual after subtracting the acknowledgment and 11.719 ms encode estimate is about 9.9 ms including other video processing and differential transit.

Clock mapping used minimum RTT from 16 exchanges before and after, assuming symmetry. Mac-to-device half-RTT bounds 2.2–3.8 ms. VM-to-device half-RTT about 37 ms, so one-way estimates are less certain. The complete RTT and matched acknowledgment subtraction use only the VM clock. Presentation time is a compositor timestamp, not electrical HDMI output. The roughly two-frame gap includes mirroring, scanout, receiver and capture timing. No independent receiver hardware timestamp was available. This test measures first change, not completed document scrolling or OCR.
