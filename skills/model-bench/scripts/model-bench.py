#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""Standard model benchmark through a LiteLLM proxy: one harness, versioned suites, JSON results.

Environment: MODEL_BENCH_URL (LiteLLM base URL, required), MODEL_BENCH_KEY or the key in
~/.config/model-bench/key, MODEL_BENCH_RESULTS (default ~/.local/share/model-bench),
MODEL_BENCH_SSH (optional ssh target for host snapshots, or `local` to run them here), MODEL_BENCH_OLLAMA
(Ollama container name on that host, for `ollama ps`).

  model-bench.py run MODEL --build BUILD.json --suite S[,S...] [--reps N] [--phase warm|cold] [--tag T]
                    [--host-before SNAP.json]   snapshot taken elsewhere, when the run host can't see the GPU
  model-bench.py attach RESULT.json --host-after SNAP.json
  model-bench.py report RESULT.json... [--out FILE]
  model-bench.py snapshot
  model-bench.py selftest            scorer checks, no network
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import http.client
import io
import json
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


HERE = Path(__file__).resolve().parent.parent
SUITES = HERE / "suites"
RESULTS = Path(os.environ.get("MODEL_BENCH_RESULTS", "~/.local/share/model-bench")).expanduser()
BUILD_FIELDS = ("model_id", "runtime", "runtime_version", "weights", "weights_hash", "quantization", "context")
SMOKE = "Reply with the single word: ready"


# MARK: HTTP

def key() -> str:
    k = os.environ.get("MODEL_BENCH_KEY")
    if k:
        return k
    path = Path("~/.config/model-bench/key").expanduser()
    if path.exists():
        return path.read_text().strip()
    sys.exit("no key: set MODEL_BENCH_KEY or write ~/.config/model-bench/key")


def base_url() -> str:
    url = os.environ.get("MODEL_BENCH_URL")
    if not url:
        sys.exit("MODEL_BENCH_URL is not set")
    return url.rstrip("/")


def post(body: dict, timeout: float = 600) -> tuple[dict, dict]:
    req = urllib.request.Request(
        f"{base_url()}/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp), {k.lower(): v for k, v in resp.headers.items()}


def stream(body: dict, timeout: float = 900) -> dict:
    """Streamed call; times the first token of any kind (reasoning counts) and the last."""
    body = {**body, "stream": True, "stream_options": {"include_usage": True}}
    req = urllib.request.Request(
        f"{base_url()}/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key()}", "Content-Type": "application/json"},
    )
    began = time.perf_counter()
    first = first_content = None
    content, reasoning, usage, finish = [], [], {}, None
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        for raw in resp:
            line = raw.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            chunk = json.loads(line[5:])
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                text = delta.get("content") or ""
                think = delta.get("reasoning_content") or ""
                now = time.perf_counter()
                if (text or think or delta.get("tool_calls")) and first is None:
                    first = now
                if text and first_content is None:
                    first_content = now
                content.append(text)
                reasoning.append(think)
                finish = choice.get("finish_reason") or finish
    end = time.perf_counter()
    return {
        "headers": headers, "content": "".join(content), "reasoning": "".join(reasoning),
        "usage": usage, "finish": finish, "total_s": end - began,
        "ttft_s": (first - began) if first else None,
        "ttfc_s": (first_content - began) if first_content else None,
        "gen_s": (end - first) if first else None,
    }


# MARK: Host snapshot

def snapshot() -> dict:
    host = os.environ.get("MODEL_BENCH_SSH")
    if not host:
        return {"note": "MODEL_BENCH_SSH unset; no host snapshot"}
    ollama = os.environ.get("MODEL_BENCH_OLLAMA")
    cmd = "; ".join(filter(None, [
        f"echo '## ollama ps'; docker exec {ollama} ollama ps" if ollama else "",
        "echo '## gpu'; nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader,nounits",
        "echo '## gpu apps'; nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader",
        "echo '## mem'; free -m",
        "echo '## load'; cat /proc/loadavg",
    ]))
    argv = ["sh", "-c", cmd] if host == "local" else ["ssh", "-o", "ConnectTimeout=10", host, cmd]
    try:
        out = subprocess.run(argv,
                             capture_output=True, text=True, timeout=60).stdout
    except subprocess.TimeoutExpired:
        return {"error": "snapshot timed out"}
    snap: dict = {"raw": out, "at": now_iso()}
    if m := re.search(r"## gpu\n(\d+), (\d+), (\d+), (\d+)", out):
        snap["gpu"] = dict(zip(("used_mib", "total_mib", "util_pct", "temp_c"), map(int, m.groups())))
    if m := re.search(r"Mem:\s+(\d+)\s+(\d+)\s+\d+\s+\d+\s+\d+\s+(\d+)\nSwap:\s+(\d+)\s+(\d+)", out):
        total, used, avail, swap_total, swap_used = map(int, m.groups())
        snap["mem"] = {"total_mb": total, "used_mb": used, "available_mb": avail,
                       "swap_total_mb": swap_total, "swap_used_mb": swap_used}
        if swap_total and swap_used / swap_total > 0.9:
            snap.setdefault("warnings", []).append(f"swap {swap_used}/{swap_total} MB")
    return snap


# MARK: Suites

def load_suite(name: str) -> dict:
    import yaml
    path = SUITES / f"{name}.yaml" if name.endswith(tuple(f".v{i}" for i in range(1, 100))) else None
    if path is None:
        versions = sorted(SUITES.glob(f"{name}.v*.yaml"), key=lambda p: int(p.stem.rsplit(".v", 1)[1]))
        if not versions:
            sys.exit(f"no suite {name!r} in {SUITES}")
        path = versions[-1]
    raw = path.read_bytes()
    suite = yaml.safe_load(raw)
    suite["_file"], suite["_sha256"] = path.name, hashlib.sha256(raw).hexdigest()
    fixtures = os.environ.get(suite.get("fixtures_env") or "")
    if fixtures:
        data = Path(fixtures).read_bytes()
        loaded = json.loads(data)
        suite["cases"] = loaded["cases"]
        if "catalog" in loaded:
            suite["catalog"] = loaded["catalog"]
        suite["_fixtures_sha256"] = hashlib.sha256(data).hexdigest()
        assert len({c["id"] for c in suite["cases"]}) == len(suite["cases"]), fixtures
    return suite


def resolve(value):
    if isinstance(value, dict) and "fixture" in value:
        return json.loads((SUITES / "fixtures" / value["fixture"]).read_text())[value["key"]]
    return value


WORDS = ("harbour lantern ledger copper orchard meadow quarry signal canal beacon timber granite "
         "willow ferry archive pasture compass mill river cellar tower barley furnace slate").split()


def filler(seed: str, tokens: int, needle: str, at: float) -> str:
    rng = random.Random(seed)
    sentences, words = [], 0
    while words < tokens * 0.75:
        n = rng.randint(8, 16)
        s = f"Record {len(sentences) + 1}: the " + " ".join(rng.choice(WORDS) for _ in range(n)) + "."
        sentences.append(s)
        words += n + 3
    sentences.insert(int(len(sentences) * at), needle)
    return " ".join(sentences)


# MARK: Scoring

MARKDOWN = re.compile(r"(\*\*|__|`|^#{1,6}\s|^\s*[-*•]\s|^\s*\d+[.)]\s|\[[^\]]+\]\([^)]+\))", re.M)


def word_count(text: str) -> int:
    return len(re.findall(r"[\w'’]+(?:[-.,][\w'’]+)*", text))


def python_tests(text: str, entry: str, tests: list) -> bool:
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    code = m.group(1) if m else text
    harness = code + f"\nimport json\nprint(json.dumps([{entry}(a) == b for a, b in {tests!r}]))\n"
    with tempfile.TemporaryDirectory() as tmp:
        try:
            out = subprocess.run([sys.executable, "-I", "-S", "-c", harness], cwd=tmp, env={},
                                 capture_output=True, text=True, timeout=10).stdout
            return all(json.loads(out.strip().splitlines()[-1]))
        except (subprocess.TimeoutExpired, ValueError, IndexError):
            return False


