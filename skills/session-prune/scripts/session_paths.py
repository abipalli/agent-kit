#!/usr/bin/env python3
"""List every filesystem path a Claude Code or pi session touched, with its current state.

usage: session_paths.py [<session-id | transcript.jsonl>] [--scratchpad <dir>] [--json]
                                              default: $PI_SESSION_FILE inside pi, else $CLAUDE_CODE_SESSION_ID;
                                              required when pi and Claude Code are nested
       session_paths.py --skills [--json]     where each installed skill is defined
       session_paths.py --selftest
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

HOME = str(Path.home())
PATH_RE = re.compile(r"""(?:~|\$HOME|/Users/[^/\s'"`]+|/home/[^/\s'"`]+|/private/tmp|/tmp|/opt|/var/folders|/etc)(?:/[^\s'"`;|&)<>,]*)?""")
WRITE_CMDS = re.compile(r"""(?<![\w./~-])(?:(?:~|\$HOME|\.{1,2})?(?:/[\w.-]+)*/s?bin/)?
    (?:mkdir|cp|mv|ln|tee|touch|install|git(?:\s+-[Cc]\s+\S+|\s+--\S+)*\s+(?:clone|worktree\s+add|bundle\s+create))(?![\w./-])""", re.X)
QUOTED = re.compile(r"'[^'\n]*'|\"(?:\\.|[^\"\\\n])*\"")


def find_transcript(arg):
    if not arg and os.environ.get("PI_CODING_AGENT"):
        if os.environ.get("CLAUDE_CODE_SESSION_ID"):  # one runs inside the other; the env can't say which
            sys.exit("both pi and Claude Code are in the environment: pass the session id or transcript path")
        arg = os.environ.get("PI_SESSION_FILE") or sys.exit(
            "inside pi but $PI_SESSION_FILE is unset (an ephemeral session or a ! command): pass the transcript path")
    arg = arg or os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("PI_SESSION_FILE")
    if not arg:
        sys.exit("no session id: pass one, or run inside Claude Code ($CLAUDE_CODE_SESSION_ID) or pi ($PI_SESSION_FILE)")
    p = Path(arg).expanduser()
    if p.suffix == ".jsonl" and p.exists():
        return p
    # Claude Code: <project>/<id>.jsonl; pi: --<cwd>--/<timestamp>_<id>.jsonl
    pi_agent = Path(os.environ.get("PI_CODING_AGENT_DIR") or Path(HOME, ".pi/agent")).expanduser()
    pi_dirs = [pi_agent / "sessions"] + [Path(d).expanduser() for d in [os.environ.get("PI_CODING_AGENT_SESSION_DIR")] if d]
    hits = (list(Path(HOME, ".claude/projects").glob(f"*/{arg}.jsonl"))
            + [h for d in pi_dirs for h in d.glob(f"*_{arg}.jsonl")] + [h for d in pi_dirs for h in d.glob(f"*/*_{arg}.jsonl")])
    if not hits:
        sys.exit(f"no transcript for session {arg}")
    return hits[0]


def expand(path, env):
    path = re.sub(r"\$(\w+)|\$\{(\w+)\}", lambda m: env.get(m.group(1) or m.group(2), m.group(0)), path)
    path = path.replace("$HOME", HOME)
    return os.path.normpath(os.path.expanduser(path)).rstrip("/") or "/"


def paths_from_bash(cmd):
    """(path, written?) pairs from one shell command; resolves VAR=path set in the same command."""
    # Heredoc bodies are file content, not commands: drop them, keep the line that opens them.
    cmd = re.sub(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\2(?=\n|$)", lambda m: m.group(0).split("\n", 1)[0], cmd, flags=re.S)
    env, out = {}, []
    for m in re.finditer(r"\b([A-Za-z_]\w*)=([~/$][^\s;&|]*)", cmd):
        env[m.group(1)] = expand(m.group(2), env)
    written = set()
    for m in re.finditer(r">>?\s*([~/$][^\s;&|)]*)", cmd):          # redirections
        written.add(expand(m.group(1), env))
    masked = QUOTED.sub(lambda m: re.sub(r"[&|;]", "_", m.group(0)), cmd)
    for seg in re.split(r"&&|\|\||\|&|[|&;\n]", masked):
        if WRITE_CMDS.search(seg):
            toks = [t for t in re.findall(r"""[~/$][^\s'"`;|&)<>]*""", seg)]
            if toks:
                written.add(expand(toks[-1], env))                      # last path arg = destination
    for m in PATH_RE.finditer(cmd):
        p = expand(m.group(0), env)
        out.append((p, p in written))
    out += [(p, True) for p in written if p not in {q for q, _ in out}]
    return out


def collect(transcript):
    seen, cwd, since = {}, None, None
    for line in open(transcript):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") == "session":  # pi header
            cwd = entry.get("cwd")
            since = entry.get("timestamp") if entry.get("parentSession") else None
            continue
        if since and str(entry.get("timestamp", "")) < since:
            continue  # copied from the parent of a forked or cloned pi session
        msg = entry.get("message", {})
        content = msg.get("content") if isinstance(msg, dict) else None
        for b in content if isinstance(content, list) else []:
            # Claude Code: tool_use/input/file_path; pi: toolCall/arguments/path.
            if not isinstance(b, dict) or b.get("type") not in ("tool_use", "toolCall"):
                continue
            inp, name = b.get("input") or b.get("arguments") or {}, b.get("name", "")
            target = inp.get("file_path") or inp.get("path")
            pairs = []
            if name.lower() in ("write", "edit", "notebookedit", "multiedit") and target:
                target = os.path.expanduser(target.removeprefix("@"))  # pi drops a leading @, expands ~, then joins cwd
                if cwd and not os.path.isabs(target):
                    target = os.path.join(cwd, target)
                pairs = [(expand(target, {}), True)]
            elif name.lower() in ("bash", "monitor") and inp.get("command"):
                pairs = paths_from_bash(inp["command"])
            for p, w in pairs:
                e = seen.setdefault(p, {"path": p, "written": False, "tools": set()})
                e["written"] |= w
                e["tools"].add(name)
    return seen


def pi_header(transcript):
    """A pi transcript's first line, or {} for a Claude Code one."""
    try:
        head = json.loads(open(transcript).readline() or "{}")
    except (json.JSONDecodeError, OSError):
        return {}
    return head if isinstance(head, dict) and head.get("type") == "session" else {}


