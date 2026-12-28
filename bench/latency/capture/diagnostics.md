# NanoKVM Lite capture diagnostics

Observed on app 2.5.4 with the existing 1080p60 direct H.264 stream. All probes were reads in the web terminal. No settings or firmware files were changed.

- /proc/cvitek/vi reported input 1920×1080, active 60–61 Hz, channel depth 0.
- /proc/cvitek/vpss reported enabled group 0 channel 0 at 60 → 60 with depth 0. Channel 1 at 60 → 30 was disabled.
- /proc/cvitek/venc reported CBR, NORMALP, ByFrame Y, EsBufQueueEn 0, VencBufferCache 0.
- /proc/cvitek/h264e reported Base profile. Whole-frame output excludes early delivery of individual slices under the current configuration.
- The deployed libkvm_mmf.so contains bindings for VI → VPSS → VENC and full-frame CVI_VENC_GetStream / ReleaseStream. libvenc.so exports CVI_VENC_SetH264SliceSplit, but enabling slice splitting alone does not make the server and decoder deliver partial pictures.

Ten samples from /proc/cvitek/venc spaced roughly 50 ms apart showed LeftBytes=0 and CurPacks=0 every time. LeftFrm was zero twice and one eight times. Hardware encode durations in microseconds were 11731, 11386, 11719, 11703, 11714, 11724, 11703, 11722, 11709, 11721. Median 11716.5 µs. Throughput 59–60 fps.

There is no evidence of a deep queue at these exposed stages. The counters do not cover the HDMI receiver, display composition, Go server, socket buffers or decoder. A zero channel depth does not prove zero pipeline delay. These timings do not measure end-to-end latency. Do not lower buffer-pool allocations on the assumption that allocated buffers equal queued frames.