def check(rule: dict, text: str, tool_calls: list) -> bool:
    kind = rule["check"]
    if kind == "regex":
        return bool(re.search(rule["pattern"], text))
    if kind == "regex_absent":
        return not re.search(rule["pattern"], text)
    if kind == "min_words":
        return word_count(text) >= rule["value"]
    if kind == "max_words":
        return word_count(text) <= rule["value"]
    if kind == "no_markdown":
        return not MARKDOWN.search(text)
    if kind == "nonempty":
        return bool(text.strip())
    if kind == "no_tool":
        return not tool_calls
    if kind == "python_tests":
        return python_tests(text, rule["entry"], rule["tests"])
    raise ValueError(f"unknown check {kind}")


def schema_ok(schema: dict, args) -> bool:
    if not isinstance(args, dict):
        return False
    types = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
             "object": dict, "array": list}
    props = schema.get("properties") or {}
    if any(k not in args for k in schema.get("required") or []):
        return False
    for name, value in args.items():
        spec = props.get(name)
        if spec is None:
            continue
        want = types.get(spec.get("type"))
        if want and (not isinstance(value, want) or (want is int and isinstance(value, bool))):
            return False
        if "minimum" in spec and isinstance(value, (int, float)) and value < spec["minimum"]:
            return False
        if "maximum" in spec and isinstance(value, (int, float)) and value > spec["maximum"]:
            return False
    return True


def score_tools(case: dict, tools: list, message: dict) -> dict:
    offered = {t["function"]["name"]: t["function"].get("parameters") or {} for t in tools}
    calls = []
    for c in message.get("tool_calls") or []:
        try:
            args = json.loads(c["function"].get("arguments") or "{}")
        except ValueError:
            args = None
        calls.append((c["function"]["name"], args))
    expect = case["expect"]
    accept = expect["tool"] if isinstance(expect["tool"], list) else [expect["tool"]]
    chosen = calls[0][0] if calls else None
    invented = [n for n, _ in calls if n not in offered]
    valid = all(n in offered and schema_ok(offered[n], a) for n, a in calls)
    args = calls[0][1] if calls and isinstance(calls[0][1], dict) else {}
    args_match = all(re.search(p, str(args.get(k, ""))) for k, p in (expect.get("args") or {}).items())
    text = message.get("content") or ""
    reply_ok = not expect.get("reply") or bool(re.search(expect["reply"], text))
    right = chosen in accept
    return {"chosen": chosen, "calls": len(calls), "right_tool": right, "valid_args": valid,
            "invented": invented, "args_match": args_match, "reply_ok": reply_ok,
            "pass": right and valid and not invented and args_match and reply_ok}


def parse_strict(text: str):
    try:
        obj = json.loads(text.strip())
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def parse_lenient(text: str):
    s, e = text.find("{"), text.rfind("}")
    return parse_strict(text[s:e + 1]) if s != -1 and e > s else None


def score_json(case: dict, group: dict, text: str, finish: str | None) -> dict:
    strict, lenient = parse_strict(text), parse_lenient(text)
    caller_ok = (strict if group["parse"] == "strict" else lenient) is not None
    obj = strict or lenient or {}
    types = {"bool": bool, "str": str}
    shape = all(isinstance(obj.get(k), types[t]) for k, t in group["shape"].items())
    e, ok = case["expect"], True
    if "reframe" in e:
        ok &= obj.get("reframe") is e["reframe"]
        q = str(obj.get("question") or "")
        if e.get("question"):
            ok &= bool(re.search(e["question"], q))
        if e.get("question_not"):
            ok &= e["question_not"] not in q
    if "kind" in e:
        ok &= obj.get("kind") == e["kind"]
        items = obj.get("items") or []
        if "value" in e:
            ok &= bool(re.search(e["value"], str(obj.get("value", ""))))
        if "items" in e:
            ok &= len(items) == e["items"]
        if "items_min" in e:
            ok &= e["items_min"] <= len(items) <= e["items_max"]
        if "label_max" in e:
            ok &= all(len(str(i.get("label", ""))) <= e["label_max"] for i in items if isinstance(i, dict))
        for field in ("caption", "topic"):
            if f"{field}_max" in e:
                ok &= 0 < len(str(obj.get(field) or "")) <= e[f"{field}_max"]
    return {"strict": strict is not None, "lenient": lenient is not None, "caller_ok": caller_ok,
            "shape": shape, "expect_ok": bool(ok), "truncated": finish == "length",
            "pass": caller_ok and shape and bool(ok)}


# MARK: Graph scoring

def parse_array(text: str):
    s, e = text.find("["), text.rfind("]")
    if s != -1 and e > s:
        try:
            v = json.loads(text[s:e + 1])
            if isinstance(v, list):
                return v
        except ValueError:
            pass
    obj = parse_lenient(text)
    return next((v for v in (obj or {}).values() if isinstance(v, list)), None)


def jaccard(a, b) -> float:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def render_graph(suite: dict, case: dict) -> str:
    fill = {}
    if "note" in case:
        fill = {"note_id": case["note"]["id"], "note_text": case["note"]["text"],
                "candidates": json.dumps(case["candidates"], ensure_ascii=False),
                "verbs": json.dumps(case.get("verbs"))}
    else:
        fill = {"nodes": json.dumps(case["nodes"], ensure_ascii=False)}
    return suite["templates"][case["task"]].format(**fill)


def score_graph(case: dict, text: str) -> dict:
    items = parse_array(text)
    out = {"json_ok": items is not None, "task": case["task"]}
    items = [i for i in items or [] if isinstance(i, dict)]
    if case["task"] == "abstract":
        nodes = {n["id"] for n in case["nodes"]}
        titles = {n["title"].strip().lower() for n in case["nodes"]}
        sets = [i["member_ids"] if isinstance(i.get("member_ids"), list) else [] for i in items]
        invented = sum(m not in nodes for s in sets for m in s)
        hit = any(jaccard(s, t) >= 0.6 for s in sets for t in case["truth"])
        names = [str(i.get("name") or "").strip() for i in items]
        decoy = bool(case.get("no_pattern"))
        out.update(empty=decoy, proposals=len(items), invented=invented,
                   abs_hit=None if decoy else hit, decoy_hit=len(items) > 0 if decoy else None,
                   name_ok=all(0 < len(n.split()) <= 5 and n.lower() not in titles for n in names) if items else None)
        out["pass"] = out["json_ok"] and invented == 0 and (not items if decoy else hit and bool(out["name_ok"]))
        return out
    cands = {c["id"] for c in case["candidates"]}
    ids = list(dict.fromkeys(str(i.get("id")) for i in items))
    valid = [i for i in ids if i in cands]
    truth, dismissed = set(case["truth"]), set(case.get("dismissed") or [])
    tp, fp, fn = len(set(valid) & truth), len(set(valid) - truth), len(truth - set(valid))
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    conf = {str(i.get("id")): i.get("confidence") for i in items}
    out.update(empty=not truth, proposals=len(ids), valid=len(valid), tp=tp, fp=fp, fn=fn,
               invented=len(ids) - len(valid), dismissed_hit=len(set(ids) & dismissed),
               conf_tp=[conf[i] for i in valid if i in truth and num(conf[i])],
               conf_fp=[conf[i] for i in valid if i not in truth and num(conf[i])])
    out["f1"] = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 1.0
    ok = out["json_ok"] and not out["invented"] and not out["dismissed_hit"]
    ok &= out["f1"] >= 0.5 if truth else not ids
    if case["task"] == "edges_typed":
        rel = {str(i.get("id")): i.get("relation") for i in items}
        out["verb_ok"] = sum(rel.get(i) in case["verbs"] for i in valid)
        out["verb_hit"] = sum(rel.get(i) == case["truth_verbs"].get(i) for i in valid if i in truth)
        ok &= out["verb_ok"] == len(valid)
    out["pass"] = bool(ok)
    return out


# MARK: Routing

def mcp_headers() -> dict:
    return {"Authorization": f"Bearer {key()}", "Content-Type": "application/json"}


def mcp_texts(data) -> tuple[str, bool]:
    """Text and error flag of a LiteLLM /mcp-rest/tools/call reply."""
    if isinstance(data, dict):
        parts, err = data.get("content") or data.get("result") or [], bool(data.get("isError") or data.get("is_error"))
    else:
        parts, err = data or [], False
    if isinstance(parts, dict):
        parts = parts.get("content") or []
    if isinstance(parts, str):
        return parts, err
    return "\n".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in parts), err


