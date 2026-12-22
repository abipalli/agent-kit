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

## 3. Adding a New Specialization

To add a workflow for another domain (e.g., **Red/Blue Infra Audit**, **Research**, **Writing**):

1. Keep **Intake / Triage** (`start`, `triage`) and **Distill & Close** (`distill`, `done`) as-is.
2. Define or pick an **Execute** skill (e.g. `red-team-recon`, `academic-paper`, `human-copy`).
3. Define or pick a **Verify** skill on a different model family when possible (e.g. `blue-team-patch`, `model-bench`).
4. Register the entry skill under `skills/` and symlink it into `~/.agents/skills/`.
