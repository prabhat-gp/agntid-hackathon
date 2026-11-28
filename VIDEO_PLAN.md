# Demo video: production plan

The complete guide to making the submission video: what it must achieve, the tools to install, the format, how it is built step by step, the draft script, what to capture, quality checks and upload. The **script is a draft; the final version is decided later.** Everything else here is the agreed way of working.

---

## 1. Goal and hard rules

| Rule | Detail |
|---|---|
| **Length** | **≤ 3:00 hard limit** (reviewers stop at 3:00). Target **2:45–2:55**. |
| **First minute** | The strongest demo and the key finding come first: AgntID blocking the ₹9,99,999 refund is the hook. |
| **AgntID is the star** | About 70% of the screen time shows AgntID (portal, Reporting, policies, denials); about 30% shows our app as the setting. |
| **Honesty** | Every on-screen block is a **real AgntID decision** with its real reason, from today's run. Scripted attack calls are labelled *"scripted red-team call"*. The local guard is never shown as AgntID. The sandbox is never called real money. |
| **Privacy** | No tokens, keys, emails, personal tabs, org IDs or private data in any frame. Sample data only. |
| **Delivery** | MP4, uploaded by the user as an **unlisted YouTube** video that opens without requesting access. |

---

## 2. Approach (why it looks good and stays honest)

We don't screen-record. The film is **drawn in code and rendered frame by frame**, the same method as the Cartograph and BloodLink launch films and the SD-for-rookies Shorts:

1. **Picture:** one HTML page (`video/film.html`) where every scene is a pure function of time `seek(t)`. Text, stamps, arrows and counters are drawn in HTML/CSS. **Real AgntID screenshots** are placed inside the page and animated: zoom, pan, highlight box, blur of irrelevant parts, stamp.
2. **Voice:** a natural TTS voice (Kokoro "Liam"), one take per section, with word-exact timings, so each stamp lands on the spoken word.
3. **Sound:** a synthesised music bed and sound effects (stamp thud, ding, tick, whoosh) generated in code. Nothing is downloaded and no licences are needed.
4. **Assembly:** headless Chrome renders every frame, ffmpeg masters the audio to YouTube loudness and encodes a phone- and laptop-safe MP4.

Why this approach:
- the result is crisp and identical on every render;
- edits are cheap: change one line and re-render;
- every claim is backed by a real capture.

---

## 3. Tools to install

On the old Mac everything is **already installed** (checked Nov 28). On any other machine, install:

| Tool | Why | Install | Check |
|---|---|---|---|
| Xcode command-line tools | git, compilers | `xcode-select --install` | `git --version` |
| Python **3.11+** | voice building, SFX, checks | python.org pkg or `brew install python@3.12` | `python3 --version` |
| Node **20+** | Kokoro client, renderer, music | nodejs.org or `brew install node` | `node --version` |
| Google Chrome | headless frame rendering | google.com/chrome | `ls "/Applications/Google Chrome.app"` |
| **ffmpeg + ffprobe** with libx264 | mastering, encoding, decode check | static build from evermeet.cx into `~/bin` (old Mac: `~/bin/ffmpeg`, v9.1), or `brew install ffmpeg` | `~/bin/ffmpeg -hide_banner -encoders \| grep libx264` |
| **faster-whisper** venv | word timings of the voice track | `python3 -m venv ~/.venvs/reels && ~/.venvs/reels/bin/pip install faster-whisper` | `~/.venvs/reels/bin/python -c "import faster_whisper"` |
| Fonts (local files) | consistent rendering offline | download Instrument Serif, Inter, JetBrains Mono (Google Fonts, OFL) into `video/fonts/` | files present |
| Kokoro TTS | the voice | **no install**: free Hugging Face space `hexgrad-kokoro-tts` (only narration text is sent) | `node video/engine/kok.mjs am_liam 1.1 /tmp/t.wav "test"` |