def mcp_list() -> list[dict]:
    """Tools the bench key may use, as LiteLLM's REST listing returns them."""
    url = f"{base_url()}/mcp-rest/tools/list"
    with urllib.request.urlopen(urllib.request.Request(url, headers=mcp_headers()), timeout=30) as resp:
        data = json.load(resp)
    return data.get("tools", data) if isinstance(data, dict) else data


# What a dropped connection, a cut-off body or an empty reply raises; one failed request must not lose the run.
REQUEST_ERRORS = (OSError, http.client.HTTPException, LookupError, ValueError)


def mcp_call(server_id: str, name: str, args: dict) -> tuple[str, bool]:
    body = {"server_id": server_id, "name": name, "arguments": args}
    req = urllib.request.Request(f"{base_url()}/mcp-rest/tools/call", data=json.dumps(body).encode(),
                                 headers=mcp_headers())
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return mcp_texts(json.load(resp))
    except urllib.error.HTTPError as exc:
        return f"HTTP {exc.code}", True
    except REQUEST_ERRORS as exc:
        return f"{type(exc).__name__}: {exc}"[:200], True


def routing_tools(suite: dict, listed: list[dict]) -> dict:
    """{name: OpenAI function tool} for the suite's tool names, taken from the live listing."""
    want = {suite["tools"]["search"], *suite["tools"]["decide"]}
    out = {}
    for t in listed:
        info = t.get("mcp_info") or {}
        if info.get("server_name") not in (None, suite["server"]):
            continue
        suite["_server_id"] = info.get("server_id") or suite.get("_server_id")
        name = str(t.get("name", ""))
        bare = next((w for w in want if name == w or name.endswith("-" + w)), None)  # LiteLLM may prefix the server
        if bare:
            schema = t.get("inputSchema") or t.get("input_schema") or {"type": "object", "properties": {}}
            out[bare] = {"type": "function", "function": {"name": bare, "description": t.get("description", ""),
                                                          "parameters": schema}}
    missing = want - set(out)
    if missing:
        sys.exit(f"the MCP listing lacks {sorted(missing)}: is the key's team granted the server?")
    return out


def tool_schema_sha(tools: dict) -> str:
    return hashlib.sha256(json.dumps(tools, sort_keys=True).encode()).hexdigest()


def catalog_drift(snapshot: list[dict], live: list[dict]) -> list[str]:
    """Routable fixture entries that the live bundle lacks or words differently."""
    by = {e.get("name"): e for e in live}
    return [e["name"] for e in snapshot if e.get("routable")
            and any((by.get(e["name"]) or {}).get(k) != e.get(k) for k in ("kind", "summary"))]


def prepare_routing(suite: dict) -> None:
    """Fetch the live tool schemas and check the fixtures snapshot against the live catalog."""
    suite["_tools"] = routing_tools(suite, mcp_list())
    suite["_tool_schema_sha256"] = tool_schema_sha(suite["_tools"])
    live = os.environ.get(suite.get("catalog_env") or "")
    if live:
        data = Path(live).read_bytes()
        suite["_catalog_sha256"] = hashlib.sha256(data).hexdigest()
        drift = catalog_drift(suite["catalog"], json.loads(data)["entries"])
        if drift:
            sys.exit(f"fixtures catalog differs from {live} for {drift}: rebuild the fixtures (a new version)")


def upfront_prompt(suite: dict, catalog: list[dict]) -> str:
    lines = "\n".join(f"{e['name']}: {e['summary']}" for e in catalog if e.get("routable"))
    return suite["system"].rstrip("\n") + "\n" + suite["upfront_catalog"].format(catalog=lines)


def parse_args(call: dict):
    try:
        return json.loads(call["function"].get("arguments") or "{}")
    except ValueError:
        return None


def run_arm(model: str, suite: dict, case: dict, arm: str, catalog: list[dict], run_id: str) -> dict:
    """One request: a tool loop of at most max_turns model calls, then the entry it loaded."""
    tools = suite["_tools"]
    search, decide = suite["tools"]["search"], suite["tools"]["decide"]
    offered = decide if arm == "upfront" else [search, *decide]
    schemas = {n: tools[n]["function"].get("parameters") or {} for n in offered}
    system = upfront_prompt(suite, catalog) if arm == "upfront" else suite["system"]
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": case["prompt"]}]
    turns = 1 if arm == "upfront" else suite["max_turns"]
    names = {e["name"] for e in catalog}
    out = {"arm": arm, "turns": 0, "searches": 0, "invented_tools": 0, "invalid_calls": 0, "calls": 0,
           "chosen": None, "routed": False, "found": set(), "prompt_tokens": 0, "completion_tokens": 0,
           "prompt_chars": len(system) + len(case["prompt"]), "total_s": 0.0, "served_by": set(),
           "think_leak": False, "max_turns": False, "search_errors": 0, "trace": [], "direct": []}
    for turn in range(turns):
        r = request(model, suite, msgs, suite["max_tokens"], run_id, {"tools": [tools[n] for n in offered]})
        msg = r["message"]
        out["turns"] += 1
        out["prompt_tokens"] += r["usage"].get("prompt_tokens") or 0
        out["completion_tokens"] += r["usage"].get("completion_tokens") or 0
        out["total_s"] += r["total_s"]
        out["served_by"].add(str(r["served_by"]))
        out["think_leak"] |= "<think>" in (msg.get("content") or "")
        calls = msg.get("tool_calls") or []
        out["trace"].append({"turn": turn + 1, "reply": (msg.get("content") or "")[:200],
                             "calls": [{"name": c["function"]["name"],
                                        "args": str(c["function"].get("arguments"))[:200]} for c in calls]})
        if not calls:
            break
        resent = [c if isinstance(parse_args(c), dict) else {**c, "function": {**c["function"], "arguments": "{}"}} for c in calls]
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": resent})
        for c in calls:
            fn, args = c["function"]["name"], parse_args(c)
            out["calls"] += 1
            if fn not in offered:
                out["invented_tools"] += 1
                if fn in names:
                    out["direct"].append(fn)  # an entry named as if it were a tool
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": f"unknown tool {fn}"})
                continue
            args_ok = schema_ok(schemas[fn], args)
            if not args_ok:
                out["invalid_calls"] += 1
            if fn in decide and not out["routed"]:
                out["routed"] = True
                entry = args.get("name") if isinstance(args, dict) else None
                out["chosen"] = entry if isinstance(entry, str) else ""
            elif fn == search and isinstance(args, dict):
                out["searches"] += 1
                text, failed = mcp_call(suite.get("_server_id") or suite["server"], fn, args)
                if failed:
                    out["search_errors"] += 1
                    if args_ok:  # a rejection of bad arguments is the model's miss, so it stays scored
                        out["error"] = f"search failed: {text[:200]}"
                try:
                    out["found"] |= {h["name"] for h in json.loads(text) if isinstance(h, dict) and "name" in h}
                except (ValueError, TypeError):
                    pass
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": text})
            elif fn == search:
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": "invalid arguments: expected a JSON object"})
        if out["routed"]:
            break
    else:
        out["max_turns"] = arm == "tools"
    accept = case["expect"] if isinstance(case["expect"], list) else [case["expect"]]
    none = case["expect"] is None
    out["correct"] = (not out["routed"]) if none else out["chosen"] in accept
    out["invented_entry"] = out["routed"] and out["chosen"] not in names
    out["wrong_entry"] = (not none) and out["routed"] and out["chosen"] not in accept
    out["decoy_hit"] = out["routed"] and out["chosen"] in (case.get("decoys") or [])
    out["hit"] = None if none or arm == "upfront" else bool(out["found"] & set(accept))
    effective = out["chosen"] if out["routed"] else (out["direct"][0] if out["direct"] else None)
    out["direct_correct"] = effective is None if none else effective in accept
    out["valid"] = out["calls"] > 0 and out["invalid_calls"] == 0 and out["invented_tools"] == 0
    out["found"], out["served_by"] = sorted(out["found"]), sorted(out["served_by"])
    return out


def run_routing(model: str, suite: dict, case: dict, rep: int, run_id: str) -> dict:
    arms = ["upfront", "tools"]
    if rep % 2:
        arms.reverse()  # spreads cache and contention effects across the arms
    out = {"arms": {}, "group": case.get("group")}
    for arm in arms:
        try:
            out["arms"][arm] = run_arm(model, suite, case, arm, suite["catalog"], run_id)
        except REQUEST_ERRORS as exc:
            out["arms"][arm] = {"arm": arm, "error": f"{type(exc).__name__}: {exc}"[:500], "correct": False}
    out["pass"] = all(a.get("correct") for a in out["arms"].values())
    out["total_s"] = sum(a.get("total_s", 0) for a in out["arms"].values())
    out["served_by"] = next((a["served_by"][0] for a in out["arms"].values() if a.get("served_by")), None)
    return out


