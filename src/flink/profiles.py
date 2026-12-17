"""Named experiment profiles. `short` is the 1x-acceleration profile: 20 event-minutes, window 5 min,
slide 30 s, 2-minute 5x step burst at minute 8, so wall time equals event time and the 2 s SLA is
in the same units as the simulator's."""
SHORT = dict(hours=20 / 60, burst_at_min=8, burst_len_min=2, burst_mult=5.0, burst_shape="step",
             window_min=5, slide_min=0.5)
PROFILES = {"default": {}, "short": SHORT}
