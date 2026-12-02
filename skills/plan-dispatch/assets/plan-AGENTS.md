# Plan home

Planning sessions run here: the daily plan, the end-of-day retro, and planning chats ("what's left", re-tiering,
what to queue). This workspace writes plans; it never starts, messages or releases workers. Dispatching, worker
questions and progress live in the dispatch home. The contract is the `plan-dispatch` skill.

- Plans: `$PLANS_DIR/<date>.md` (default `~/.agents/plans`). Its `## Agent queue` is the handoff to dispatch: one
  self-contained brief per item (repo, worktree, done-when, role, gate). Dispatch writes status markers and
  `## Updates`; read them before re-planning or writing the retro.
- Re-plan in place: edit today's file (tiers, queue, Not today) and add a dated `## Updates` line saying what
  changed, so dispatch picks it up.
- Dashboard: `$PLANS_DIR/dashboard.html`, re-rendered on every save of the plan; open it in a browser tab here.
- Anything that speaks for the user (chat, review comments, tickets, email) is a draft.
