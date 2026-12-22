# AIGC Agent Studio

An agent skill that helps filmmakers develop and review scripts, assets, storyboards and prompts while keeping creative decisions traceable to their brief and source material.

Creative requirements can disappear as a brief moves between writing, shot planning and generation tools. This project combines a filmmaking reference library, task-specific source reading and offline validation to make those handoffs reviewable. Intended users are independent filmmakers and creative agent operators; this is a design hypothesis, not a claim of completed user research.

## Try the offline demo

With Python 3.10+ installed, open the extracted project folder and run:

~~~bash
python -m pip install -r requirements.txt
python scripts/compile_intent_delivery.py samples/papercut_empty_shot_intent.en.json --out out/demo --draft
~~~

The synthetic brief asks for a five-second vertical paper-cut shot: a clock shadow, a blue wall, a fixed overhead camera, negative space and rain only. The actual run produces:

~~~text
gate_status: PASS
contract_status: READY
verification_status: PASS
delivery_readiness: DRAFT_REVIEW_REQUIRED
output: out/demo/13_Draft_Prompt.md
~~~

PASS/READY here describe declared engineering constraints. The output remains a draft. Removing --draft without supplying valid current review evidence returns nonzero and creates no current Final. [Read the captured output and failure examples](docs/DEMO.md). The demo uses no model API key, LibTV installation or media generation.

[See an actual natural-language creator journey](docs/CREATOR_JOURNEY.md): intake, a rejected draft, scoped template repairs, rejected source citations and a recorded evidence-reviewed text result. The original failures and operator assistance are retained.

## Use it as a creative skill

Creators describe their task to an Agent in natural language, for example:

> Review this storyboard. Check who initiates the handover, whether the final possession state is clear, and whether the action is physically reachable. Do not generate media.

The Agent follows [SKILL.md](SKILL.md): establish the requested endpoint, consider the library domains, read applicable original sources and exceptions, explain consequential choices briefly, then check the real artifact before delivery. A screenplay critique can end with a critique; a prompt request ends with prompts. A film workflow additionally requires approved generation, current platform evidence, media review and assembly. The user does not fill in JSON. The JSON sample above exposes the internal handoff for technical reviewers.

| Layer | Available behavior | Evidence boundary |
| --- | --- | --- |
| Agent skill and reference library | Script development/review, assets, storyboards, visual craft, sound, reverse analysis, local rework and production workflow instructions | Agent operating rules; a library entry does not prove a successful film or universal understanding |
| Offline Python tools | Structured handoff validation, graph/prompt compilation, declared-constraint checks, source/read-receipt validation, current-task delivery review | Runnable code and regression cases; semantic checks cover explicit supported predicates |
| Optional platform adapters | LibTV command planning, execution/resume and readback interfaces | Live platform/media behavior is not exercised by the offline demo; separate authorization is required |

## How it works

~~~mermaid
flowchart LR
  B[Natural-language brief] --> A[Agent: task and endpoint]
  A --> C[Consider domains and select sources]
  C --> R[Read full applicable sources and exceptions]
  R --> D[Task-grounded choices and artifact draft]
  D --> V[Check actual artifact and current evidence]
  V -->|missing or inconsistent| W[Draft or unresolved review]
  V -->|evidence valid| F[Evidence-reviewed text or plan]
  F --> P[Separately approved platform and media workflow]
~~~

The source catalog inventories the public tree, including historical examples and implementation support. The Agent must consider every domain, with task-specific reasons for applicability; only relevant sources need full reading. A changed or unregistered file invalidates the catalog until deliberate maintenance review. Hashes, receipts and quoted decisions check consistency, not private model thought or artistic correctness. See the [delivery protocol](references/delivery-review.md).

Design choices:

- **Natural-language intake, explicit internal handoff.** The Agent interprets the brief; Python validates its structured representation. User locks and Agent proposals remain distinct. Unsupported creative fields are rejected rather than silently discarded.
- **Draft availability, evidence-bound finalization.** Offline work stays usable; a Final requires current task/output/source evidence and independent constraint checks. Old generated Finals are archived on an unreviewed rerun.
- **Domain-wide consideration, selective full reading.** The library stays discoverable without treating every reference as relevant to every shot. Metadata classification is a discovery aid; dependency and exception reading still require judgement.
- **Synthetic public fixtures.** Graph failure cases remain reproducible without distributing the original private project. They do not establish visual fidelity.

