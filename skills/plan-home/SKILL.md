---
name: plan-home
description: "One plan workspace renamed daily to the plan date, with a nested workspace and interactive child session per plan item, status markers owned by each child, and a live dashboard. Use for \"set up plan home\", \"spawn plan items\", \"plan dashboard\", or when acting as the plan home or an item child."
---

# Plan home

One Orca folder workspace, the **plan home**, writes the day's plan. Each plan item that qualifies gets its own
workspace nested under it, with an interactive child session. Everything meets in one file per day,
`$PLANS_DIR/<YYYY-MM-DD>.md` (default `~/.agents/plans`).

| Who | Does | Writes | Never |
|---|---|---|---|
| **plan home** | the daily plan, the retro, planning chats; renames itself to the plan date each morning; spawns the item workspaces | the day's plan: tiers, `## Agent queue`, Not today | start or message workers itself |
| **item child** | researches its item read-only, asks the user only what is left (scope, acceptance, gate), then runs the task gate; its workers nest under it and send their questions to it | its own row's marker, `## Updates` lines | edit other rows or re-plan |

## The plan file

Any daily-plan method works if it keeps this shape:

- Tier sections whose names start with `Must · high`, `Must · medium` or `Nice`, each a table
  `| # | Item | Why | Mode | Your part | Est |`. These count toward progress.
- List sections starting `Would like`, `Agent queue` and `Not today`, one `- ` bullet per item.
- `## Updates`: one timestamped `- ` bullet per event, oldest first. Keep it the last section.

## Status markers

An item's status is the marker at the start of its Item cell or bullet; no marker means open.

| Marker | Set by | When |
|---|---|---|
| `🔄 running ·` | item child | its first worker starts |
| `✅ done ·` | item child | its last worker is released and the outcome is known; add one `## Updates` line with the result |
| `⛔ blocked ·` | item child | it stalls on something outside the run |
| `⏸ <why> ·` | either | the user parks it |

Mark whole items, not steps. Replace the marker rather than stacking them.

## Item workspaces

Orca cannot nest folder workspaces, so each item is a git worktree of a local, never-pushed **items repo**
(`ITEMS_REPO`, default `~/.agents/items`) whose parent is the plan home. After the plan is written, call once per
qualifying item (Must and Nice rows, plus Agent-queue items that have no row):

```sh
scripts/spawn-item --name "<display name>" --item "<YYYY-MM-DD> #<n> <item text>" [--reference <KEY>] [--pr <N>]
```

- Prints `exists <id>` or `created <id>`. An item exists when a worktree under the plan home has the same display
  name, so reruns create nothing.
- Names follow your placement rules: `<TICKET> <purpose>`, `#<pr> <purpose>`, else `<date> › <purpose>`.
- Model flags come from `ITEM_AGENT_ARGS` (an owner override that skips the tier tool's bench gate), else `agent-tier conductor --for orca --agent claude`. If neither
  works it stops; there is no fallback model.
- The child starts with the item text as its prompt and follows the items repo's `AGENTS.md`
  (`assets/item-AGENTS.md` is the template).
- `PLAN_HOME` (default `~/.agents/orchestrator`) names the plan home folder. Rename its workspace to the plan
  date first thing each morning; lineage is keyed by id, so children stay attached.

## Dashboard

`scripts/plan-dashboard` renders today's plan (or the newest one) into `$PLANS_DIR/dashboard.html`: counts,
progress over the tier tables, every item with its status, and the updates newest first. The page reloads every
30 seconds, and the script rewrites the file only when the output changes. `--check` runs its self-test.

## Set up

1. `scripts/install.sh` creates the plan home from `assets/plan-AGENTS.md` and the items repo from
   `assets/item-AGENTS.md` (existing `AGENTS.md` files are kept), adds both to Orca, and on macOS installs a
   launchd job that re-renders the dashboard whenever the plans folder changes. Override the locations with
   `PLAN_HOME`, `ITEMS_REPO` and `PLANS_DIR`.
2. Point your daily-plan automation at the plan home, and have it call `scripts/spawn-item` per item. Tell the
   retro to read `## Updates`.
3. Open `dashboard.html` in a browser tab in the plan workspace (`orca tab create --url file://...`).

Organisation specifics (where the plan comes from, approval rules, notes to read) go in each home's `AGENTS.md`
or a context-pack addendum for this skill, not here.
