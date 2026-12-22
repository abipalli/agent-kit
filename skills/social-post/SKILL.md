---
name: social-post
model: balanced
effort: medium
description: "Write, edit or review LinkedIn and other social posts from a real case, then humanize and QA them. Use for \"write a post\", \"turn this case into a post\", \"review this draft\", \"is this post ready\", \"make it sound human\"."
metadata:
  calls: ["humanizer", "vault"]
---

# Social posts that work

Craft rules from an analysis of twelve strong AI-in-business LinkedIn posts, five that backfired, LinkedIn's 2026 ranking statements and B2B buyer surveys. LinkedIn first; the rules carry to X, Threads and Bluesky with length and format adapted. Examples: `references/examples.md` (read when choosing a type or checking a draft against a precedent).

Brand specifics (voice, audience, thesis, case library, permissions) are not in this skill. If the context pack has an addendum for it, apply it; also load the brand's vault project note.

## Pipeline

1. **Load context.** Run the `vault` skill: read its `README.md`, then the brand's project note. Tell the user which notes loaded. Vault content stays out of repos; only the facts a post uses reach the post.
2. **Gate.** Need a real story: who (anonymised), process, before, after, period, permission. Missing facts are asked for, never invented. Numbers that exist but are unconfirmed do not stop the draft: write as if they hold and list each in the Verify-before-publish table (step 6); publishing waits on that table, not on the prose.
3. **Pick a type** (below) and draft with the rules.
4. **Humanize.** Run the `humanizer` skill on the draft (embedded mode, text only). Pass the brand's past posts as a voice sample when available. Then verify it kept every number, label, period, error share, "what I haven't measured" line and the visual note; restore any loss.
5. **QA.** Run the checklist on the humanized text. Fix failures; re-humanize only changed lines.
6. **Return** the output format. Record new facts, cases and decisions in the vault note (replace stale facts, add a CHANGELOG line).

Orchestration (which role and model runs each stage) and batch variance (shape cards so a week of posts does not read as one template): `references/orchestration.md`. Read it when running more than one post.

## Eight rules

1. Write from your own work: specifics and a point of view. Generic posts get about 23% fewer impressions outside your network.
2. Carry knowledge or advice the reader can apply in their own business (61% of B2B buyers share content because it gives practical guidance).
3. Prove with specifics: one scene, before → after, over what period. State figures plainly; the post carries no confessions about data quality.
4. AI helps people; it doesn't replace them. Never "AI replaced N people".
5. Open with a scene or a number, not a question. First line under 40 characters.
6. 150–400 words, paragraphs of 1–3 sentences.
7. Own visual (photo, screenshot, document), not a link card.
8. Never ask for engagement: no "comment YES", code words, tagging for reach, pods.

Context rule: the reader has never heard of the brand, the client or the tool. Anonymising a client must not strip the context; describe them by need and give one everyday example of what the thing does.

## Post types

| # | Type | Outline | Case lens |
|---|------|---------|-----------|
| 1 | Scene and math | scene (one person, one task, minutes, frequency) → cost in owner's currency → what we did, plain words → what changed (labelled measured/pilot/estimate) → math the reader can redo → question about the same process in the reader's business | before/after, business outcome |
| 2 | What didn't work | first attempt and cost → real diagnosis → what changed (often scope cut) → numbers before/after. Own the mistake | what didn't work |
| 3 | Decision framework | first line names the reader's choice → 2–3 criteria → order of steps → own example where the plain option beat the fancy one | lessons from the field |
| 4 | What we gave to AI, what we kept | what AI does daily → what it isn't trusted with and why → a specific mistake → what it looks like for employee and customer | human + AI |
| 5 | They asked for X, needed Y | asked for → what we saw in the actual work → real cause → what we did and what changed. Only with an outcome | hidden bottleneck |
| 6 | A year later | what you wrote before → what happened since → what turned out wrong | none |

If the brand's case library tags lenses, use them to pick the type.

## Proof

- Write the story with its figures plainly and period, for example "over four weeks". Do not hedge or confess in the post: no "pilot", "estimate" or "measured" tags used as disclaimers, no "I haven't measured yet", no notes on data quality.
- Due diligence happens before publishing, in the Verify-before-publish table: every figure with its source, label (measured, pilot, estimate, projected) and what still needs confirming. The draft assumes the figures hold; publishing waits until each row is confirmed.
- Never turn a forecast or a quote into an achieved result. If a figure is an estimate by nature, say so as part of the story ("we estimated 13 to 24 months").
- Say what the AI isn't trusted with and where it got something wrong when that is part of the story.
- Answer the likely comment-section question up front ("did deals close?").
- Leave one takeaway: what we learned, stated as a fact about the work, not an order or a slogan.
- Client anonymous (industry, size, process). Name or client numbers only with permission.

## Red lines

- Engagement bait, code words, tagging for reach.
- "AI replaced N people", "digital employees", headcount-equivalent claims.
- Story before the result; projection presented as a result.
- Ending on a slogan or aphorism.
- Banned words: transform, empower, unlock, revolutionize, leverage, seamless, game-changing, cutting-edge, visionary. The humanizer's patterns apply too.
- Unicode "bold", emoji checklists, bait hashtags, a post that is only a link.
- Borrowed statistics without source; numbers without client, timeframe or method.
- AI writing the whole thing: idea, example and conclusion come from the founder's real material.

## Checklist (all pass before "ready")

1. First line: scene or number, under 40 characters, not a question.
2. One person, one process, one before → after number.
3. Every number sits in the Verify-before-publish table with source, label and period; the post text states no forecast as an achieved result and carries no data-accuracy hedges.
4. Says what AI isn't trusted with, or where it went wrong.
5. Ends on one concrete takeaway (what we learned), not a slogan, order, question or confession. Advice applicable to the reader's own business, and a stranger understands in the first three paragraphs who is speaking, what was built and for whom, with every term of art defined or replaced (cold-reader test: could a bakery owner retell it?).
6. 150–400 words, paragraphs of 1–3 sentences.
7. Own visual specified, free of private names.
8. No "AI replaced people" / "digital employees".
9. No engagement requests, code words, bait hashtags.
10. No banned words, no closing slogan, no remaining humanizer tells.
11. Client unidentifiable without permission; their numbers only with consent.
12. Sounds like the founder talking to another business owner.
13. Matches the profile headline.

## Cadence and measurement

- 2–3 posts a week to start; more doesn't lower per-post reach.
- No "golden hour" (about 8% of final views come in hour one). Reply to comments when there is something to add.
- Judge against your own past posts: saves, followers gained, comments per reaction. What matters most: messages from owners in the target segment.

## Output format

```
Type: <1–6> · Case: <id> · Vault notes: <paths loaded>
<post text, humanized>
Visual: <what to photograph/screenshot, what to redact>
Verify before publish: <table: figure or claim → source → label → what still needs confirming; publish blocked until every row is confirmed>
Humanizer: <tells removed, one line>
Open items: <facts or permissions missing; unmeasured claims>
Checklist: <failures only, or "all pass">
```

Drafts built on unapproved internal numbers carry "publish only after the founder approves". Never publish or post.