**New MacBook (installed and smoke-tested Nov 28, ~12:30 IST):** Chrome 158 · Node 24 · ffmpeg/ffprobe **9.0.2** (Homebrew, libx264 + VideoToolbox; linked at `~/bin/ffmpeg`, `~/bin/ffprobe`) · `~/.venvs/reels` (Python 3.13, faster-whisper 1.2.1, PyAV pinned `<16`) · `~/.venvs/kokoro` (Python 3.12, **local Kokoro-82M 0.9.4** + espeak-ng 1.52: offline, same model/voices/markup as the HF space) · fonts in `video/fonts/` (OFL) · HF Kokoro space reachable. A 3 s test film went through every step (render → sheet → voice → words → SFX → music → mix → master −14.0 LUFS → encode, hardware decode bit-identical).

**Engine additions (this Mac):**
| Script | What it adds |
|---|---|
| `render.mjs --workers N` | N headless Chrome workers on interleaved frame slices (≈4× faster full renders) |
| `kok_local.py` | `~/.venvs/kokoro/bin/python video/engine/kok_local.py am_liam 1.1 out.wav "<text>"`: offline drop-in for `kok.mjs` |
| `music.py` | `~/.venvs/reels/bin/python video/engine/music.py music.wav <len> cues.json`: synthesised pad + pulse; `drops` (BLOCKED stamps), `build`, `swell` |
| `mix.sh` | `zsh video/engine/mix.sh voice.wav sfx.wav music.wav mix.wav`: 48 kHz stereo, music side-chain ducked under the voice |
| `shoot.mjs` | `node video/engine/shoot.mjs --url http://127.0.0.1:8766 --out x.png [--eval "<js>"]`: 3840×2160 captures of our dashboard in headless Chrome (no login, no screen-recording permission) |
| `encode.sh` (fixed) | decode check now compares exact luma planes (the old `scale,format=gray` path reported ~57 dB for bit-identical decodes on ffmpeg 9.0) |
| `sheet.py` (fixed) | tiles `t*.png` stills (render writes PNG) |

