"""~/.venvs/reels/bin/python words.py voice.wav [out.json] -- word start/end times (faster-whisper, base.en, CPU)."""
import json, sys
from faster_whisper import WhisperModel
m = WhisperModel("base.en", device="cpu", compute_type="int8")
segs, _ = m.transcribe(sys.argv[1], word_timestamps=True, beam_size=5, vad_filter=False)
words = [[w.word.strip(), round(w.start, 3), round(w.end, 3)] for s in segs for w in s.words]
for w in words: print(f"{w[1]:6.2f} {w[2]:6.2f}  {w[0]}")
if len(sys.argv) > 2: json.dump(words, open(sys.argv[2], "w"))
