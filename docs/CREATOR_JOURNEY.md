# Creator journey: a brief becomes reviewed text

This is an observed Agent-assisted workflow for one synthetic brief, not a user study or a finished-film demonstration. The creator supplies natural language. The Agent forms internal records; the creator does not write JSON. [The outcome receipt](evidence/creator-journey/outcome.json) records each stage and its limits.

## Brief and endpoint

The [original Chinese brief](evidence/creator-journey/brief.zh.txt) asks for one eight-second, 16:9 woodcut empty shot: a red scarf on a station bench after rain, a fixed side wide view, stillness, complete silence, no people or captions, and no media/platform/upload work. The endpoint is a prompt, not a film.

## What actually happened

1. Hermes beam-free produced the [internal intake](evidence/creator-journey/intake.json). Both the current JSON Schema and runtime validator accepted it. Actual compilation returned a draft with engineering PASS/READY, while delivery_readiness remained DRAFT_REVIEW_REQUIRED.
2. Codex planned the joint source closure and supplied all selected sources in full. The source-guided review spotted a real contradiction: the static task was still instructed by a template to complete a picture change. The [original review](evidence/creator-journey/review_initial_malformed.txt) also had a JSON quoting error and was not accepted as a usable review record.
3. Independent inspection exposed related default-boundary errors: an empty scene could blanket-ban clothing objects or an explicitly allowed offscreen voice. Four new regression cases failed before repair; a moving-empty-scene preservation case passed. Codex changed only the affected empty-scene defaults. All five new cases and 81 affected intent/style/state cases then passed. Old source plans were rejected as requiring replanning after the compiler change.
4. Hermes refined a woodcut material/ink proposal. Codex moved the control label out of creative text, recorded proposal provenance and translated the same proposal into Chinese; the locked style, scarf color, stillness, framing and silence were retained. This is disclosed operator assistance, not an unaided-model success claim.
5. A subsequent model reply said ready, but the actual evidence gate and formal CLI rejected it because source excerpts were absent from the originals. Exit 1 produced no Final. Targeted correction used literal current-source excerpts and fixed an asset-board rule being cited outside its scope. The [before-correction record](evidence/creator-journey/current_review.before_correction.json), [correction](evidence/creator-journey/review_correction.json) and [CLI trace](evidence/creator-journey/cli_trace.json) are preserved.
6. The [corrected bound review](evidence/creator-journey/bound_review.json) covered all current requirement IDs. The actual formal entry returned REVIEW_EVIDENCE_READY and independently verified supported constraints. It wrote the [recorded final text](evidence/creator-journey/13_Final_Prompt.md). Creative quality, media quality and generation authorization remained false.

The [source trace and complete captures](evidence/creator-journey/source_trace.json) support byte/excerpt checks. The original full-query and private process receipts are retained in local work evidence. Intake used a separate recorded run; the source review, refinement and citation correction reused the same actual Hermes review session after source-version checks.

## Reproduce a safe engineering draft

~~~bash
python scripts/compile_intent_delivery.py samples/woodcut_station_refined_intent.json --out out/creator-demo --draft
~~~

This replays the structured sample into a draft without a model key, LibTV or media generation. It is not a fresh natural-language model run or renewed creative approval. For a new creator task, load SKILL.md in an Agent host and supply the brief; the Agent must form current intent, select/read applicable sources and obtain new current-task review evidence.

The archived bound review is tied to catalog.snapshot.json and the recorded session/task/output. Copying it into a changed repository or session is not a supported way to approve a new Final. The ordinary no-review command remains blocked. A formal text result also does not verify a generated image/video, audience comprehension, source selection reliability across all future briefs or a full production workflow.
