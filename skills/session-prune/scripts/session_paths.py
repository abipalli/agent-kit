#!/usr/bin/env python3
"""List every filesystem path a Claude Code session touched, with its current state.

usage: session_paths.py [<session-id | transcript.jsonl>] [--scratchpad <dir>] [--json]
                                              id defaults to $CLAUDE_CODE_SESSION_ID
       session_paths.py --skills [--json]     where each installed skill is defined
       session_paths.py --selftest
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

HOME = str(Path.home())
PATH_RE = re.compile(r"""(?:~|\$HOME|/Users/[^/\s'"`]+|/home/[^/\s'"`]+|/private/tmp|/tmp|/opt|/var/folders|/etc)(?:/[^\s'"`;|&)<>,]*)?""")
WRITE_CMDS = re.compile(r"""
    (?: (?<![\w./~-])                                   # a bare name
      | (?<![^\s'"`;&|()<>]) [^\s'"`;&|()<>]*/ )       # or a whole token ending in /name
    (?: mkdir|cp|mv|ln|tee|touch|install
      | git (?:\s+-[Cc]\s+(?:"[^"]*"|'[^']*'|\S+) | \s+--\S+(?:\s+(?:"[^"]*"|'[^']*'|[^\s-]\S*))?)*
            \s+ (?:clone|worktree\s+add|bundle\s+create) )
    (?![\w./-])""", re.X)
QUOTED_RE = re.compile(r"""\\. | '[^']*' | "(?:\\.|[^"\\])*" """, re.X)  # spans whose & | ; are not separators
REDIRECT_RE = re.compile(r"""(?:(?<!\S)\d+)?(?:(&>>?|>[>|&]?)|<{1,3})\s*("[^"]*"|'[^']*'|[^\s'"`;&|()<>]*)""")  # group 1: output, 2: target
COMMENT_RE = re.compile(r"(?<![^\s;&|(])\#[^\n]* | " + QUOTED_RE.pattern, re.X)  # quotes and escapes matched so a # in them is skipped
SHELL_C = re.compile(r"(?<![\w.-])(?:ba|da|k|z)?sh\s+(?:-[\w-]+\s+)*-\w*c\s+")


def mask(cmd):
    """cmd with & | ; ( ) ` and newlines blanked inside quotes and escapes, and | inside $(...) or backticks; same length.
    A shell -c script is masked as a command of its own; a command with an unpaired quote is not masked at all."""
    if re.search(r"['\"]", QUOTED_RE.sub("", cmd)):
        return cmd
    def script(q):  # a double-quoted script is unescaped first, padded to keep its length
        body = q[1:-1] if q[0] != '"' else re.sub(r"(?:\\.)+", lambda e: re.sub(r"\\(.)", r"\1", e.group(0)).rjust(len(e.group(0))), q[1:-1])
        return q[0] + mask(body) + q[-1]
    scripts = {m.end() for m in SHELL_C.finditer(cmd)}
    s = QUOTED_RE.sub(lambda m: script(m.group(0)) if m.start() in scripts else re.sub(r"[&|;\n()`]", "_", m.group(0)), cmd)
    out, depth, tick = list(s), 0, 0
    for i, c in enumerate(s):
        if c == "(" and (depth or s[i - 1:i] in ("$", "<", ">")):
            depth += 1
        elif c == ")" and depth:
            depth -= 1
        elif c == "`":
            tick ^= 1
        elif c == "|" and (depth or tick) and "|" not in (s[i - 1:i], s[i + 1:i + 2]):
            out[i] = "_"
    return "".join(out)


def find_transcript(arg):
    arg = arg or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not arg:
        sys.exit("no session id: pass one, or run inside Claude Code ($CLAUDE_CODE_SESSION_ID)")
    p = Path(arg).expanduser()
    if p.suffix == ".jsonl" and p.exists():
        return p
    hits = list(Path(HOME, ".claude/projects").glob(f"*/{arg}.jsonl"))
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
    cmd = re.sub(r"<<(-)?\s*\\?(['\"]?)([\w.-]+)\2[^\n]*\n.*?\n(?(1)\t*)\3(?=\n|$)", lambda m: m.group(0).split("\n", 1)[0], cmd, flags=re.S)
    cmd = COMMENT_RE.sub(lambda m: "" if m.group(0).startswith("#") else m.group(0), cmd)
    env, out = {}, []
    for m in re.finditer(r"\b([A-Za-z_]\w*)=([~/$][^\s;&|]*)", cmd):
        env[m.group(1)] = expand(m.group(2), env)
    written = set()
    masked, start = mask(cmd), 0
    for m in [*re.finditer(r"&&|\|\||\|&|(?<![<>])&(?!>)|(?<!>)\||[;\n]", masked), None]:
        seg, start = cmd[start:m.start() if m else len(cmd)], m.end() if m else len(cmd)
        for r in REDIRECT_RE.finditer(seg):
            t = r.group(2).strip("'\"")
            if r.group(1) and t[:1] in ("~", "/", "$"):
                written.add(expand(t, env))
        if WRITE_CMDS.search(seg):
            toks = re.findall(r"""(?<![^\s'"`(=])[~/$][^\s'"`)<>]*""", REDIRECT_RE.sub(" ", seg))
            if toks:
                written.add(expand(toks[-1], env))                      # last path arg = destination
    for m in PATH_RE.finditer(cmd):
        p = expand(m.group(0), env)
        out.append((p, p in written))
    out += [(p, True) for p in written if p not in {q for q, _ in out}]
    return out


def collect(transcript):
    seen = {}
    for line in open(transcript):
        try:
            msg = json.loads(line).get("message", {})
        except json.JSONDecodeError:
            continue
        content = msg.get("content")
        for b in content if isinstance(content, list) else []:
            if b.get("type") != "tool_use":
                continue
            inp, name = b.get("input", {}), b.get("name", "")
            pairs = []
            if name in ("Write", "Edit", "NotebookEdit", "MultiEdit") and inp.get("file_path"):
                pairs = [(expand(inp["file_path"], {}), True)]
            elif name in ("Bash", "Monitor") and inp.get("command"):
                pairs = paths_from_bash(inp["command"])
            for p, w in pairs:
                e = seen.setdefault(p, {"path": p, "written": False, "tools": set()})
                e["written"] |= w
                e["tools"].add(name)
    return seen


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
    for z in (".claude", ".agents", ".config", ".ssh", ".orca", "Library", ".gitconfig", ".local"):
        if p.startswith(f"{HOME}/{z}"):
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
    for cmd in ("bin/cp a /tmp/w", "./tools/cp a /tmp/w", "/opt/x/cp a /tmp/w", "sudo ./tools/mv a /tmp/w", "(tools/ln a /tmp/w)",
                "cat ../cp /tmp/w", "${HOME}/bin/cp a /tmp/w", '"$HOME/bin/cp" a /tmp/w', "if /bin/mkdir /tmp/w; then",
                "while /bin/cp a /tmp/w; do", "! /bin/mkdir /tmp/w", "FOO=1 /bin/cp a /tmp/w", "nice /bin/cp a /tmp/w",
                "timeout 5 /bin/cp a /tmp/w", "sudo -u bob /bin/cp a /tmp/w", "xargs -0 /bin/cp -t /tmp/w",
                'git -C "/my dir" worktree add /tmp/w'):
        assert dict(paths_from_bash(cmd))["/tmp/w"] is True, cmd
    assert dict(paths_from_bash('cp a "/tmp/w;x"'))["/tmp/w;x"] is True
    for cmd in ("~/x/install.sh /tmp/w", "ls ~/x/cp-tool /tmp/w", "ls --install /tmp/w", "cat ~/cp/a /tmp/w",
                "cat $(ls | head -1) /tmp/w"):
        assert dict(paths_from_bash(cmd))["/tmp/w"] is False, cmd
    for cmd in ('git commit -m "subj\n\nbody" && cp x /tmp/w && cat "/tmp/r"', 'python3 -c "a\nb" && cp x /tmp/w && cat "/tmp/r"',
                'gh pr create --body "a\n\nb" && cp x /tmp/w && cat "/tmp/r"', "python3 -c '\na\n' && cp x /tmp/w && cat '/tmp/r'"):
        assert [p for p, w in paths_from_bash(cmd) if w] == ["/tmp/w"], cmd
    for cmd in ("cp $(ls a | head -1) /tmp/w", "cp `ls a | head -1` /tmp/w", 'mv "$f" $(echo x | sed s/a/b/) /tmp/w',
                "x=$(cd /x && mkdir /tmp/w)", "x=$(ls a|/bin/tee /tmp/w)"):
        assert [p for p, w in paths_from_bash(cmd) if w] == ["/tmp/w"], cmd
    for cmd in ("cp 2>&1 a /tmp/w", "cp >/dev/null 2>&1 a /tmp/w", "cp a /tmp/w &>/dev/null", "cp a /tmp/w # done && ls /tmp/r",
                "cp a /tmp/w # copy to /tmp/r", "cp ~/.zshrc /tmp/w  # backup; restore: cp /tmp/w ~/.zshrc"):
        assert sorted(p for p, w in paths_from_bash(cmd) if w and p != "/dev/null") == ["/tmp/w"], cmd
    assert dict(paths_from_bash("cat /tmp/r 2>&1 | grep install"))["/tmp/r"] is False
    for cmd, want in (("cp &>/dev/null a /tmp/w", ["/tmp/w"]), ("cp a /tmp/w >| /tmp/log", ["/tmp/log", "/tmp/w"]),
                      ("cp >|/tmp/log a /tmp/w", ["/tmp/log", "/tmp/w"]), ("cp a /tmp/w 2>/dev/null", ["/tmp/w"]),
                      ("cp a /tmp/w >/dev/null 2>&1", ["/tmp/w"]), ("cp a /tmp/w2>/dev/null", ["/tmp/w2"]),
                      ("tee /tmp/w < /tmp/r", ["/tmp/w"]), ('tee /tmp/w <<< "$HOME/r"', ["/tmp/w"]),
                      ("cat f > /tmp/out", ["/tmp/out"]), ("cp a /tmp/w & cat /tmp/r", ["/tmp/w"]),
                      ("cat > /tmp/f <<-EOF\n\tit's here\n\tEOF\ncp a /tmp/w\nls /tmp/r\necho 'x'", ["/tmp/f", "/tmp/w"]),
                      ("cp a /tmp/w >&/tmp/log", ["/tmp/log", "/tmp/w"]), ("cp a /tmp/w >& /tmp/log", ["/tmp/log", "/tmp/w"]),
                      ('cp a /tmp/w > "/tmp/log"', ["/tmp/log", "/tmp/w"]), ("mkdir /tmp/w 2>'/tmp/err'", ["/tmp/err", "/tmp/w"]),
                      ('cp a /tmp/w >"$HOME/log"', sorted([f"{HOME}/log", "/tmp/w"])), ('cp a /tmp/w &> "/tmp/log"', ["/tmp/log", "/tmp/w"]),
                      ("git clone x /tmp/w >& /tmp/clone.log", ["/tmp/clone.log", "/tmp/w"]), ('cp >"/tmp/log" a /tmp/w', ["/tmp/log", "/tmp/w"]),
                      ("cp a /tmp/w >&2", ["/tmp/w"]), ('tee /tmp/w < "/tmp/r"', ["/tmp/w"]),
                      ('sh -c "cd /r && cp a /tmp/w && cat /tmp/r"', ["/tmp/w"]), ("bash -c 'mkdir -p /tmp/w; ls /tmp/r'", ["/tmp/w"]),
                      ("sudo sh -c 'mkdir -p /etc/w && cat /etc/r'", ["/etc/w"]), ('timeout 9 bash -lc "mkdir /tmp/w && ls /tmp/r"', ["/tmp/w"]),
                      ("env A=1 nohup zsh -c 'cp a /tmp/w; cat /tmp/r'", ["/tmp/w"]),
                      ('bash -c "cp \\"a; b\\" /tmp/w && cat /tmp/r"', ["/tmp/w"]),
                      ("bash -c '\nS=/tmp/s\nmkdir -p $S/a $S/b\ntouch $S/a/f.txt\ncat $S/r.json\n'", ["/tmp/s/a/f.txt", "/tmp/s/b"]),
                      ('msg="$(echo "don\'t")"; cp a /tmp/w; ls \'/tmp/r\'', ["/tmp/w"]),
                      ('x="$(grep "it\'s" f)"\ncp a /tmp/w\ncat \'/tmp/r\'', ["/tmp/w"]),
                      ("cat > /tmp/f <<\\EOF\nit's\nEOF\ncp a /tmp/w\nls '/tmp/r'", ["/tmp/f", "/tmp/w"]),
                      ("cat > /tmp/f <<'END-OF-FILE'\nit's\nEND-OF-FILE\ncp a /tmp/w\nls '/tmp/r'", ["/tmp/f", "/tmp/w"]),
                      ("git --git-dir /r/.git worktree add /tmp/w", ["/tmp/w"]),
                      ('L=/tmp/l; git -C "$R" worktree add "$L/w" origin/main', ["/tmp/l/w"])):
        assert sorted(p for p, w in paths_from_bash(cmd) if w and p != "/dev/null") == want, cmd
    for a in (["--scratchpad"], ["--scratchpad", "--json"]):
        r = subprocess.run([sys.executable, __file__, "x", *a], capture_output=True, text=True)
        assert "--scratchpad needs a directory" in r.stderr, a
    with tempfile.TemporaryDirectory() as d:
        Path(d, "t.jsonl").touch()
        r = subprocess.run([sys.executable, __file__, "t.jsonl", "--scratchpad", "s", "--json"], capture_output=True, text=True, cwd=d)
        assert json.loads(r.stdout)["scratchpad"] == os.path.join(os.path.realpath(d), "s"), r.stdout
    assert zone("/tmp/x/scratch/a", "/tmp/x/scratch") == "scratchpad"
    assert tier("x", "/r", {"/r"}) == "employer"
    assert tier("git@host:team/x.git", "/s", set()) == "personal"
    assert tier("", "/s", set()) == "local-only"
    print("selftest ok")


if __name__ == "__main__":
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
    sid = t.stem
    scratch = scratch or next((str(p) for r in ("/private/tmp", "/tmp") for p in Path(r).glob(f"claude-*/*/{sid}/scratchpad")), None)
    rows = describe(collect(t), scratch)
    if "--json" in sys.argv:
        print(json.dumps({"session": sid, "transcript": str(t), "scratchpad": scratch, "paths": rows}, indent=1)); sys.exit()
    print(f"session {sid}\ntranscript {t}\nscratchpad {scratch or 'unknown (pass --scratchpad)'}\n")
    cur = None
    for r in rows:
        if r["zone"] != cur:
            cur = r["zone"]; print(f"## {cur}")
        flag = "W" if r["written"] else "r"
        extra = f" -> {r['link_to']}" if r["link_to"] else ""
        g = f" [{r['git']} in {r['repo']}]" if r["repo"] else ""
        print(f"  {flag} {r['kind']:7} {r['path']}{extra}{g}")
