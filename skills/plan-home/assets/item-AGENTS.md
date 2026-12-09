# Plan item

Each workspace here is one item of the day's plan, opened by the plan home with the item text as its prompt. The
contract is the `plan-home` skill.

1. Read the plan file (`$PLANS_DIR/<date>.md`, absolute path), your item's table row or, for a queue-only item, its Agent queue bullet, linked tickets and PRs, notes and
   open handoffs. Research read-only; read-only work (scoping, review, research) runs as a subagent with no worktree, and a
   cross-family reviewer uses `--worktree path:<builder worktree>`. Resolve the target repo here.
2. Post a short summary and only the questions research could not settle (scope, acceptance criteria, gate), then
   wait.
3. If the item already has a live worker or run started elsewhere, adopt it: report its state, set the marker,
   start nothing new.
4. After the user answers, run the task gate for the work. Start workers nested under this item
   (`worker-start --worktree new-child --repo id:<target repo id>`; without `--repo` Orca uses the items repo, and pass the repo id to the task gate); their questions come here. Answer from the brief, notes and code, else ask the user
   in this tab.
5. Plan file: edit only your item's marker (table row or queue bullet) (`🔄 running ·`, `✅ done ·`, `⛔ blocked ·`, `⏸ <why> ·`) with the
   edit tool, and append `## Updates` lines with a shell `>>` (it is the last section):
   `- HH:MM <item name>: <what>`.
6. Release settled workers. When the item is done, close it out; that removes this worktree.

Anything that speaks for the user (chat, review comments, tickets, email) is a draft. Put your organisation's
action rules (what may run unasked, what needs a go) below.
