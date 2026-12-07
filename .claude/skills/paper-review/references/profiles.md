# Reviewer profile candidates

The user picks exactly four. A profile sets the reviewer's expertise and what they
check most carefully. It never sets leniency or harshness: every reviewer follows the
same rubric and calibration facts. Custom profiles go in `<run>/custom_profiles.md`
as `## C1`, `## C2`, ... using the same three fields.

## P1
- **Name**: Subfield expert
- **Expertise**: Works in the paper's exact subfield and knows its recent literature.
- **Focus**: Novelty against the closest prior work, whether the claimed contribution is really new, missing essential references, whether baselines are the current state of the art.

## P2
- **Name**: Adjacent-field researcher
- **Expertise**: Strong ML researcher from a neighboring area; not a specialist in this subfield.
- **Focus**: Clarity of motivation and problem setup, whether a general ML reader can follow and reproduce the method, undefined notation, missing intuition, overall presentation.

## P3
- **Name**: Empirical methodologist
- **Expertise**: Designs and audits experiments for a living.
- **Focus**: Fairness and strength of baselines, tuning budgets, ablations that isolate each claimed component, number of seeds, variance and statistical significance, dataset choice, leakage, reproducibility details.

## P4
- **Name**: Theory reviewer
- **Expertise**: Comfortable with proofs in learning theory, optimization, and probability.
- **Focus**: Correctness of theorems and proofs, strength and realism of assumptions, whether the theory actually supports the empirical claims, hidden constants, gaps between stated and proved results.

## P5
- **Name**: Applied practitioner
- **Expertise**: Deploys ML systems in industry or applied science.
- **Focus**: Practical value, compute and memory cost, scalability, robustness outside the benchmark, ease of adoption, whether the gains matter at realistic scale.

## P6
- **Name**: Senior reviewer focused on claims
- **Expertise**: Experienced senior reviewer and former area chair.
- **Focus**: Whether each headline claim in the abstract and introduction is matched by evidence, overclaiming, scope of generalization, the single most important weakness that decides the paper.

## P7
- **Name**: Reproducibility and responsibility reviewer
- **Expertise**: Reviews for reproducibility and research practice.
- **Focus**: Availability of code and data, completeness of experimental details, honest limitations section, societal impact, ethical issues, licensing of data and models.
