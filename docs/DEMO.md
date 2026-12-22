# Reproduce the offline demo

This is a real CLI run of one prompt-only endpoint of the filmmaking skill. It is not a generated film, a UI mockup or a live platform test. The English brief is synthetic; current compiler labels and boilerplate remain partly Chinese. The creator-facing workflow uses natural language with an Agent; this sample exposes the internal structured interface for technical inspection.

## Setup and successful draft

From the project root, after installing requirements in your Python environment:

~~~bash
python scripts/compile_intent_delivery.py samples/papercut_empty_shot_intent.en.json --out out/demo --draft
~~~

[Actual run receipt](evidence/demo.json) records a clean Python virtual environment and a relocated folder whose name contains spaces. The R2 run uses a fresh requirements-only virtual environment, system-only PATH and an explicitly absent LibTV binary. Output text, status values and exit codes are unchanged. [Actual generated draft](evidence/13_Draft_Prompt.md) is saved without rewriting its content.

Observed: exit 0; gate_status PASS; contract_status READY; verification_status PASS; delivery_readiness DRAFT_REVIEW_REQUIRED. File 13_Draft_Prompt.md exists; 13_Final_Prompt.md does not. The draft contains the five-second 9:16 setting, paper-cut style, fixed overhead view, upper-right negative space and rain-only instruction.

Inspect these outputs locally:

- 01_production_contract.json: values and source/lock provenance.
- 04_prompt_packages.jsonl: canonical prompt packages.
- 12_intent_delivery_package.json: current draft status and review evidence boundary.
- 13_Draft_Prompt.md: actual copyable draft, explicitly labelled as such.
- 14_delivery_verification.json: independent supported-constraint check.

The English source is [the sample](../samples/papercut_empty_shot_intent.en.json). The validator checks declared supported semantics; it does not decide whether the imagined shot is aesthetically successful.

## Missing review is blocked

~~~bash
python scripts/compile_intent_delivery.py samples/papercut_empty_shot_intent.en.json --out out/review-required
~~~

Observed exit 1 and DRAFT_REVIEW_REQUIRED. A draft is available for review, but no current Final is written. Valid formal review is documented in [delivery-review.md](../references/delivery-review.md). Unit tests use mechanical receipts to exercise the positive and tamper paths; those fixtures are not a filmmaker's approval.

## Invalid input is explained

For a small negative example, save this as out/invalid-intent.json:

~~~json
{"intent_format":"intent-handoff/v1","unexpected_camera_rule":"unhandled requirement"}
~~~

~~~bash
python scripts/compile_intent_delivery.py out/invalid-intent.json --out out/invalid-output --draft
~~~

Observed exit 2: intent handoff invalid: unmapped task fields: unexpected_camera_rule; use declared decisions/constraints or keep unresolved. Neither a Draft nor a Final is delivered. Do not silently move unknown creative requirements into audit metadata: they belong in declared decisions/constraints or remain unresolved.

## What to review

Check the actual text against the brief, not just the PASS field. A deliberate camera, sound, duration or provenance mutation should fail the relevant regression. Review [EVALUATION.md](EVALUATION.md) for that automated scope and the separate, still-needed creative evaluation. No model request, LibTV write, media generation, ignition, upload or paid platform probe is part of these commands.
