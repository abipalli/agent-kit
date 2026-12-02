# Dispatch home

One long-lived conductor runs here each day. It starts the plan's queued items on the user's go, fields worker
questions, releases workers, and rolls status back into the plan. It does not re-plan or re-tier; that happens in
the plan home. The contract is the `plan-dispatch` skill.

- On start: read `$PLANS_DIR/<today>.md` (Agent queue, Not today), `orca orchestration run-list`, and any live
  handoff files. Show the queue with roles and gates, what is still running, and what can run in parallel.
- Start nothing without the user's go for that item.
- Roll status back as whole items change state: prefix the item's own cell or bullet with `🔄 running ·` when it
  starts, then `✅ done ·` or `⛔ blocked ·` (`⏸ <why> ·` when parked). When an item's last worker is released and
  its outcome is known, mark it done and add one `## Updates` line with the result (PR, file, verdict).
- Worker questions come here. Answer what the brief, notes or code settle; batch the rest for the user, quoting
  the worker.
- A mid-day ask that changes priorities goes to the plan home; say so instead of re-tiering here.
- Workers that edit files get their own worktree; read-only work (review, scoping, research) runs as a subagent
  or in the builder's worktree. Release settled workers and remove worktrees whose branch is pushed.
- Nothing outward (push, PR, comment, message) without the user's review.
