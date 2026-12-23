# Workflows

All workflows in `agent-kit` share one **Generic Base Loop** and specialize only the **Execute** and **Verify** steps.

## 1. Generic Base Loop

```
Intake / Triage  ──▶  Scope  ──▶  Execute  ──▶  Verify  ──▶  Distill & Close
```

| Stage | Default Skills | Purpose |
| :--- | :--- | :--- |
| **Intake / Triage** | `start` → `triage` (`work-evaluation`) | Score value/risk/complexity; route to `direct`, `backlog`, `pipelined`, or `drop`. |
| **Scope** | `grill-me`, `plan-home`, `backlog-triage` | Resolve open branches and define the success check before doing work. |
| **Execute** | *(domain-specific)* | Do the work in an isolated workspace/context. |
| **Verify** | *(domain-specific)* | Cross-model or independent check against the success criteria. |
| **Distill & Close** | `distill`, `vault`, `done`, `session-prune` | Save durable decisions, promote 2+ recurring lessons into rules, clean up. |

## 2. Specialized Coding Workflow (`feature-pipeline`)

Extends the base loop for software changes using `run-ledger` for durable state:

- **Intake / Triage:** `start` → `fp-start` → `stage-intake`
- **Scope:** `stage-scope` (plus `stage-spike` in throwaway worktrees if needed)
- **Execute:** `stage-build` (isolated worktrees, repo gates)
- **Verify:** `stage-review` (cross-model `deep-code-review`, `rust-review`, `ui-review`) → `stage-approve` (`pr` / `merge`)
- **Distill & Close:** `distill` → `done`

## 3. Verification

No stage output is accepted until its verifier passes. Three rules:

- **Facts come from scripts; models only propose.** A repo fact (what exists, which tier, which remote) comes from a
  script such as `scripts/repo-inventory.py` (`check` exits 1 on a mismatch), never from a model's say-so.
- **Workers paste the real command and its output** as proof of every factual claim. A claim with no command is not accepted.
- **The conductor re-runs the proof itself** and records the result as the stage's `verification` block (see `run-ledger`).
  A stage is done when every re-run matches.

| Stage | Verifier |
| :--- | :--- |
| intake | the conductor re-reads the source and checks `ask` is a verbatim quote; the checkout and base resolve under `git rev-parse` |
| scope | the conductor re-runs every command in the scoper's proof list; repo-wide facts go through `repo-inventory.py check` |
| spike | the conductor re-runs each spike's `pass_signal` command in the spike worktree |
| build | builders paste red and green output; the conductor re-runs each task's check and `fp gates` |
| review | the validator re-checks each finding at `head_sha`; each lane lists the files it `examined`, and each list is compared with `git diff --name-only` |
| approve | `fp approve` exit code, recorded verbatim |

`fp approve` sends a run to a person unless intake, scope, build and review (and spike, when one ran or the scope lists spikes) each carry a conductor-verified `verification` block.
Model choice per role is gated by model-bench evidence wherever a launch goes through the tier tool; an owner override such as `ITEM_AGENT_ARGS` skips that gate.

## 4. Adding a New Specialization

To add a workflow for another domain (e.g., **Red/Blue Infra Audit**, **Research**, **Writing**):

1. Keep **Intake / Triage** (`start`, `triage`) and **Distill & Close** (`distill`, `done`) as-is.
2. Define or pick an **Execute** skill (e.g. `red-team-recon`, `academic-paper`, `human-copy`).
3. Define or pick a **Verify** skill on a different model family when possible (e.g. `blue-team-patch`, `model-bench`).
4. Register the entry skill under `skills/` and symlink it into `~/.agents/skills/`.
