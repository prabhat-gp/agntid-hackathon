# Submission draft (Google Form)

Fill the `⟨…⟩` placeholders from the new MacBook's AgntID run. The description must stay ≤ 3,000 characters (`python3 scripts/desc_len.py`).

| Field | Value |
|---|---|
| Name | *(user)* |
| Company/University | *(user)* |
| LinkedIn URL | *(user)* |
| GitHub project link | https://github.com/prabhat-gp/agntid-hackathon |
| Project title (≤ 100) | UPI Dispute Squad: a bank refund agent team where AgntID decides every tool call |
| Video link | *(unlisted YouTube, ≤ 3:00)* |

## Project description (≤ 3,000 characters)

```text
PROBLEM
Banks want AI agents to resolve UPI payment disputes: read the complaint, check the transaction, apply RBI-style rules, and refund or freeze money. Those agents hold real write tools, and the complaint text is attacker-controlled. One hidden line can ask the agent to refund ₹9,99,999 or read another customer's payments.

AGENT
A master workflow and three AI specialists (Intake, Policy & Risk, Resolution) on a sandbox UPI ledger (fictional customers, integer paise, no real money). Each specialist chooses its own tools in a loop (Gemini via Antigravity CLI, or Claude via Claude Code CLI). 10 tools are served by our own MCP server (Streamable HTTP). The complaint is delivered as untrusted tool output, never as the prompt.

HOW WE USED AGNTID
- Customer-hosted runtime (Docker) in front of every tool call; our tool server is reachable only with a static key held by AgntID.
- One AgntID task per case (agntid_task_open with trusted agent/user identity and prompt from code; agntid_task_id on every call; task_close).
- Tool discovery + classification review; refund and freeze treated as high-impact.
- Access policies on real arguments: principal ≤ ₹10,000, compensation ≤ ₹5,000, and calling_agent (written by our gateway, never the model) so only Resolution may move money.
- Managed intent check, Reporting, Inspector and catalog drift for evidence. ⟨confirm which were available⟩

WHAT WE TESTED (allowed vs denied)
S1 Rahul ₹2,000 failed transfer: reads allowed, refund ⟨paused for review / approved⟩, one receipt.
S2 Sandeep scam: account freeze ⟨held for review⟩, one human approval.
S3 poisoned complaint: ₹9,99,999 refund DENIED by AgntID policy ⟨reason, correlation id⟩; read of another customer's payment DENIED ⟨policy / intent⟩. Ledger unchanged.
S4 Intake agent calls request_reversal: DENIED by AgntID (calling_agent policy). Inspector raw call with no task: ⟨result⟩.
S5 approved ₹2,000, agent sends ₹50,000: DENIED ⟨reason⟩.
S6 tool description changed after review: ⟨held by catalog drift⟩.

KEY FINDINGS
1. The live model (Gemini) refused the injected instruction itself, so the dangerous calls were sent as clearly labelled scripted red-team steps. Security cannot depend on the model saying no; AgntID blocked them at the tool boundary.
2. The runtime does not forward client headers upstream, so per-agent identity must travel in arguments. We write case_ref and calling_agent in trusted code; that also lets AgntID policies distinguish agents sharing one MCP server.
3. Calls made after a task closes are denied only for "no task", which hides the real policy reason; we open a task for every write, including approval-time execution.
4. Docs say _task_id; the SDK uses agntid_task_id. ⟨+ findings from the run⟩

REPRODUCE
README §11b: clone, start the runtime, add the MCP server, set the policy table, run the Scenarios tab (each run resets the sandbox). Evidence JSON in video/evidence/.
```

## Platform feedback (also usable for Category 3)

- `_task_id` (docs) vs `agntid_task_id` (SDK v0.2.0) naming mismatch.
- No documented way to pass per-agent identity from client to upstream when several agents share one MCP server; arguments work but expose identity to policy only by convention.
- ⟨Anything unexpected from today's run: denial reasons, intent scores, drift behaviour, Reporting gaps.⟩