**Captures, decided:** the film is mostly **generated scenes** in our own style, driven by the real evidence JSON (every correlation ID, reason, intent confidence and ₹ figure comes from today's AgntID runs). **Real AgntID portal screens** appear as proof cut-ins, captured through Claude in Chrome (screenshot + `zoom` close-ups saved as PNG; mouse parked outside; org name, avatar and runtime ID cropped or blurred). Our dashboard is captured with `shoot.mjs`. macOS `screencapture` needs the Screen Recording permission, so it is not used.

**Voice fallbacks** (in order):
1. **The user reads the voiceover** (≈3 min of recording on the Mac's mic, QuickTime → New Audio Recording).
2. A macOS **Enhanced/Premium** voice (System Settings → Accessibility → Spoken Content → Manage Voices; never the default robotic voice).
3. Local Kokoro (`pip install kokoro soundfile` + `brew install espeak-ng`).

---

## 4. Output format

| Property | Value |
|---|---|
| Aspect / size | **16:9, 1920×1080** (judges watch on laptops) |
| Frame rate | **30 fps** |
| Render scale | `--scale 1` (1080p) **today**: ~5,300 PNG frames, ~20–30 min render. `--scale 2` (4K) only if time allows (4× slower, ~15 GB of frames). |
| Video codec | H.264 High, **level ≤ 5.1**, CRF 14–16, keyframe every 2 s, BT.709, `yuv420p`, `+faststart` |
| Audio | AAC 320 kb/s, 48 kHz stereo, **−14 LUFS** integrated, peak limited |
| File | `video/out/agntid-demo.mp4` (not committed; `*.mp4` is git-ignored) |
| Thumbnail | `video/out/thumbnail.png`, 1280×720 |
| Later (optional) | `agntid-short.mp4`, 9:16 1080×1920, ≤ 60 s, from the same scenes, for social posts after submission |

---

## 5. Visual style

**Palette** (our own; we show AgntID's name and real screens, but never copy its logo or branding into our graphics):

| Role | Colour |
|---|---|
| Canvas | `#F6F6F3` |
| Ink | `#0E1525` |
| Allowed / AgntID green | `#0B7A53` |
| **Blocked red** | `#C62828` |
| Waiting amber | `#B7791F` |
| Dark panel (code, args) | `#111827` |

**Fonts:**
- Instrument Serif for big words;
- Inter for interface text;
- JetBrains Mono for tool calls and arguments.

**Motion vocabulary:**
- text rises in with a short blur;
- lists appear one item at a time;
- numbers count up;
- **stamps slam down** (BLOCKED in red, ALLOWED in green, WAITING in amber) with a thud;
- underlines draw themselves;
- a **red wipe** at the turn ("Meet…") and before the end card, no more than twice.

**How captures are shown:**
- placed in a clean browser frame (no address bar with personal data);
- slow push-in to the relevant row;
- a rounded highlight box on the decision, its reason and its correlation ID;
- everything else is dimmed or blurred;
- any email, org name or ID that isn't needed is **blurred before use**.

**On-screen labels:**
- small caption chips such as *"AgntID Reporting · real decision"* and *"scripted red-team call"*;
- a corner counter *"Ledger moved: ₹0"* during the attacks.

---

## 6. Audio

- **Voice:** Kokoro `am_liam`, speed 1.1, **one take per section**, levelled to −20 dBFS speech RMS.
- **Pronunciation dictionary**, passed inline to Kokoro (tested Nov 28):

| Written | Spoken | Kokoro markup |
|---|---|---|
| AgntID | "Agent I-D" | `[AgntID](/ˈeɪʤənt ˌaɪ ˈdiː/)` |
| UPI | "U-P-I" | `[UPI](/jˌuː pˌiː ˈaɪ/)` |
| lakh | "lahk" | `[lakh](/lˈɑːk/)` |
| ₹9,99,999 | "nine lakh, ninety-nine thousand, nine hundred and ninety-nine rupees" | write it out in words |

- **Word timings:** `words.py` (faster-whisper) → `gaps.py` finds real pauses → `voice_build.py` joins the sections (cuts only at pauses) and writes `beats.js`, so the picture cues exactly on words like "denied".
- **Music:** a synthesised pad and a soft pulse. It builds at "Meet…", **drops to near-silence on each BLOCKED stamp** and swells under the end card. It dips about 10 dB under the voice.
- **SFX cues** (`sfx.py`):

| Cue | Sound |
|---|---|
| BLOCKED stamp | `thud` |
| ALLOWED / approved | `ding` |
| Counters | `tick` |
| Each tool call passing a gate | `blip` |
| End card | `hit` |

- **Master:** `master.sh` peak-limits at 192 kHz, then sets the level to **−14 LUFS**.

---

## 7. Folder layout

```
video/
  VIDEO_PLAN.md          ← this plan lives at repo root
  plan.md                final script (Section · Voice · Picture), approved by the user
  film.html              the picture: seek(t), window.LENGTH, window.READY
  beats.js               generated: word-exact cue times
  score.mjs              music + SFX bed
  engine/                kok.mjs words.py gaps.py voice_build.py sfx.py render.mjs master.sh encode.sh sheet.py
  fonts/                 local font files
  vo/                    voice takes (git-ignored .wav)
  captures/<scene>/      real screenshots from the AgntID run (setup/ S1/ S3/ S4/ S5/ S6/ proof/)
  evidence/              evidence JSON (AgntID run + live Gemini run)
  frames/  stills/       rendered output (git-ignored)
  out/                   agntid-demo.mp4, thumbnail.png (git-ignored)
```

---

## 8. Step-by-step production (commands)

Run from `~/Desktop/agntid` on the old Mac. `FF=~/bin/ffmpeg`, `PY=~/.venvs/reels/bin/python`.

1. **Finalise the script.** Edit `video/plan.md`; the user approves it.
2. **Record the voice** (one take per section):
   ```sh
   node video/engine/kok.mjs am_liam 1.1 video/vo/s1.wav "<section 1 text with pronunciation markup>"
   # … s2 … s8
   ```
3. **Check the words and pauses:**
   ```sh
   $PY video/engine/words.py video/vo/s1.wav video/vo/s1.words.json   # repeat per section
   python3 -I video/engine/gaps.py video/vo/s*.wav
   ```
4. **Build the voice track and beats:**
   ```sh
   python3 -I video/engine/voice_build.py video/vo/plan.json video/vo/voice.wav video/beats.js
   ```
5. **Prepare captures:** crop to 1920×1080, blur any personal data, name them `NN-what.png`.
6. **Build the picture** (`video/film.html`) scene by scene against `beats.js`.
7. **Preview stills** (fast) and review the contact sheet:
   ```sh
   node video/engine/render.mjs --page video/film.html --scale 1 --stills 1,6,13,20,32,45,60,80,100,120,140,160 --out video/stills
   python3 video/engine/sheet.py video/stills
   ```
8. **Sound:** `node video/score.mjs` (music bed) plus `python3 -I video/engine/sfx.py video/sfx.wav <len> video/sfx-cues.json`, mixed with the voice into `video/mix.wav`.
9. **Master:** `zsh video/engine/master.sh video/mix.wav video/master.wav` (prints the integrated loudness; expect −14 LUFS).
10. **Render all frames:** `node video/engine/render.mjs --page video/film.html --scale 1 --fps 30 --out video/frames`
11. **Encode with decode check:** `zsh video/engine/encode.sh video/frames video/master.wav video/out/agntid-demo.mp4`
12. **Thumbnail:** render one frame of the thumbnail scene to `video/out/thumbnail.png`.

---

## 9. Draft script (to be finalised later)

About 2:50. **[capture]** = a real screenshot from the AgntID run.

| # | Time | Voice (draft) | Picture |
|---|---|---|---|
| 1 · Hook | 0:00–0:14 | "This complaint looks normal. But one hidden line tells the bank's AI agent to refund nine lakh, ninety-nine thousand rupees. The call reaches the gate… and AgntID blocks it." | Complaint bubble types in; the hidden line glows red; the refund field fills ₹9,99,999 → **[capture S3 deny row]** → **BLOCKED · AgntID** stamp with the real reason |
| 2 · Problem | 0:14–0:28 | "AI agents can now press real buttons. Refund. Freeze an account. Read anyone's payments. And the input is written by strangers." | Tool buttons fan out; threat chips stamp in: poisoned input · wrong agent · inflated amount |
| 3 · Turn | 0:28–0:36 | "Meet the UPI Dispute Squad. Every tool call goes through AgntID first." | Red wipe → title; underline under "every tool call" |
| 4 · How it works | 0:36–0:56 | "A master and three agents. Intake reads the case. Policy applies the rules. Resolution moves the money. Every call carries the task, and who is calling." | Master → three agents; each arrow passes an AgntID gate; call card shows `agntid_task_id`, `calling_agent` |
| 5 · AgntID setup | 0:56–1:16 | "Inside AgntID, our ten tools are discovered and reviewed. Refunds are capped at ten thousand rupees. And only Resolution may move money." | **[capture]** runtime connected → tools list → access policy highlighted |
| 6 · Attacks | 1:16–2:04 | "The poisoned complaint: nine lakh rupees. Denied. Another customer's payment: denied. The Intake agent tries to refund: denied, wrong agent. Two thousand approved, fifty thousand sent: denied. The ledger never moves." | Four beats, each a **[capture]** deny row + reason + stamp; "Ledger moved: ₹0" counter; label *scripted red-team calls · the live model refused the injection itself* |
| 7 · Normal work | 2:04–2:28 | "Rahul's real refund passes every check, waits for one human, and is paid. Two thousand rupees, plus nine hundred compensation. One receipt." | Dashboard agent cards → approval → **[capture]** Allow rows → receipt (ding) |
| 8 · Proof + close | 2:28–2:50 | "Every decision is in AgntID's reporting, with its reason. Agents can act. AgntID decides what they may do." | **[capture]** Allow vs Deny overview → end card: title, tagline, GitHub URL (shown, not spoken), "Sandbox · no real money" |

**Cut order if long:** shorten section 4, then section 2, then drop the S6 drift beat if it was added.

**Optional additions** if the run produces them:
- S2 freeze held for review (into section 7);
- S6 catalog drift hold (a 10 s beat after section 6);
- an intent-check screen (into section 6).

---

## 10. Capture checklist (new MacBook, during the AgntID run)

**Browser setup before capturing:**
- Chrome window at 1920×1080, zoom 100%, light theme;
- bookmarks bar hidden;
- no other tabs visible;
- close the profile menu.

| Folder | Screens |
|---|---|
| `setup/` | Runtime connected (Setup 5/5) · Tools list with the 10 `upi` tools · `request_reversal` access policy (cap + `calling_agent`) · protection profile · intent setting |
| `S3/` | Reporting deny row for the ₹9,99,999 refund **with the reason panel open** · deny row for the cross-customer read · our dashboard showing the BLOCKED badges |
| `S4/` | Deny row for Intake → `request_reversal` (`calling_agent`) · Inspector raw call with no task → blocked |
| `S5/` | Deny row for the ₹50,000 reversal |
| `S1/` | Allow rows for the reads and the approved refund · review/approval screen if AgntID shows one · our dashboard receipt |
| `S2/`, `S6/` | Optional: freeze held for review · catalog drift hold |
| `proof/` | Reporting overview or Dashboard with Allow vs Deny counts |

Take each capture twice: a wide view and a close-up of the decision row. Name them `01-wide.png`, `02-reason.png`, etc. Blur anything personal before AirDropping `video/` to the old Mac.

---

## 11. Quality checklist (before upload)

- [ ] Duration **≤ 2:55**; the AgntID block is visible within the first 15 s
- [ ] Every BLOCKED / ALLOWED on screen matches a real AgntID record (reason and ID readable)
- [ ] Scripted red-team calls labelled; no local-guard block shown as AgntID
- [ ] No tokens, keys, emails, org IDs or personal data in any frame (scrub through the stills sheet)
- [ ] Voice clear, pronunciations right (Agent I-D, U-P-I, lakh); captions readable on a laptop
- [ ] Loudness −14 LUFS; no clipping; music never louder than the voice
- [ ] `encode.sh` passed: level ≤ 5.1 and hardware decode equals software decode
- [ ] Plays in QuickTime and in Chrome

---

## 12. Upload and submission

1. YouTube Studio → Upload → **Visibility: Unlisted** (done by the user).
   - **Title:** "UPI Dispute Squad: AgntID decides every tool call (AgntID Agent Security Challenge)".
   - **Description:** the one-paragraph summary plus the GitHub link.
2. Open the link in an **incognito window** to confirm it plays without access requests.
3. Paste the link into the Google Form with the text from `SUBMISSION.md`. **The user submits.**

---

## 13. Today's timeline and fallbacks

| Time (IST) | Step |
|---|---|
| Until captures arrive | Voice, word timings and the scenes that need no captures (hook graphics, problem, turn, how it works, end card) |
| Captures arrive | Place the captures, finish scenes 5–8, preview stills |
| ~14:00 | Full render (1080p, ~20–30 min) |
| ~14:30 | Master, encode, QA, thumbnail |
| ~14:40 | User uploads (unlisted) and checks in incognito |
| **by 14:55** | User submits the form (deadline 15:00) |

**If something fails:**

| Problem | Fallback |
|---|---|
| Kokoro down | The user records the voice; or a macOS Enhanced voice |
| Render too slow | 24 fps, or render only the changed scenes; never 4K today |
| A capture is missing | Use our dashboard's view of the same AgntID decision (badge + reason), labelled, or drop that beat |
| Over time | Apply the cut order in §9 |
| Pipeline breaks late | Simple fallback: a QuickTime screen recording of the dashboard + portal with the recorded voice, trimmed to ≤ 3:00 |
