"""~/.venvs/reels/bin/python music.py out.wav length [cues.json]
Synthesised music bed (no samples, no licences): a slow minor pad (Am–F–C–G, 8 s per chord), a soft sub pulse and a
filtered-noise air layer, 48 kHz stereo. cues.json (optional): {"drops": [t, ...], "build": t, "swell": t}
  drops: the bed falls to near-silence for ~1.2 s at each t (BLOCKED stamps); build: the pulse enters at t ("Meet…");
  swell: the bed rises for the end card from t."""
import json, sys
import numpy as np
R = 48000
out, length = sys.argv[1], float(sys.argv[2])
cues = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}
n = int(R * length); t = np.arange(n) / R
chords = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]          # Am F C G (MIDI)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
pad = np.zeros(n); seg = 8.0
for i, chord in enumerate(chords * int(length // (seg * 4) + 2)):
    a, b = int(i * seg * R), int((i + 1) * seg * R + R)                      # 1 s overlap for a soft crossfade
    if a >= n: break
    b = min(b, n); tt = t[a:b] - t[a]
    env = np.minimum(1, tt / 1.5) * np.minimum(1, (tt[-1] - tt + 1e-9) / 1.0)
    for m in chord:
        f = hz(m)
        pad[a:b] += env * (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt + 0.3) + 0.15 * np.sin(2 * np.pi * f * 1.003 * tt)) / 3
pulse_env = np.exp(-((t % 0.5) / 0.09))                                   # 120 bpm sub pulse
pulse = 0.5 * pulse_env * np.sin(2 * np.pi * 55 * t)
pulse *= np.clip((t - cues.get("build", 0)) / 2.0, 0, 1)
rng = np.random.default_rng(7); air = np.convolve(rng.standard_normal(n), np.ones(400) / 400, mode="same") * 0.6
gain = np.full(n, 1.0)
for d in cues.get("drops", []):
    gain *= 1 - 0.9 * np.exp(-(((t - d - 0.5) / 0.55) ** 2))
if "swell" in cues:
    gain *= 1 + 0.8 * np.clip((t - cues["swell"]) / 4.0, 0, 1)
fade = np.minimum(1, t / 2.0) * np.minimum(1, (length - t) / 2.5)
mix = (0.22 * pad + 0.12 * pulse + 0.02 * air) * gain * fade
left = mix + 0.015 * np.sin(2 * np.pi * 0.07 * t) * pad; right = mix - 0.015 * np.sin(2 * np.pi * 0.07 * t) * pad
st = np.stack([left, right], 1); st /= max(1e-9, np.abs(st).max() / 0.5)
import wave
with wave.open(out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(R); w.writeframes((st * 32767).astype("<i2").tobytes())
print(f"music bed {length:.1f} s → {out}")
