---
name: plan-dispatch
description: "Split daily coordination into a plan workspace (writes the day's plan) and a dispatch workspace (starts workers, fields questions, rolls status back), with a live dashboard. Use for \"set up plan and dispatch\", \"plan dashboard\", or when acting as either home."
---

# Plan and dispatch

Two Orca folder workspaces share one file per day, `$PLANS_DIR/<YYYY-MM-DD>.md` (default `~/.agents/plans`).

| Home | Does | Writes | Never |
|---|---|---|---|
| **plan** | the daily plan, the retro, planning chats | the day's plan: tiers, `## Agent queue`, Not today | start, message or release workers |
| **dispatch** | one conductor a day: starts queued items on the user's go, fields worker questions, releases workers | status markers on items, `## Updates`, handoff results | re-plan or re-tier |

The plan file is the only interface. The retro reads both halves.

## The plan file

Any daily-plan method works if it keeps this shape:

- Tier sections whose names start with `Must · high`, `Must · medium` or `Nice`, each a table
  `| # | Item | Why | Mode | Your part | Est |`. These count toward progress.
- List sections starting `Would like`, `Agent queue` and `Not today`, one `- ` bullet per item.
- `## Updates`: one timestamped `- ` bullet per event, oldest first.

## Status markers

An item's status is the marker at the start of its Item cell or bullet; no marker means open.

| Marker | Set by | When |
|---|---|---|
| `🔄 running ·` | dispatch | its first worker starts |
| `✅ done ·` | dispatch | its last worker is released and the outcome is known; add one `## Updates` line with the result |
| `⛔ blocked ·` | dispatch | it stalls on something outside the run |
| `⏸ <why> ·` | either | the user parks it |

Mark whole items, not steps. Replace the marker rather than stacking them.

## Dashboard

`scripts/plan-dashboard` renders today's plan (or the newest one) into `$PLANS_DIR/dashboard.html`: counts,
progress over the tier tables, every item with its status, and the updates newest first. The page reloads every
30 seconds, and the script rewrites the file only when the output changes. `--check` runs its self-test.

## Set up

1. `scripts/install.sh` creates both homes from `assets/*-AGENTS.md` (it keeps an existing `AGENTS.md`), adds
   them to Orca as folder workspaces named `plan` and `dispatch`, and on macOS installs a launchd job that
   re-renders the dashboard whenever the plans folder changes. Override the locations with `PLAN_HOME`,
   `DISPATCH_HOME` and `PLANS_DIR`.
2. Point your daily-plan and retro automations at the plan home, and tell the retro to read `## Updates`.
3. Optional: `orca/install.sh` adds `Dispatch preload`, a weekday 07:00 automation. It runs
   `scripts/dispatch-preload.sh`, which opens an idle agent in the dispatch home with the day's dispatch prompt
   typed but not sent, so the user reviews it before any work starts. Model flags come from
   `DISPATCH_AGENT_ARGS`, else `agent-tier conductor` when installed.
4. Open `dashboard.html` in a browser tab in the plan workspace (`orca tab create --url file://...`).

Organisation specifics (where the plan comes from, approval rules, notes to read) go in each home's `AGENTS.md`
or a context-pack addendum for this skill, not here.
