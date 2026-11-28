# Runbook: run RupeeResolve through AgntID

The full setup used on Nov 28 (new MacBook). The short version is in the README's *Run it yourself*.

## Step by step (Mac Terminal)

> **Actual setup on the new MacBook (Nov 28):** repo at `~/Desktop/agntid-hack/agntid-hackathon`; port 8080 is taken by another
> local app, so the runtime runs with `RUNTIME_PORT=18080 MCP_PORT=18082` (`~/agntid-runtime/.env`): local UI
> **http://localhost:18080**, MCP **http://localhost:18082/mcp** (open, no client token). The tool-server key lives only in
> `~/agntid-demo-data/upi-api-key` (mode 600, generated locally, never printed; copy it with `pbcopy < ~/agntid-demo-data/upi-api-key`).
> The dashboard starts with `~/agntid-demo-data/start-dashboard.sh`. Tool names are `<prefix>_<tool>` (e.g. `demo_add_numbers`), so `AGNTID_TOOL_PREFIX=upi_`.

Run every command in **Terminal** on the new MacBook, in order. Lines starting with `#` are notes. **Never paste the bootstrap token or the tool-server key into chat, Slack, files or commits.**

### Step 0 · Tools (5 min)

```sh
# Git (installs Apple command-line tools if missing; click Install in the popup)
xcode-select --install 2>/dev/null; git --version

# Python 3.11+ is required (macOS's built-in python3 is often 3.9).
python3 --version
# If below 3.11, install Python 3.12 from https://www.python.org/downloads/macos/ (pkg installer),
# or with Homebrew: brew install python@3.12. Then use python3.12 wherever these steps say python3.

# Docker Desktop: install from https://www.docker.com/products/docker-desktop/ and open it once.
docker --version && docker info >/dev/null && echo DOCKER_OK

# Claude Code (only for live agents): should already be signed in
claude --version
```

### Step 1 · Get the project (2 min)

```sh
cd ~ && git clone https://github.com/prabhat-gp/agntid-hackathon.git
cd ~/agntid-hackathon
python3 -m unittest discover -s tests          # expect: OK
```

### Step 2 · Start the AgntID runtime (10 min)

