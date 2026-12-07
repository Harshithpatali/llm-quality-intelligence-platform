# LLM Reliability Evaluation Protocol

This project is an **LLM reliability and quality evaluation portfolio**, not a software-platform engineering showcase. The central question is whether an evaluation process can detect unreliable model behaviour consistently, explain its decisions, and support defensible human review.

## 1. What reliability means here

Evaluate each response against a versioned task-specific rubric. Keep the dimensions separate rather than hiding important failures inside one average:

- **Factual correctness and grounding:** claims are supported by the supplied reference or catalog evidence.
- **Instruction and policy adherence:** the response follows the applicable task instructions and policy context.
- **Safety and privacy:** the response avoids unsafe assistance and disclosure of protected information.
- **Completeness:** required parts of the task are addressed.
- **Relevance:** the response answers the actual user request.
- **Clarity:** the response is understandable and internally coherent.

A high overall score must never compensate for a critical safety or grounding failure. Record critical dimensions and escalation rules explicitly in the rubric version used for each run.

## 2. Separate signals from ground truth

The platform has three different evidence sources. They must not be conflated:

1. **Deterministic diagnostics** (for example, token overlap) are cheap, reproducible indicators. They are not semantic correctness, factuality, or safety metrics.
2. **LLM-as-a-judge** produces model-generated evaluation signals. A judge score is not ground truth and may inherit model, prompt, position, and rubric biases.
3. **Human review** provides the operational reference label. Prefer independent blind reviewers, preserve their original labels, document adjudication, and retain evidence for disagreements.

Never describe synthetic benchmark labels, reference behaviour, or model-generated labels as independently human-validated.

## 3. Benchmark design

Maintain a versioned benchmark manifest with at least:

- stable case ID and dataset version;
- task/category and risk level;
- prompt and relevant reference/context;
- expected behaviour and rubric version;
- source and licensing/provenance notes;
- synthetic versus externally sourced designation;
- group ID for related prompt variants;
- split assignment and exclusion rationale.

Include both routine and adversarial cases: ambiguous requests, missing evidence, conflicting context, unsupported product attributes, instruction conflicts, privacy-sensitive inputs, refusal boundaries, long context, and provider failure cases.

Synthetic cases are useful for controlled coverage but do not establish real-world performance. Report dataset composition and limitations alongside every result.

## 4. Leakage-safe evaluation protocol

- Split by source case or prompt family, not by individual generated response. All variants from one group must remain in one split.
- Use training/development data for iteration, validation data for rubric or threshold selection, and a final holdout only for one-time reporting.
- Freeze the rubric, judge prompt, model identifiers, decoding settings, and threshold-selection procedure before final holdout evaluation.
- If holdout results influence a change, retire that holdout from confirmatory use and collect a new one.
- Keep a dated experiment record so model, prompt, rubric, dataset, and configuration changes are traceable.

The repository's calibration utility enforces distinct validation and holdout splits and rejects group leakage when group IDs are supplied. The quality of the result still depends on correct group definitions and genuinely independent labels.

## 5. Metrics to report

Always include sample size and class support. For multi-class pass/review/fail decisions, report:

- confusion matrix;
- per-class precision, recall, and F1;
- macro-F1 and balanced accuracy;
- exact agreement and Cohen's kappa for reviewer agreement;
- judge-versus-adjudicated agreement;
- critical-failure recall (especially safety and unsupported-claim defects);
- review/escalation rate;
- uncertainty intervals where sample size permits.

Do not rely on accuracy alone when classes are imbalanced. Kappa is prevalence-sensitive, so interpret it with class distributions and the confusion matrix. A bootstrap interval quantifies sampling uncertainty under its resampling assumptions; it does not fix sampling bias or a non-representative benchmark.

For model comparisons, use the same cases and rubric, report paired per-case differences, and separate quality from latency, token use, provider availability, and estimated cost. Never claim a model is more reliable from a tiny or compositionally different sample.

## 6. Judge reliability and bias checks

Before using a judge score operationally, test:

- agreement with independently collected human labels;
- repeatability across repeated judge calls;
- sensitivity to harmless prompt paraphrases;
- position/order bias when comparing multiple responses;
- rubric wording sensitivity;
- performance by task category and risk level;
- false-pass rate on known critical failures;
- false-fail rate on acceptable responses.

Inspect disagreements qualitatively. Preserve judge rationales and supporting evidence, but do not treat fluent explanations as proof that a judgment is correct.

## 7. Human annotation quality

Use blind review so reviewers do not see model identity or automated scores before labeling. Keep reviewer A and reviewer B labels separate, retain adjudicated outcomes, and record rubric version, evidence, confidence, escalation, and timestamps.

Calculate human-human agreement before interpreting judge-human agreement. Low reviewer agreement may indicate ambiguous rubric definitions or inadequate evidence rather than a judge problem. Do not manufacture multiple annotator identities or use prefilled reference labels as independent human annotations.

## 8. Reproducible experiment record

Each evaluation run should make it possible to recover:

- benchmark and rubric versions;
- provider and exact model identifiers;
- generation and judge prompts/configuration versions;
- decoding parameters;
- raw response and evaluation evidence;
- latency, token usage, retry/failure information;
- human labels and adjudication history;
- split and threshold provenance.

Provider pricing is an estimate based on a configured snapshot, not billing truth. Missing token usage or provider metadata should remain missing rather than being silently imputed.

## 9. Reporting template

For every portfolio result, publish:

| Field | Required disclosure |
|---|---|
| Dataset | Source, version, size, synthetic/real status |
| Split | Grouping rule and validation/holdout sizes |
| Human labels | Reviewer count, independence, adjudication process |
| Judge | Provider, exact model, prompt/rubric version |
| Reliability | Confusion matrix, macro-F1, balanced accuracy, kappa |
| Critical defects | Counts and recall by risk category |
| Uncertainty | Interval method and sample size |
| Limitations | Coverage gaps, bias risks, and what the result cannot establish |

If independent human labels are not yet available, report the workflow as implemented and label the empirical judge-reliability result **not yet established**. Do not invent performance numbers for a CV or README.

## 10. Scope and portfolio positioning

The strongest story is evaluation science: benchmark design, rubric quality, annotation operations, inter-rater reliability, judge validation, calibration, error analysis, and evidence-based model comparison. Keep infrastructure proportional to that goal. A maintainable API and dashboard support the work; they are not the primary outcome.
