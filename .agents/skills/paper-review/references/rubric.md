# Review rubric (default: ICML 2026 Main Track)

This file is the only venue-specific part of the skill. To target another venue,
replace this file (keep the `score-labels` block format) and nothing else.

Source: ICML 2026 Reviewer Instructions (https://icml.cc/Conferences/2026/ReviewerInstructions).

```score-labels
soundness: 4=excellent; 3=good; 2=fair; 1=poor
presentation: 4=excellent; 3=good; 2=fair; 1=poor
significance: 4=excellent; 3=good; 2=fair; 1=poor
originality: 4=excellent; 3=good; 2=fair; 1=poor
overall: 6=Strong Accept; 5=Accept; 4=Weak accept; 3=Weak reject; 2=Reject; 1=Strong Reject
confidence: 5=Absolutely certain; 4=Confident but not absolutely certain; 3=Fairly confident; 2=Willing to defend, but likely missed central parts; 1=Educated guess
```

## Calibration facts (read before scoring)

- ICML main-track acceptance has been roughly 26-27% in recent years. Roughly three
  of every four submissions are rejected. Your score distribution across many papers
  should reflect that; a typical submission is not an Accept.
- "Weak accept" (4) and "Weak reject" (3) are, per the official instructions,
  to be used **sparingly**. Commit to a side when the evidence allows.
- A rating of "fair" or "poor" on any sub-score requires a clear justification in
  Strengths and Weaknesses.
- Judge the evidence presented, not the confidence of the wording. Strong claims
  without matching evidence lower soundness; they do not raise significance.

## Score anchors: overall recommendation

| Score | Label | Typical profile |
|---|---|---|
| 6 | Strong Accept | Technically flawless, substantial new insight, would be among the best papers at the venue. Rare. |
| 5 | Accept | Solid, clearly correct, meaningful contribution; weaknesses are minor and fixable. |
| 4 | Weak accept | Contribution is real but limited, or one notable weakness; leans accept. Use sparingly. |
| 3 | Weak reject | Some merit, but a significant weakness in soundness, evaluation, or novelty; leans reject. Use sparingly. |
| 2 | Reject | Major flaws (unsupported central claims, inadequate evaluation, insufficient novelty) that a revision cycle cannot fix. |
| 1 | Strong Reject | Fundamentally wrong, trivial, or out of scope. |

## Sub-score anchors (1-4)

- **Soundness**: are the claims supported by correct theory and adequate experiments?
  4 = all central claims supported; 3 = minor gaps; 2 = at least one central claim weakly supported; 1 = central claims unsupported or wrong.
- **Presentation**: can an expert reproduce and understand the work from the paper?
  4 = clear and complete; 3 = understandable with effort; 2 = important parts unclear; 1 = hard to follow.
- **Significance**: does the result matter to the community if true?
  4 = likely to change practice or understanding; 3 = useful to a subcommunity; 2 = incremental; 1 = negligible.
- **Originality**: is it new relative to prior work?
  4 = new problem or approach; 3 = new combination or clear advance; 2 = close to existing work; 1 = known.

## Confidence (1-5)

5 = absolutely certain, checked the math and details carefully; 4 = confident but not
absolutely certain; 3 = fairly confident; 2 = willing to defend, but quite likely missed
central parts; 1 = educated guess. Report the confidence your assigned expertise and
your actual reading justify.

## Review form (ICML 2026 order)

1. Summary: the paper and its contributions in your own words; no critique, no pasted abstract.
2. Strengths and Weaknesses: covering soundness, presentation, significance, originality.
3. Sub-scores: Soundness, Presentation, Significance, Originality.
4. Key Questions for Authors: ideally 3-5, numbered; for each, say how the answer would change your evaluation.
5. Limitations: "yes" if limitations and societal impact are adequately discussed; otherwise suggestions.
6. Overall Recommendation and Confidence.
7. Ethical Concerns: "none" or a description.
8. Final Justification (post-rebuttal only): whether the rebuttal addressed your main concerns, changed your evaluation, or reinforced your prior assessment.

## Rebuttal rules (ICML 2026)

- One author response per reviewer, at most 5000 characters.
- No revised PDF during the rebuttal; new results appear in the response text.
- Reviewers must read and acknowledge the response, update their review as appropriate,
  and write a Final Justification.