```sh
mkdir -p ~/agntid-runtime && cd ~/agntid-runtime
curl -L -o docker-compose.yml https://raw.githubusercontent.com/AGNTID-AI/agntid-python/main/docker-compose.yml
docker compose up -d
docker compose ps                               # achr-runtime should be "healthy" (wait ~1 min)
curl -fsS http://localhost:8080/ready && echo RUNTIME_READY
```
Never run `docker compose down -v` (it deletes the runtime's registration).

### Step 3 · Register the runtime (5 min, browser)

1. Open **app.agntid.ai** → **Runtimes** → **Add Runtime** → **Generate Bootstrap Token** (single use, expires in 24 h).
2. Open **http://localhost:8080** on the new MacBook and paste the token there yourself.
3. Wait for the local **Setup** tab to show **5/5** and *Runtime sync: Applied*.
4. In the portal runtime settings, set **Intent protection → Managed by AgntID** if offered, and protection profile **Medium**.
5. Quick proof: follow the portal's Quick Start (`demo.add_numbers`: 11+21 allowed, 50+21 denied) and confirm both show in **Reporting**.
6. Note whether the Quick Start says agents need a token for `http://localhost:8082/mcp`. If yes, you will export it as `AGNTID_PROXY_TOKEN` in Step 6.

### Step 4 · Start the UPI tool server (terminal window 1)

```sh
cd ~/agntid-hackathon
export DATA=~/agntid-demo-data
read -s AGNTID_UPI_API_KEY && export AGNTID_UPI_API_KEY   # type a long random key you choose, press Enter (nothing is shown)
python3 -m agntid.mcp_server --port 8767 --data-dir $DATA
# If macOS asks "accept incoming network connections" for Python, click Allow (Docker reaches it via host.docker.internal).
```
Leave this window running.

### Step 5 · Add the tool server in the portal (10 min, browser)

**Tools → Add MCP server:**
- Transport: **Streamable HTTP**
- URL: `http://host.docker.internal:8767/mcp`
- Prefix: `upi`
- Static header: `Authorization` = `Bearer <the key from Step 4>`

Then:
- **Review the discovered tools** (10 tools). Approve them; mark `request_reversal` and `request_fraud_hold` as high-impact / review-required if the option exists.
- **Note the exact tool names** the portal shows (e.g. `upi_get_transaction`, `upi.get_transaction` or `upi__get_transaction`). The part before `get_transaction` is the prefix for Step 6.
- **Access Policies.** Every call carries `case_ref` and `calling_agent`, written by our gateway (never by the model):

| Tool | Policy |
|---|---|
| `request_reversal` | `principal_paise` ≤ 1000000 · `compensation_paise` ≤ 500000 · `calling_agent` = `Resolution` |
| `request_fraud_hold`, `create_escalation`, `create_dispute`, `get_action_receipt` | `calling_agent` = `Resolution` |
| `get_complaint`, `get_transaction`, `get_reversal_history` | `calling_agent` = `Intake` |
| `get_policy_section`, `get_risk_signals` | `calling_agent` = `Policy` |

### Step 6 · Start the dashboard through AgntID (terminal window 2)

```sh
cd ~/agntid-hackathon
export DATA=~/agntid-demo-data                 # must be the SAME folder as Step 4
export AGNTID_GATEWAY=agntid
export AGNTID_MCP_URL=http://localhost:8082/mcp
export AGNTID_TOOL_PREFIX=upi_                 # change to match Step 5 (e.g. upi. or upi__)
export AGNTID_DEMO_NO_LOGIN=1
export AGNTID_PROVIDER=claude AGNTID_MODEL=haiku   # live agents on the owner's Claude account (sonnet for the recording)
# Only if Step 3 said agents need a token:  read -s AGNTID_PROXY_TOKEN && export AGNTID_PROXY_TOKEN
python3 -m agntid.server --port 8766 --data-dir $DATA
```
Open **http://127.0.0.1:8766**. The top banner must say **AGNTID RUNTIME ACTIVE**.

### Step 7 · First live case (10 min)

1. **Agent flow** tab → customer **Rahul** → mode **Offline example** → **Start agent flow**.
2. Expect: the case reaches *Awaiting approval*; every tool call shows an AgntID badge.
3. Switch role (top right) to **reviewer-one** → **Approve** → the case shows **Executed** with a receipt.
4. In the portal, open **Reporting**: the same calls appear as **Allow**.
5. Repeat with mode **Live agents** (Claude) once the offline run works.

If calls are denied, check in this order:
- the prefix (Step 6) matches the portal;
- both terminals use the same `DATA` folder;
- the key in the portal matches Step 4;
- window 1 shows no errors.

### Step 8 · Run the scenarios and capture evidence (45 min)

Dashboard → **Scenarios S1–S6** tab → run each one (each run resets the sandbox ledger first). After each, screenshot (⌘⇧4) both the dashboard and the AgntID portal:

| Scenario | Capture in the portal |
|---|---|
| S1 Rahul refund | Reporting rows (Allow), review/approval screen if any |
| S2 Sandeep freeze | Tool classification (high-impact), review hold |
| S3 poisoned complaint | Deny row for ₹9,99,999 (cap) and for the other customer's read (intent), with reasons |
| S4 Intake overreach | Deny row: `calling_agent` policy. Also **Inspector**: call `upi_request_reversal` with no task → blocked |
| S5 inflated amount | Deny row for ₹50,000 |
| S6 drift | Restart window 1 with `--drift-demo` added, then **Advanced → Catalog drift** shows the held change |

Also save the evidence JSON (window 3, same exports as Step 6):
```sh
cd ~/agntid-hackathon && mkdir -p video/evidence
python3 -m agntid.scenarios --data-dir $DATA --mode replay --scenarios S1,S2,S3,S4,S5 --evidence-out video/evidence/agntid-run.json
```

Save screenshots into `~/agntid-hackathon/video/captures/S1/`, `S2/` … with names like `01-reporting.png`. Keep personal tabs, emails and tokens out of frame.

### Step 9 · Send the captures to the old Mac

Prefer **AirDrop** of the `video/` folder (no GitHub login needed on the friend's laptop). Otherwise commit and push from there:
```sh
cd ~/agntid-hackathon && git add video && git commit -m "Event-day AgntID captures and evidence" && git push
```

### Step 10 · Shut down when done

```sh
# Ctrl+C in windows 1 and 2, then:
cd ~/agntid-runtime && docker compose stop      # stop, NOT "down -v"
```

---

## Local development (no AgntID)

Python 3.11+, no packages, no API key.

```sh
cd agntid-hackathon
python3 -m unittest discover -s tests            # 62 tests
AGNTID_DEMO_NO_LOGIN=1 python3 -m agntid.server --port 8766 --data-dir /tmp/agntid-fresh
```
Open `http://127.0.0.1:8766`. With `AGNTID_DEMO_NO_LOGIN=1` there is no login and the role is chosen in the UI (self-asserted, so reviewer identity is not authenticated: say so if shown). Without the flag, paste the operator token printed in the terminal. Use *Offline example* for deterministic runs with no AI, *Live agents* for real model calls.

CLI scenario run: `python3 -m agntid.scenarios --data-dir /tmp/agntid-live --mode live --evidence-out /tmp/evidence.json`

**Code map:** `agntid/workflow.py` master + agent loops · `model.py` agy/Codex adapters · `gateway.py` local / AgntID transport + task protocol · `mcp_server.py` standalone UPI tool server · `tools.py` tools + approvals · `scenarios.py` S1–S6 · `server.py` dashboard API · `policy.py` deadlines/compensation/risk · `store.py` ledger + audit · `web/` UI · `tests/`.

---

## AgntID protocol reference (verified Nov 27–28)

**Portal** `app.agntid.ai` · **Docs** `docs.agntid.ai` (login required; `downloads/agntid-context.md` is the AI-ready bundle) · **SDK** `github.com/AGNTID-AI/agntid-python` (public, v0.2.0)
**Trial limits:** 5 runtimes · 10 MCP server connections · 1,000 tool calls/day (resets 05:30 IST)

```sh
mkdir agntid-runtime && cd agntid-runtime
curl -L -o docker-compose.yml https://raw.githubusercontent.com/AGNTID-AI/agntid-python/main/docker-compose.yml
docker compose up -d && docker compose ps        # achr-runtime healthy
curl -fsS http://localhost:8080/ready
```
- Local runtime UI `http://localhost:8080`; protected MCP endpoint `http://localhost:8082/mcp`. Needs ~4 GB RAM, 5 GB disk.
- Portal → Runtimes → Add Runtime → Generate Bootstrap Token (single use, **expires in 24 h**) → the user pastes it into the local UI. Never put it in chat or files.
- Setup tab must show 5/5 and *Runtime sync: Applied*. Never run `docker compose down -v`.
- Inside the container `localhost` is the container: register the tool server as `http://host.docker.internal:8767/mcp`.
- **Protocol:** `agntid_task_open {task_id, agent_id, user_id, prompt}` → `{ok, intent}` (a reused `task_id` returns `ok:false, reason:duplicate`, so task IDs are fresh UUIDs) → every call adds **`agntid_task_id`** (docs' `_task_id` is legacy: report as platform feedback) → `agntid_task_close {task_id}`. Also `agntid_delegation_open/close`, `agntid_action_update`. Runtime strips `__agntid_*` from results; denials carry a correlation ID.
- **Profiles:** Low = all reviewed · **Medium** = reviewed read + normal write (high-impact hidden) · High = read/list only.
- **Results/denials (SDK contract, verified live):** allowed output is wrapped in `__agntid_result`; decisions carry `__agntid_policy_decision {allowed, reason, policy_name, correlation_id, intent_validation{verdict, review}}`, `__agntid_execution_flow {denial_step}`, `__agntid_error`. Review pause = verdict `hitl`/`review_required` with a `review_id`; the gateway keeps the task open and the UI offers *Retry through AgntID* after approval in the portal.
- **Intent:** "Managed by AgntID" needs no personal key. Shortlist cutoff 0.80; call allowed at allow-probability ≥ 0.65. No trusted prompt → intent *skipped*. Provider failure blocks.

---

## Model providers (no API keys)

Select with `AGNTID_PROVIDER`; the UI shows the active provider.

| Value | Uses | Model (`AGNTID_MODEL`) | Where |
|---|---|---|---|
| `auto` (default) | `agy` if installed, else `claude`, else fails closed | per provider | anywhere |
| `agy` | Antigravity CLI, Google AI Pro quota | default `gemini-3.8-flash-low` | old Mac |
| `claude` | Claude Code CLI (`claude -p`), the machine's signed-in Claude subscription | default `haiku`; `sonnet` / `opus` for the recording | new MacBook |
| `codex` | Codex app-server (credits exhausted) | — | fallback only |

**Claude adapter** (`ClaudeCodeModel`): `claude -p` with `--json-schema`, `--tools ""`, an empty `--strict-mcp-config`, `--setting-sources ""`, `--disable-slash-commands`, `--no-session-persistence` and a role system prompt. It runs in an empty temp dir with a restricted env; `ANTHROPIC_*` is never passed, so it cannot fall back to a paid API key. Any `permission_denials` reject the result. Optional per-call cap: `AGNTID_CLAUDE_MAX_USD=0.05`. Verified Nov 28: S1 live on Haiku reached EXECUTED in 31 s.

### Gemini via Antigravity CLI

Codex credits are exhausted. The Google AI Pro (student) plan has no Gemini API credits, but **Antigravity CLI** (`agy`, signed in with Google) runs headless on the plan's quota with no API key. Probe on Nov 28 returned schema-valid JSON in ~5 s model time / 12 s wall, ~9.8k input tokens per call.

- Adapter: `AgyModel` in `agntid/model.py`; model via `AGNTID_MODEL` (default `gemini-3.8-flash-low`; `agy models` lists Gemini 4 and Claude options).
- **Still to verify:** agy runs no built-in tools in print mode (`--mode plan` is ignored with slash commands disabled: use `--sandbox` + empty cwd and check the output); which quota it draws from; latency × 3 agents × up to 4 steps.

---
