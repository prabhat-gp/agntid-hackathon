"""python3 -I sfx.py out.wav length cues.json  -- synthesises a mono 48 kHz SFX track from cues: [[time, kind], ...]
kinds: blip, thud (BLOCKED stamp), shot, ding (allowed), tick (typing/counter), hit (payoff), whoosh (card flight), soft (UI chip)."""
import json, math, random, struct, sys, wave
R = 48000
out, length, cues = sys.argv[1], float(sys.argv[2]), json.load(open(sys.argv[3]))
buf = [0.0] * int(R * length)
rnd = random.Random(7)
def add(t0, dur, f):
    s = int(t0 * R)
    for i in range(int(dur * R)):
        if 0 <= s + i < len(buf): buf[s + i] += f(i / R)
env = lambda t, a, d: min(1, t / a) * math.exp(-t / d)
K = {
  "blip": (0.09, lambda t: 0.30 * env(t, .003, .025) * math.sin(2*math.pi*(1300 + 900*t) * t)),
  "thud": (0.45, lambda t: 0.75 * env(t, .004, .09) * math.sin(2*math.pi*(95 - 50*t) * t) + 0.25 * env(t, .002, .03) * (rnd.random()*2-1)),
  "shot": (0.12, lambda t: 0.16 * env(t, .001, .018) * (rnd.random()*2-1)),
  "ding": (0.6, lambda t: 0.28 * env(t, .004, .16) * (math.sin(2*math.pi*1046*t) + .5*math.sin(2*math.pi*1568*t))),
  "tick": (0.05, lambda t: 0.14 * env(t, .001, .008) * math.sin(2*math.pi*2400*t)),
  "hit":  (1.0, lambda t: 0.6 * env(t, .003, .25) * math.sin(2*math.pi*(70 - 20*t) * t) + 0.2 * env(t, .002, .05) * (rnd.random()*2-1)),
  "whoosh": (0.55, lambda t: 0.22 * min(1, t / .18) * math.exp(-max(0, t - .18) / .12) * (rnd.random()*2-1) * (0.5 + 0.5 * math.sin(2*math.pi*(300 + 2400*t) * t))),
  "soft": (0.35, lambda t: 0.12 * env(t, .002, .05) * math.sin(2*math.pi*880*t)),
}
for t, k in cues:
    d, f = K[k]; add(t, d, f)
with wave.open(out, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(R)
    w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x)) * 32767)) for x in buf))
