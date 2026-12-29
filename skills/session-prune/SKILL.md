---
name: session-prune
model: reasoning
effort: high
description: "End a session stateless: inventory every path and outside change it made, move anything of value out of temp locations into its durable home, confirm which repo each skill lives in, delete the rest. Use for \"prune this session\", \"clean up the session\", \"make this stateless\"."
---

# Session prune

Leave nothing of value only in this session: not in the scratchpad, `/tmp`, an uncommitted file, or the
transcript. Everything either lives in its durable home (a repo, the vault, `~/.agents`) or is deleted.
Nothing another session owns is touched.

## 1. Find the session

In Claude Code the id is `$CLAUDE_CODE_SESSION_ID`; in pi the transcript is `$PI_SESSION_FILE`.
`session_paths.py` reads whichever is set when given none. It stops when both pi and Claude Code are in
the environment (one runs inside the other): pass your own tool's value, `"$PI_SESSION_FILE"` in pi or
`"$CLAUDE_CODE_SESSION_ID"` in Claude Code. It also stops inside pi without a transcript (an ephemeral
session, or a `!` command); an ephemeral session has nothing to inventory, so list its paths from the
conversation instead. If neither is set, pass the transcript path if you were given it, or the last
folder of the scratchpad path in the system prompt (`<tmp>/claude-*/<project>/<session-id>/scratchpad`);
otherwise ask. Never guess from "newest transcript": parallel sessions share the project folder.

## 2. Inventory

Run, from this skill's folder:

```sh
python3 scripts/session_paths.py [<session-id | transcript.jsonl>]  # every path the session wrote or read, with state
python3 scripts/session_paths.py --skills                            # where each installed skill is defined
```

The first lists each path with `W` (written) or `r` (read), its kind, zone (`scratchpad`, `tmp`, `config`,
`other`) and git state (`clean`, `modified`, `untracked`, `ignored`, repo root). In Claude Code, if it
prints `scratchpad unknown`, rerun with `--scratchpad <dir>` from the system prompt; pi has no scratchpad.
A forked or cloned pi session lists only what it did after the fork, and says so; the parent's paths are
in the parent's transcript. The script reads the transcript, so it sees Write/Edit and paths in Bash
commands; it cannot see writes hidden inside scripts. Then add what no path list shows, from the
transcript and these checks:

| Outside state | Check |
|---|---|
| Commits not pushed | `git -C <repo> log --branches --not --remotes --oneline` for each repo touched |
| Branches and worktrees made | `git -C <repo> branch -vv`, `git worktree list`; scratch worktrees are the paths of this session's `git worktree add` calls in the transcript |
| Commits that landed on someone else's branch | reflog `checkout: moving` lines between your commits |
| Background tasks, monitors | the session's task list; stop any still running |
| Scheduled jobs | `orca automations list`, `~/Library/LaunchAgents/` or `systemctl --user list-timers`, `crontab -l` |
| Agents and bots | `orca bot list`, handoff files whose `owner` is this session |
| Links and global config | symlinks the inventory shows, `~/.gitconfig`, `~/.claude/settings.json`, `~/.agents/overlays` |
| Remote state | repos created, PRs opened, messages or drafts posted |
| Backups made | bundles or copies, especially ones holding sensitive content |

## 3. Classify every item

| Class | When | Action |
|---|---|---|
| **keep** | durable and committed (or intentionally untracked, e.g. git-ignored links) | nothing |
| **commit** | durable, in a repo, uncommitted or unpushed | commit on the right branch; push only with approval |
| **migrate** | in scratchpad or `/tmp` and still useful (a script, a finding, a draft, a decision) | move to its home, below |
| **record** | outside state a later session must be able to find (automation, bot, link, config, backup) | one line in the vault: what, where, how to look it up |
| **delete** | temp with no further value (clones, scans, intermediate output, scratch worktrees this session added) | delete after migration; a worktree by its exact path with `orca worktree rm --worktree path:<p> --force`, else `git worktree remove --force <p>` and `git worktree prune` |
| **flag** | not created by this session (worktrees included), owned by another session, or unclear | report; do not touch |

Homes, by what the item is (apply `~/.agents/vault/conventions/public-repos.md` before writing anywhere):

- Decision, convention, project state, how to look something up → vault note + `CHANGELOG.md` line.
- Reusable procedure → a skill, in the repo of its tier: public generic, personal, or employer.
  Employer names go in the employer context pack (`~/.agents/context`), never a public or personal repo.
- Code or config → the repo it configures, on its own branch if another session holds the current one.
- Live-task state → the handoff file that owns it.
- Anything sensitive (secrets, tokens, pre-cleanup backups) → never into a repo or the vault; keep the
  file local, record its path and when to delete it.

## 4. Confirm skill locations

From `--skills`, list each skill the session created, edited or ran with its repo, remote and tier:

- `public`, `personal`, `employer`: defined in that repo; check it is committed and pushed.
- `untracked`: sits in a repo folder but git does not track it. Say who installed it (a tool's bundled
  skill, another session) and whether it should be tracked, git-ignored, or installed by its tool.
- `local-only`: no repo at all. It must be migrated before the session ends.

A skill whose content belongs to a different tier than its repo (employer names in a public skill) is a
finding: move the specifics to the context pack and keep the skill generic.

## 5. Plan, approve, execute

Show the plan as one table (item · class · action · destination), grouped by class. Get approval for
anything outside the scratchpad: deletes, commits, pushes, config changes. Deleting from the scratchpad
after its useful parts are migrated needs no approval.

Then execute in this order: migrate → commit → record → delete. Never delete or rewrite anything in the
**flag** class.

## 6. Verify and report

Rerun the inventory. Done when the scratchpad holds nothing, every touched repo is clean or its leftovers
are flagged with a reason, no background task runs, and every **record** item has its vault line.

Report in under 20 lines: counts per class, where each migrated item went, the skill-location table,
anything still pending on the user (passwords, approvals), and flagged items with their likely owner.
