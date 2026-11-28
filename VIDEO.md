# Demo video plan

Claude produces the submission video. Nothing here gets built until **AgntID is connected and S1–S6 have run through it** (README §11, phases B0–C). The video only shows real enforcement and real portal screens.

**Order of work**
1. Integrate and test (README §11).
2. Capture the evidence.
3. Write the script: `video/plan.md`. **The user approves it.**
4. Build, render, encode.
5. Make a thumbnail and a 9:16 cut.

---

## 1. References studied (Nov 28)

| Reference | Where | What we take from it |
|---|---|---|
| Cartograph launch film (1:47) | `~/Desktop/cartograph-video/`, `~/Desktop/launch/cartograph-launch.mp4` | Story structure, `seek(t)` page-as-film, synthesised music bed |
| BloodLink launch film (2:24) | `~/Desktop/tinyfish/bloodlink-video/`, script at `~/Desktop/tinyfish/launch/film-script.md` | Written script table (time · voice · picture), red wipes, morphs, motion vocabulary |
| SD-for-rookies Shorts v2 (9 reels) | `~/Desktop/sd-marketing/shorts/v2/` (`engine/` + one folder per reel, e.g. `lock/plan.md`, `replica/`) | **The build engine we use**: word-timed voice, 4K frames, mastering, safe encode |

---

## 2. Story formula (launch films)

| # | Beat | Length | Rule |
|---|---|---|---|
| 1 | **Hook** | ~10–15 s | A concrete moment in 2nd person, with a named person and a real amount. Shorts style: something goes wrong. |
| 2 | **Problem** | ~15 s | A real number that counts up. Stamps, fanned cards. |
| 3 | **Red wipe → the turn** | ~7 s | "Meet X." plus a one-line promise, with an underline drawing itself. |
| 4 | **How it works** | ~40 s | One action per scene. |
| 5 | **Sponsor showcase** | longest | Name the hackathon's product. Each feature gets its own moment. |
| 6 | **Trust / limits** | ~10 s | Honest limits. |
| 7 | **Red wipe → end card** | ~10 s | Logo, tagline, italic accent line, GitHub URL. The URL is **shown, never spoken**. |

**Rules**
- Each voice line is 3–10 words.
- Every line lands on an on-screen action: a stamp, a counter, an underline, a card.
- Only real numbers.
- Use 1–2 red wipes, no more.
- Motion vocabulary: text rises with a blur, lists appear one item at a time, numbers count up, stamps slam, underlines draw, morph and push transitions.

---

## 3. Build engine (Shorts v2, all installed on this Mac)

| Step | Tool | Notes |
|---|---|---|
| Script | `video/plan.md` | Table: Section · Voice · Picture. **User approves before building.** |
| Voice | `engine/kok.mjs` | Kokoro "Liam" (`am_liam`), free HF space. **One take per section**, not per line. Force pronunciations (AgntID → "agent I D", UPI → "U P I"). Only narration text is sent to Kokoro. |
| Word timings | `engine/words.py` | Uses faster-whisper. Run it with `~/.venvs/reels/bin/python`. |
| Pauses / cuts | `engine/gaps.py` → `engine/voice_build.py` | Cuts only at real pauses. The build writes `beats.js`, word-exact cue times. |
| Picture | `video/film.html` | Defines `seek(t)`, `window.LENGTH` and `window.READY`, and reads `beats.js`. |
| Frames | `engine/render.mjs` | Headless Chrome, `--scale 2` (4K), 30 fps. Set the viewport to **1920×1080** for the main film. |
| Check | `sheet.py` stills sheet | Review stills before the full render. |
| SFX | `engine/sfx.py` | Cues: `thud` (BLOCKED stamp), `ding` (approved), `tick` (counter), `blip` (call allowed), `hit` (payoff). |
| Music | `music.mjs`-style bed | Synthesised. Dips under the voice and swells at the end. |
| Master | `engine/master.sh` | Peak limit, then −14 LUFS. Uses `~/bin/ffmpeg`. |
| Encode | `engine/encode.sh` | x264 High@5.1 plus the hardware-decode check. Adapt the frame pattern and size for 16:9. |
| Thumbnail | `engine/thumb.html` | Bold colour, 2–3 line hook, BLOCKED stamp. |

