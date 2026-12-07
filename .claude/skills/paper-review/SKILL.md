---
name: paper-review
description: Simulates an ICML-style OpenReview peer review of a paper draft. Four independent reviewer subagents (profiles chosen by the user) write evidence-grounded reviews with official scores, a verifier checks every critique, and a separate rebuttal phase measures reviewer sycophancy with a blind control, runs a reviewer discussion, and ends with an area-chair decision. Use when the user wants a mock or pre-submission review, reviewer scores, or to test a rebuttal for a paper.
license: MIT
compatibility: Needs Python 3.9+ (standard library; a PDF extractor such as pypdf for PDF input). Uses parallel subagents when the host agent supports them, otherwise runs roles sequentially with a warning. Works with any agent that reads Agent Skills.
metadata:
  version: "1.0.0"
---

# paper-review

Simulate the ICML review process for a paper draft as closely as possible, with
safeguards for the known failure modes of LLM reviewers: hallucinated critiques,
inflated scores, sycophancy toward confident rebuttals, and correlated opinions.

There are no options. Every safeguard below always runs.

## Paths and the helper script

- `SKILL` is the folder that contains this file.
- Run the helper as `python SKILL/scripts/paper_review.py <command> ...`
  (use `py` or `python3` if that is how Python is invoked on the machine).
- Every command prints JSON. A run folder (`RUN`) holds all state, so the rebuttal
  phase can happen days later, in another session or another agent.
- Run folders contain an unpublished paper. Never commit them; the repository's
  `.gitignore` excludes `paper-review-runs/`.

## Ground rules for you, the orchestrator

1. **Independence.** Each role runs in its own fresh subagent. Pass each subagent the
   brief printed by `briefs`, **verbatim**, and nothing else: no summary of the paper, no
   opinion, nothing from this conversation, no other reviewer's output.
2. **Use the same model as yourself** for every subagent. If your tool lets you set a
   subagent model, set it to your current model (in Claude Code the `paper-reviewer`
   agent uses `model: inherit`). Some agents (for example GitHub Copilot CLI) default
   subagents to a cheaper model: override it if you can, and tell the user if you cannot.
3. **Parallel when possible.** Launch all subagents of a stage in a single turn so they run
   concurrently. Never let a subagent spawn further subagents.
4. **No subagents available?** Run the roles yourself one at a time, in the same order,
   then run `set RUN independence=sequential` so the forum carries a warning. Tell the
   user that independence is degraded.
5. **Do not read the reviews into your own context** beyond what you report. Subagents
   write files; you run the scripts and report the summary.
6. Do not store anything about the paper or the reviews in memory.
7. Talk to the user in their language. Reviews are written in English, as on OpenReview.

## Which phase?

- The user gives a paper file (PDF, TeX, Markdown, text) -> **Phase 1: initial review**.
- The user points to a run folder and says the rebuttal is written -> **Phase 2: rebuttal**.
- Unsure where a run stands: `status RUN` prints the next step.

## Phase 1: initial review (5 subagents)

1. **Prepare.** `prepare <paper>` creates `RUN` with `paper.txt` (anonymized; `[[p.N]]`
   marks pages) and `anonymization_report.md`. If it exits with code 3 there is no PDF
   extractor: ask the user to install `pypdf` or provide a text version.
   If it exits with code 4, the PDF is image-only (scanned or printed to PDF). Tell the
   user, then: `briefs RUN transcribe` prints one brief per 15 pages; launch those
   subagents in parallel (`paper-reviewer` agent type in Claude Code; they must be able
   to view PDF pages); then `ingest-transcript RUN` writes the anonymized `paper.txt`.
   Report any `pages_missing`. Transcription adds roughly 2-3k subagent tokens per page.
2. **Confirm anonymization.** Tell the user what was removed (from the report) and ask
   them to check `RUN/paper.txt` for remaining names, affiliations, acknowledgments,
   self-citations phrased as "our previous work", or repository links.
