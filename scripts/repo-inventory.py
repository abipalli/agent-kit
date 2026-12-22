#!/usr/bin/env python3
"""Deterministic repo inventory for scoping. Facts come from git, never from a model.

  repo-inventory.py inventory [--root ~/Developer] [--depth 3]       > inventory.json
  repo-inventory.py check inventory.json proposals.json [decisions.json]   # exit 1 on any problem
  repo-inventory.py scope inventory.json proposals.json [decisions.json]   > scope.json (runs check first)

decisions.json holds the owner's calls, {"<repo>": {"action": "...", "note": "..."}};
a proposal must match every decision exactly.

proposals.json is the only part a model writes:
  {"actions": {"<repo>": {"action": "...", "reason": "..."}},
   "tasks": [{"task_id", "goal", "repo", "files", "success_check", "irreversible"}],
   "summary": "...", "reasoning": "...", "risk": "low|medium|high", "sensitive_areas": [...]}

Tier rules:
  no remote                                    -> staging
  host in self_hosted                          -> prod-selfhosted
  github.com under an owned org/user           -> prod-public
  anything else (other people's repos, hf.co)  -> external
  overrides win over all of the above.
self_hosted, owned and overrides are personal, so they live outside this public repo in
$REPO_INVENTORY_CONFIG (default ~/.config/repo-inventory.json):
  {"self_hosted": ["git.example.com"], "owned": ["my-github-user"],
   "overrides": {"<repo>": "<tier>"}}
Prints no file contents and no env values.
"""
import json
import os
import re
import subprocess
import sys

CONFIG = os.path.expanduser(os.environ.get("REPO_INVENTORY_CONFIG", "~/.config/repo-inventory.json"))
_cfg = json.load(open(CONFIG)) if os.path.exists(CONFIG) else {}
SELF_HOSTED = {h.lower() for h in _cfg.get("self_hosted", [])}
OWNED = {o.lower() for o in _cfg.get("owned", [])}
OVERRIDES = dict(_cfg.get("overrides", {}))
ACTIONS = {"keep", "promote", "archive", "prune", "merge-into-agent-kit", "merge-into-profiles"}
IRREVERSIBLE = {"archive", "prune", "merge-into-agent-kit", "merge-into-profiles"}


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def host_and_owner(url):
    """Return (host, owner) for scp-style, ssh:// and https:// remotes."""
    m = re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?([^:/]+)[:/](?:\d+/)?/?([^/]+)/", url)
    if not m:
        return "", ""
    host = m.group(1).lower()
    if host.startswith("github-"):  # ssh host aliases such as github-mambattu
        host = "github.com"
    return host, m.group(2).lower()


def tier(rel, url):
    if rel in OVERRIDES:
        return OVERRIDES[rel], "override"
    if not url:
        return "staging", "no remote"
    host, owner = host_and_owner(url)
    if host in SELF_HOSTED:
        return "prod-selfhosted", f"host {host}"
    if host == "github.com" and owner in OWNED:
        return "prod-public", f"github owner {owner}"
    return "external", f"{host or 'unknown host'} owner {owner or '?'}"


def inventory(root, depth):
    root = os.path.expanduser(root)
    repos = []
    for dirpath, dirnames, _ in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        level = 0 if rel == "." else rel.count(os.sep) + 1
        if ".git" in dirnames and rel != ".":
            url = git(dirpath, "remote", "get-url", "origin")
            t, why = tier(rel, url)
            dirty = git(dirpath, "status", "--porcelain")
            repos.append({
                "repo": rel,
                "remote": url or None,
                "branch": git(dirpath, "branch", "--show-current") or "(detached)",
                "dirty": len(dirty.splitlines()) if dirty else 0,
                "unpushed": git(dirpath, "rev-list", "--count", "@{u}..HEAD") or None,
                "tier": t,
                "tier_rule": why,
            })
        dirnames[:] = [d for d in dirnames if d != ".git" and not d.startswith(".")] if level < depth else []
    return sorted(repos, key=lambda r: r["repo"].lower())


def check(inv, prop, decisions=None):
    problems = []
    for name, d in (decisions or {}).items():
        got = prop.get("actions", {}).get(name, {}).get("action")
        if got != d["action"]:
            problems.append(f"{name}: owner decided {d['action']!r}, proposal says {got!r}")
    names = {r["repo"] for r in inv}
    actions = prop.get("actions", {})
    for name in sorted(names - set(actions)):
        problems.append(f"no action for {name}")
    for name, a in actions.items():
        if name not in names:
            problems.append(f"action for unknown repo {name}")
            continue
        if set(a) - {"action", "reason"}:
            problems.append(f"{name}: proposals may only set action and reason, not {sorted(set(a) - {'action', 'reason'})}")
        if a.get("action") not in ACTIONS:
            problems.append(f"{name}: action {a.get('action')!r} not in {sorted(ACTIONS)}")
        if not a.get("reason"):
            problems.append(f"{name}: missing reason")
    for t in prop.get("tasks", []):
        if t.get("repo") not in names:
            problems.append(f"task {t.get('task_id')}: unknown repo {t.get('repo')!r}")
        act = actions.get(t.get("repo"), {}).get("action")
        if act in IRREVERSIBLE and t.get("irreversible") is not True:
            problems.append(f"task {t.get('task_id')}: {act} must be irreversible: true")
    for name, a in actions.items():
        if a.get("action") in IRREVERSIBLE and not any(t.get("repo") == name for t in prop.get("tasks", [])):
            problems.append(f"{name}: {a['action']} has no task")
    return problems


def scope(inv, prop, decisions=None):
    actions = prop["actions"]
    decisions = decisions or {}
    merged = [{**r, **actions[r["repo"]], **({"owner_decision": decisions[r["repo"]]["note"]} if r["repo"] in decisions else {})} for r in inv]
    tiers = {}
    for r in inv:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    return {"scope": {
        "status": "ok", "verdict": "proceed",
        "summary": prop.get("summary", ""), "reasoning": prop.get("reasoning", ""),
        "risk": prop.get("risk", "medium"), "sensitive_areas": prop.get("sensitive_areas", []),
        "spikes": [], "tier_counts": tiers, "inventory": merged, "tasks": prop.get("tasks", []),
        "facts_source": "scripts/repo-inventory.py (git), actions from the model",
        "next": "build",
    }}


def main(argv):
    if len(argv) < 2 or argv[1] not in ("inventory", "check", "scope"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if not _cfg:
        print(f"warning: no config at {CONFIG}; every remote will be external", file=sys.stderr)
    if argv[1] == "inventory":
        root = argv[argv.index("--root") + 1] if "--root" in argv else "~/Developer"
        depth = int(argv[argv.index("--depth") + 1]) if "--depth" in argv else 3
        json.dump(inventory(root, depth), sys.stdout, indent=1)
        print()
        return 0
    inv, prop = (json.load(open(p)) for p in argv[2:4])
    decisions = json.load(open(argv[4])) if len(argv) > 4 else None
    problems = check(inv, prop, decisions)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if argv[1] == "check":
        print(f"ok: {len(inv)} repos, {len(prop.get('tasks', []))} tasks")
    else:
        json.dump(scope(inv, prop, decisions), sys.stdout, indent=1)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
