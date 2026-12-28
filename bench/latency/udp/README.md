# Direct video over UDP experiment

Run `../../../.venv/bin/python bench.py` here. This is an offline transport experiment. The first test sends 3,600 fake H.264 access units over an actual loopback socket, checks byte equality and times fragmentation, send, receive and reassembly. The second runs a seeded delivery simulation. It models 60 fps, a 24 KB IDR every 30 frames, 1.5 KB deltas, 36 ms one-way delay, 0–3 ms jitter and independent packet loss. TCP stalls the ordered stream for one extra 72 ms RTT on loss. UDP adds one 1152-byte parity packet per multi-packet frame. UDP drops incomplete frames and rejects dependent frames until a keyframe. The simulation does not model bandwidth limits, congestion control, actual codec behavior or Tailscale routing.

Age measures how old the latest usable frame was at 60 Hz display samples after warmup. It excludes input, capture and decoding. This differs from measured input-to-screen latency.

| Loss | TCP median / p95 / p99 ms | UDP median / p95 / p99 ms | UDP usable frames |
|---|---|---|---|
| 0% | 50 / 50 / 50 | 50 / 50 / 50 | 3600 |
| 0.1% | 50 / 50 / 66.7 | 50 / 50 / 50 | 3600 |
| 1% | 50 / 100 / 116.7 | 50 / 50 / 133.3 | 3525 |
| 3% | 50 / 116.7 / 116.7 | 50 / 450 / 766.7 | 2987 |

Local loopback measured 0.059 ms median and 0.135 ms p95. No median improvement in the network model. Keep direct H.264 over TCP for now. Parity overhead adds roughly 51% relative to payload for this simulated workload.

`relay.py` is a prototype library only. Use connected UDP sockets on private Tailscale interfaces with restrictive peer ACLs. The CGNAT range check alone does not authenticate a peer. Start the receiver first, then supply the sender with a separately authenticated local NanoKVM direct video websocket. Restart both peers together. A production implementation would need session IDs, explicit stale-stream detection, congestion control, forced keyframe recovery and live testing. No live transport was deployed.