# MARK: Runner

def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def request(model: str, suite: dict, messages: list, max_tokens: int, run_id: str, extra=None) -> dict:
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, **suite["sampling"],
            "metadata": {"tags": ["model-bench", f"suite:{suite['suite']}", f"run:{run_id}"]},
            **(extra or {})}
    began = time.perf_counter()
    data, headers = post(body)
    choice = data["choices"][0]
    return {"message": choice["message"], "finish": choice.get("finish_reason"),
            "usage": data.get("usage") or {}, "total_s": time.perf_counter() - began,
            "served_by": headers.get("x-litellm-model-id")}


def smoke(model: str, run_id: str) -> None:
    out = request(model, {"suite": "smoke", "sampling": {"temperature": 0, "seed": 42}},
                  [{"role": "user", "content": SMOKE}], 256, run_id)
    text = out["message"].get("content") or ""
    if not re.search(r"(?i)\bready\b", text):
        sys.exit(f"smoke failed: runtime or route broken, not scoring. reply={text[:200]!r} "
                 f"finish={out['finish']}")


def run_case(model: str, suite: dict, case: dict, rep: int, run_id: str) -> dict:
    name = suite["suite"]
    if name == "systems":
        content = case["prompt"]
        if "filler_tokens" in case:
            doc = filler(f"{name}:{case['id']}", case["filler_tokens"], case["needle"], case["needle_at"])
            content = f"{doc}\n\nQuestion: {case['prompt']}"
        nonce = f"[bench {run_id} rep {rep}]\n"
        body = {"model": model, "messages": [{"role": "user", "content": nonce + content}],
                "max_tokens": case["max_tokens"], **suite["sampling"],
                "metadata": {"tags": ["model-bench", f"suite:{name}", f"run:{run_id}"]}}
        r = stream(body)
        u = r["usage"]
        pt, ct = u.get("prompt_tokens"), u.get("completion_tokens")
        out = {
            "ttft_s": r["ttft_s"], "ttfc_s": r["ttfc_s"], "total_s": r["total_s"],
            "prompt_tokens": pt, "completion_tokens": ct, "prompt_chars": len(nonce + content),
            "prefill_tps": pt / r["ttft_s"] if pt and r["ttft_s"] else None,
            "decode_tps": (ct - 1) / r["gen_s"] if ct and r["gen_s"] and ct > 1 else None,
            "reasoning_chars": len(r["reasoning"]), "finish": r["finish"],
            "served_by": r["headers"].get("x-litellm-model-id"),
        }
        checks = [check(rule, r["content"], []) for rule in case.get("rubric") or []]
        out.update(score=sum(checks) / len(checks) if checks else None, reply=r["content"][:400])
        out["pass"] = all(checks)
        return out
    if name in ("tools", "voice"):
        tools = resolve(suite["tools"])
        msgs = [{"role": "system", "content": resolve(suite["system"])},
                {"role": "user", "content": case["prompt"]}]
        r = request(model, suite, msgs, suite["max_tokens"], run_id, {"tools": tools})
        msg = r["message"]
        if name == "tools":
            out = score_tools(case, tools, msg)
        else:
            text = msg.get("content") or ""
            checks = {rule["check"]: check(rule, text, msg.get("tool_calls") or [])
                      for rule in suite["rubric"]}
            out = {**checks, "words": word_count(text), "pass": all(checks.values())}
    elif name == "json":
        group = suite["groups"][case["group"]]
        msgs = [{"role": "system", "content": resolve(group["system"])},
                {"role": "user", "content": case["prompt"]}]
        extra = {"response_format": group["response_format"]} if "response_format" in group else None
        r = request(model, suite, msgs, group["max_tokens"], run_id, extra)
        out = score_json(case, group, r["message"].get("content") or "", r["finish"])
    elif name == "graph":
        r = request(model, suite, [{"role": "user", "content": render_graph(suite, case)}],
                    suite["max_tokens"], run_id)
        out = score_graph(case, r["message"].get("content") or "")
    elif name == "routing":
        return run_routing(model, suite, case, rep, run_id)
    elif name == "quality":
        r = request(model, suite, [{"role": "user", "content": case["prompt"]}],
                    case.get("max_tokens", suite["max_tokens"]), run_id)
        text = r["message"].get("content") or ""
        checks = [check(rule, text, r["message"].get("tool_calls") or []) for rule in case["rubric"]]
        out = {"score": sum(checks) / len(checks), "checks": checks, "pass": all(checks)}
    else:
        raise ValueError(f"unknown suite {name}")
    text = r["message"].get("content") or ""
    out.update(total_s=r["total_s"], finish=r["finish"], served_by=r["served_by"],
               completion_tokens=r["usage"].get("completion_tokens"),
               think_leak="<think>" in text, reply=text if name == "graph" else text[:400])
    return out


def spread(values: list) -> dict | None:
    vals = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not vals:
        return None
    return {"median": statistics.median(vals), "min": min(vals), "max": max(vals), "n": len(vals)}


def summarize_routing(cases: list) -> dict:
    """Per arm, each metric as a spread over repetitions (share of cases, or a mean per request)."""
    reps = max(len(c["reps"]) for c in cases)
    share = lambda xs: sum(xs) / len(xs) if xs else None
    mean = lambda xs: statistics.mean(xs) if xs else None
    out = {}
    arms = sorted({a for c in cases for r in c["reps"] for a in r["arms"]})
    for arm in arms:
        def rows(i, keep=lambda c, a: True):
            return [(c, c["reps"][i]["arms"][arm]) for c in cases
                    if i < len(c["reps"]) and arm in c["reps"][i]["arms"] and keep(c, c["reps"][i]["arms"][arm])]
        ok = lambda c, a: "error" not in a
        positive = lambda c, a: ok(c, a) and c["expect"] is not None
        none = lambda c, a: ok(c, a) and c["expect"] is None
        metrics = {
            "routing_acc": lambda i: share([a["correct"] for _, a in rows(i, ok)]),
            "routing_acc_direct": lambda i: share([a["direct_correct"] for _, a in rows(i, ok)]),
            "routable_acc": lambda i: share([a["correct"] for _, a in rows(i, positive)]),
            "none_acc": lambda i: share([a["correct"] for _, a in rows(i, none)]),
            "false_route": lambda i: share([a["routed"] for _, a in rows(i, none)]),
            "miss": lambda i: share([not a["routed"] for _, a in rows(i, positive)]),
            "wrong_entry": lambda i: share([a["wrong_entry"] for _, a in rows(i, positive)]),
            "decoy_hit": lambda i: share([a["decoy_hit"] for _, a in
                                          rows(i, lambda c, a: ok(c, a) and c.get("group") == "distractor")]),
            "valid_calls": lambda i: share([a["valid"] for _, a in rows(i, lambda c, a: ok(c, a) and a["calls"] > 0)]),
            "direct_calls": lambda i: sum(len(a["direct"]) for _, a in rows(i, ok)),
            "search_errors": lambda i: sum(a.get("search_errors", 0) for _, a in rows(i)),
            "invented_tools": lambda i: sum(a["invented_tools"] for _, a in rows(i, ok)),
            "invented_entries": lambda i: sum(a["invented_entry"] for _, a in rows(i, ok)),
            "hit_at_k": lambda i: share([a["hit"] for _, a in rows(i, lambda c, a: ok(c, a) and a.get("hit") is not None)]),
            "searches": lambda i: mean([a["searches"] for _, a in rows(i, ok)]),
            "turns": lambda i: mean([a["turns"] for _, a in rows(i, ok)]),
            "prompt_tokens": lambda i: mean([a["prompt_tokens"] for _, a in rows(i, ok)]),
            "completion_tokens": lambda i: mean([a["completion_tokens"] for _, a in rows(i, ok)]),
            "prompt_chars": lambda i: mean([a["prompt_chars"] for _, a in rows(i, ok)]),
            "latency_s": lambda i: mean([a["total_s"] for _, a in rows(i, ok)]),
            "failures": lambda i: sum("error" in a or a.get("max_turns", False) or a.get("think_leak", False)
                                      for _, a in rows(i)),
        }
        out[arm] = {k: spread([f(i) for i in range(reps)]) for k, f in metrics.items()}
        same = [len({a["chosen"] for r in c["reps"] for a in [r["arms"].get(arm)] if a and "error" not in a}) == 1
                for c in cases]
        out[arm]["consistency"] = share(same)
    return out


