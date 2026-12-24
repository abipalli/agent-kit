# Done: clear the Orca workspace

Loaded by step 7 of `SKILL.md` when this session runs in Orca. Only when the verdict is
`Safe to clear: yes`. First print one line naming what is about to be cleared, then the verdict: removing the
workspace stops this session, so these are the last tool calls.

Find it with `orca worktree current --json` (`id`, `repoId`, `isMainWorktree`). Stop and say why if an agent
other than this session runs in it (`orca worktree ps`), or a handoff with `status: working` or `blocked`
lists its path or branch under `## Owns`.

- Child worktree (`isMainWorktree` false): `orca worktree rm --worktree id:<id>`. No `--force`, no
  `--delete-branch`; the branch stays. `current` is refused, so pass the id.
- Project root (a folder workspace or a repo's main worktree): `worktree rm` can't remove it. Hide the project
  with `orca repo hide --repo id:<repoId>` only when all hold, else leave it and name the failed check:
  1. It is not under "Core projects" in the context pack `~/.agents/context/skills/done.md`. Without that
     file, every project is core.
  2. It has no other worktree (`orca worktree list`).
  3. Nothing depends on it: no match for its path in `~/.agents/handoffs` or `~/.agents/plans` other than
     lines that mark the work done, no automation for it (`orca automations list`), and no symlink into it
     (`find ~/.agents ~/.claude -maxdepth 3 -type l -lname '<path>*'`).

Hiding never deletes the folder; `orca repo unhide` brings it back.
