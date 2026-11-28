"""~/.venvs/kokoro/bin/python kok_local.py <voice> <speed> <out.wav> "<text>"
Local, offline Kokoro-82M (same model and voices as the hexgrad HF space used by kok.mjs): a drop-in fallback when the
free space is slow or down. Supports the same inline pronunciation markup, e.g. [AgntID](/ˈeɪʤənt ˌaɪ ˈdiː/).
Writes 24 kHz mono 16-bit PCM like kok.mjs. First run downloads the model (~330 MB) from Hugging Face."""
import sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf
from kokoro import KPipeline
voice, speed, out, text = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")   # 'a' = American English (am_/af_ voices)
chunks = [audio.numpy() if hasattr(audio, "numpy") else np.asarray(audio) for _, _, audio in pipe(text, voice=voice, speed=speed)]
sf.write(out, np.concatenate(chunks), 24000, subtype="PCM_16")
print(voice, "ok (local)")