def summarize(suite: dict, cases: list) -> dict:
    reps = max(len(c["reps"]) for c in cases)
    per_rep = []
    for i in range(reps):
        row = [c["reps"][i] for c in cases if i < len(c["reps"]) and "error" not in c["reps"][i]]
        per_rep.append(sum(r.get("pass", False) for r in row) / len(cases))
    summary = {"pass_rate": spread(per_rep), "errors": sum("error" in r for c in cases for r in c["reps"])}
    flat = [r for c in cases for r in c["reps"] if "error" not in r]
    if suite["suite"] == "systems":
        for c in cases:
            ok = [r for r in c["reps"] if "error" not in r]
            summary[c["id"]] = {k: spread([r.get(k) for r in ok]) for k in
                                ("ttft_s", "decode_tps", "prefill_tps", "prompt_tokens", "total_s")}
            summary[c["id"]]["recall"] = spread([r.get("score") for r in ok])
    elif suite["suite"] == "tools":
        for k in ("right_tool", "valid_args", "args_match"):
            summary[k] = sum(bool(r.get(k)) for r in flat) / max(len(flat), 1)
        summary["invented_calls"] = sum(len(r.get("invented") or []) for r in flat)
        none = [r for c in cases if c["expect"]["tool"] is None for r in c["reps"] if "error" not in r]
        summary["no_tool_correct"] = sum(r["chosen"] is None for r in none) / max(len(none), 1)
    elif suite["suite"] == "voice":
        for k in ("no_tool", "nonempty", "max_words", "no_markdown"):
            summary[k] = sum(bool(r.get(k)) for r in flat) / max(len(flat), 1)
        summary["words"] = spread([r.get("words") for r in flat])
    elif suite["suite"] == "json":
        for k in ("caller_ok", "strict", "lenient", "shape", "expect_ok", "truncated"):
            summary[k] = sum(bool(r.get(k)) for r in flat) / max(len(flat), 1)
    elif suite["suite"] == "graph":
        e = [r for r in flat if r["task"] != "abstract"]
        a = [r for r in flat if r["task"] == "abstract"]
        tp, fp, fn = (sum(r[k] for r in e) for k in ("tp", "fp", "fn"))
        summary["precision"] = tp / (tp + fp) if tp + fp else None
        summary["recall"] = tp / (tp + fn) if tp + fn else None
        summary["f1"] = spread([r["f1"] for r in e])
        summary["invented"] = sum(r["invented"] for r in flat)
        summary["dismissed_hit"] = sum(r["dismissed_hit"] for r in e)
        typed = [r for r in e if "verb_ok" in r]
        summary["verb_ok"] = sum(r["verb_ok"] for r in typed) / max(sum(r["valid"] for r in typed), 1) if typed else None
        summary["verb_acc"] = sum(r["verb_hit"] for r in typed) / max(sum(r["tp"] for r in typed), 1) if typed else None
        ct, cf = ([c for r in e for c in r[k]] for k in ("conf_tp", "conf_fp"))
        summary["calibration_gap"] = statistics.mean(ct) - statistics.mean(cf) if ct and cf else None
        empty = [r for r in e if r["empty"]]
        summary["empty_ok"] = sum(r["proposals"] == 0 for r in empty) / len(empty) if empty else None
        mean = lambda xs: sum(xs) / len(xs) if xs else None
        summary["abs_recall"] = mean([r["abs_hit"] for r in a if r["abs_hit"] is not None])
        summary["abs_decoy"] = mean([r["decoy_hit"] for r in a if r["decoy_hit"] is not None])
        summary["abs_name_ok"] = mean([r["name_ok"] for r in a if r["name_ok"] is not None])
    elif suite["suite"] == "routing":
        summary["arms"] = summarize_routing(cases)
        summary["errors"] = sum("error" in a for c in cases for r in c["reps"] for a in r["arms"].values())
    elif suite["suite"] == "quality":
        summary["rubric"] = spread([statistics.mean(r["score"] for r in
                                    (c["reps"][i] for c in cases if "error" not in c["reps"][i]))
                                    for i in range(reps)])
    summary["latency_s"] = spread([r.get("total_s") for r in flat])
    summary["served_by"] = sorted({str(r.get("served_by")) for r in flat})
    if suite["suite"] == "routing":
        summary["served_by"] = sorted({str(x) for c in cases for r in c["reps"] for a in r["arms"].values()
                                       for x in a.get("served_by", [])})
    return summary


def cmd_run(args) -> None:
    build = json.loads(Path(args.build).read_text())
    missing = [f for f in BUILD_FIELDS if not build.get(f)]
    if missing:
        sys.exit(f"build file lacks {missing}: no result without the exact build")
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name in args.suite.split(","):
        suite = load_suite(name)
        reps = args.reps or suite["reps"]
        if "cases" not in suite:
            sys.exit(f"suite {suite['suite']} has no cases: set {suite.get('fixtures_env')} to a fixtures JSON")
        cases = suite["cases"]
        if suite["suite"] == "routing":
            if "catalog" not in suite:
                sys.exit("routing fixtures need a \"catalog\" list next to \"cases\"")
            prepare_routing(suite)
        if args.phase == "cold":
            if suite["suite"] != "systems":
                sys.exit("--phase cold runs the systems suite only")
            cases, reps = [c for c in cases if c["id"] == "ping"], 1
        run_id = f"{dt.datetime.now():%Y%m%d-%H%M%S}-{args.model}-{suite['suite']}-{args.phase}"
        before = json.loads(Path(args.host_before).read_text()) if args.host_before else snapshot()
        if args.phase == "warm":
            smoke(args.model, run_id)
        results = [{"id": c["id"], "expect": c.get("expect"), "group": c.get("group"), "reps": []} for c in cases]
        for rep in range(reps):
            for case, res in zip(cases, results):
                try:
                    out = run_case(args.model, suite, case, rep, run_id)
                except REQUEST_ERRORS as exc:
                    out = {"error": f"{type(exc).__name__}: {exc}"[:500], "pass": False}
                res["reps"].append(out)
                flag = "ok " if out.get("pass") else ("ERR" if "error" in out else "-- ")
                print(f"{flag} {suite['suite']}/{case['id']} rep {rep + 1}/{reps}", file=sys.stderr)
        if suite["suite"] == "routing" and suite.get("_catalog_sha256"):
            try:
                suite["_catalog_sha256_after"] = hashlib.sha256(Path(os.environ[suite["catalog_env"]]).read_bytes()).hexdigest()
            except OSError:
                suite["_catalog_sha256_after"] = "unreadable"
        summary = summarize(suite, results)
        served = [s for s in summary["served_by"] if s != "None"]
        mismatch = [s for s in served if s != build["model_id"]]
        result = {
            "schema": "model-bench/v1", "run_id": run_id, "model": args.model, "phase": args.phase,
            "tag": args.tag, "started": before.get("at") or now_iso(), "finished": now_iso(),
            "build": build, "suite": {"name": suite["suite"], "version": suite["version"],
                                      "file": suite["_file"], "sha256": suite["_sha256"],
                                      "fixtures_sha256": suite.get("_fixtures_sha256"),
                                      "tool_schema_sha256": suite.get("_tool_schema_sha256"),
                                      "catalog_sha256": suite.get("_catalog_sha256"),
                                      "catalog_sha256_after": suite.get("_catalog_sha256_after")},
            "sampling": suite["sampling"], "reps": reps, "host_before": before,
            "host_after": snapshot(), "served_by_mismatch": mismatch, "summary": summary,
            "cases": results,
        }
        path = RESULTS / f"{run_id}.json"
        path.write_text(json.dumps(result, indent=1, ensure_ascii=False))
        if mismatch:
            print(f"WARNING: served by {mismatch}, build says {build['model_id']}", file=sys.stderr)
        print(path)


# MARK: Report

def fmt(s: dict | None, digits: int = 1) -> str:
    if not s:
        return "–"
    m = f"{s['median']:.{digits}f}"
    return m if s["n"] == 1 or s["min"] == s["max"] else f"{m} [{s['min']:.{digits}f}–{s['max']:.{digits}f}]"


