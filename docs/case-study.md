# Case study: keeping a creative handoff accountable

## Problem and intended users

A filmmaker may request a five-second vertical paper-cut shot with a fixed overhead camera and rain only. A handoff can preserve the duration but lose the camera, style, silence requirements or requested endpoint. Storyboard review also needs causal reasoning: a receiver taking an object is different from a giver initiating a handover. The skill supports those creative tasks as well as planning for production.

Independent filmmakers and creative agent operators are a target-user hypothesis. No interviews, observed user study or production-effect statistics are claimed here.

## Requirements and workflow

The creator uses natural language. The Agent forms an internal task record, distinguishes user facts from proposals and chooses the appropriate endpoint: script/review, assets, storyboard, prompts, reverse analysis or separately authorized production. Python interfaces expose that internal handoff for reproducibility; they do not transfer JSON-entry work to the creator.

The accepted design requires all library domains to enter the consideration step. The Agent selects relevant full sources and exceptions, records short task-grounded choices, checks their application to the actual artifact, and leaves unresolved work as a draft. All-domain consideration is not an instruction to load every book on every task.

## Iteration observed in this release

| Observed problem | Change | Check and remaining limit |
| --- | --- | --- |
| Baseline compilation could create a Final with engineering PASS/READY without current reading/review evidence | Actual delivery entry now creates Draft by default; a current review record is required for Final | Missing-review CLI and task/output/source/session tampering regressions; consistency is not proof of comprehension |
| New creative keys could disappear from the internal handoff | Unknown creative fields now raise a validation error | Dedicated unknown-field tests; Agent extraction of a natural-language brief still needs review |
| LibTV and a digest test used one machine's paths | Resolve explicit environment/PATH/home executable and repository-relative test path | Mocked adapter/resume cases and real relocated offline demo; live LibTV was not executed |
| Fidelity regression imported a helper that was absent | Added narrowly scoped graph mutations and replaced private fixtures with labelled synthetic graphs | Regression evaluates the manifest's scale/schema/lineage failures; no film reconstruction claim |
| Publication material mixed private paths, historical evidence and uncertain licensing | Normalised public paths, kept original private hashes, added rights ledger and notices | Recovery-index hash verification and local publication scan; owner clearance remains necessary |

The first diagnostic full-suite attempt failed because existing tests still expected an unconditional Final and default CLI success. Those rendering/constraint tests were migrated to explicit drafts without removing their semantic assertions. Separate tests now enforce the final-delivery boundary. Failed raw runs remain in the private work evidence; the public verification receipt describes the final candidate only.

## Second observed iteration: a stationary scarf

A natural-language request for a still, silent woodcut empty shot revealed three overly broad defaults in the prompt compiler: requesting picture change; excluding clothing even when the scarf was a prop or excluding explicitly allowed offscreen speech; and requesting undeclared human voice. The [creator journey](CREATOR_JOURNEY.md) retains the original draft and the actual failed review. Minimal empty-scene wording repairs preserve declared objects, action and sound boundaries. Five focused regressions cover static and moving scenes, props and offscreen/unspecified voices; four failed before repair and all five passed after it.

The review itself failed too: a ready reply quoted text absent from the source. The formal CLI rejected it without writing Final. Targeted source/scope corrections led to an actual evidence-reviewed text result. Operator normalization and the immutable evaluated source version are disclosed; this is not evidence of autonomous all-library selection or finished media. [Related work](RELATED_WORK.md) separately explains overlap and scope without borrowing other projects' results.

## Architecture and trade-offs

Natural-language intake remains an Agent responsibility. Structured validation protects explicit supported values and provenance; it cannot guarantee that the Agent captured everything. A static source catalog makes unregistered/changed files visible, while applicability and dependency reading require Agent judgement. Current review evidence binds the task, source captures, choices and actual output; it does not score artistic quality.

The original filmmaking studio scope is retained. The offline prompt compiler is a reproducible demonstration of one endpoint, not a replacement definition of the project. Platform execution, media review and finishing require their own authorization and evidence. A text critique need not become a film-generation job.

## Evaluation and next step

See [DEMO.md](DEMO.md), [EVALUATION.md](EVALUATION.md) and the [verification receipt](evidence/verification.json). Automated regressions are real software evidence. The bounded synthetic cross-mode evaluation in EVALUATION.md retains failed first drafts and clearly labelled independent revisions; it does not establish autonomous creative reliability. A future creator review should test whether the workflow preserves all requirements without unnecessary questions, and whether selected craft choices improve an actual artifact. That study has not been performed.

## Contribution and DI connection

The owner confirms independent development using AI-assisted coding. The [contribution ledger](CONTRIBUTIONS.md) records observed decisions and assistance; detailed personal reflection remains unsupplied. The design connects human creative requirements to system interfaces (iConnect) and to narrative, camera, sound and media handoffs (iMedia). This is an application framing, not an official assessment. The [official programme page](https://isd.hkust.edu.hk/academics/meng-in-design-intel/) describes the clusters and permits portfolio links such as GitHub repositories.
