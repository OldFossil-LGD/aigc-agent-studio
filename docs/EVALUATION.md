# Evaluation: evidence and limits

## What is measured now

The automated suite checks software behavior: structured intent validation, explicit supported constraint semantics, camera/style/sound/state propagation, graph contracts, source planning and read evidence, final-delivery gating, path resolution, and synthetic graph fidelity. The [verification receipt](evidence/verification.json) identifies actual commands, environment and outcomes. The [demo receipt](evidence/demo.json) contains one successful engineering draft and two expected rejections.

New review-gate cases bind a task, canonical output, catalog, full current source captures and decisions. They reject missing or dismissed mandatory domains, generic rationale without task grounding, missing requirements, false source/output excerpts, partial captures, wrong sessions and changed tasks/outputs. A positive fixture reaches REVIEW_EVIDENCE_READY while keeping creative_quality_verified, media_quality_verified and generation_authorized false. These are mechanical fixtures, explicitly not evidence of a model's reading comprehension.

The fidelity manifest uses synthetic nodes and edges to expose over/under-building, schema mismatch and missing lineage. Its cases do not measure visual/narrative similarity or prove a platform replica. The original private project fixtures are not distributed.

## Baseline and iteration

The baseline entry could label a prompt Final with engineering PASS/READY and no current source/decision review. The missing-review regression now requires a draft and nonzero default CLI exit. The fidelity regression formerly stopped at a missing helper import; the standalone CLI now runs its manifest. Machine-specific path use was replaced with environment/PATH/home resolution and repository-relative test paths. Unknown creative fields now fail validation.

The private work evidence retains red/green trials, unsuccessful Hermes attempts and an early failing full-suite diagnostic. Targeted test counts overlap and are not added to the full-suite total. Warnings are recorded rather than hidden. A configured CI matrix is not counted as a remotely executed check.

## Bounded cross-mode text evaluation actually performed

[Fixed briefs](evidence/cross-mode/briefs.json), [original Hermes drafts](evidence/cross-mode/hermes_first.json), [rework outputs](evidence/cross-mode/hermes_rework.json), [explicitly Codex-reviewed revisions](evidence/cross-mode/codex_reviewed.json), [source versions](evidence/cross-mode/source_versions.json) and [independent audit](evidence/cross-mode/audit.json) are retained. The cases cover a stylized empty shot, silence versus no-dialogue, fixed two-person framing, active handover, physical state continuity, two-shot story/editing/sound, limited copy reversal and local self-take review.

The first outputs were generated without the later audit feedback. Codex supplied complete routed source bundles, so this is a bounded source-guided evaluation, not a demonstration of autonomous all-library discovery. It exposed real errors: fragments were implicitly moved back to a table; a two-shot cut was placed at shot2's end; several source/output excerpts were paraphrases rather than literal evidence. Targeted Hermes rework improved the text but retained some evidence-format errors; one job returned empty text with exit1. Those failures were not overwritten or counted as success. Codex then made labelled independent revisions, including the two cases without usable rework output.

The actual [evidence-gate run](evidence/cross-mode/gate_results.json) accepted seven independently revised text records for evidence consistency. The limited-reverse case remained rejected because actual accessible copy data was missing. This is the expected bounded rejection, not an eighth completed workflow. Every result keeps creative_quality_verified, media_quality_verified and generation_authorized false. Source captures contain exact bytes supplied in the recorded queries; that proves consistency, not model attention or comprehension. Archived catalog bindings are evaluation evidence, not approvals reusable after source/task/output changes.

A separate eight-case [local-review revision probe](evidence/cross-mode/local_review_revision.json) retains active handover versus self-take, already clear possession, sealed-glass impossibility, ambiguous envelope identity and unique-object boundaries. It is synthetic text evidence, not playback or audience testing.

## Observed creator journey and regressions

[The creator journey](CREATOR_JOURNEY.md) follows one actual synthetic natural-language brief through Hermes intake, schema/runtime validation, compilation, source review, correction and a successful formal text endpoint. Codex selected/supplied the sources, made scoped code repairs, normalized proposal metadata and independently checked the result. This is an assisted completion observation, not an unaided model score or a real-user study.

A static woodcut empty shot exposed template instructions for picture change and related empty-scene defaults. Four regression cases failed before repair; the moving-empty-scene preservation case already passed. All five then passed, and 81 affected cases passed (overlapping counts). Actual [red](evidence/empty-scene-regression/empty_scene_all_red.txt), [green](evidence/empty-scene-regression/empty_scene_green.txt) and [affected-suite](evidence/empty-scene-regression/targeted_after_fix.stderr.txt) logs are retained. A model's ready self-report with absent source quotations was actually rejected: formal CLI exit 1, no Final. Targeted literal-source corrections then produced REVIEW_EVIDENCE_READY and a recorded Final with creative/media/generation claims still false. Raw failed text, corrections, actual command traces, source captures and the historical catalog snapshot are retained together. That archived approval is not valid for a changed source tree, session, task or output.

## Creator study protocol (not yet performed)

Use approved or synthetic briefs spanning: text-only storyboard review; character performance and active handover; a stylized empty shot with sound exclusions; a multi-shot state change; lighting/material choices; local rework; reverse analysis with limited access. For each brief:

1. Independently list explicit user locks, proposals, unresolved facts and the requested endpoint.
2. Have the Agent consider all domains, choose applicable full sources/dependencies/exceptions, and produce its task-bound decisions and actual artifact. Do not provide a fabricated review receipt.
3. A creator reviews whether every applicable requirement is preserved, sources actually support choices, irrelevant rules were dismissed for good reasons, and questions do not repeat known facts.
4. Deliberately mutate the task, source capture and final text; check that the relevant evidence/semantic gate catches inconsistency. Record misses as well as correct rejections.
5. Assess causal clarity, creative usefulness and unnecessary constraints separately from machine status. If media is absent, label motion/contact/sound effects unverified. Media evaluation requires separately approved generation and actual playback.

Record brief IDs, source versions, artifacts, independent annotations and unresolved disagreements. No sample count, success rate, audience benefit, cost reduction or finished-film score is reported before collecting that evidence. The workflow cannot guarantee private model thinking or eliminate all superficial reasoning; it makes missing records and several inconsistencies detectable.

## Comparison boundary

The Agent skill adds context routing and craft workflow instructions to the engineering tools; a raw compiler invocation exercises only declared structured inputs. A source catalog improves discoverability, but selected metadata is not equivalent to full source reading. No head-to-head benchmark against another creative system, unassisted creator or film model was conducted. [Related work](RELATED_WORK.md) compares inspected upstream documentation with implemented local features. It remains a scope/design comparison, not superiority or an upstream runtime result.