def pct(v) -> str:
    return "–" if v is None else f"{v * 100:.0f}%"


def cmd_report(args) -> None:
    runs: dict = {}
    for p in args.results:
        r = json.loads(Path(p).read_text())
        label = r["build"].get("label") or r["model"]
        runs.setdefault(label, {"build": r["build"]})[f"{r['suite']['name']}:{r['phase']}"] = r
    lines = ["# Model benchmark", "", "Medians over repetitions, [min–max] where they differ.", "",
             "## Builds", "", "| model | served by | runtime | weights | quant | ctx | hash |",
             "|---|---|---|---|---|---|---|"]
    for label, rs in runs.items():
        b = rs["build"]
        lines.append(f"| {label} | {b['model_id']} | {b['runtime']} {b['runtime_version']} | {b['weights']} "
                     f"| {b['quantization']} | {b['context']} | `{str(b['weights_hash'])[:12]}` |")
    lines += ["", "## Systems", "",
              "| model | cold load s | ping TTFT s | decode tok/s | prefill 2k tok/s | prefill 16k tok/s | recall 2k / 16k |",
              "|---|---|---|---|---|---|---|"]
    for label, rs in runs.items():
        w = (rs.get("systems:warm") or {}).get("summary") or {}
        c = (rs.get("systems:cold") or {}).get("summary") or {}
        cold = c.get("ping", {}).get("ttft_s")
        warm = w.get("ping", {}).get("ttft_s")
        load = f"{cold['median'] - warm['median']:.1f}" if cold and warm else "–"
        g = lambda case, k: w.get(case, {}).get(k)
        lines.append(f"| {label} | {load} | {fmt(g('ping', 'ttft_s'), 2)} | {fmt(g('decode', 'decode_tps'))} "
                     f"| {fmt(g('prefill-2k', 'prefill_tps'), 0)} | {fmt(g('prefill-16k', 'prefill_tps'), 0)} "
                     f"| {fmt(g('prefill-2k', 'recall'), 2)} / {fmt(g('prefill-16k', 'recall'), 2)} |")
    lines += ["", "## Behaviour", "",
              "| model | tools pass | right tool | valid args | invented | no-tool correct | voice pass | ≤40 words | no markdown | JSON caller-ok | strict | shape+expect | quality rubric |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for label, rs in runs.items():
        t = (rs.get("tools:warm") or {}).get("summary") or {}
        v = (rs.get("voice:warm") or {}).get("summary") or {}
        j = (rs.get("json:warm") or {}).get("summary") or {}
        q = (rs.get("quality:warm") or {}).get("summary") or {}
        pr = lambda s: fmt({k: (x * 100 if k != "n" else x) for k, x in s["pass_rate"].items()}, 0) + "%" if s.get("pass_rate") else "–"
        lines.append(f"| {label} | {pr(t)} | {pct(t.get('right_tool'))} | {pct(t.get('valid_args'))} "
                     f"| {t.get('invented_calls', '–')} | {pct(t.get('no_tool_correct'))} | {pr(v)} "
                     f"| {pct(v.get('max_words'))} | {pct(v.get('no_markdown'))} | {pct(j.get('caller_ok'))} "
                     f"| {pct(j.get('strict'))} | {pct(j.get('expect_ok'))} | {fmt(q.get('rubric'), 2)} |")
    graph = [(label, (rs.get("graph:warm") or {})) for label, rs in runs.items() if rs.get("graph:warm")]
    if graph:
        lines += ["", "## Graph", "",
                  "| model | precision | recall | F1 | invented | dismissed hit | empty ok | verb ok | verb acc | calibration gap | abstraction recall | decoy hit | name ok | pass |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for label, r in graph:
            g = r.get("summary") or {}
            pr = g.get("pass_rate")
            lines.append(f"| {label} | {pct(g.get('precision'))} | {pct(g.get('recall'))} | {fmt(g.get('f1'), 2)} "
                         f"| {g.get('invented', '–')} | {g.get('dismissed_hit', '–')} | {pct(g.get('empty_ok'))} "
                         f"| {pct(g.get('verb_ok'))} | {pct(g.get('verb_acc'))} "
                         f"| {'–' if g.get('calibration_gap') is None else format(g['calibration_gap'], '.2f')} "
                         f"| {pct(g.get('abs_recall'))} | {pct(g.get('abs_decoy'))} | {pct(g.get('abs_name_ok'))} "
                         f"| {pct(pr['median']) if pr else '–'} |")
    routing = [(label, rs["routing:warm"]) for label, rs in runs.items() if rs.get("routing:warm")]
    if routing:
        cols = (("routing_acc", "routing", "p"), ("routing_acc_direct", "routing incl. direct", "p"), ("routable_acc", "routable", "p"), ("none_acc", "none ok", "p"),
                ("false_route", "false route", "p"), ("miss", "miss", "p"), ("wrong_entry", "wrong entry", "p"),
                ("decoy_hit", "decoy hit", "p"), ("valid_calls", "valid calls", "p"), ("invented_tools", "invented tools", "n"),
                ("direct_calls", "direct calls", "n"), ("search_errors", "search errors", "n"), ("invented_entries", "invented entries", "n"), ("hit_at_k", "hit@k", "p"), ("searches", "searches", "f"),
                ("turns", "turns", "f"), ("prompt_tokens", "prompt tok", "d"), ("completion_tokens", "compl tok", "d"),
                ("latency_s", "latency s", "f"), ("failures", "failures", "n"), ("consistency", "consistent", "c"))
        lines += ["", "## Routing", "", "Medians over repetitions, [min–max]; per request, tokens and latency are summed over turns.", "",
                  "| model | arm | " + " | ".join(c[1] for c in cols) + " |", "|---|---|" + "---|" * len(cols)]
        for label, r in routing:
            for arm, m in sorted(((r.get("summary") or {}).get("arms") or {}).items()):
                cells = []
                for k, _, kind in cols:
                    v = m.get(k)
                    cells.append(pct(v) if kind == "c" else
                                 fmt({x: (y * 100 if x != "n" else y) for x, y in v.items()}, 0) + "%" if kind == "p" and v else
                                 fmt(v, {"n": 0, "f": 1, "d": 0}.get(kind, 1)))
                lines.append(f"| {label} | {arm} | " + " | ".join(cells) + " |")
    fx = {r["suite"].get("fixtures_sha256") for _, r in graph}
    mixed = [f"- graph results use {len(fx)} different fixtures files: not comparable"] if len(fx) > 1 else []
    rfx = {(r["suite"].get("fixtures_sha256"), r["suite"].get("tool_schema_sha256"), r["suite"].get("catalog_sha256"))
           for _, r in routing}
    if len(rfx) > 1:
        mixed.append(f"- routing results use {len(rfx)} different fixtures, tool-schema or catalog hashes: not comparable")
    moved = [f"- {label}: the live catalog.json changed or could not be read after the run" for label, r in routing
             if r["suite"].get("catalog_sha256_after") not in (None, r["suite"].get("catalog_sha256"))]
    warn = [*moved] + [f"- {label}: {k} served by {r['served_by_mismatch']}" for label, rs in runs.items()
            for k, r in rs.items() if k != "build" and r.get("served_by_mismatch")]
    host = [f"- {label} {k}: {', '.join(r['host_before'].get('warnings', []))}" for label, rs in runs.items()
            for k, r in rs.items() if k != "build" and r["host_before"].get("warnings")]
    if warn or host or mixed:
        lines += ["", "## Warnings", "", *warn, *host, *mixed]
    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).write_text(text)
    print(text)


# MARK: Selftest

def cmd_attach(args) -> None:
    path = Path(args.result)
    result = json.loads(path.read_text())
    result["host_after"] = json.loads(Path(args.host_after).read_text())
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False))


