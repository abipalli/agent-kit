#!/usr/bin/env python3
"""Show what one tick of a product backlog conductor would do. Read-only: it writes nothing to the tracker.

  product-pipeline.py plan --config PATH [--fixtures DIR] [--ledger PATH] [--limit N]   one JSON object on stdout
  product-pipeline.py selftest                                                          short offline smoke test

PATH is .product-pipeline.json in the product repo's main checkout (see SKILL.md). The tracker is
GitLab REST v4, GET only, token from tracker.token_file. --fixtures DIR replaces the tracker and the
ledger: issues.json, label_events/<iid>.json, runs.json (absent: the ledger is asked). Tests are in tests/.
"""
import argparse
import datetime
import http.client
import io
import json
import os
import re
import subprocess
import sys
import types
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

# The run ledger sits next to this skill.
LEDGER = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "run-ledger",
                                       "scripts", "feature-pipeline.py"))
LIMIT = 1000
MAX_PAGES = 200
KINDS = ["feel", "think", "do"]
DEFAULT_LABELS = {"priorities": ["p1", "p2", "p3"], "needs_owner": "needs-owner", "hold": "hold"}
TRACKER_KEYS = {"url", "project", "token_file"}
TOP_KEYS = {"product", "tracker", "owners", "labels", "cap", "repos"}
DEP_REF = re.compile(r"([\w.-]+(?:/[\w.-]+)*)?#([0-9]{1,9})(?![0-9])")
# A line that looks like a directive once spaces, quotes, bullets, bold, headings and HTML tags are skipped.
# Only the exact forms at the start of a line are read; any other such line makes the ticket wait.
DIRECTIVE = re.compile(r"(?:[\s>*#_+-]|[0-9]+[.)]|&nbsp;|<[^<>]{0,100}>)*(depends|blocked\s*by|repo\s*:)", re.I)
NO_DATE = "9999-99-99"


class ConfigError(Exception):
    pass


class ApiError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


def die(msg):
    sys.exit(f"error: {msg}")


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def nonempty(v):
    return isinstance(v, str) and bool(v.strip())