[Case study and iteration evidence](docs/case-study.md) · [Evaluation method](docs/EVALUATION.md)

## Related work

This studio acknowledges overlap with Hell Grind AIGC Skill, AIGC Film Studio and screenwriting-skills. Its implemented emphasis is a shared boundary between current creative evidence and actual text/planning artifacts. [The source-backed comparison](docs/RELATED_WORK.md) distinguishes documented scope from tested behavior and makes no superiority claim.

## Install and verify

Requirements: Python 3.10+ and jsonschema >= 4.0. A native Windows Python 3.13.14 environment was used for this local review; consult the [verification receipt](docs/evidence/verification.json) for executed commands and limits. Linux and remote GitHub Actions execution remain unverified.

A virtual environment is recommended. In PowerShell, activation is optional:

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts/compile_intent_delivery.py samples/papercut_empty_shot_intent.en.json --out out/demo --draft
~~~

On POSIX systems (documented, not locally exercised):

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/compile_intent_delivery.py samples/papercut_empty_shot_intent.en.json --out out/demo --draft
~~~

After installing dependencies, using that environment's Python:

~~~bash
python -m unittest discover -s tests -v
python scripts/knowledge_catalog.py
python scripts/fidelity_regression.py
python scripts/verify_recovery_index.py
~~~

Optional media helpers (`reverse_shotlist.py`, `film_contact_sheets.py`, `subtitle_bands.py`, `consensus_cuts.py`) additionally use NumPy, OpenCV and `imageio-ffmpeg`. From the skill folder, install them with `python -m pip install -e ".[media]"` (a dependency install; this project is consumed as a skill folder, not as a published wheel) or install those packages directly. Core prompt/gate scripts and every script's `--help` work without those extras; invoking a media helper without them exits with an install hint instead of a traceback.

To load the Agent skill, copy this complete folder into your host's configured skill directory and let it read SKILL.md. There is no bundled model or API credential. Agent/model usage and any approved platform generation can have separate costs. For the optional LibTV adapter, set LIBTV_BIN to its executable or install libtv on PATH; a user-home installation is also resolved. No platform binary is bundled.

## Project map

| Path | Purpose |
| --- | --- |
| [SKILL.md](SKILL.md) | Agent entry and routing rules |
| [references](references/) | Active craft/workflow rules, source catalog and labelled historical material |
| [scripts](scripts/) / [schemas](schemas/) | Compilers, contracts, validators and platform adapters |
| [samples](samples/) / [tests](tests/) / [evals](evals/) | Runnable inputs, automated regressions and evaluation fixtures |
| [docs](docs/) | Demo, design process, evidence and publication boundaries |
| [DI_OPTIMIZATION_REPORT.md](DI_OPTIMIZATION_REPORT.md) | Checklist disposition, actual verification and owner tasks |

## Evaluation and limitations

The [local verification receipt](docs/evidence/verification.json) records the full suite and separate gates. Tests cover explicit constraints, style/state propagation, review evidence and tampering, portability and synthetic graph fidelity. The [evaluation note](docs/EVALUATION.md) separates these checks from future creative/user evaluation. CI is configured for Windows and Ubuntu; a workflow file is not a remote pass receipt.

This iteration does not establish audience comprehension, finished-film quality, model thinking, real-world user benefit or cost savings. Source selection and artistic judgement remain fallible. Historical rules and examples require current applicability checks; external model capabilities and prices require fresh platform evidence. Text-only tasks do not verify actual motion, contact, clipping or sound. See [publication boundaries](docs/PUBLICATION_BOUNDARIES.md) for data handling.

## My Contributions

Independently developed using AI-assisted coding. [Contribution details](docs/CONTRIBUTIONS.md) distinguish the owner's project decisions, AI assistance and credited upstream work.

## Credits and license

The existing [LICENSE](LICENSE) is retained. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) preserves verified notices and lists unresolved provenance; it is not blanket clearance for all references. Owner identity, redistribution scope and public-release approval remain pending. README organization drew on the value/demo/setup structure of [Ruff](https://github.com/astral-sh/ruff/blob/main/README.md) and [MarkItDown](https://github.com/microsoft/markitdown/blob/main/README.md); their results, badges and wording were not adopted.

Prepared as a portfolio artifact for HKUST's [MEng in Design Intelligence](https://isd.hkust.edu.hk/academics/meng-in-design-intel/). Connections to iConnect and iMedia are the project's interpretation of its design/technology and media workflow; no affiliation, assessment or admissions outcome is claimed.