def selftest_routing() -> None:
    import yaml
    suite = yaml.safe_load((SUITES / "routing.v1.yaml").read_text())
    catalog, cases = suite["selftest_catalog"], suite["selftest_cases"]
    obj = lambda *req: {"type": "object", "required": list(req), "properties": {r: {"type": "string"} for r in req}}
    suite["_tools"] = {n: {"type": "function", "function": {"name": n, "description": "", "parameters": obj(a)}}
                       for n, a in (("catalog_search", "query"), ("catalog_get", "name"), ("catalog_workflow", "name"))}
    suite["catalog"] = catalog
    expect = {c["prompt"]: c["expect"] for c in cases}
    first = lambda e: e[0] if isinstance(e, list) else e
    call = lambda name, args, cid="c1": {"content": "", "tool_calls": [
        {"id": cid, "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}}]}
    text = {"content": "Plain answer."}
    state = {"hits": [], "model": None}

    def fake_request(model, suite_, messages, max_tokens, run_id, extra=None):
        offered = [t["function"]["name"] for t in extra["tools"]]
        msg = state["model"](offered, messages, expect[messages[1]["content"]])
        return {"message": msg, "finish": "stop", "usage": {"prompt_tokens": 100, "completion_tokens": 10},
                "total_s": 0.5, "served_by": "stub"}

    def fake_call(server, name, args):
        if state.get("err"):
            return "HTTP 500", True
        return json.dumps([{"name": n, "kind": "skill", "summary": "", "score": 1} for n in state["hits"]]), False

    def oracle(offered, msgs, want):
        if want is None:
            return text
        if "catalog_search" in offered and not any(m["role"] == "tool" for m in msgs):
            state["hits"] = [first(want)]
            return call("catalog_search", {"query": msgs[1]["content"]})
        return call("catalog_get", {"name": first(want)})

    def go(model, case, rep=0):
        state["model"] = model
        return run_routing("stub", suite, case, rep, "selftest")

    globals_ = globals()
    saved = globals_["request"], globals_["mcp_call"]
    globals_["request"], globals_["mcp_call"] = fake_request, fake_call
    try:
        for c in cases:
            r = go(oracle, c)
            assert r["pass"] and all(a["correct"] for a in r["arms"].values()), c["id"]
        r = go(oracle, cases[0])
        assert r["arms"]["upfront"]["turns"] == 1 and r["arms"]["tools"]["turns"] == 2 and r["arms"]["tools"]["searches"] == 1
        assert r["arms"]["tools"]["hit"] is True and r["arms"]["upfront"]["hit"] is None
        assert r["arms"]["tools"]["prompt_tokens"] == 200 and r["arms"]["tools"]["valid"]
        assert list(r["arms"]) == ["upfront", "tools"] and list(go(oracle, cases[0], 1)["arms"]) == ["tools", "upfront"]
        none = go(oracle, cases[3])["arms"]["tools"]
        assert none["correct"] and not none["routed"] and none["hit"] is None
        always = lambda o, m, w: call("catalog_get", {"name": "alpha-plan"})
        a = go(always, cases[3])["arms"]["upfront"]
        assert a["routed"] and not a["correct"] and not a["wrong_entry"]
        d = go(always, cases[2])["arms"]["upfront"]
        assert d["decoy_hit"] and d["wrong_entry"] and not d["correct"]
        ghost = go(lambda o, m, w: call("catalog_get", {"name": "zeta-ghost"}), cases[0])["arms"]["upfront"]
        assert ghost["invented_entry"] and ghost["wrong_entry"] and not ghost["correct"]
        tool = go(lambda o, m, w: call("turn_on_lights", {}) if not any(x["role"] == "tool" for x in m) else text, cases[0])["arms"]["tools"]
        assert tool["invented_tools"] == 1 and not tool["valid"] and not tool["routed"] and not tool["correct"]
        bad = go(lambda o, m, w: call("catalog_get", {"name": 5}), cases[0])["arms"]["upfront"]
        assert bad["invalid_calls"] == 1 and not bad["valid"] and bad["routed"] and not bad["correct"]
        assert [c["name"] for c in tool["trace"][0]["calls"]] == ["turn_on_lights"] and tool["trace"][1]["reply"] == "Plain answer."
        direct = go(lambda o, m, w: call("alpha-plan", {}), cases[0])["arms"]["upfront"]
        assert direct["direct"] == ["alpha-plan"] and not direct["correct"] and direct["direct_correct"] and not direct["routed"]
        nonedirect = go(lambda o, m, w: call("alpha-plan", {}), cases[3])["arms"]["upfront"]
        assert nonedirect["correct"] and not nonedirect["direct_correct"]
        wrongdirect = go(lambda o, m, w: call("beta-pour", {}), cases[0])["arms"]["upfront"]
        assert not wrongdirect["correct"] and not wrongdirect["direct_correct"]
        state["err"], state["hits"] = True, []
        failed = go(oracle, cases[0])["arms"]["tools"]
        assert failed["search_errors"] == 1 and failed["error"].startswith("search failed")
        badargs = go(lambda o, m, w: call("catalog_search", {}) if "catalog_search" in o and not any(x["role"] == "tool" for x in m) else text,
                     cases[0])["arms"]["tools"]  # the backend rejects empty arguments, which fail the schema: the miss stays scored
        state["err"] = False
        assert badargs["invalid_calls"] == 1 and badargs["search_errors"] == 1 and "error" not in badargs and not badargs["correct"]
        # a search whose arguments are not a JSON object still gets a tool reply, and the bad string is not resent
        seen: list = []

        def malformed(o, m, w):
            seen.append(list(m))
            return call("catalog_search", "{bad") if "catalog_search" in o and not any(x["role"] == "tool" for x in m) else text
        go(malformed, cases[0])
        again = [m for m in seen if any(x["role"] == "tool" for x in m)][0]
        assert again[-1]["role"] == "tool" and "invalid arguments" in again[-1]["content"]
        assert again[-2]["tool_calls"][0]["function"]["arguments"] == "{}"
        # one failed request is an error row for that case, never an exception that loses the run
        for exc in (ConnectionResetError("reset"), http.client.RemoteDisconnected("closed"), http.client.IncompleteRead(b"x"), IndexError("no choices")):
            def boom(o, m, w, exc=exc):
                raise exc
            row = go(boom, cases[0])
            assert all("error" in a and not a["correct"] for a in row["arms"].values()), repr(exc)
        dropped = summarize(suite, [{"id": "x", "expect": "alpha-plan", "group": "positive", "reps": [go(boom, cases[0])]}])
        assert dropped["errors"] == 2 and dropped["arms"]["tools"]["failures"]["median"] == 1
        directs = summarize(suite, [{"id": c["id"], "expect": c["expect"], "group": c["group"], "reps": [go(lambda o, m, w: call("alpha-plan", {}), c)]}
                                    for c in cases[:1]])["arms"]["upfront"]
        assert directs["direct_calls"]["median"] == 1 and directs["routing_acc_direct"]["median"] == 1 and directs["routing_acc"]["median"] == 0
        broken = [{"id": "x", "expect": "alpha-plan", "group": "positive", "reps": [
            {"arms": {"upfront": {"arm": "upfront", "error": "URLError: down", "correct": False}, "tools": failed}}]}]
        assert summarize(suite, broken)["errors"] == 2
        got = summarize(suite, broken)["arms"]["tools"]
        assert got["search_errors"]["median"] == 1 and got["failures"]["median"] == 1
        loop = go(lambda o, m, w: call("catalog_search", {"query": "x"}) if "catalog_search" in o else text, cases[0])["arms"]["tools"]
        assert loop["max_turns"] and loop["turns"] == suite["max_turns"] and not loop["routed"] and not loop["correct"]
        state["hits"] = ["delta-rule"]  # retrieval miss: the model still guesses right, with no hit
        lucky = go(lambda o, m, w: call("catalog_search", {"query": "x"}) if not any(x["role"] == "tool" for x in m)
                   else call("catalog_get", {"name": "alpha-plan"}), cases[0])["arms"]["tools"]
        assert lucky["correct"] and lucky["hit"] is False
        state["hits"] = ["alpha-plan"]  # selection miss: found, then the wrong entry loaded
        unlucky = go(lambda o, m, w: call("catalog_search", {"query": "x"}) if not any(x["role"] == "tool" for x in m)
                     else call("catalog_get", {"name": "beta-pour"}), cases[0])["arms"]["tools"]
        assert unlucky["hit"] is True and unlucky["wrong_entry"] and not unlucky["correct"]
        results = [{"id": c["id"], "expect": c["expect"], "group": c["group"],
                    "reps": [go(oracle, c, i) for i in range(2)]} for c in cases]
        mixed = summarize(suite, [{"id": c["id"], "expect": c["expect"], "group": c["group"],
                                   "reps": [go(always, c, i) for i in range(2)]} for c in cases])["arms"]["upfront"]
    finally:
        globals_["request"], globals_["mcp_call"] = saved
    near = lambda k, v: abs(mixed[k]["median"] - v) < 1e-9
    assert near("routing_acc", 0.2) and near("routable_acc", 1 / 3) and near("none_acc", 0) and near("false_route", 1)
    assert near("miss", 0) and near("wrong_entry", 2 / 3) and near("decoy_hit", 1) and near("valid_calls", 1)
    assert mixed["failures"]["median"] == 0 and mixed["invented_tools"]["median"] == 0
    summary = summarize(suite, results)
    t = summary["arms"]["tools"]
    assert t["routing_acc"]["median"] == 1 and t["false_route"]["median"] == 0 and t["consistency"] == 1
    assert t["hit_at_k"]["median"] == 1 and summary["served_by"] == ["stub"] and summary["errors"] == 0
    listed = [{"name": n, "inputSchema": obj("x"), "mcp_info": {"server_name": "catalog", "server_id": "sid1"}}
              for n in ("catalog_search", "catalog_get", "catalog_workflow")]
    listed.append({"name": "catalog_get", "inputSchema": obj("zzz"), "mcp_info": {"server_name": "web", "server_id": "sid2"}})
    got = routing_tools(suite, listed)
    assert sorted(got) == ["catalog_get", "catalog_search", "catalog_workflow"] and suite["_server_id"] == "sid1"
    assert got["catalog_get"]["function"]["parameters"]["required"] == ["x"]
    assert "catalog_search" in routing_tools(suite, [{"name": "catalog-" + n, "inputSchema": obj("x")}
                                                     for n in ("catalog_search", "catalog_get", "catalog_workflow", "search")])
    assert catalog_drift(catalog, catalog) == [] and catalog_drift(catalog, catalog[1:]) == ["alpha-plan"]
    assert catalog_drift(catalog, [{**e, "summary": "x"} for e in catalog]) == [e["name"] for e in catalog if e["routable"]]
    assert "delta-rule" not in upfront_prompt(suite, catalog) and "alpha-plan: Plan a garden" in upfront_prompt(suite, catalog)
    assert mcp_texts({"content": [{"type": "text", "text": "hi"}], "isError": True}) == ("hi", True)
    real, env = urllib.request.urlopen, dict(os.environ)
    os.environ.update(MODEL_BENCH_URL="http://stub", MODEL_BENCH_KEY="k")
    try:
        for exc in (urllib.error.URLError("down"), http.client.IncompleteRead(b"x"), TimeoutError("slow"), http.client.RemoteDisconnected("closed")):
            def hang(*a, exc=exc, **k):
                raise exc
            urllib.request.urlopen = hang
            text_, flagged = mcp_call("sid", "catalog_search", {"query": "x"})
            assert flagged and text_, repr(exc)
    finally:
        urllib.request.urlopen = real
        os.environ.clear()
        os.environ.update(env)
    build = {"label": "m", "model_id": "stub", "runtime": "r", "runtime_version": "1", "weights": "w",
             "weights_hash": "h", "quantization": "q", "context": 1}
    res = {"build": build, "model": "m", "phase": "warm", "suite": {"name": "routing", "fixtures_sha256": "f"},
           "host_before": {}, "served_by_mismatch": [], "summary": summary}
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "r.json").write_text(json.dumps(res))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_report(argparse.Namespace(results=[str(Path(tmp) / "r.json")], out=None))
    assert "## Routing" in buf.getvalue() and "| m | tools | 100%" in buf.getvalue(), buf.getvalue()
    for after in ("changed-hash", "unreadable"):
        moved = {**res, "label": "m2", "suite": {**res["suite"], "catalog_sha256": "a", "catalog_sha256_after": after}, "build": {**build, "label": "m2"}}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "r.json").write_text(json.dumps(moved))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cmd_report(argparse.Namespace(results=[str(Path(tmp) / "r.json")], out=None))
        assert "changed or could not be read after the run" in buf.getvalue(), after


def cmd_selftest(_) -> None:
    import yaml
    assert word_count("It's 8,849 m tall — about 29,032 ft.") == 7
    assert MARKDOWN.search("Tips:\n- sleep") and not MARKDOWN.search("Sleep at 10 pm, keep it dark.")
    assert parse_lenient('Sure: {"reframe": false, "question": ""} done') and not parse_strict('x {"a":1}')
    tools = resolve({"fixture": "prompts.v1.json", "key": "glass_tools"})
    msg = {"tool_calls": [{"function": {"name": "resume_session", "arguments": '{"session_id": 3}'}}]}
    s = score_tools({"expect": {"tool": "resume_session", "args": {"session_id": "^3$"}}}, tools, msg)
    assert s["pass"], s
    msg = {"tool_calls": [{"function": {"name": "resume_session", "arguments": '{"session_id": "3"}'}}]}
    assert not score_tools({"expect": {"tool": "resume_session"}}, tools, msg)["valid_args"]
    msg = {"tool_calls": [{"function": {"name": "turn_on_lights", "arguments": "{}"}}]}
    assert score_tools({"expect": {"tool": None}}, tools, msg)["invented"] == ["turn_on_lights"]
    assert python_tests("```python\ndef f(s):\n    return s == s[::-1]\n```", "f", [["aba", True]])
    assert len(filler("x", 2000, "NEEDLE", 0.5).split()) > 1400
    for path in sorted(SUITES.glob("*.yaml")):
        suite = yaml.safe_load(path.read_text())
        assert path.stem == f"{suite['suite']}.v{suite['version']}", path
        cases = suite.get("cases") or suite["selftest_cases"]
        assert len({c["id"] for c in cases}) == len(cases), path
    graph = yaml.safe_load((SUITES / "graph.v1.yaml").read_text())
    for case in graph["selftest_cases"]:
        render_graph(graph, case)
        if case["task"] == "abstract":
            good = [{"name": "Garden care", "kind": "concept", "member_ids": t, "rationale": "x"} for t in case["truth"]]
            if case["no_pattern"]:
                bad = [{"name": "Misc", "member_ids": [n["id"] for n in case["nodes"]]}]
            else:
                bad = [{"name": case["nodes"][0]["title"], "member_ids": case["truth"][0]}]
        else:
            rel = case.get("truth_verbs") or {}
            good = [{"id": i, "relation": rel.get(i), "reason": "x", "confidence": 0.9} for i in case["truth"]]
            bad = [{"id": "ghost", "reason": "x", "confidence": 0.9}]
        assert score_graph(case, json.dumps(good))["pass"], case["id"]
        assert score_graph(case, "Sure! " + json.dumps(good) + " Done.")["pass"], case["id"]
        assert not score_graph(case, json.dumps(bad))["pass"], case["id"]
        assert not score_graph(case, "no json here")["pass"], case["id"]
    dis = next(c for c in graph["selftest_cases"] if c["id"] == "edges-dismissed")
    s = score_graph(dis, json.dumps([{"id": "c4", "reason": "x", "confidence": 0.8},
                                     {"id": "c5", "reason": "x", "confidence": 0.7}]))
    assert s["dismissed_hit"] == 1 and not s["pass"] and s["conf_tp"] == [0.8] and s["conf_fp"] == [0.7], s
    typed = next(c for c in graph["selftest_cases"] if c["id"] == "typed-hit")
    s = score_graph(typed, json.dumps([{"id": "c8", "relation": "invents", "reason": "x", "confidence": 1}]))
    assert s["verb_ok"] == 0 and not s["pass"], s
    assert parse_array('{"proposals": [{"id": "c1"}]}') == [{"id": "c1"}] and parse_array("[]") == []
    selftest_routing()
    print("selftest ok")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("model")
    r.add_argument("--build", required=True)
    r.add_argument("--suite", default="systems,tools,voice,json,quality")
    r.add_argument("--reps", type=int)
    r.add_argument("--phase", choices=("warm", "cold"), default="warm")
    r.add_argument("--tag")
    r.add_argument("--host-before")
    at = sub.add_parser("attach")
    at.add_argument("result")
    at.add_argument("--host-after", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("results", nargs="+")
    rp.add_argument("--out")
    sub.add_parser("snapshot")
    sub.add_parser("selftest")
    args = ap.parse_args()
    if args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "report":
        cmd_report(args)
    elif args.cmd == "attach":
        cmd_attach(args)
    elif args.cmd == "snapshot":
        print(json.dumps(snapshot(), indent=1))
    else:
        cmd_selftest(args)


if __name__ == "__main__":
    main()
