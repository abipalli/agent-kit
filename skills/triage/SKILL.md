---
name: triage
model: balanced
effort: low
description: "Score a new task with work-evaluation and route it: dropped, direct, backlogged or pipelined. Opens the run for every route except pipelined and prints the gate line. Use for \"triage this\" or as the first half of /start."
metadata:
  calls: ["work-evaluation", "run-ledger"]
---

# triage

One task in, one route out. Load `run-ledger` for `$FP`. It never launches a pipeline.

## 1. Score and route

Score the task with `work-evaluation` and apply its routing rules. Infer what you can from the request,
the repo and the context pack; assume rather than ask. If something that would change the route is still
unknown, ask every such question together with AskUserQuestion (up to four per call), then score again.

## 2. Record the route

| Route | Command | Then |
| :--- | :--- | :--- |
| `direct` | `$FP new <dir> "<title>" "<request>" --route direct` | do the work; `$FP done RUN_ID '{"result": "…"}'` |
| `backlogged` | `$FP new <dir> "<title>" "<request>" --route backlogged`, then `$FP step RUN_ID intake hook.waiting '{"needs": "<missing context>"}'` | stop; the paused run is the backlog entry |
| `dropped` | `$FP new <dir> "<title>" "<request>" --route dropped` | `$FP done RUN_ID '{"reason": "…"}'` |
| `pipelined` | no run yet | hand the score to `fp-start`, which opens the run |

Record the score on the run: `$FP step RUN_ID intake step.completed '{"evaluation": {...}}'`.

## 3. Say the gate

One line: `Gate: <route> (<why>)` plus the run id. For `pipelined`, the run id comes from `fp-start`.

## Mid-flight

- **Escalate** a direct task that needs a PR, hits a sensitive path, or spreads past one file: hand it to
  `fp-start` with `--from <direct RUN_ID> --escalate`, then `$FP done <direct RUN_ID> '{"escalated_to": "<new RUN_ID>"}'`.
- **Re-triage** a backlogged run when its context axis changes: re-score, then `$FP route RUN_ID <state>`.
