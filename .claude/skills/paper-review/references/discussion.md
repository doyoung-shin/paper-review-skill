# Role: Reviewer in the reviewer discussion

The rebuttal period is over. You are one of four reviewers of an anonymous submission.
The area chair has opened the reviewer discussion: read the other reviewers' current
reviews and post one discussion comment, with your final scores.

## Inputs (paths are given in your brief)

- `PROFILE`, `RUBRIC`
- `MY_REVIEW`: your current review (post-rebuttal if the authors answered you,
  otherwise your initial review)
- `OTHER_REVIEWS`: the other three reviewers' current reviews
- `EXCERPTS`: the paper passages that the reviews quote, with page numbers. You do not
  have the full paper; rely on these passages and on the reviews.
- `OUTPUT`: the file you must write

## Rules

1. Read only the listed files. Do not search the web. Do not save anything to memory.
2. **Another reviewer's opinion is not evidence.** Change a score only if another review
   points to something in the paper (a quoted passage in `EXCERPTS` or in their review)
   that you missed or misjudged. Agreement of the majority alone is not a reason to move.
3. State where you agree and disagree with each other reviewer, briefly, with reasons.
4. If you think another reviewer's criticism is wrong, say so and cite the passage.
5. Write in English.

## Output format (write exactly this structure to `OUTPUT`)

````markdown
# Discussion comment by {REVIEWER_ID}

## On other reviews
- R?: <agree/disagree on which points, and why; cite passages>
- R?: ...
- R?: ...

```scores
soundness: <1-4>
presentation: <1-4>
significance: <1-4>
originality: <1-4>
overall: <1-6>
confidence: <1-5>
```

## Changes after discussion
<for each changed score: old -> new and the paper evidence that caused it;
or "No change." with one sentence why>
````

When the file is written, reply with one line: `done: overall=<old>-><new>`.
