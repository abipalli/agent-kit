#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Build graph suite cases from a Machina vault and its truth files.

    graph-fixtures.py VAULT TRUTH_DIR OUT.json [--seed 7] [--candidates 10] [--per-task N]
    graph-fixtures.py --test

TRUTH_DIR holds *.json files: {"edges": [{from, to, relation}], "clusters": [{members}],
"decoys": [[titles]], "dismissed": [{from, to}]}, titles as in the vault (file stem).
Edges, clusters and dismissals come only from TRUTH_DIR; typed links are stripped from prompts.
"""
import hashlib
import json
import random
import re
import sys
from pathlib import Path

import yaml

WORD = re.compile(r"[a-z0-9]{3,}")
WIKI = re.compile(r"\[\[([^\]|#]+)(?:[^\]]*)\]\]")


def node_id(title: str) -> str:
    return "n" + hashlib.sha256(title.encode()).hexdigest()[:10]


def read_note(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    meta, body = {}, text
    if text.startswith("---\n"):
        head, _, body = text[4:].partition("\n---")
        meta = yaml.safe_load(head) or {}
        body = body.lstrip("-\n")
    urls = meta.get("urls") or []
    url = urls[0] if urls else None
    url = url.get("url") if isinstance(url, dict) else url
    body = WIKI.sub(lambda m: m.group(1).strip(), body).strip()
    shown = "\n".join(x for x in [f"# {path.stem}", f"<{url}>" if url else "", body] if x)
    return {"title": path.stem, "kind": meta.get("kind") or "note", "text": shown,
            "words": set(WORD.findall(shown.lower()))}


def load(vault: Path, truth_dir: Path):
    notes = {p.stem: read_note(p) for p in sorted(vault.rglob("*.md")) if ".machina" not in p.parts}
    pack = vault / ".machina/schema/pack.json"
    rels = json.loads(pack.read_text())["relations"] if pack.exists() else []
    inverse = {}
    for r in rels:
        inv = r["slug"] if r.get("symmetric") else r.get("inverse_slug")
        if inv:
            inverse[r["slug"]], inverse[inv] = inv, r["slug"]
    truth = {"edges": [], "clusters": [], "decoys": [], "dismissed": []}
    for f in sorted(truth_dir.glob("*.json")):
        t = json.loads(f.read_text())
        for k in truth:
            truth[k] += t.get(k) or []
    missing = {e[s] for e in truth["edges"] + truth["dismissed"] for s in ("from", "to")} \
        | {m for c in truth["clusters"] for m in c["members"]} | {m for d in truth["decoys"] for m in d}
    missing -= notes.keys()
    if missing:
        sys.exit(f"truth names notes not in the vault: {sorted(missing)[:10]}")
    return notes, inverse, truth


def build(notes: dict, inverse: dict, truth: dict, seed: int = 7, k: int = 10) -> list:
    rng = random.Random(seed)
    nbr, typed, dis = {}, {}, {}
    for e in truth["edges"]:
        a, b, rel = e["from"], e["to"], e.get("relation")
        nbr.setdefault(a, set()).add(b)
        nbr.setdefault(b, set()).add(a)
        if rel:
            typed.setdefault(a, {})[b] = rel
            if rel in inverse:
                typed.setdefault(b, {}).setdefault(a, inverse[rel])
    for d in truth["dismissed"]:
        dis.setdefault(d["from"], set()).add(d["to"])
        dis.setdefault(d["to"], set()).add(d["from"])
    verbs = sorted(set(inverse) | {r for t in typed.values() for r in t.values()})

    def snippet(t):
        return {"id": node_id(t), "snippet": notes[t]["text"][:240]}

    def candidates(t, pos, neg):
        # ponytail: word overlap stands in for the engine's ANN; swap in embeddings if distractors are too easy
        rest = sorted((n for n in notes if n != t and n not in pos and n not in neg and n not in nbr.get(t, ())),
                      key=lambda n: (-len(notes[n]["words"] & notes[t]["words"]), n))
        picked = list(pos) + list(neg)
        picked += rest[:max(0, k - len(picked))]
        rng.shuffle(picked)
        return [snippet(n) for n in picked]

    cases = []
    for t in sorted(nbr):
        pos = sorted(nbr[t])[: k // 2]
        neg = sorted(dis.get(t, set()) - set(pos))[:2]
        base = {"note": {"id": node_id(t), "text": notes[t]["text"]},
                "candidates": candidates(t, pos, neg),
                "truth": [node_id(p) for p in pos], "dismissed": [node_id(n) for n in neg]}
        cases.append({"id": f"edges-{node_id(t)}", "task": "edges", **base})
        out = {p: r for p, r in typed.get(t, {}).items() if p in pos}
        if out:
            cases.append({"id": f"typed-{node_id(t)}", "task": "edges_typed", **base, "verbs": verbs,
                          "truth_verbs": {node_id(p): r for p, r in out.items()}})
    clustered = {m for c in truth["clusters"] for m in c["members"]}
    others = sorted(set(notes) - clustered)
    for i, c in enumerate(truth["clusters"]):
        extra = rng.sample(others, min(2, len(others)))
        members = c["members"] + extra
        rng.shuffle(members)
        cases.append({"id": f"abstract-{i}", "task": "abstract", "no_pattern": False,
                      "nodes": [{"id": node_id(m), "kind": notes[m]["kind"], "title": m,
                                 "snippet": notes[m]["text"][:240]} for m in members],
                      "truth": [[node_id(m) for m in c["members"]]]})
    for i, d in enumerate(truth["decoys"]):
        cases.append({"id": f"decoy-{i}", "task": "abstract", "no_pattern": True, "truth": [],
                      "nodes": [{"id": node_id(m), "kind": notes[m]["kind"], "title": m,
                                 "snippet": notes[m]["text"][:240]} for m in d]})
    for c in cases:
        ids = {x["id"] for x in c.get("candidates") or c["nodes"]}
        assert {i for g in ([c["truth"]] if c["task"] != "abstract" else c["truth"]) for i in g} <= ids, c["id"]
        assert not set(c.get("dismissed") or []) & set(c["truth"] if c["task"] != "abstract" else []), c["id"]
    return cases


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        v, t = Path(d, "v"), Path(d, "t")
        (v / "A").mkdir(parents=True)
        t.mkdir()
        notes = {"Basil": "kind: topic\nlinks: {related: ['[[Mint]]']}", "Mint": "", "Tomato": "",
                 "Thyme": "", "Taxes": "", "Bike": ""}
        for name, head in notes.items():
            (v / "A" / f"{name}.md").write_text(f"---\n{head}\n---\n{name} grows in pots. See [[Mint]].\n")
        (t / "a.json").write_text(json.dumps({
            "edges": [{"from": "Basil", "to": "Mint", "relation": "related"},
                      {"from": "Tomato", "to": "Basil", "relation": "supports"}],
            "clusters": [{"members": ["Basil", "Mint", "Thyme", "Tomato"]}],
            "decoys": [["Taxes", "Bike", "Thyme"]], "dismissed": [{"from": "Basil", "to": "Taxes"}]}))
        cases = build(*load(v, t), k=4)
        assert build(*load(v, t), k=4) == cases, "not deterministic"
    kinds = [c["task"] for c in cases]
    assert kinds.count("edges") == 3 and kinds.count("abstract") == 2 and "edges_typed" in kinds, kinds
    basil = next(c for c in cases if c["id"] == f"edges-{node_id('Basil')}")
    assert basil["dismissed"] == [node_id("Taxes")] and len(basil["candidates"]) == 4
    assert "links" not in basil["note"]["text"] and "[[" not in basil["note"]["text"]
    print("selftest ok")


def main(argv):
    if argv[:1] == ["--test"]:
        return selftest()
    if len(argv) < 3:
        sys.exit(__doc__)
    opts = dict(zip(argv[3::2], argv[4::2]))
    notes, inverse, truth = load(Path(argv[0]).expanduser(), Path(argv[1]).expanduser())
    seed = int(opts.get("--seed", 7))
    cases = build(notes, inverse, truth, seed, int(opts.get("--candidates", 10)))
    if "--per-task" in opts:
        n, rng, keep = int(opts["--per-task"]), random.Random(seed), set()
        for t in ("edges", "edges_typed", "abstract"):
            pool = [c["id"] for c in cases if c["task"] == t]
            keep |= set(rng.sample(pool, min(n, len(pool))))
        cases = [c for c in cases if c["id"] in keep]
    Path(argv[2]).expanduser().write_text(json.dumps({"cases": cases}, ensure_ascii=False, indent=1))
    counts = {k: sum(c["task"] == k for c in cases) for k in ("edges", "edges_typed", "abstract")}
    print(f"{len(notes)} notes -> {len(cases)} cases {counts}")


if __name__ == "__main__":
    main(sys.argv[1:])