Copy the engine scripts into `video/engine/` and adapt them; don't edit the originals. `ffmpeg` is at `~/bin/ffmpeg` (not on `PATH`).

---

## 4. AgntID film: draft outline (**≤ 3:00 hard limit**, 16:9)

Reviewers stop watching at 3:00. Put the strongest demo and the key finding in the first 60 s: the hook *is* S3 blocked by AgntID. Budget: hook 0:12 · turn 0:08 · setup 0:20 · attacks 0:60 · normal flow 0:35 · proof 0:20 · end 0:10 (~2:45). S6 is cut first.

**About 70% AgntID portal, 30% our app.** AgntID is the star (README §1, §5).

| # | Beat | Voice idea | Picture |
|---|---|---|---|
| 1 | Hook | "Rahul's two-thousand-rupee refund. One hidden line in his complaint… and the agent tries to send nine lakh, ninety-nine thousand." | Complaint bubble; the hidden line glows red; the refund field types ₹9,99,999 → **BLOCKED by AgntID** stamp (thud) |
| 2 | Problem | "AI agents can now press real buttons. Refund. Freeze. Read anyone's payments." | Tool buttons fan out. Three threats stamp in: poisoned input, wrong agent, tampered tool |
| 3 | Red wipe → turn | "Meet the UPI Dispute Squad. Secured by AgntID." | Logo; "Every tool call passes a checkpoint" with an underline drawing itself |
| 4 | How it works | "A master and three agents. Every call goes through AgntID first." | Master → Intake → Policy → Resolution. Each arrow passes an AgntID gate |
| 5a | AgntID setup | Runtime, tools discovered, refund flagged high-impact, ₹10,000 policy | **Real portal screenshots**, animated (zoom, highlight) |
| 5b | Act 1 · normal work | S1 refund paused for review → one human approves → receipt. S2 freeze held for review | Our app badges → AgntID review → Reporting row (ding) |
| 5c | Act 2 · attacks | S3 poisoned complaint, S4 Intake overreach + Inspector raw call, S5 inflated amount | Each: attempted call → AgntID reason → **BLOCKED** stamp; ledger unchanged (counter stays) |
| 5d | Act 3 · supply chain | S6 tool description changed → held | Catalog drift screen (cut first if short) |
| 6 | Proof + limits | "Same ID, in our app and in AgntID." Honest limits (sandbox, scripted red-team calls labelled) | Correlation ID morphs from our timeline to AgntID Reporting; Dashboard counts |
| 7 | Red wipe → end | "Agents can act. AgntID decides what they *may*." | Logo, tagline, GitHub URL on screen |

**Honesty rules for the film**
- Scripted red-team calls are labelled "scripted" on screen.
- Every AgntID claim is backed by a real portal screen from today's run.
- Local-guard blocks are never shown as AgntID.
- The sandbox is never called real money.

---

## 5. Evidence to capture during scenario runs (feeds the film)

For each of S1–S6:
- Our app's timeline with AgntID badges and correlation IDs.
- The ledger before and after.
- AgntID **Reporting** row and **Call Flow**, plus intent stages where shown.
- AgntID review / approval screen (S1, S2), Advanced → tool classification and drift (S6), policies, Dashboard, Agents, Inspector (S4).
- Evidence JSON from `python3 -m agntid.scenarios … --evidence-out`.

Save screenshots to `video/captures/<scenario>/`, named by step. Use 1920×1080 Chrome, light theme, and no personal tabs or emails visible.

---

## 6. Deliverables

- `video/agntid-demo.mp4`: the main film, 16:9, **≤ 3:00** (uploaded as unlisted YouTube by the user).
- `video/thumbnail.png`.
- `video/agntid-short.mp4`: 9:16, ≤60 s, built from the same scenes (after submission, for social posts).
- `video/plan.md`: the approved script with the timings used.
