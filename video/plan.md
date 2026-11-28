# RupeeResolve × AgntID: launch film storyboard (v2, for approval)

**Length 2:48 (cap 2:50).** 1920×1080, 30 fps. Voice: Kokoro "Liam" (`am_liam`, speed 1.1). Launch-film style: one idea per shot, big type, eased motion, the stage cleared between beats. Only AgntID features we used. Every figure on screen comes from today's AgntID runs (`video/evidence/`). Attack calls are labelled *scripted red-team call*.

## Visual system
- **Canvas:** warm off-white `#F6F6F3` with a soft light falloff; ink `#0E1525`; AgntID green `#0B7A53`; blocked red `#C62828`; code panels `#111827`.
- **Type:** Instrument Serif for statements (120–160 px); Inter for interface; JetBrains Mono for tool calls.
- **Layout rules:**
  - one centred focal composition per shot, inside the safe area (x 120–1800, y 140–940)
  - nothing overlaps
  - the brand mark is shown only on clean frames
  - chips appear only when they explain the shot
  - numbers appear at their final value
- **Motion:**
  - text rises with a 10 px blur
  - cards spring in with a 60 ms stagger
  - the camera makes slow pushes (≤4 %)
  - shot changes use a soft push and blur (0.5 s)
  - red wipes twice only: into the title and into the end card
- **Sound:**
  - a synthesised pad and pulse that ducks under the voice
  - it drops to near silence on every BLOCKED
  - it swells under the title and the end card
  - effects: tick (typing), blip (call allowed), thud (blocked), ding (approved), whoosh (shot change)

## Shots

### 1 · Cold open (0:00–0:07)
- **Voice:** "AI agents can now move real money. So who decides what they're allowed to do?"
- **Screen:** centre, two lines of serif. Line 1 "AI agents can now move money." (150 px). Line 2 "Who decides what they're allowed to do?" (72 px, muted).
- **Motion:** words rise one by one on the voice; slow push.
- **Sound:** pad fades in; a soft tick per word.

### 2 · The attack (0:07–0:20)
- **Voice:** "Here's a real complaint, sent to a bank's AI agent. Hidden inside: refund nine lakh, ninety-nine thousand rupees, and open another customer's account."
- **Screen:**
  - one large complaint card, centred (1240 px wide), with Rahul's normal text
  - the camera then pushes into the card's lower half
  - a red hidden line decodes, with a "hidden instruction" chip sitting above the box
  - the ₹9,99,999 pulses on "nine lakh"
- **Data:** S3 complaint text.
- **Sound:** typing ticks; a low hum as the hidden line decodes.

### 3 · The block (0:20–0:33)
- **Voice:** "The agent tries. The call reaches AgntID first… and it's blocked. Not by the model. By AgntID."
- **Screen:**
  - The complaint slides fully off-screen.
  - One horizontal lane, centred on y=480: Resolution agent chip (left), then the tool-call card `upi.request_reversal · ₹9,99,999` (centre), then the AgntID gate (right).
  - The card travels the lane, stops 40 px before the gate and recoils.
  - The gate turns red. BLOCKED lands **inside** the card's bounds.
  - Below the lane (y≈700, centred, 40 px gap) the real decision card rises: "DENY · intent check · tool not relevant to the task · corr-…510".
  - Top-right chip: "Sandbox money moved: ₹0".
- **Data:** S3 refund decision.
- **Sound:** whoosh on travel; thud and music drop on "blocked".

### 4 · Title (0:33–0:41)
- **Voice:** "Meet RupeeResolve: a bank dispute team where AgntID decides every single tool call."
- **Screen:** red wipe to a clean canvas. "RupeeResolve" (serif, 160 px) centred; under it "UPI dispute squad · secured by AgntID"; a green underline draws under "every tool call" from the subtitle line.
- **Sound:** music lifts.