def session_id(transcript):
    """The pi header's id, else the file stem."""
    return pi_header(transcript).get("id") or Path(transcript).stem


def git_state(p):
    d = p if os.path.isdir(p) and not os.path.islink(p) else os.path.dirname(p)
    if not os.path.isdir(d):
        return None, None
    r = subprocess.run(["git", "-C", d, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode:
        return None, None
    root = r.stdout.strip()
    s = subprocess.run(["git", "-C", root, "status", "--porcelain", "--ignored", "--", p], capture_output=True, text=True).stdout
    if not s:
        return root, "clean"
    code = s[:2]
    return root, {"??": "untracked", "!!": "ignored"}.get(code, "modified")


def zone(p, scratch):
    if scratch and p.startswith(scratch):
        return "scratchpad"
    if p.startswith(("/tmp", "/private/tmp", "/var/folders")):
        return "tmp"
    for z in (".claude", ".pi", ".agents", ".config", ".ssh", ".orca", "Library", ".gitconfig", ".local"):
        if p == f"{HOME}/{z}" or p.startswith((f"{HOME}/{z}/", f"{HOME}/{z}.")):
            return "config"
    return "other"


def describe(entries, scratch):
    rows = []
    for e in entries.values():
        p = e["path"]
        # Already gone (deleted, or a parse artefact) means nothing left to prune.
        if p in (HOME, "/", "/tmp", "/private/tmp", "/dev/null") or not os.path.lexists(p):
            continue
        kind = "missing" if not os.path.lexists(p) else "symlink" if os.path.islink(p) else "dir" if os.path.isdir(p) else "file"
        root, gs = git_state(p) if kind != "missing" else (None, None)
        rows.append({"path": p, "kind": kind, "written": e["written"], "zone": zone(p, scratch),
                     "repo": root, "git": gs, "link_to": os.readlink(p) if kind == "symlink" else None,
                     "tools": sorted(e["tools"])})
    return sorted(rows, key=lambda r: (r["zone"], r["repo"] or "", r["path"]))


def overlay_roots():
    """Repos listed in ~/.agents/overlays (private context-specific trees): the employer tier."""
    roots = set()
    f = Path(HOME, ".agents/overlays")
    for line in f.read_text().splitlines() if f.exists() else []:
        line = line.split("context:", 1)[-1].strip()
        if not line or line.startswith("#"):
            continue
        r = subprocess.run(["git", "-C", os.path.expanduser(line), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if not r.returncode:
            roots.add(r.stdout.strip())
    return roots


def gh_visibility(remote):
    """PUBLIC / PRIVATE / INTERNAL for a GitHub remote, trying every signed-in gh account."""
    m = re.search(r"github[^:/]*[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?$", remote)
    if not m:
        return ""
    users = re.findall(r"account (\S+)", subprocess.run(["gh", "auth", "status"], capture_output=True, text=True).stdout
                       + subprocess.run(["gh", "auth", "status"], capture_output=True, text=True).stderr)
    for u in users or [""]:
        tok = subprocess.run(["gh", "auth", "token"] + (["-u", u] if u else []), capture_output=True, text=True).stdout.strip()
        v = subprocess.run(["gh", "api", f"repos/{m.group(1)}/{m.group(2)}", "-q", ".visibility"],
                           capture_output=True, text=True, env=dict(os.environ, GH_TOKEN=tok)).stdout.strip()
        if v:
            return v.upper()
    return ""


def tier(remote, root, overlays):
    if root in overlays:
        return "employer"
    if not remote:
        return "local-only"
    return "public" if gh_visibility(remote) == "PUBLIC" else "personal"


def skill_sources():
    rows, overlays, cache = [], overlay_roots(), {}
    base = Path(HOME, ".agents/skills")
    if not base.is_dir():
        sys.exit(f"no skills directory at {base} (missing or a dangling link)")
    for d in sorted(base.iterdir()):
        if not (d / "SKILL.md").exists():
            continue
        real = os.path.realpath(d)
        r = subprocess.run(["git", "-C", real, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        root = r.stdout.strip() if not r.returncode else None
        remote = subprocess.run(["git", "-C", root, "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip() if root else ""
        if root not in cache:
            cache[root] = tier(remote, root, overlays)
        t = cache[root]
        rel = os.path.relpath(real, root) if root else real
        if root and subprocess.run(["git", "-C", root, "ls-files", "--error-unmatch", "--", f"{rel}/SKILL.md"],
                                   capture_output=True).returncode:
            t = "untracked"  # sits in the repo's folder but git does not track it
        rows.append({"skill": d.name, "repo": root, "remote": remote, "tier": t, "path": rel})
    return rows


def session_free_env():
    return {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID" and not k.startswith("PI_")}


def selftest():
    cmd = 'S=/tmp/x/scratch; mkdir -p $S/a && cat > $S/a/f.md <<EOF\nhi\nEOF\ncp ~/src/y.txt /tmp/dest.txt; ls ~/Developer'
    got = dict(paths_from_bash(cmd))
    assert got["/tmp/x/scratch/a/f.md"] is True, got
    assert got["/tmp/dest.txt"] is True, got
    assert got[f"{HOME}/Developer"] is False, got
    assert got[f"{HOME}/src/y.txt"] is False, got
    body = "cat > /tmp/out.md <<'EOF'\nsee /tmp/not-a-path and ~/nope\nEOF\necho done"
    got = dict(paths_from_bash(body))
    assert "/tmp/out.md" in got and "/tmp/not-a-path" not in got, got
    got = dict(paths_from_bash("cat ~/.pi/agent/settings.json | grep -n install"))
    assert got[f"{HOME}/.pi/agent/settings.json"] is False, got
    got = dict(paths_from_bash("cat ~/x/install.sh ~/.pi/agent/settings.json"))
    assert not any(got.values()), got
    assert dict(paths_from_bash("echo x | tee /tmp/f"))["/tmp/f"] is True
    assert dict(paths_from_bash("sudo cp a /tmp/b"))["/tmp/b"] is True
    assert dict(paths_from_bash("for f in a; do (cp $f /tmp/c); done"))["/tmp/c"] is True
    for cmd in ("x=$(mkdir /tmp/w)", "x=`mkdir /tmp/w`", "\\cp a /tmp/w", "/bin/cp a /tmp/w",
                "/usr/local/bin/install -m644 a /tmp/w", "~/.local/bin/cp a /tmp/w", "$HOME/bin/mkdir /tmp/w",
                "./bin/install a /tmp/w", "git -C /r worktree add /tmp/w", "git --git-dir=/r/.git worktree add /tmp/w",
                "git worktree add -b b/$(date +%s) /tmp/w", "cd /x & mkdir /tmp/w", "make |& tee /tmp/w",
                "cp $(ls a) /tmp/w", 'cp "a & b" /tmp/w', "cp 'a|b' /tmp/w", 'git commit -m "x | y" && cp "p&q" /tmp/w',
                "# don't\ncp a /tmp/w && cat /tmp/r\n# it's", 'cp "a;b" /tmp/w', "../bin/cp a /tmp/w"):
        assert dict(paths_from_bash(cmd))["/tmp/w"] is True, cmd
    for cmd in ("~/x/install.sh /tmp/w", "ls ~/x/cp-tool /tmp/w", "ls --install /tmp/w", "cat ~/cp/a /tmp/w"):
        assert dict(paths_from_bash(cmd))["/tmp/w"] is False, cmd
    for a in (["--scratchpad"], ["--scratchpad", "--json"]):
        r = subprocess.run([sys.executable, __file__, "x", *a], capture_output=True, text=True)
        assert "--scratchpad needs a directory" in r.stderr, a
    with tempfile.TemporaryDirectory() as d:
        Path(d, "t.jsonl").touch()
        r = subprocess.run([sys.executable, __file__, "t.jsonl", "--scratchpad", "s", "--json"], capture_output=True, text=True, cwd=d)
        assert json.loads(r.stdout)["scratchpad"] == os.path.join(os.path.realpath(d), "s"), r.stdout
    with tempfile.TemporaryDirectory() as d:
        t = Path(d, "2026-01-01T00-00-00-000Z_abc.jsonl")
        blocks = [{"type": "toolCall", "name": "write", "arguments": {"path": f"{d}/w.md", "content": "x"}},
                  {"type": "toolCall", "name": "edit", "arguments": {"path": f"{d}/e.md", "edits": []}},
                  {"type": "toolCall", "name": "read", "arguments": {"path": f"{d}/r.md"}},
                  {"type": "toolCall", "name": "bash", "arguments": {"command": f"cp a {d}/b.txt"}}]
        t.write_text(json.dumps({"type": "session", "version": 3, "id": "abc"}) + "\n"
                     + json.dumps({"type": "message", "message": {"role": "assistant", "content": blocks}}) + "\n"
                     + json.dumps({"type": "message", "message": {"role": "toolResult", "content": ["x"]}}) + "\n")
        got = {p: e["written"] for p, e in collect(t).items()}
        assert got == {f"{d}/w.md": True, f"{d}/e.md": True, f"{d}/b.txt": True}, got  # read isn't tracked
        assert session_id(t) == "abc"
        call = lambda path, ts: json.dumps({"type": "message", "timestamp": ts, "message": {"role": "assistant", "content": [
            {"type": "toolCall", "name": "write", "arguments": {"path": path}}]}}) + "\n"
        t.write_text(json.dumps({"type": "session", "id": "abc", "cwd": d, "timestamp": "2026-02-01T00:00:00.000Z",
                                 "parentSession": "/x.jsonl"}) + "\n"
                     + call("old.md", "2026-01-01T00:00:00.000Z") + call("rel/n.md", "2026-02-01T00:00:01.000Z")
                     + call("@at.md", "2026-02-01T00:00:02.000Z"))
        assert set(collect(t)) == {f"{d}/rel/n.md", f"{d}/at.md"}, collect(t)  # parent's entry skipped
        r = subprocess.run([sys.executable, __file__, str(t)], capture_output=True, text=True)
        assert "forked from /x.jsonl" in r.stdout, r.stdout
        sessions = Path(d, "home/.pi/agent/sessions/--x--")
        sessions.mkdir(parents=True)
        Path(sessions, "2026-01-01T00-00-00-000Z_xyz.jsonl").touch()
        Path(d, "agent/sessions/--y--").mkdir(parents=True)
        Path(d, "agent/sessions/--y--/2026-01-01T00-00-00-000Z_qrs.jsonl").touch()
        clean = session_free_env()
        for sid, extra in (("xyz", {}), ("qrs", {"PI_CODING_AGENT_DIR": f"{d}/agent"})):
            r = subprocess.run([sys.executable, __file__, sid, "--json"], capture_output=True, text=True,
                               env={**clean, "HOME": f"{d}/home", **extra})
            assert json.loads(r.stdout)["transcript"].endswith(f"_{sid}.jsonl"), (sid, r.stdout, r.stderr)
        cc, pi = Path(d, "cc.jsonl"), Path(d, "pi.jsonl")
        cc.touch(); pi.touch()
        both = {**clean, "CLAUDE_CODE_SESSION_ID": str(cc), "PI_SESSION_FILE": str(pi)}
        r = subprocess.run([sys.executable, __file__, "--json"], capture_output=True, text=True, env=both)
        assert json.loads(r.stdout)["transcript"] == str(cc), r.stdout  # outside pi, Claude Code wins
        in_pi = {**clean, "PI_CODING_AGENT": "true"}
        r = subprocess.run([sys.executable, __file__, "--json"], capture_output=True, text=True,
                           env={**in_pi, "PI_SESSION_FILE": str(pi)})
        assert json.loads(r.stdout)["transcript"] == str(pi), r.stdout
        for extra, msg in (({}, "PI_SESSION_FILE is unset"), ({"CLAUDE_CODE_SESSION_ID": str(cc)}, "both pi and Claude Code")):
            r = subprocess.run([sys.executable, __file__], capture_output=True, text=True, env={**in_pi, **extra})
            assert msg in r.stderr, r.stderr
    env = session_free_env()
    r = subprocess.run([sys.executable, __file__], capture_output=True, text=True, env=env)
    assert "no session id" in r.stderr, r.stderr
    r = subprocess.run([sys.executable, __file__, "--help"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "usage: session_paths.py" in r.stdout, r.stdout
    r = subprocess.run([sys.executable, __file__, "--bogus"], capture_output=True, text=True, env=env)
    assert r.returncode != 0 and "usage: session_paths.py" in r.stderr, r.stderr
    with tempfile.TemporaryDirectory() as d:
        t = os.path.join(d, "t.jsonl")
        Path(t).touch()
        r = subprocess.run([sys.executable, __file__, "--json"], capture_output=True, text=True, env={**env, "CLAUDE_CODE_SESSION_ID": t})
        assert json.loads(r.stdout)["transcript"] == t, r.stdout
        r = subprocess.run([sys.executable, __file__, "--json"], capture_output=True, text=True, env={**env, "PI_SESSION_FILE": t})
        assert json.loads(r.stdout)["transcript"] == t, r.stdout
    assert zone(f"{HOME}/.pi/agent/settings.json", None) == "config"
    assert zone(f"{HOME}/.pixel/x", None) == "other"
    assert zone(f"{HOME}/.claude.json", None) == "config"
    assert zone("/tmp/x/scratch/a", "/tmp/x/scratch") == "scratchpad"
    assert tier("x", "/r", {"/r"}) == "employer"
    assert tier("git@host:team/x.git", "/s", set()) == "personal"
    assert tier("", "/s", set()) == "local-only"
    print("selftest ok")


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):
        print(__doc__); sys.exit()
    if bad := [a for a in sys.argv[1:] if a.startswith("--") and a not in ("--json", "--scratchpad", "--skills", "--selftest")]:
        sys.exit(f"unknown flag {bad[0]}\n\n{__doc__}")
    if "--selftest" in sys.argv:
        selftest(); sys.exit()
    if "--skills" in sys.argv:
        rows = skill_sources()
        if "--json" in sys.argv:
            print(json.dumps(rows, indent=1)); sys.exit()
        for r in rows:
            print(f"  {r['skill']:22} {r['tier']:10} {r['remote'] or r['repo'] or '-'}  ({r['path']})")
        sys.exit()
    args, scratch = sys.argv[1:], None
    if "--scratchpad" in args:
        i = args.index("--scratchpad")
        if i + 1 == len(args) or args[i + 1].startswith("--"):
            sys.exit("--scratchpad needs a directory")
        scratch = os.path.abspath(os.path.expanduser(args[i + 1]))
        del args[i:i + 2]
    t = find_transcript(next((a for a in args if not a.startswith("--")), None))
    sid = session_id(t)
    scratch = scratch or next((str(p) for r in ("/private/tmp", "/tmp") for p in Path(r).glob(f"claude-*/*/{sid}/scratchpad")), None)
    rows, parent = describe(collect(t), scratch), pi_header(t).get("parentSession")
    if "--json" in sys.argv:
        print(json.dumps({"session": sid, "transcript": str(t), "scratchpad": scratch, "forked_from": parent,
                          "paths": rows}, indent=1)); sys.exit()
    print(f"session {sid}\ntranscript {t}\nscratchpad {scratch or 'unknown (pass --scratchpad)'}")
    if parent:
        print(f"forked from {parent}: only paths touched after the fork are listed")
    print()
    cur = None
    for r in rows:
        if r["zone"] != cur:
            cur = r["zone"]; print(f"## {cur}")
        flag = "W" if r["written"] else "r"
        extra = f" -> {r['link_to']}" if r["link_to"] else ""
        g = f" [{r['git']} in {r['repo']}]" if r["repo"] else ""
        print(f"  {flag} {r['kind']:7} {r['path']}{extra}{g}")
