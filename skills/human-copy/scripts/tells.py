#!/usr/bin/env python3
"""Flag mechanical tells of machine-sounding copy. Standard library only.

Usage: tells.py FILE   (or pipe text on stdin)
Exit status is 1 when any tell is found. A hit is a prompt to look, not proof.
"""
import re
import statistics
import sys

HYPE = {
    "seamless", "seamlessly", "powerful", "effortless", "effortlessly", "robust",
    "elevate", "unlock", "leverage", "empower", "delve", "tapestry", "pivotal",
    "showcase", "vibrant", "revolutionary", "cutting-edge", "game-changing",
    "supercharge", "streamline", "transform", "journey", "landscape", "holistic",
}
NOT_X_BUT_Y = [
    r"\b(?:is|are|was|were) not (?:just |only |merely )?[^.?!]{1,60}?[,;:\u2014\u2013-]+\s*(?:it|this|that|they|we)(?:'s|'re| is| are)\b",
    r"\b(?:isn't|aren't) (?:just |only |merely )?[^.?!]{1,60}?[,;:\u2014\u2013-]+\s*(?:it|this|that|they|we)(?:'s|'re| is| are)\b",
    r"\b(?:it|this|that)(?:'s| is) not (?:just |only |about )?[^.?!]{1,60}?[,;:\u2014\u2013-]*\s*(?:it|this|that)(?:'s| is)\b",
    r"\b(?:isn't|aren't|is not|are not) (?:just |only |merely )?(?:a |an |the )?[^.?!]{1,40}\.\s+(?:It|This|That|They|We)(?:'s|'re)\b",
    r"\bnot (?:just|only) [^.?!]{1,60}\bbut\b",
    r"\bmore than (?:just )?a\b",
]
CLOSERS = (r"^(because|after all|in the end|in summary|that's|and that's|ultimately)\b",)
VAGUE = [r"\bloved by\b", r"\btrusted by\b", r"\bmany (?:people|users|teams)\b", r"\bexperts (?:say|agree)\b"]


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


def words(s):
    return re.findall(r"[A-Za-z0-9'’-]+", s)


def main():
    text = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    hits = []

    for m in re.finditer(r"[\u2014\u2013]|(?<=\w) -- (?=\w)", text):
        line = text.count("\n", 0, m.start()) + 1
        hits.append((line, "dash", "em or en dash; use a comma, colon or a new sentence"))

    sents = sentences(text)
    lengths = [len(words(s)) for s in sents]
    run = 0
    for i, n in enumerate(lengths):
        run = run + 1 if n <= 4 else 0
        if run == 3:
            hits.append((0, "staccato", f"three short sentences in a row near: {sents[i][:40]!r}"))

    for pat in NOT_X_BUT_Y:
        for m in re.finditer(pat, text, flags=re.I):
            hits.append((text.count("\n", 0, m.start()) + 1, "not-x-but-y", m.group(0)[:70]))

    found_hype = [w for w in words(text.lower()) if w in HYPE]
    if found_hype:
        hits.append((0, "hype", f"{len(found_hype)} hype words: {sorted(set(found_hype))}"))

    for pat in VAGUE:
        for m in re.finditer(pat, text, flags=re.I):
            hits.append((text.count("\n", 0, m.start()) + 1, "vague", m.group(0)))

    for i, s in enumerate(sents):
        if s.endswith("?") and i == 0:
            hits.append((1, "question-hook", "opens with a question"))
        if s.endswith("!"):
            hits.append((0, "exclamation", s[:40]))
    if sents:
        last = sents[-1]
        if len(words(last)) <= 8 and any(re.match(p, last, flags=re.I) for p in CLOSERS):
            hits.append((0, "closer", f"aphoristic closer: {last!r}"))
        elif len(sents) > 3 and len(words(last)) <= 5:
            hits.append((0, "closer", f"very short final line: {last!r} (fine if it adds a fact; a tell if it restates)"))

    for m in re.finditer(r"\b([A-Z][a-z]+)\. ([A-Z][a-z]+)\. ([A-Z][a-z]+)\.", text):
        hits.append((text.count("\n", 0, m.start()) + 1, "triad", m.group(0)))
    for m in re.finditer(r"\b([A-Za-z]+), ([A-Za-z]+),? and ([A-Za-z]+)\b", text):
        if all(len(g) <= 8 for g in m.groups()):
            hits.append((text.count("\n", 0, m.start()) + 1, "triad?", m.group(0) + " (fine if it lists a real set of items; a tell if it is there for rhythm)"))

    spread = statistics.pstdev(lengths) if len(lengths) > 2 else 0
    print(f"sentences: {len(sents)}  mean words: {statistics.mean(lengths) if lengths else 0:.1f}  spread: {spread:.1f}")
    if len(lengths) > 4 and spread < 3:
        hits.append((0, "uniform-rhythm", f"sentence lengths barely vary (spread {spread:.1f})"))

    for line, kind, msg in sorted(set(hits)):
        where = f"line {line}" if line else "text"
        print(f"{where}: [{kind}] {msg}")
    print(f"{len(hits)} tells found")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