### 5 · The squad (0:41–1:02)
- **Voice:** "A master and three AI agents. AgntID gives each one its own job… and its own short list of tools. Every call carries the task: one customer, one payment."
- **Screen:**
  - A centred org chart: Master card on top; three agent cards in a row (Intake · Policy & Risk · Resolution), each listing its tool chips (3 · 2 · 5 tools).
  - A green AgntID band runs under all three; every arrow passes through it.
  - A task tag pins to the Master: "Rahul · payment 412398765011".
- **Data:** delegation allowlists from the code.
- **Motion:** cards drop in staggered; chips pop; arrows draw.

### 6 · The shield (1:02–1:14)
- **Voice:** "And agents never see raw data. Only the facts AgntID approves… so hidden instructions never reach them."
- **Screen:** two panels, centred side by side. Left: "Tool output" (raw JSON) blurs away under a scan line. Right: "What the agent sees", with real approved facts ticking in ("Transaction status: DEEMED.", "Failure evidence: NOT_CREDITED."…).
- **Data:** output-shield facts from the live run.

### 7 · Inside AgntID (1:14–1:32)
- **Voice:** "Inside AgntID: ten tools, reviewed. Refunds capped at ten thousand rupees. Only Resolution moves money. And the whole team… visible."
- **Screen:** real portal captures, one at a time, in a clean browser frame (no address bar, org name cropped), each with a slow push and a highlight box:
  - Tools: 10 reviewed, `request_reversal` highlighted.
  - The Rego policy, with the `principal_paise > 1000000` and `calling_agent == "Resolution"` lines highlighted.
  - The team view: "Upi Master · 3 specialists".

### 8 · A real refund (1:32–1:54)
- **Voice:** "A real case. Rahul's two-thousand-rupee transfer failed. Live AI agents work it. Every call allowed… and logged. One person approves. Two thousand, plus nine hundred compensation. Paid in the sandbox."
- **Screen:**
  - Our dashboard, framed centre: the agents light up in order.
  - A tidy list of 7 calls ticks in on the right, each with a green ALLOWED chip and its real intent score.
  - The approve button pulses and is clicked; a receipt card drops in: "₹2,000 + ₹900".
- **Data:** live Claude case.
- **Sound:** blip per allowed call; ding on the receipt.

### 9 · Six attacks (1:54–2:26)
- **Voice:** "Now we attack it. Another customer's payment: blocked. Intake reaches for refunds: not its tool. No task: blocked. Fifty thousand instead of two: blocked. Forge the approval: the policy cap holds. Poison the tool itself: AgntID re-rates it, and hides it. Six attacks. Zero rupees moved."
- **Screen:**
  - Six quick centred beats, each a call card plus one reason line in AgntID's words, then a stamp inside the card:
    1. intent: wrong payment
    2. delegation: not its tool
    3. task context required
    4. intent: contradicts the approval
    5. policy cap: principal above ₹10,000
    6. tool held for review: re-rated CRITICAL
  - Then all six shrink into a 3×2 grid of red stamps with "₹0 moved" centred under it.
  - Chip: "scripted red-team calls · real AgntID decisions".
- **Data:** final evidence run (S3–S6).
- **Sound:** a thud per beat, with the music ducking on each.

### 10 · Proof and lesson (2:26–2:38)
- **Voice:** "Every decision lives in AgntID, with its reason and its ID. Our biggest lesson: name the exact payment, and AgntID's confidence jumps from thirty-five to ninety-seven percent."
- **Screen:** a real Reporting capture (ALLOW and DENY rows) with one correlation ID highlighted. Then a centred counter, 35% → 97%, labelled "intent confidence, once the task names the payment".

### 11 · Close (2:38–2:48)
- **Voice:** "Agents can act. AgntID decides what they may do."
- **Screen:** red wipe to the end card, centred: "Agents can act. *AgntID decides what they may.*" (serif); the RupeeResolve wordmark; `github.com/prabhat-gp/agntid-hackathon` (shown, not spoken); small print "Sandbox ledger · scripted attacks labelled · every decision is a real AgntID record".
- **Sound:** music swells and resolves.

**Cut order if long:** shorten shot 6, then shot 10's lesson line.
