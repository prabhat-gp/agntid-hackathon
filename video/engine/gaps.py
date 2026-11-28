"""python3 -I gaps.py take.wav [...] -- the real pauses in a take (>= 80 ms under the voice_build guard's level), to place cuts in."""
import math, struct, sys, wave
for f in sys.argv[1:]:
    w = wave.open(f); sr = w.getframerate(); x = struct.unpack("<%dh" % w.getnframes(), w.readframes(w.getnframes()))
    step = int(.01 * sr); q = [math.sqrt(sum(v * v for v in x[i:i + step]) / step) < 400 for i in range(0, len(x) - step, step)]
    out, i = [], 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]: j += 1
            if j - i >= 8 and i > 0 and j < len(q): out.append(f"{i/100:.2f}-{j/100:.2f} (mid {(i+j)/200:.2f})")
            i = j
        else: i += 1
    print(f.rsplit("/", 1)[-1], " | ".join(out))
