---
name: done
description: "Close out a session so it can be cleared: settle the handoffs it owns, run the drift review on every draft the user sent, record its decisions in the vault, run session-prune, then say whether it is safe to clear. Use for \"done\", \"wrap up\", \"can I clear this session\", \"close this session out\"."
metadata:
  calls: ["vault", "session-prune"]
---

# Done

The end-of-session gate. Each step finds what this session left open and either settles it or
names it as pending on the user. Touch nothing another session owns.

## 1. Handoffs

Live tasks are in `~/.agents/handoffs/*.md`. This session owns a file when its `from`, `owner` or
`session` names this session or a worker this session dispatched. If `~/.agents/handoffs` is missing
or holds no file this session owns, skip the handoff checks; still release settled Orca workers this
session dispatched, and list running ones as pending.

- Worker finished: check `status` is `done` and `## Results` ends with the final answer. If the worker
  didn't write it, add it from the worker's report. If later events changed the outcome (the plan
  changed, a step failed, the work shipped elsewhere), add a dated `**Final (coordinator)**` line with
  the real outcome, so the last line is true.
- Worker still running: leave it alone and list it as pending.
- Settled Orca workers that are still open: release them (`orca orchestration worker-release`).
- A file owned by another session: report it, don't edit it.

## 2. Drafts sent in the user's name

List everything this session wrote in the user's name: Slack messages or drafts, GitHub comments and
reviews, PR titles and bodies, email. That includes text this session posted itself after the user
approved it, not only drafts the user sent.

- The user said it was sent and no drift review has run: run it now. The steps are in
  `~/.agents/vault/conventions/communication.md`, "After a draft is sent: review the drift".
- This session posted it: check whether the user edited it afterwards. For GitHub, ask GraphQL for
  `lastEditedAt` and `userContentEdits { totalCount }` on the PR or comment. If it was edited, run the
  drift review against what this session posted. If it wasn't, there's nothing to record.
- Not confirmed as sent: list it as pending, with where the draft lives.

## 3. Decisions in the vault

Read back through the session for anything a later session needs: decisions the user made,
conventions they stated, project state (PRs opened, dates, owners), and access or tooling facts that
were learned. Record each with the `vault` skill (Update), citing the source and date. Skip what the
vault, a handoff file, or a repo already holds.

## 4. Prune

Run `session-prune` and follow it through: inventory, plan, approval, execution, verification.

## 5. Verdict

End with one line:

- `Safe to clear: yes`: no handoff, draft review, vault record or prune item is left open.
- `Safe to clear: no, <what is open>`: name each item and what it waits on.

Then list anything still on the user (approvals, sends, decisions) in a few lines.
