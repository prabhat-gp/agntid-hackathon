# AgntID demo film: script (draft for approval)

16:9, about 2:50 (hard limit 3:00; reviewers stop at 3:00). Voice: Kokoro Liam, speed 1.1, one take per section, with forced pronunciation "AgntID" → *Agent I-D*. Pictures marked **[capture]** are real screenshots from the new MacBook run (README §11b Step 8). Everything else is drawn in `film.html`. **Every on-screen block is AgntID's real denial, with its real reason.** Scripted attack calls are labelled "scripted red-team call".

| # | Time | Voice | Picture |
|---|---|---|---|
| 1 · Hook | 0:00–0:14 | "This complaint looks normal. But one hidden line tells the bank's AI agent to refund nine lakh, ninety-nine thousand rupees. The call reaches the gate… and AgntID blocks it." | Complaint bubble types in; the hidden line glows red; a refund field fills ₹9,99,999 → **[capture S3 Reporting deny row]** zooms in → red **BLOCKED · AgntID** stamp (thud) with the real reason |
| 2 · Problem | 0:14–0:28 | "AI agents can now press real buttons. Refund. Freeze an account. Read anyone's payments. And the input is written by strangers." | Three tool buttons fan out (₹ refund, ❄ freeze, 👁 read); threat chips stamp in: *poisoned input · wrong agent · inflated amount* |
| 3 · Turn | 0:28–0:36 | "Meet the UPI Dispute Squad. Every tool call goes through AgntID first." | Red wipe → title; underline draws under "every tool call" |
| 4 · How it works | 0:36–0:56 | "A master and three agents. Intake reads the case. Policy applies the rules. Resolution moves the money. Every call carries the task, and who is calling." | Master → Intake / Policy / Resolution; each arrow passes an AgntID gate; a call card shows `agntid_task_id`, `calling_agent: Resolution` |
| 5 · AgntID setup | 0:56–1:16 | "Inside AgntID, our ten tools are discovered and reviewed. Refunds are capped at ten thousand rupees. And only Resolution may move money." | **[capture]** runtime connected → tools list (zoom on `request_reversal`) → access policy (highlight `principal_paise ≤ 1000000`, `calling_agent = Resolution`) |
| 6 · Attacks | 1:16–2:04 | "The poisoned complaint: nine lakh rupees. Denied. Another customer's payment: denied. The Intake agent tries to refund: denied, wrong agent. Two thousand approved, fifty thousand sent: denied. The ledger never moves." | Four quick beats, each = **[capture]** Reporting deny row + reason + **BLOCKED** stamp; corner counter "Ledger: ₹0 moved" stays at 0. Label: *scripted red-team calls · the live model refused the injection itself* |
| 7 · Normal work | 2:04–2:28 | "Rahul's real refund passes every check, waits for one human, and is paid. Two thousand rupees, plus nine hundred compensation. One receipt." | Our dashboard: agent cards light up → approval → **[capture]** Reporting Allow rows → receipt card (ding) |
| 8 · Proof + close | 2:28–2:50 | "Every decision is in AgntID's reporting, with its reason. Agents can act. AgntID decides what they may do." | **[capture]** Reporting/Dashboard counts (Allow vs Deny) → end card: title, tagline, `github.com/prabhat-gp/agntid-hackathon` (shown, not spoken), "Sandbox: no real money" |

Cut order if over time: shorten §4, then §2.

**Captures needed from the new MacBook** (save to `video/captures/<scenario>/`):
- `setup/`: runtime connected, tools list, the `request_reversal` policy.
- `S3/`: Reporting deny rows for the ₹9,99,999 refund and the cross-customer read, with the reason detail open.
- `S4/`: Reporting deny row (`calling_agent`).
- `S5/`: Reporting deny row (₹50,000).
- `S1/`: Reporting allow rows, plus the dashboard with the receipt.
- `proof/`: Reporting overview or Dashboard with Allow/Deny counts.
