# Changelog

## 1.1.0

Synchronised with the current studio tree (2026-12-22). The 1.1 line is the
working skill; entries that only existed on the 1.0.1-beta public branch were
not carried forward.

- Reference library: 19 imported books (fight craft, fight pacing/effects
  safety, fight routing, fight revision, asset registry, asset realism,
  coverage and staging, director design basis, emotion translation,
  generation and splice, light and sound stage, master skeleton and receipts,
  opening confirm, performance depth, preview and evidence, reference slots,
  scene and prop plates, spatial blueprint, timing and segmentation) plus
  `references/workflow-delivery-discipline.md`.
- Intake: new projects confirm through `references/opening-confirm.md`; the
  unreleased GrillMe session tooling (`scripts/grill_*.py`,
  `references/grill-me.md`, `schemas/creative_intent_contract.schema.json`,
  `samples/grill_ledger_papercut_prompt.json`) is removed from the tree.
- Format conflicts resolved in favour of the studio standard: 12-block / 13-15
  delivery layout over imported two-zone draft layouts; `asset-standard` L1
  plan + L2 camera-view library over human-review plate layouts; stated
  machine checks limited to implemented checks.
- Code quality: shared I/O primitives in `scripts/_common.py` with atomic
  UTF-8/LF writes and `atomic_write_stream`; inline self-tests extracted to
  `_audit_prompt_selftest.py` / `_libtv_orchestrate_selftest.py`; 0
  duplicated top-level function bodies, 0 unused imports, 0 bare
  `open(...).read()/write()`.
- Security and robustness: sanitised, atomic downloads in
  `reverse_shotlist.py`; ZIP member and total size caps in
  `check_merged_delivery.py`; cache isolation and PATH-only lookup in
  `work_units.py`; fail-closed handling of malformed gate input in
  `production_capability_gate.py` (`evaluate` 536 to 278 lines).
- Packaging: `[project.optional-dependencies].media`, `-h/--help` on every
  CLI, CI validates the knowledge catalog before running tests.
- Documentation: `README.md` rewritten around the offline demo, creator
  journey, layer/evidence table and install verification;
  `docs/implementation/CODE_OPTIMIZATION_REPORT.md` and
  `docs/implementation/CODE_QUALITY_AUDIT_2026-12-20.md` added; local paths
  normalised to `<HOME>`.
- Removed from the published tree: `docs/LIBTV_SETUP.md`,
  `docs/assets/public-beta.png`, `examples/grillme_walkthrough.py`,
  `evals/mutation_cases.json`, `references/crowd-and-take-length.md`,
  `references/final-delivery-audit.md`, `scripts/delivery_contract.py`,
  `scripts/final_delivery_audit.py`, `scripts/proc.py` and their tests.

## 1.0.1-beta.2

- Preserve the complete ordered reference list when applying multiple incoming edges.
- Give colliding asset display names stable, distinct node names and reject invalid or duplicate IDs.
- Verify that all planned assets and shots exist, including asset-only canvases.
- Read existing canvas nodes before writing and resume matching plans with an explicit project UUID.
- Isolate CLI stdin, bound CLI waits and report missing executables and connection failures.
- Add offline regressions for reference integrity, input validation and interrupted builds.

## 1.0.1-beta.1

Public Beta.

- Mark the current public version as Beta and align the package metadata.
- Link the Public Beta preview with the updated GitHub address.
- State the LibTV dependency at the start of the README and skill entry.
- Add MCP and CLI setup guidance, account authorization and read-only connection checks.
- Explain that bundled Python platform executors invoke the CLI and that the offline demo covers local compilation.

## 1.0.0

Initial product-focused public upload, subsequently classified as a Beta prerelease.

- Filmmaking skill and reference library for scripts, assets, storyboards and shot prompts.
- Offline compilers and checks for declared constraints, source evidence and delivery state.
- MIT license with project copyright attributed to jiangchenxi, plus upstream notices and recorded provenance limits.
- Synthetic examples and local regressions. Platform generation and media review use separate approval and evidence.

See THIRD_PARTY_NOTICES.md for unresolved source-version and redistribution checks.
