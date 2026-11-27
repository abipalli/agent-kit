---
name: ui-review
description: "Strict UI lane for a review: judge anything a person sees (screens, components, styles, copy, motion) against Apple-grade simplicity, focus and cleanliness, with render evidence. Use for \"ui review\" or inside a broader review of visible changes."
---

# UI Review

A review lane for any change a person will see: apps, sites, surveys, emails. It judges the
result the way Apple's design team would: does it earn its place, is it calm, is it obvious. It
runs beside correctness and design-language review, never instead of them.

If the context pack has an addendum for this skill (house tokens, motion rules, brand), apply it.
It adds to the rubric and wins where they disagree.

## The bar

Ship only what you would be proud to put in front of someone who has never seen it. Simplicity is
not fewer features on the screen. It is having decided what matters and removing the rest.

## Rubric

Score each line pass, fail or not applicable, with evidence from a render. No evidence, no pass.

1. **One thing per screen.** A single primary action, visually obvious in under a second. A second competing action is a fail.
2. **Subtraction.** Name the three things you would remove first. If nothing can go, say why. Every element, label, border, icon, shadow and sentence must do work.
3. **Hierarchy.** At most three type sizes and two weights on a screen. Importance reads from size, weight and space, not from colour or decoration.
4. **Space and rhythm.** One spacing scale. Consistent margins, gutters and alignment edges. Breathing room is part of the design, not leftover.
5. **Colour restraint.** The accent appears once per view, for the primary action or the selection. Colour never carries meaning alone.
6. **Words.** Plain, short, human. Say what the thing is or does; no explaining the interface to the person. Delete any sentence a calm label could replace.
7. **Deference.** Content leads; chrome recedes. Controls look like what they do and sit where the hand expects them.
8. **Direct manipulation and feedback.** Every tap answers at once and visibly. State changes are obvious and reversible. Nothing important is hidden behind a gesture.
9. **Motion.** It explains cause and effect or it is removed. One curve, short, never looping, instant under Reduce Motion.
10. **Every state designed.** First run, empty, loading, error, offline, long text, many items, small screen, large text. A raw error string or a blank hole is a fail.
11. **Touch and access.** 44 pt targets, readable contrast (4.5:1 text), full keyboard and screen-reader path, Dynamic Type.
12. **Details.** Pixel alignment, optical balance, consistent corner radii and icon weights, no clipped or truncated text, no layout jump on state change.
13. **Consistency.** The same thing looks and behaves the same everywhere in the product. A new pattern needs a reason.
14. **Honesty.** No dark patterns, no inflated claims, no promise the code does not keep.

## How to review

1. Render the real thing at phone width (390 and 320) and desktop width, light and dark. Look at
   every state, not only the happy path. Look at the images, do not infer from code.
2. Fill the rubric. Quote the evidence: a measured value, a screenshot path, a line of text.
3. Give a verdict: **Ship** (nothing to remove, nothing to fix), **Fix then ship** (list), or
   **Rethink** (the idea of the screen is wrong; say what it should be).
4. List "remove first": up to three things whose deletion improves the screen.
5. Report findings in the calling review's format: severity, `file:line` where known, two to four
   plain sentences, the smallest change.

Severity: **Critical** when a person is confused, misled or blocked, or the verdict is Rethink.
**Warning** when the screen is cluttered, inconsistent or off the rhythm. **Suggestion** for
polish. A finding with no render evidence is dropped.

## What this lane does not do

It does not judge code correctness, performance or security. It does not invent features. It does
not ask for decoration. When in doubt it asks to remove.