def validate_config(raw):
    """Return the config with defaults filled in, or raise ConfigError naming every problem."""
    if not isinstance(raw, dict):
        raise ConfigError("config must be a JSON object")
    bad = [f"unknown key {k!r}" for k in raw if k not in TOP_KEYS]
    if not (isinstance(raw.get("product"), str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]*", raw["product"])):
        bad.append("product must be a slug (lower case letters, digits, . _ -)")
    t = raw.get("tracker")
    if not isinstance(t, dict):
        bad.append("tracker must be an object")
        t = {}
    else:
        bad += [f"tracker.{k} is not a known key" for k in t if k not in TRACKER_KEYS]
        if not (nonempty(t.get("url")) and t["url"].startswith("https://")):
            bad.append("tracker.url must be an https:// URL")
        if not nonempty(t.get("project")):
            bad.append("tracker.project must be a non-empty string")
        if "token_file" in t and not nonempty(t["token_file"]):
            bad.append("tracker.token_file must be a non-empty string")
    owners = raw.get("owners")
    if not (isinstance(owners, list) and owners and all(is_int(o) for o in owners)):
        bad.append("owners must be a non-empty list of numeric user ids")
    labels = {**DEFAULT_LABELS}
    given = raw.get("labels", {})
    if not isinstance(given, dict):
        bad.append("labels must be an object")
        given = {}
    for k, v in given.items():
        if k not in DEFAULT_LABELS:
            bad.append(f"labels.{k} is not a known key")
        elif k == "priorities" and not (isinstance(v, list) and v and all(nonempty(p) for p in v)):
            bad.append("labels.priorities must be a non-empty list of names")
        elif k != "priorities" and not nonempty(v):
            bad.append(f"labels.{k} must be a non-empty string")
        else:
            labels[k] = v
    cap = raw.get("cap", 2)
    if not is_int(cap) or cap < 0:
        bad.append("cap must be an integer, 0 or more")
    repos = raw.get("repos", {})
    if not isinstance(repos, dict):
        bad.append("repos must be an object")
        repos = {}
    for name, r in repos.items():
        if not isinstance(r, dict):
            bad.append(f"repos.{name} must be an object")
        else:
            bad += [f"repos.{name}.{k} is not a known key" for k in r]
    if bad:
        raise ConfigError("; ".join(bad))
    tracker = {"token_file": "~/.config/product-pipeline/gitlab-token", **t}
    return {"product": raw["product"], "tracker": tracker, "owners": owners, "labels": labels, "cap": cap,
            "repos": repos}


def load_config(path):
    try:
        with open(path) as f:
            raw = json.load(f)
    except FileNotFoundError:
        die(f"config not found: {path}")
    except (OSError, ValueError) as e:
        die(f"config is not valid JSON: {path}: {e}")
    try:
        return validate_config(raw)
    except ConfigError as e:
        die(f"bad config {path}: {e}")


def read_token(path):
    """The token: one line of printable ASCII. A bad token is refused without echoing any of it."""
    path = os.path.expanduser(path)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            token = f.read().strip()
    except OSError:
        die(f"token file not found or unreadable: {path}")
    if not token:
        die(f"token file is empty: {path}")
    if not re.fullmatch(r"[\x21-\x7e]+", token):
        die(f"token file must hold one line of printable ASCII: {path}")
    return token


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so the token header never follows one to another host."""

    def redirect_request(self, *a, **kw):
        return None


class Client:
    """GitLab REST v4 reader. get() is the only request site and it hard-codes GET."""

    def __init__(self, base, token, opener=None):
        self.base, self.token = base.rstrip("/") + "/api/v4/", token
        self.open = opener or urllib.request.build_opener(NoRedirect).open

    def get(self, path, params=None):
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": self.token, "Accept": "application/json"}, method="GET")
        try:
            with self.open(req, timeout=30) as r:
                return json.loads(r.read().decode()), r.headers.get("X-Next-Page") or ""
        except urllib.error.HTTPError as e:
            raise ApiError(f"GET {path}: HTTP {e.code}", e.code) from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            # Only the type name: an exception's text can carry the header value.
            raise ApiError(f"GET {path}: {type(e).__name__}") from None

    def get_all(self, path, params=None):
        out, page = [], "1"
        for _ in range(MAX_PAGES):
            data, nxt = self.get(path, {**(params or {}), "per_page": 100, "page": page})
            if not isinstance(data, list):
                raise ApiError(f"GET {path}: expected a list")
            out += data
            if not nxt:
                return out
            if not re.fullmatch(r"[0-9]+", nxt):
                raise ApiError(f"GET {path}: bad next page header")
            page = nxt
        raise ApiError(f"GET {path}: more than {MAX_PAGES} pages")


class Gitlab:
    def __init__(self, client, project):
        self.c, self.pid, self.down = client, "projects/" + urllib.parse.quote(project, safe=""), False

    def issues(self):
        return self.c.get_all(f"{self.pid}/issues", {"state": "all"})

    def label_events(self, iid):
        """None when unavailable. A 404 is that ticket's; any other failure stops all further requests."""
        if self.down:
            return None
        try:
            return self.c.get_all(f"{self.pid}/issues/{iid}/resource_label_events")
        except ApiError as e:
            self.down = e.status != 404
            return None


class Fixtures:
    """Tracker and ledger from files."""

    def __init__(self, root):
        self.root = root

    def load(self, rel, default):
        p = os.path.join(self.root, rel)
        if not os.path.exists(p):
            return default
        try:
            with open(p) as f:
                return json.load(f)
        except ValueError as e:
            die(f"fixture {rel} is not valid JSON: {e}")

    def issues(self):
        got = self.load("issues.json", None)
        if not isinstance(got, list):
            die("fixtures need issues.json (a list of issues)")
        return got

    def label_events(self, iid):
        return self.load(f"label_events/{iid}.json", None)

    def runs(self):
        return self.load("runs.json", None)


def sh(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(str(e)) from None
    if r.returncode:
        lines = (r.stderr.strip() or r.stdout.strip()).splitlines() or [""]
        raise RuntimeError(f"exit {r.returncode}: {lines[-1][-300:]}")  # the end of a traceback says why
    return r.stdout


def load_runs(run, ledger=LEDGER, limit=LIMIT):
    """The ledger's runs via the injected runner (run-ledger's `list --json`)."""
    try:
        out = run([sys.executable, ledger, "list", "--json", "--limit", str(limit)])
    except RuntimeError as e:
        die(f"ledger unavailable: {e}")
    try:
        runs = json.loads(out)
    except ValueError:
        die("ledger output is not JSON")
    if not isinstance(runs, list):
        die("ledger output is not a list")
    if len(runs) >= limit:
        die("ledger list hit the limit; raise --limit")
    return [r for r in runs if isinstance(r, dict)]


def meta(run):
    m = run.get("metadata")
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except ValueError:
            m = {}
    return m if isinstance(m, dict) else {}


def clean(text):
    """A tracker or ledger string made safe to print: control, format and separator characters dropped, cut at 200."""
    s = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn") else c
                for c in ("" if text is None else str(text)))
    return " ".join(s.split())[:200]


def ticket_iid(run, project):
    t = meta(run).get("ticket")
    if not isinstance(t, dict) or t.get("project") not in (None, "", project):
        return None
    iid = t.get("iid")
    if is_int(iid):
        return iid
    return int(iid) if isinstance(iid, str) and re.fullmatch(r"[0-9]{1,9}", iid) else None


def labels_of(i):
    return [x for x in i.get("labels") or [] if isinstance(x, str)] if isinstance(i.get("labels"), list) else []


def milestone_of(i):
    return i["milestone"] if isinstance(i.get("milestone"), dict) else {}


def due_of(i):
    d = milestone_of(i).get("due_date")
    return d if isinstance(d, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d) else NO_DATE


def describe(desc, project):
    """What the description's own lines say: the exact `Depends on` and `Repo:` forms, and any other directive-like line."""
    out = {"deps": [], "foreign": 0, "bad_dep": False, "repo": None, "bad_repo": False}
    for line in (desc if isinstance(desc, str) else "").splitlines():
        m = DIRECTIVE.match(line[:2000])
        if not m:
            continue
        if line.startswith("Depends on "):
            refs = DEP_REF.findall(line[len("Depends on "):])
            out["bad_dep"] |= not refs
            for prefix, n in refs:
                if prefix in ("", project):
                    out["deps"].append(int(n))
                else:
                    out["foreign"] += 1
        elif line.startswith("Repo: ") and line[6:].split():
            out["repo"] = out["repo"] or line[6:].split()[0]
        elif m.group(1).lower().startswith("repo"):
            out["bad_repo"] = True
        else:
            out["bad_dep"] = True
    return out


def kind_set_by_owner(events, kind, owners):
    adds = [e for e in events if isinstance(e, dict) and e.get("action") == "add"
            and (e.get("label") or {}).get("name") == kind]
    if not adds:
        return False
    last = max(adds, key=lambda e: (str(e.get("created_at") or ""), e.get("id") or 0))
    return (last.get("user") or {}).get("id") in owners


def blockers(iid, kind, ctx):
    """Runs linked to the ticket that stop it, all but a completed run that stopped after scope for a do ticket."""
    return [r for r in ctx.by_iid.get(iid, [])
            if not (r.get("status") == "completed" and meta(r).get("stop_after") == "scope" and kind == "do")]


def cycle_with(iid, ctx):
    """A direct dependency of the ticket that leads back to it through open tickets, else None."""
    for n in dict.fromkeys(ctx.desc[iid]["deps"]):
        if n == iid or ctx.states.get(n) != "opened":
            continue
        todo, seen = [n], {n}
        while todo:
            for m in ctx.desc[todo.pop()]["deps"]:
                if m == iid:
                    return n
                if m not in seen and ctx.states.get(m) == "opened":
                    seen.add(m)
                    todo.append(m)
    return None


def reasons(i, ctx):
    """Readiness only: every reason the issue cannot be dispatched, [] when it can."""
    if i.get("state") != "opened":
        return ["closed"]
    iid, lab, labels = i["iid"], ctx.cfg["labels"], labels_of(i)
    found = [k for k in KINDS if k in labels]
    d, why = ctx.desc[iid], []
    if not found:
        why.append("no kind label: needs triage")
    elif len(found) > 1:
        why.append("conflicting kind labels")
    elif found[0] == "feel":
        why.append("feel: needs the owner")
    elif found[0] == "do" and not milestone_of(i).get("title"):
        why.append("do: no milestone")
    for n in dict.fromkeys(d["deps"]):
        if n == iid:
            why.append("depends on itself")
        elif n not in ctx.states:
            why.append(f"depends on #{n}: not found")
        elif ctx.states[n] != "closed":
            why.append(f"depends on #{n}: open")
    if cycle := cycle_with(iid, ctx):
        why.append(f"depends on a cycle with #{cycle}")
    if d["foreign"]:
        why.append("depends on a ticket in another project: not checked")
    if d["bad_dep"]:
        why.append("unparsed Depends on line")
    for name in ("needs_owner", "hold"):
        if lab[name] in labels:
            why.append(f"labelled {lab[name]}")
    why += [f"run {clean(r.get('run_id'))} {clean(r.get('status'))}"
            for r in blockers(iid, found[0] if len(found) == 1 else None, ctx)]
    if d["bad_repo"]:
        why.append("unparsed Repo line")
    elif d["repo"] is not None and d["repo"] not in ctx.cfg["repos"]:
        why.append("unknown repo")
    if not why:  # a single think or do ticket: the one reason that costs a request, so ask last
        events = ctx.src.label_events(iid)
        if not isinstance(events, list):
            why.append("label events unavailable")
        elif not kind_set_by_owner(events, found[0], ctx.owners):
            why.append("kind label not set by an owner")
    return why


def plan(cfg, product_dir, src, runs, now):
    project, prios = cfg["tracker"]["project"], cfg["labels"]["priorities"]
    seen = {}  # offset paging can repeat an issue
    for i in src.issues():
        if isinstance(i, dict) and is_int(i.get("iid")):
            seen.setdefault(i["iid"], i)
    runs = [r for r in runs if isinstance(r, dict)]
    by_iid = {}
    for r in runs:
        n = ticket_iid(r, project)
        if n is not None:
            by_iid.setdefault(n, []).append(r)
    ctx = types.SimpleNamespace(cfg=cfg, owners=set(cfg["owners"]), project=project, src=src, by_iid=by_iid,
                                states={n: i.get("state") for n, i in seen.items()},
                                desc={n: describe(i.get("description"), project) for n, i in seen.items()})
    tickets, needs_triage, order = [], [], {}
    for iid in sorted(seen):
        i = seen[iid]
        labels = labels_of(i)
        found = [k for k in KINDS if k in labels]
        kind = found[0] if len(found) == 1 else None
        prio = next((p for p in prios if p in labels), prios[-1])
        mile = clean(milestone_of(i).get("title")) or None
        d = ctx.desc[iid]
        mine = sorted(by_iid.get(iid, []), key=lambda r: str(r.get("updated_at") or r.get("created_at") or ""))
        shown = (blockers(iid, kind, ctx) or mine or [None])[-1]
        why = reasons(i, ctx)
        if i.get("state") == "opened" and not found:
            needs_triage.append(iid)
        tickets.append({
            "iid": iid, "title": clean(i.get("title")), "state": "opened" if i.get("state") == "opened" else "closed",
            "kind": kind, "priority": prio, "milestone": mile, "depends_on": list(dict.fromkeys(d["deps"])),
            "repo": cfg["product"] if d["repo"] is None else d["repo"] if d["repo"] in cfg["repos"] else None,
            "run": None if shown is None else {"run_id": clean(shown.get("run_id")), "status": clean(shown.get("status")),
                                               "stop_after": clean(meta(shown).get("stop_after")) or None},
            "ready": not why, "reasons": why})
        order[iid] = (prios.index(prio), due_of(i), mile or "", iid)
    running = sum(1 for r in runs if meta(r).get("product") == cfg["product"] and r.get("status") == "running")
    free = max(cfg["cap"] - running, 0)
    here = os.path.realpath(product_dir)

    def in_product(r):
        try:
            return os.path.realpath(meta(r)["repo"]) == here
        except ValueError:  # an embedded null byte: not a path
            return False

    unlinked = [{"run_id": clean(r.get("run_id")), "title": clean(meta(r).get("title")), "status": r.get("status"),
                 "stage": clean(meta(r).get("stage")) or None, "has_questions": bool(meta(r).get("questions"))}
                for r in runs if r.get("status") in ("running", "paused") and not meta(r).get("ticket")
                and isinstance(meta(r).get("repo"), str) and meta(r)["repo"]
                and in_product(r)]
    return {"product": cfg["product"], "as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "tickets": tickets,
            "dispatch_order": sorted((t["iid"] for t in tickets if t["ready"]), key=order.get)[:free],
            "slots": {"cap": cfg["cap"], "running": running, "free": free, "liveness": "not checked"},
            "needs_triage": needs_triage, "unlinked_runs": unlinked}


def selftest():
    """Smoke test: config, a ready and a blocked ticket, GET only, token redaction. Details are in tests/."""
    raw = {"product": "acme", "tracker": {"url": "https://gitlab.example.com", "project": "g/p"}, "owners": [7]}
    cfg = validate_config(raw)
    assert cfg["cap"] == 2 and cfg["labels"]["hold"] == "hold" and cfg["repos"] == {}
    for bad in ({"product": 1}, {"owners": []}, {"cap": True}, {"typo": 1}, {"repos": {"web": {"x": 1}}}):
        try:
            validate_config({**raw, **bad})
        except ConfigError:
            continue
        raise AssertionError(f"accepted {bad}")
    token, reqs = "glpat-SECRET-0123", []
    issues = [{"iid": 1, "title": "a", "state": "opened", "labels": ["do", "p1"], "description": "",
               "milestone": {"title": "m"}},
              {"iid": 2, "title": "b", "state": "opened", "labels": ["do"], "description": "Depends on #3",
               "milestone": {"title": "m"}},
              {"iid": 3, "title": "c", "state": "opened", "labels": [], "description": "", "milestone": None}]

    def reply(body):
        r = io.BytesIO(json.dumps(body).encode())  # readable and a context manager, as urlopen's reply is
        r.headers = {}
        return r

    def opener(req, timeout=None):
        reqs.append(req)
        if req.full_url.endswith("resource_label_events?per_page=100&page=1"):
            return reply([{"id": 1, "action": "add", "created_at": "t", "user": {"id": 7}, "label": {"name": "do"}}])
        return reply(issues)

    out = plan(cfg, "/p/prod", Gitlab(Client("https://gitlab.example.com", token, opener), "g/p"), [],
               datetime.datetime(2026, 1, 2, tzinfo=datetime.timezone.utc))
    ready = {t["iid"]: t["ready"] for t in out["tickets"]}
    assert ready == {1: True, 2: False, 3: False} and out["dispatch_order"] == [1] and out["needs_triage"] == [3], out
    assert reqs and all(r.get_method() == "GET" and r.data is None for r in reqs)
    assert {n for n in dir(Client) if not n.startswith("_")} == {"get", "get_all"}

    def boom(req, timeout=None):
        raise ValueError(f"Invalid header value {token!r}")

    try:
        Client("https://gitlab.example.com", token, boom).get("projects/1/issues")
    except ApiError as e:
        assert "SECRET" not in str(e) and "glpat" not in str(e), str(e)
    else:
        raise AssertionError("no error")
    print("selftest ok")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--config", required=True)
    p.add_argument("--fixtures")
    p.add_argument("--ledger", default=LEDGER)
    p.add_argument("--limit", type=int, default=LIMIT)
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.cmd == "plan" and a.limit < 1:
        ap.error("--limit must be a positive integer")
    if a.cmd == "selftest":
        return selftest()
    cfg = load_config(a.config)
    product_dir = os.path.dirname(os.path.realpath(a.config))
    try:
        if a.fixtures:
            src = Fixtures(a.fixtures)
            runs = src.runs()  # None when runs.json is absent
        else:
            token = read_token(cfg["tracker"]["token_file"])
            src = Gitlab(Client(cfg["tracker"]["url"], token), cfg["tracker"]["project"])
            runs = None
        if runs is None:
            runs = load_runs(sh, os.path.normpath(a.ledger), a.limit)
        out = plan(cfg, product_dir, src, runs, datetime.datetime.now(datetime.timezone.utc))
    except ApiError as e:
        die(str(e))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
