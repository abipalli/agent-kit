---
name: done
description: "Close out a session and clear it: settle handoffs, run the drift review, record decisions, give every follow-up a home, prune, then say whether it is safe to clear. Use for \"done\", \"wrap up\", \"can I clear this session\", \"close this session out\"."
metadata:
  calls: ["vault", "session-prune", "fp-start"]
---

# Done

The end-of-session gate. Each step finds what this session left open and either settles it or
names it as pending on the user. Touch nothing another session owns.

## 1. Handoffs

Live tasks are in `~/.agents/handoffs/*.md`. This session owns a file when its `from`, `owner` or
`session` names this session or a worker this session dispatched. If `~/.agents/handoffs` is missing
or holds no file this session owns, skip the handoff checks; still release settled Orca workers this
session started.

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

## 4. Follow-ups

Nothing the session leaves unfinished may live only in the transcript. Collect every open item: what
steps 1 to 3 found, anything this session promised, found but didn't do, or handed to someone, each
decision waiting on the user, and every run or agent this session started that is still going.

- **One durable home each**, with owner, next step, where it runs and what it waits on: a ticket in the
  project's tracker when it has one (update an existing ticket rather than opening a duplicate); a
  handoff file in `~/.agents/handoffs` for live work another agent will pick up; otherwise a line in the
  project's vault note. Re-read that home's latest state first: a pane's last screen or your own earlier
  notes can be hours old.
- **Running work this session started** (pipeline runs, Orca or herdr agents): record where to read it
  and who it reports to. Leave it running.
- **Offer to start** the follow-ups that can proceed without the user: name each with its route
  (`fp-start` into `feature-pipeline`, an Orca worktree agent, a herdr agent), tier and stop point.
  Start only the ones the user approves, and record each run id or handle in the follow-up's home.
- **On the user**: the exact action, where to take it (ticket, pane, command) and any deadline.

## 5. Prune

Run `session-prune` and follow it through: inventory, plan, approval, execution, verification.
A scratch worktree this session made that still exists is an open prune item, so the verdict is no.
Never delete the session's own working directory here: that stops every later shell command. It goes
last, in step 7.

## 6. Verdict

The verdict is the last line of your final message: plain text on a line of its own, no formatting and
nothing after it.

- `Safe to clear: yes`: no handoff, draft review, vault record or prune item is left open, and every
  follow-up has a home. Follow-ups waiting on the user don't block once they are written down.
- `Safe to clear: no, <item> (waits on <who>); <item> (waits on <who>)`: name each open item and what it
  waits on.

Print the follow-ups (what, its home, whether it waits on the user or is running) above the verdict.

## 7. Clear the session

Only when the verdict is `Safe to clear: yes`, and not in an automatic run (below). Print the verdict and
one line naming what is about to be cleared; these are the last tool calls. Then clear for the harness this
session runs in:

- **Orca** (`orca worktree current` succeeds): read `orca.md` in this folder and follow it.
- **herdr** (`HERDR_PANE_ID` is set): close this session's tab with `herdr tab close <tab>`, only when no
  other pane in it runs anything (`herdr pane list`).
- **pi or Claude Code**: an agent can't clear its own session. Tell the user the command: `/new` (pi) or
  `/clear` (Claude Code) for a fresh session in the same folder, `/quit` to leave.

If the session's working directory is a scratch folder this session created and nothing else uses it,
delete it as the very last tool call.

## Automatic run

A session dispatched with a brief that ends "when finished, run `done`" runs this skill itself once its
work is finished. The user can read the verdict line off the session (`^Safe to clear: (yes|no)(, .+)?$`)
and run `done` to close it.

- Every step keeps its approval. Where one is needed (prune, a send, starting a follow-up) and nobody is
  there to give it, don't assume it: list it as open, so the verdict is `no`.
- Stop after step 6. Step 7 runs only when the user runs `done`.
