# DI Optimization Report

## 1. Project Snapshot

AIGC Agent Studio is an Agent skill and Python tool repository for filmmaking: script development and review, assets, storyboards, prompts, sound/editing planning, reverse analysis and local rework, with optional platform production adapters. The Agent takes natural-language briefs; JSON is an internal handoff and technical demonstration interface. Python 3.10+ and jsonschema are the project dependencies. The offline demo does not need model keys or LibTV.

Target users are independent filmmakers and creative Agent operators, a design hypothesis without user-study claims. The most relevant application framing is iConnect (creative needs connected to technical interfaces) and iMedia (narrative, image, sound and production handoffs). These are our interpretations of the [official programme](https://isd.hkust.edu.hk/academics/meng-in-design-intel/), not an HKUST assessment. The supplied [checklist](HKUST_DI_GitHub_Optimization_Checklist.md) is a self-preparation standard.

Real evidence: [observed creator journey](docs/CREATOR_JOURNEY.md), [source-backed related work](docs/RELATED_WORK.md), [complete checklist disposition](docs/CHECKLIST_STATUS.md), [runnable demo and expected rejections](docs/DEMO.md), [actual generated draft](docs/evidence/13_Draft_Prompt.md), [software verification](docs/evidence/verification.json), [design iteration](docs/case-study.md), and [evaluation boundaries](docs/EVALUATION.md). The owner confirms independent AI-assisted development; copyright and public-release scope remain unconfirmed.

## 2. Baseline Issues

| Priority | Observed issue | Effect |
| --- | --- | --- |
| P0 | Default prompt entry created a Final with engineering PASS/READY without current reading/decision review | Unreviewed work could look formally deliverable |
| P0 | Machine-specific adapter/test paths; fidelity regression imported an absent helper | Portability failure and a broken standalone evaluation entry |
| P0 | Private project fixtures/local provenance mixed into publication material | Data boundary and public reproducibility problems |
| P1 | Source/read planning was separate from final delivery; some unknown creative fields were silently dropped | Traceability and completeness gaps |
| P1 | README lacked a real no-key demo, process/limits, application framing and owner-confirmed contributions | Reviewers could not readily assess value or evidence |

P2: broader creator/user validation, head-to-head benchmarking and remotely executed platform matrix remain outside the demonstrated results. The related-work comparison is based on inspected upstream documentation, not executed competing systems. No benchmark gain or production success is invented.

## 3. Changes Made

| Files / area | Change and reason |
| --- | --- |
| scripts/compile_intent_delivery.py | Draft by default; current task/source/output/decision evidence plus independent constraint checks required for Final; recognized stale Finals archived; actual output inventory includes later-created delivery files |
| scripts/delivery_review.py | Shared review boundary for prompts and text/planning endpoints; current unresolved declaration must be explicitly empty; rejects missing/stale/tampered evidence without claiming artistic or media quality |
| scripts/knowledge_catalog.py; references/knowledge-catalog.json | Full public-file discovery and roles; every domain considered for each task; changed/unknown sources invalidate the catalog; metadata remains a discovery aid |
| SKILL.md; references/context-reading.md; context-dependencies.json; studio-workflow.md; run-sheet.md; stage1-delivery-entry.md; delivery-review.md | Connected real user/Agent workflow, full applicable source reading and current delivery evidence; user does not enter JSON; original endpoints retained |
| scripts/intent_handoff.py | Unknown creative keys now fail validation instead of disappearing; audit metadata stays separate from prompt instructions |
| scripts/apply_libtv_plan.py; tests/test_digest_hashseed.py | Environment/PATH/home resolution and repository-relative test paths, preserving execution and no-ignition controls |
| scripts/make_fidelity_fixtures.py; fidelity_regression.py; evals/fidelity | Restored standalone regression; synthetic graphs replace original private project fixtures without relabelling them as old media evidence |
| tests/test_release_portability.py; test_delivery_evidence_entry.py; test_bound_delivery_review.py; test_unknown_creative_fields.py; test_text_delivery_review.py; test_fidelity_regression_cli.py | Added actual portability, failure, positive, tamper and text-endpoint checks; existing rendering/semantic assertions migrated explicitly to drafts |
| references/direction-reasoning.md | A fresh synthetic probe exposed repeated questions about locked conditions and invented character-knowledge gaps; clarified those boundaries and retained active-handover versus self-take and continuous possession reasoning |
| scripts/compile_prompt_packages.py; tests/test_empty_scene_objects.py | An actual static empty-shot task exposed defaults that requested picture change, banned clothing props/offscreen speech, or requested undeclared human voices. Four regression failures became five passing cases, including preservation of a moving empty scene |
| docs/CREATOR_JOURNEY.md; docs/evidence/creator-journey; samples/woodcut_station*.json | Observed natural-language intake through rejected review and corrected formal text, preserving failed originals, operator assistance and historic source bindings |
| docs/RELATED_WORK.md; docs/evidence/comparison_sources.json; docs/CONTRIBUTIONS.md; docs/CHECKLIST_STATUS.md | Source-backed scope comparison, owner-confirmed solo AI-assisted development, observed participation, and full checklist disposition |
| README.md; docs/DEMO.md; docs/case-study.md; docs/EVALUATION.md | English value/demo/setup narrative, actual artifact, design choices and evaluation scope |
| THIRD_PARTY_NOTICES.md; docs/PUBLICATION_BOUNDARIES.md; migration metadata | Verified current upstream notices, unresolved rights ledger, explicit public-view redactions with original source hashes retained privately |
| .github/workflows/tests.yml; .gitignore; CONTRIBUTING.md | Offline Windows/Ubuntu CI configuration and environment/capture/output hygiene; no remote CI result is claimed |

Hermes beam-free provided bounded audits, a portability implementation, draft prose and text probes; Codex independently read back changes, rejected unusable output, implemented remaining gates and integrated fixes. Failed jobs and diagnostic runs are retained in private batch evidence. The owner subsequently confirmed solo AI-assisted development; the tool receipts describe assistance, not a manually-written-code claim.

## 4. Quality Checklist Score

Self-check only: 5 = implemented with evidence, 2 = partial/evidence limited, 0 = missing. No N/A items are used; terminal/CLI presentation is assessed for this project. Scores concern this artifact, not admission prospects.

| Item | Score | Evidence and reason |
| --- | ---: | --- |
| A1 | 5 | README first screen: purpose, handoff problem and intended creator |
| A2 | 5 | README natural-language storyboard scenario and explicitly hypothetical users |
| A3 | 5 | README and case study explain handoff, draft, selective-reading and synthetic-fixture trade-offs |
| A4 | 5 | RELATED_WORK compares documented scope of three actual related projects with this implementation; no industry-first or benchmark claim |
| B1 | 5 | CREATOR_JOURNEY records actual natural-language intake, draft, rejected citations, correction and successful formal text endpoint with operator assistance; film production is outside this tested endpoint |
| B2 | 5 | Demo exit/status and unmapped-field error; review rejection/tamper cases |
| B3 | 5 | English information hierarchy, readable terminal outputs, relative documentation links |
| B4 | 5 | Case study records baseline gap, actual fixes and retained failed checks |
| C1 | 5 | Clean-venv relocated demo using README commands without keys/LibTV |
| C2 | 5 | Missing helper/path fixes, invalid-input and draft/final regressions |
| C3 | 5 | Focused source catalog/review modules, explicit inputs and scoped integration; regressions retained |
| C4 | 5 | Actual full unittest and separate local gates; light CI configured, remote execution unverified |
| D1 | 5 | docs/evidence/demo.json and unedited generated draft are actual terminal/artifact evidence |
| D2 | 5 | docs/case-study.md: problem, constraints, design, implementation, checks and limits |
| D3 | 5 | EVALUATION, creator journey and cross-mode audit record synthetic tasks, failed originals, red/green regression and actual completion/rejection evidence; real-user/media study is explicitly unperformed |
| D4 | 5 | Evaluation, publication and notices identify semantic, media, privacy and copyright limits |
| E1 | 5 | English README with real demo, scope, setup, evidence, concise contribution statement and limits |
| E2 | 5 | Exact no-key sample and isolated-environment install/run; supported platform limits explicit |
| E3 | 2 | Local hygiene/links/data boundary improved; ownership and some redistribution scope unresolved |
| E4 | 2 | Owner confirms solo AI-assisted development; detailed role-specific artifacts and personal reflection are not supplied |

Total: **94/100** (18 complete items, 2 partial items; no official scoring claim).

## 5. Verification

R3 updates contribution documentation following owner confirmation. Runtime, references (excluding the discovery catalog), schemas, samples and tests are byte-identical to R2; the 398-test/eleven-check result below belongs to that verified software payload. New documentation/catalog, targeted review-entry, ZIP and installation checks are recorded separately in the R3 acceptance receipt; the full suite is not represented as newly rerun for this prose-only update.

The [verification record](docs/evidence/verification.json) lists actual commands and their snapshot scope. The R2 full suite executed **398 tests, OK**, with source files unchanged by checks. All eleven checks (full suite, prompt self-test, references, host skill format, recovery, library health/doctor, catalog, fidelity, intent and semantics self-tests) returned exit 0 on that frozen candidate. Its runtime/reference payload is recorded in the verification file. Publication-log and documentation assembly is followed by a separate final frozen-tree acceptance before integration; its exact full-file manifest and receipt accompany the local release.

The R1 baseline had 393 tests. Five new empty-scene cases record four failures before repair and five passes after it; the 81 affected cases overlap with the full suite and are not added to it. The [actual creator journey](docs/CREATOR_JOURNEY.md) records a malformed review, rejected source quotations, correction and successful formal text creation with disclosed operator assistance. It does not measure finished media or unaided reliability.

~~~bash
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python scripts/audit_prompt.py --self-test
python scripts/lib_health.py refs
python scripts/verify_recovery_index.py
python scripts/lib_health.py
python scripts/lib_doctor.py
python scripts/knowledge_catalog.py
python scripts/fidelity_regression.py
python scripts/compile_intent_delivery.py --self-test
python scripts/verify_delivery_semantics.py --self-test
~~~

An external host skill-creator quick_validate.py also checks SKILL.md format; it is a maintainer checker using host PyYAML, not a runtime dependency promised by requirements.txt. Runtime/tests use a requirements-only native Windows Python 3.13.14 venv with jsonschema 4.26.0. pip check returned no broken requirements. A real relocated directory contains spaces. Draft/missing-review/invalid-input demo exits are 0/1/2, with no Final for either rejection. Existing unclosed-handle ResourceWarning messages are retained, not hidden.

Bundled Git was available even though bare Git was not on PATH. Actual rev-parse checks on both candidate and installed directories returned exit 128: not a git repository. Neither directory has Git metadata from which to verify commits, remotes or a Git working-tree state; file manifests and byte backups protect local changes. No repository was initialized. Linux and remote Actions were not run. No remote repository, upload, deployment or live LibTV/media execution occurred. No broad security audit or universal secrets-clearance claim follows from the local pattern scan.

## 6. What Still Needs Human Input

- **Contribution detail (optional strengthening):** solo AI-assisted development is now owner-confirmed and stated concisely. A dated design decision and personal reflection can be added if available; no manual-coding or detailed responsibility claim is inferred.
- **Ownership and rights:** confirm copyright holder/root LICENSE scope, consumed upstream revisions, ambiguous origins and public redistribution of the mixed library; review THIRD_PARTY_NOTICES.md.
- **Portfolio assets:** provide only cleared real images/video if you want a media showcase. This local project currently demonstrates text/software behavior, not finished-film quality.
- **User evidence:** supply genuine research/creator feedback if it exists, or conduct the documented evaluation. No interviews or results have been manufactured.
- **Public release:** select the destination repository, confirm public/private scope and authorize upload separately. Remote CI results can then be collected; a workflow configuration alone does not supply them.

## 7. Top 5 Next Actions

| Action | Impact | Effort / dependency |
| --- | --- | --- |
| Optionally add one dated project decision and a short personal reflection | High: application authenticity | Owner input; small documentation edit |
| Resolve source/version/license ledger and choose publication scope | High: legitimate distribution | Owner and, where needed, upstream permission; scope-dependent |
| Run the configured remote Windows/Ubuntu matrix | High: independent portability evidence | Authorized repository publication/CI; small technical task |
| Have creators independently review varied fixed briefs/artifacts | High: usefulness and reasoning failure evidence | Real reviewers; record disagreements, not just successful cases |
| Add a cleared actual media case with separate playback review | Medium/high: creative demonstration | Cleared materials and explicit generation/export/publication approval if needed |

## 8. Admission-facing Pitch

AIGC Agent Studio supports filmmakers developing scripts, assets, storyboards and prompts with AI agents. It addresses a practical handoff problem: creative requirements can disappear between a brief and production tools. Creators use natural language; the agent records decisions, selects relevant filmmaking sources and checks the actual output. Python validators preserve declared constraints and separate usable drafts from evidence-reviewed delivery. This iteration adds an offline demo, source discovery, current-task review gates, portability fixes and synthetic regression data. Automated checks and bounded text reviews provide inspectable evidence, while artistic judgement, user benefit and media quality remain separate questions. Detailed contribution evidence and publication rights remain to be supplied.
