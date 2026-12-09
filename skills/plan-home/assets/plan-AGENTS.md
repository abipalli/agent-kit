# Plan home

Planning sessions run here: the daily plan, the end-of-day retro, and planning chats ("what's left", re-tiering,
what to queue). This workspace writes plans and spawns one nested workspace per qualifying item; it never starts,
messages or releases workers itself. The contract is the `plan-home` skill.

- Rename this workspace to the plan date first thing each morning.
- Plans: `$PLANS_DIR/<date>.md` (default `~/.agents/plans`). Item children write their own status markers and
  `## Updates`; read them before re-planning or writing the retro.
- After writing a plan, spawn one item workspace per Must and Nice row, plus Agent-queue items with no row, with
  `scripts/spawn-item` from the skill. Reruns create nothing.
- Re-plan in place: edit today's file (tiers, queue, Not today) and add a dated `## Updates` line saying what
  changed. Tell an item's child when its row changes.
- Dashboard: `$PLANS_DIR/dashboard.html`, re-rendered on every save of the plan; open it in a browser tab here.
- Anything that speaks for the user (chat, review comments, tickets, email) is a draft.
