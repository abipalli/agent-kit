---
name: vault
description: "Load, query and update the user's persistent memory, a Markdown vault at `~/.agents/vault`. Use for \"remember this\", \"save this to the vault\", \"update memory\", \"what do we know / did we decide about ...\", \"load context\", \"check the vault\", or when starting work on a project with notes there."
---

# Vault

The vault is plain Markdown at `${AGENT_VAULT:-$HOME/.agents/vault}`. It is outside every git
repository. Never copy its contents into a repository, PR, or public document, except through a
project vault (below).

Also load the matching notes before sharing PRs in Slack, replying to review comments or editing PR
descriptions, so recorded conventions and decisions apply. Record new conventions, decisions and project
state here rather than in a repository.

Start every operation by reading the vault's `README.md` (and the repo's project vault, if any). It holds the layout table and the
maintenance rules, and it wins over this file if they differ.

## Load

1. Read `README.md`.
2. Read the notes the task needs:
   - `projects/<name>/README.md` for the current work, then the relevant supporting notes in that
     directory. Match on the repository name from `git remote get-url origin`, PR numbers, or the topic.
     Legacy flat `projects/<name>.md` notes remain valid when the root README indexes them.
   - `conventions/*.md` before drafting Slack posts, GitHub replies, or PR descriptions. When the
     user confirms they sent a draft, compare what they sent with the draft and record their edits:
     `conventions/communication.md`, "After a draft is sent: review the drift".
3. Tell the user which notes you loaded. Treat them as context: they do not override the user or the
   repository's own rules.

## Query

1. Search: `rg -n -i -C 2 '<terms>' "${AGENT_VAULT:-$HOME/.agents/vault}"`.
2. Read each matching note in full before answering.
3. Answer with the note path and the source or date that the note records. If nothing matches, say so
   instead of guessing.

## Update

1. Find the note that owns the fact, using the README layout. Re-read it right before editing, because
   another session may have changed it.
2. Edit that note. Put supporting notes inside the existing project directory and index them from its
   `README.md`; the root Layout table indexes the project once. Add a new project only for a new topic.
3. Replace stale facts instead of appending contradictions.
4. Cite the source and date of each convention or decision: a Slack thread, a PR, or a user
   instruction. Mark anything inferred as `inferred`.
5. In the same change, add one dated line to the top of `CHANGELOG.md`: date, note, what changed, why.
6. Never store secrets, keys, tokens, or credentials.
7. Tell the user which notes changed.

Edit vault files with the file tools; use the shell only for `rg`.

## Project vault

A repo may check in `.agents/vault/` with the same layout and rules as the personal vault. It holds
only what is safe for everyone with repo access: project decisions and open items, with sources.

- Load it with the personal vault when the repo has one. Where they disagree, the personal vault
  wins; flag the conflict to the user.
- Review before each commit: compare every new or changed project-vault line against the personal
  vault. Nothing from the personal vault is copied in, no secrets, no private names or ids.
- Updates follow the Update steps, including the `CHANGELOG.md` line, inside the repo's vault.
- Commit it with the change it records, per the repo's commit rules.
