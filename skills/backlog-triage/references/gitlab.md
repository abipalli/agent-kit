# GitLab commands for `register`

Read this when the tracker is GitLab and you are creating or labelling tickets. Replace
`<GROUP>/<PROJECT>` with the project path from the org context. In API paths the slash is `%2F`.

```sh
R=<GROUP>/<PROJECT>
glab issue list -R $R -P 100                      # dedupe: open; add --all for closed
glab label create -R $R -n do -c "#2f7d5b" -d "Action: scoped and ready to execute"
glab api "projects/<GROUP>%2F<PROJECT>/milestones" -X POST -f "title=0.6.0" -f "description=..."
glab issue create -R $R -t "Title" --description-file body.md -l do,p1 -m 0.6.0 -y
glab issue update 17 -R $R -l p1 -m 0.6.0         # -l adds labels; --unlabel removes
```

- `--description-file` avoids shell quoting problems with long bodies. `-y` skips the confirmation.
- `glab issue create` prints the new ticket's URL; take the number from it so later tickets can name it.
- Use `glab` or Python's `urllib` for the API. System `curl` can fail against servers that require
  post-quantum TLS.

## Plan limits (free tier)

Checked on a self-hosted free instance; confirm on yours.

- **Epics** are not available (the group epics endpoint returns 404). Use milestones as the epic and
  release grouping.
- **Blocking links** (`link_type=blocks`) are rejected as invalid; only `relates_to` is accepted. Keep
  the `Depends on #N` line as the machine-readable dependency.
- **Scoped labels** (`kind::do`) are plain names without mutual exclusion on free, so enforce "one kind,
  one priority" in the triage record, not in the tracker.
