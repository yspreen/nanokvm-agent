# NanoKVM Lite 2.5.4 latency experiments

Measured sender clock to first decoded test patch transition on a mirrored Mac, 1080p. The small panel toggled brightness on wheel input. No OCR or model time. The app used an authenticated terminal for temporary trials only. No firmware image or persistent daemon installed.

## Cloud server via Tailscale

Two alternating blocks of 10 per method, milliseconds. Stock MCP input with direct H.264 median 170.5. Direct relative USB wheel with the same video median 159.5.

    MCP 263 172 188 183 169 173 217 169 211 163
    HID 183 153 153 153 191 164 169 153 169 153
    MCP 303 167 161 181 166 178 166 152 169 169
    HID 204 155 175 155 146 153 153 168 171 169

Live UDP via a Python relay on the KVM, 10 validated transitions, median 217.5 ms. Includes relay overhead. Initial pilot excluded because a stale frame triggered a false positive. Retest required alternating expected intensities.

    UDP 168 163 166 184 242 193 243 262 269 244

## Local

See sweep.log for raw samples. 60 fps, 1000 kbps was fastest. Acknowledged flow with GOP 10/30/100 measured 86.5/87/89 ms. No deep VI, VPSS or VENC queues observed. No persistent buffer or encoder patch justified.

Device-local JPEG stream, 1/8 scale grayscale decode and probe at a fixed pixel, input to detection in ms, no network return. Median 1107.5 ms. Detector-only synthetic performance excludes capture and decode.

    JPEG 1181 1186 1216 1021 1034 1008

These results measure a high contrast patch, not settled document pixels. Keep stock input and 60 fps direct H.264 until a narrowly scoped HID endpoint can be deployed without an interactive root terminal. No claim of reaching one network RTT.