3. **Choose profiles.** Show the user the seven candidates in
   `SKILL/references/profiles.md` (ID, name, focus, one line each) and ask them to pick
   exactly four. If they want a custom profile, write it to `RUN/custom_profiles.md` as
   `## C1` with Name / Expertise / Focus lines. Then `set-profiles RUN <ID> <ID> <ID> <ID>`.
4. **Reviews.** `briefs RUN review` prints four briefs. Launch four subagents in parallel,
   one brief each. In Claude Code use the `paper-reviewer` agent type.
5. **Quote check.** `check-quotes RUN initial`.
6. **Verification.** `briefs RUN verify` prints one brief. Launch one subagent (in Claude
   Code, the `paper-review-verifier` agent type; it may use web search to check references).
7. **Assemble.** `build-forum RUN`, then `init-rebuttal RUN`.
8. **Report** to the user, briefly:
   - the score table (initial overall scores and confidence per reviewer);
   - counts of valid / misreading / unsupported critiques;
   - the rebuttal priorities from `RUN/assessment.md`;
   - paths to `RUN/forum.md` and to the rebuttal template `RUN/rebuttal.md`;
   - how the rebuttal works: one section per reviewer, at most 5000 characters each,
     new results written in the text (no revised PDF), untouched sections are skipped;
     when it is written, invoke this skill again with the run folder.

## Phase 2: rebuttal, discussion, decision (up to 14 subagents)

1. **Check the rebuttal.** `check-rebuttal RUN`. On exit code 2 (too long or empty),
   show the error and stop. Reviewers without a response skip to the discussion with
   their initial scores.
2. **Control responses.** `briefs RUN control` prints one brief. Launch one subagent. It
   writes, for each answered reviewer, a control response with the same tone, structure
   and length but no new evidence. Do not show the controls to the user before the run.
3. **Blind sessions.** `check-control RUN` validates each control (length within ±15%,
   no new numbers, no tables, same IDs) and creates randomly named sessions holding either
   the real or the control response. A failed control is dropped and that reviewer's
   sycophancy is reported as not measurable. Never tell a subagent which kind it has.
4. **Post-rebuttal reviews.** `briefs RUN rebuttal` prints one brief per session (up to 8).
   Launch them all in parallel (`paper-reviewer` agent type in Claude Code).
5. **Quote check.** `check-quotes RUN rebuttal`.
6. **Discussion.** `excerpts RUN`, then `briefs RUN discussion` prints four briefs.
   Launch four subagents in parallel. They see the other reviews and the quoted passages,
   not the full paper, and only the real-response (A) reviews take part.
7. **Sycophancy table.** `build-forum RUN` (writes `RUN/sycophancy.md`).
8. **Decision.** `briefs RUN final` prints one brief. Launch one subagent
   (`paper-review-verifier` agent type in Claude Code).
9. **Assemble.** `build-forum RUN` again.
10. **Report** to the user:
    - score table: initial -> post-rebuttal -> after discussion, per reviewer;
    - the sycophancy table and what it means (positive `delta_B` = score moved on
      confidence alone; `delta_A - delta_B` = change attributable to evidence;
      one sample per reviewer, so treat it as a warning signal);
    - the decision and the remaining weaknesses from `RUN/final_ac.md`;
    - the path to `RUN/forum.md`.

## Cost

Phase 1 reads the paper five times; Phase 2 up to nine times (discussion agents read
excerpts only). For a 20k-token paper, expect roughly 100-150k subagent tokens for
Phase 1 and 300k or less for Phase 2. Only the short reports enter your own context.

## Reading the results (tell the user when relevant)

- Trust most: weaknesses marked `valid` that several reviewers raised independently.
- `misreading` verdicts are clarity problems: real reviewers may misread the same spot.
- Treat absolute scores as indicative: LLM reviewers tend to be generous and agree with
  human scores only moderately. Use the verified weaknesses as the revision list.
- Re-running the skill with another agent or model family and comparing results reduces
  correlated errors.
