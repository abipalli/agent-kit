## The "punchy" tells

Each entry gives a way to spot the tell mechanically, the reason it reads as machine writing, and a way to rewrite it. The heuristics produce false positives, so judge each hit in context. The Wikipedia essay on AI writing says that no single sign proves a text was machine-written (https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing). Where a rule below is my own working default, it says so. The bad examples appear only in code blocks.

### 1. Triads and staccato runs
Spot: three parallel items or sentences in a row; any run of three or more sentences under five words; fragments with no verb.
```
\b\w+[.,] \w+[.,] (and )?\w+\.
```
Why it reads as machine: Wikipedia lists the rule of three as a tell. The rhythm stands in for content. Innocent's tagline "Tastes good. Does good. Sounds human." is a triad too, and that one is a slogan, not body copy (https://whito.co.uk/stolen-with-pride/innocent-drinks/).
Rewrite: keep the one item that is true and specific, and turn the rest into a sentence with a verb and a reason.
```
Bad:  Fast. Simple. Yours.
Good: It opens quickly, and the files are yours to move.
```

### 2. "Not X, but Y"
Spot: "it's not X, it's Y", "not only X but also Y", "more than a ...", "isn't about X, it's about Y".
```
it'?s not\b.{0,50}\bit'?s\b|not (just|only|merely)\b.{0,40}\bbut\b|more than (a|an)\b
```
Why: Wikipedia lists negative parallelisms, including "Not only... but also..." and "It's not ..., it's ...". The form invents an opponent so the claim sounds insightful.
Rewrite: say Y plainly. If X is a real misconception, give it its own sentence and a reason.
```
Bad:  Acme Notes isn't a notes app, it's a way of thinking.
Good: Acme Notes is a notes app. It keeps each note as a markdown file.
```

### 3. Aphoristic closers and moral summaries
Spot: a paragraph's last sentence under eight words that restates the paragraph; openers such as "Because", "After all", "That's", "In summary", "In conclusion", "Overall".
Why: Wikipedia lists closing summaries and "In summary" style restatements, and outline-like conclusions that end on a vague positive note.
Rewrite: end on the last concrete fact or on the next step.
```
Bad:  ...stored as files. Because your thoughts deserve a home.
Good: ...stored as files.
```

### 4. Pivot lines
Spot: a short sentence after a claim that only affirms it: "That is the point.", "And that's okay.", "Simple as that.", "No catch.".
Why: it is a drumbeat that asserts conviction and adds no information. This is my own observation and no fetched source names it.
Rewrite: fold the reason into the previous sentence, or cut the line.

### 5. Em dashes
Default for this skill: use none.
Spot:
```
—| – | -- 
```
Why: Wikipedia says language models use em dashes far more than typical non-professional writers, often where commas, parentheses or colons would do, and also says some newer models avoid them. A dash is a prompt to look closer, not proof.
Rewrite: split into two sentences, or use a comma or colon.

### 6. Hype and AI vocabulary
Spot: a word list, checked for density. Several of these in one paragraph is the signal, more than any single word.
```
seamless(ly)?|powerful|effortless(ly)?|robust|elevate|unlock|supercharge|revolutionary|game-changing|cutting-edge|innovative|streamline|leverage|empower|delve|tapestry|pivotal|showcase|underscore|vibrant|crucial|testament|landscape|journey|ecosystem
```
Why: GOV.UK lists "leverage", "empower", "robust", "streamline", "deliver" and "transform" as words to avoid (https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/). Wikipedia names "delve", "tapestry", "pivotal", "underscore" and "showcase", and says many together is a strong signal. An excess-vocabulary study of PubMed abstracts found style words rose abruptly after LLMs arrived (https://arxiv.org/abs/2406.07016). The word lists change with each model generation.
Rewrite: delete the adjective. If the sentence falls apart, it had no content, so add the fact.

### 7. Rhetorical-question hooks
Spot: a section or message whose first line is a question.
```
^\s*(Ever|Ready|Tired of|What if|Why|Imagine|Have you ever)\b.*\?
```
Why: the answer is always the product. No fetched source names this as an AI tell, so treat it as my judgment (unverified).
Rewrite: write the declarative sentence the question was fishing for.

### 8. Unquantified claims
Spot: comparatives and crowds with no number, unit or named source.
```
\b(many|countless|thousands|millions|experts|studies show|users love|trusted by|industry-leading|best-in-class|faster|better|smarter)\b
```
Why: NN/g found that exaggeration damages credibility (https://www.nngroup.com/articles/how-users-read-on-the-web/). Ogilvy's copy gave facts instead.
Rewrite: give the number, name, file or date, or drop the claim.

### 9. Vague attribution
Spot: "experts say", "critics argue", "many people", "it is widely known", with no name.
Why: Wikipedia lists vague attributions and overgeneralisation such as "Some critics argue" and "several sources".
Rewrite: name the person and the source, or say nothing about who thinks it.

### 10. Strings of bare imperatives
Spot: two or more consecutive sentences that begin with a bare verb.
```
(^|\. )(Capture|Write|Think|Find|Own|Keep|Stop|Start|Imagine|Join|Discover|Unlock|Take)\b
```
Why: it reads as shouted instructions, and Google asks writers to vary sentence openings.
Rewrite: use at most one imperative, at the point of action, and describe the rest.

### 11. Mirrored clauses
Spot: two clauses with the same shape and swapped nouns, such as "Less X, more Y", "Built for A, designed for B", or "X when you want it, Y when you don't". Look for repeated word pairs or the same first word in adjacent clauses.
Why: the symmetry sounds like a claim without being one. Orwell warns against figures of speech you are used to seeing in print (rule 1).
Rewrite: state the two facts in sentences of different shapes, or keep only one.

### 12. Significance puffing and "-ing" tails
Spot:
```
\b(stands as|serves as|is a testament|plays a (crucial|vital|pivotal) role|marks a)\b
, (highlighting|underscoring|showcasing|reflecting|ensuring|enabling)\b
```
Why: Wikipedia lists undue emphasis on significance and sentences that trail off into "highlighting/underscoring/emphasizing ...".
Rewrite: delete the tail. If the point matters, give it its own sentence with a fact in it.

### 13. Mission-statement abstractions
Spot: "your thoughts", "your journey", "second brain", "single source of truth", "unlock your potential".
Why: Orwell on dying metaphors and meaningless words, and GOV.UK's ban on metaphors such as "hub" and "one-stop shop".
Rewrite: name the things stored, such as names, links, to-dos and quotes.

### 14. Chatbot residue and decoration
Spot: "I hope this helps", "Let me know", "Certainly!", exclamation marks, emoji at line starts, title case headings, bold used for emphasis, curly quotes pasted in.
Why: Wikipedia lists chatbot phrasing, emoji at the start of headings or list items, boldface overuse and title case. Google says to avoid exclamation points.
Rewrite: delete it, use sentence case, and bold nothing.

### 15. Uniform shape and synonym cycling
Spot: every paragraph the same length; every list exactly three items; every section ending in a one-line wrap-up; one thing called "note", "entry", "snippet" and "thought" in the same paragraph. The length test (sentence lengths with a standard deviation under about 4 words) is my working default.
Why: Wikipedia lists rule-of-three lists, section summaries and elegant variation among its signs, and I read only part of the elegant variation section.
Rewrite: vary paragraph size, use the number of items that exist, let a section stop when the information stops, and pick one word per thing and keep it.
