---
name: fp-start
model: balanced
effort: low
description: "Kick off a triaged, pipelined task: ask one pre-run question (launcher, stop point, repo) with inferred defaults, open the run and start feature-pipeline. Use after triage routes to pipelined, or for \"start the pipeline for this\"."
metadata:
  calls: ["run-ledger", "feature-pipeline"]
---

# fp-start

Starts one pipelined run. Load `run-ledger` for `$FP`. Input: the request, the triage score, and optionally
a `--from` run to escalate.

## 1. Infer

Fill each field from the request, the repo and the context pack before asking anything.

| Field | Inference | Default |
| :--- | :--- | :--- |
| repo dir | the repo the request names, else the current one | cwd's repo |
| stop point | "just scope it" → `scope`; "build it" → `build`; "review it" → `review`; a PR ask → `approve` | `approve` |
| launcher | `orca` if any role needs an opencode-pinned model (`researcher`, `planner`, `aggregator`); `herdr` otherwise | `herdr` |

## 2. One pre-run prompt

Always ask once per run, even when every field was inferred. Use a single AskUserQuestion with the
inferred values as the recommended first option of each question: launcher (`herdr` or `orca`), stop point
(`scope`, `build`, `review`, `approve`), and repo dir only when the inference was a guess. A bare accept
takes every default. Never ask per agent launch.

## 3. Open and hand off

`$FP new <repo-dir> "<title>" "<request verbatim>" --stop-after <stop>` (add `--from <RUN_ID> --escalate`
when escalating), then `$FP step RUN_ID intake step.completed '{"launcher": "<herdr|orca>"}'`.
Follow `feature-pipeline`, dispatching every stage agent through the chosen launcher
(`agents/rules/model-tiers.md` has the commands).

Say the gate line: `Gate: pipelined (<why>), stops after <stop>, via <launcher>. Run <id>`.
