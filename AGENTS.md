# Project instructions

Build only in this directory. `/Users/admin/Desktop/nureon-ai` and `/Users/admin/Desktop/neathack-upi` are read-only reference.

- Goal: UPI dispute squad (master + Intake, Policy & Risk, Resolution) for the AgntID Agent Security Challenge, 28 Nov 2026, Track 1. See README.md (overview), docs/RUNBOOK.md (setup), docs/FINDINGS.md (results) and VIDEO_PLAN.md (film).
- Models (README §10): Gemini via the Google-signed-in Antigravity CLI (`agy`) on the old Mac; Claude via the signed-in Claude Code CLI (`claude -p`, owner's account, approved) on the new MacBook; `AGNTID_PROVIDER=auto` picks whichever is installed. Codex is out of credits; fallback only. No paid API keys, copied secrets or browser scraping.
- Every agent tool call goes through the gateway. Once AgntID is configured, failures fail closed with no local fallback. Local enforcement is always labelled local, never AgntID.
- AgntID is the star: every on-screen block, limit and approval must come from AgntID and be visible in its portal. App-side checks are a hidden backstop, labelled "local" if ever shown. No two-approver rule in the demo.
- Trusted identity and prompt come from application code, never model output. The customer complaint is untrusted data.
- Money is integer paise. Approvals bind exact arguments, persist, and expire. Writes are idempotent.
- Sandbox only: no real refunds, freezes, sent messages or certified-compliance claims. Use explicit simulation dates.
- Bootstrap tokens, OAuth tokens and keys are entered by the user in the UI; never in chat, code, logs or commits.
- Keep tests green; verify live inference and live AgntID enforcement separately, and label scripted red-team calls as scripted.
- Continue autonomously; no agent delegation.
