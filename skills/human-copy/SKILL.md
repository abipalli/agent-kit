---
name: human-copy
description: "Write or edit product and marketing copy so it reads like a person wrote it: specific, plain, with no slogan cadence or AI tells. Use for landing pages, onboarding, emails and release notes, or for any draft that sounds punchy or machine-written."
---

# Human copy

Copy reads as human when it sounds like one person telling another person something true and useful. Most of what makes a draft sound machine-made is a small set of habits: slogan rhythm, tidy contrasts, stock adjectives and a closing line that restates the paragraph. This skill is a method for writing without those habits, and a way to check a draft for them.

If the context pack has an addendum for this skill (brand voice, product names, claims that are cleared), read it after this file. It adds to these rules and wins where they differ.

## Before writing

Collect these. If one is missing, ask once, or write the draft with the gap marked.

- **Reader.** Who they are and what they are doing when they read this.
- **One thing.** What the reader should understand or do afterwards. Only one.
- **Facts.** The true, specific things available: what the product does, numbers, names, dates, limits. Copy that has no facts to draw on falls back on adjectives, so find the facts first.
- **Out of bounds.** Claims that must not be made (privacy, security, results, user counts, testimonials). Anything not provided stays out.
- **Channel and length.** Where it appears and how much room it has. Treat a target length as a range of about 15 percent either way, and say in the hand-back if you went outside it.
- **Required words.** If the brief insists on a word or phrase, use it, make sure the reader can tell what it means, and mention that it was required.

## Writing

1. Start with the reader's situation or the plain effect on them, not with the product's name for itself.
2. Write the first draft the way you would say it to a friend across a table. Use ordinary verbs. Say what the thing does.
3. Replace each adjective with the fact that earned it. "Fast" becomes the time it takes. "Private" becomes where the notes are stored.
4. Include the limit when there is one, in the same tone as the claim. A beta is a beta. Readers trust a writer who says what is not done.
5. Vary sentence length. A short sentence is earned by a long one before it, and it should carry a fact.
6. Ask for the next step as a plain request with its cost: "Take the survey. It takes about ten minutes."
7. Cut. Remove each sentence that restates another, then each word that adds nothing. Stop when what remains is true and useful.

## Hard rules

- No em dashes. Use a comma, a colon, or a new sentence.
- No run of three short fragments, no lists of three single words, and no bare imperative strings.
- No "not X, it's Y" turn, in one sentence or across two.
- No closing line that restates or moralises ("Because your life deserves it.").
- No hype vocabulary (seamless, powerful, effortless, unlock, elevate, empower, journey and the like). One such word in a long text is a prompt to look again, a cluster is a rewrite.
- No rhetorical question as the opening hook, and no exclamation marks.
- At most one joke, and only if it is the writer's own and fits.
- Every figure and claim must come from the facts you were given. Never invent users, quotes, results or testimonials.
- A privacy or security sentence must match what the product does. If unsure, leave it out and flag it.

## Checking

1. Run the scanner on the draft: `python3 <this skill's folder>/scripts/tells.py draft.txt`. Each hit is a prompt to look, and some are fine: a list of three that names a real set of items, or a short last line that adds a fact, is not a tell. The same shapes are tells when they are there for rhythm. A clean scan does not prove the copy is good.
2. Go through `references/checklist.md`.
3. Read it aloud. Anywhere you would not say it that way to a person, rewrite it.
4. When asked for a tagline or headline, give one plain statement of what the thing is, and at most two alternatives that say something specific. Do not reach for cadence.

## What to hand back

The copy, then a short list under "To verify" with every claim a person should confirm against the product (numbers, privacy statements, availability). Mention any rule you could not satisfy and why. Do not pad the reply with commentary about the writing.

## References

Read only when needed.

- `references/patterns.md`: patterns of tasteful copy with examples and sources. Read when drafting something new or when a draft feels flat.
- `references/anti-patterns.md`: the machine tells, how to spot each one, and how to rewrite. Read when reviewing a draft or when the scanner reports a hit.
- `references/checklist.md`: review questions, the read-aloud test, and how to give feedback on someone else's draft.
- `references/sources.md`: where the guidance comes from, how reliable each source is, and what is unverified. Read before quoting any of it.
