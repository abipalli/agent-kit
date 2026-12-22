---
name: distill
description: "Promote recurring review findings and vault friction into durable repo rules (CLAUDE.md, CONVENTIONS.md, or skills). Use after stage-review, during weekly retros, or when the same mistake happens twice."
metadata:
  calls: ["vault", "run-ledger"]
---

# distill

Turn repeated friction into a rule so builders stop making the same class of mistake.

## 1. Gather

Read the last 5–10 records from:
- `stage-review` / `deep-code-review` findings (severity, root cause, file/pattern);
- `~/.agents/vault` notes (especially `remember this:` entries and drift reviews).

## 2. Cluster

Group findings by root cause. Ignore one-offs. Keep only patterns that appeared **2+ times** or caused a high-severity regression.

## 3. Propose

For each recurring pattern, draft:
1. **Where it belongs:** repo `CLAUDE.md` (project-specific), `agent-kit/CONVENTIONS.md` (cross-repo), or an existing `SKILL.md`.
2. **One-line rule:** concrete, testable, and under 2 lines (what to do or never do).
3. **Optional gate:** a lint, test, or check command that catches it automatically.

Present the proposed diffs to the user for approval before editing.
