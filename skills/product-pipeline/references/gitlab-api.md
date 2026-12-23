# GitLab API for product-pipeline

Read this before changing `scripts/product-pipeline.py` or adding any tracker write. For free-tier
limits (no epics, no blocking links), scoped labels and why `urllib` rather than `curl`, read
[`backlog-triage`'s GitLab notes](../../backlog-triage/references/gitlab.md). This file keeps what is
specific to this script. In API paths the project's slash is `%2F`.

## Endpoints

Both are GET, under `<url>/api/v4/`.

| Endpoint | For |
| :--- | :--- |
| `projects/<GROUP>%2F<PROJECT>/issues?state=all` | every ticket: `iid`, `title`, `state`, `labels` (names), `milestone` (with `due_date`), `description` |
| `projects/<GROUP>%2F<PROJECT>/issues/<iid>/resource_label_events` | who added a label and when: `action`, `user.id`, `label.name`, `created_at` |

Whether `resource_label_events` shows the author for a label set at ticket creation is unverified; a
missing author makes the ticket wait, never run. Whether the issue's embedded `milestone` always
carries `due_date` is unverified; without it the ticket sorts last.

Descriptions are read line by line: a line that looks like `Depends`, `Blocked by` or `Repo:` after
spaces, quote, list, bold, heading and HTML markers, but is not the exact form at the start of the
line, makes the ticket wait.

## Transport

- Header `PRIVATE-TOKEN: <token>`, the token read from `tracker.token_file`: one line of printable
  ASCII, refused otherwise without echoing it. Never print it, log it or put it in an argument or URL.
- An error names the request path plus the HTTP status or the exception type, never the exception's
  text, which can carry the header value.
- GET only, no redirects (the token header must not follow one to another host), `https://` only.
- Pagination: `per_page=100` and `page=N`; follow the `X-Next-Page` response header until it is
  empty, at most 200 pages. Offset paging can repeat an issue; the plan keeps the first copy.

## Before any write

`plan` makes no write; this is for a change that adds one.

- Quick actions in a note posted through the API (a line starting with `/`, such as `/close` or
  `/label`) may run as the token's user. Whether they do is unverified. Assume they do.
- Post comments only from fixed templates. Put nothing from a ticket, note or run into one unless it
  is a number, an id or a URL the script built. Neutralise any line that starts with `/`.
- Allowed writes: comment, label, unlabel, close. Never edit a title or description, create a ticket,
  or remove `hold`.
- Quick-action behaviour on edited notes, and on a label action by a token without permission, is
  unverified; check on the target instance before relying on it.
