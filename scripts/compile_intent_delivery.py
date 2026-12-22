#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compile_intent_delivery —— 用户意图 → 提示词正本 → 可直接复制的 Markdown。

这是阶段一的**真实入口**：Agent 把用户原话理解成 `intent-handoff/v1` 文档，
本脚本负责结构化交接、校验与转换，然后：

1. 编译生产合同 / 图 / Prompt Package（正本 = `prompt-package/v1`）；
2. 把正本交给旧离线渲染器做**单向适配**渲染出 Markdown；
3. 写出一份可复制的最终提示词 Markdown（含来源与消费证据）。

不联网、不点火、不生成媒体、不写平台画布。

用法：
  python scripts/compile_intent_delivery.py <intent_handoff.json> --out out/
  python scripts/compile_intent_delivery.py --self-test

停止点：`prompt_only` / `single_shot` 在图计划与 Prompt Package 停止，
不产生 05/08 执行计划。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

# The skill root must be importable as a package *before* the first
# `scripts.<mod>` import. When this file is run as a CLI script, sys.path[0]
# is `skill/scripts/`, and the bare name `scripts` then resolves to an
# unrelated namespace package on some hosts (e.g.
# site-packages/win32/scripts). Once that namespace package is bound, every
# `from scripts.<mod> import ...` fails and the whole compiler falls back to
# flat imports — which is not fatal, but it makes different modules load as
# two distinct objects and it silently starves the delivery verifier of its
# routing table. Putting the skill root at the front of sys.path makes the
# real package win and keeps every module loaded exactly once.
_SKILL_ROOT = Path(__file__).resolve().parent.parent
if sys.path and sys.path[0] != str(_SKILL_ROOT):
    sys.path.insert(0, str(_SKILL_ROOT))

try:
    from scripts.compile_production import compile_production
    from scripts.offline_package_lint import _no_duplicate_pairs
    from scripts.intent_handoff import (
        FORMAT,
        IntentHandoffError,
        intake_readiness,
        to_compiler_input,
        validate_intent_handoff,
    )
    from scripts.production_capability_gate import evaluate
    from scripts.render_offline_prompts import (
        PROMPT_PACKAGE_FORMAT,
        UnsupportedPackageFormat,
        render,
    )
    from scripts.verify_delivery_semantics import verify_delivery
    from scripts._common import write_text
except ImportError:
    from compile_production import compile_production
    from offline_package_lint import _no_duplicate_pairs
    from intent_handoff import (
        FORMAT,
        IntentHandoffError,
        intake_readiness,
        to_compiler_input,
        validate_intent_handoff,
    )
    from production_capability_gate import evaluate
    from render_offline_prompts import (
        PROMPT_PACKAGE_FORMAT,
        UnsupportedPackageFormat,
        render,
    )
    from verify_delivery_semantics import verify_delivery
    from _common import write_text


DELIVERY_PACKAGE = "12_intent_delivery_package.json"
VERIFICATION_REPORT = "14_delivery_verification.json"
COPYABLE_MARKDOWN = "13_Final_Prompt.md"
DRAFT_MARKDOWN = "13_Draft_Prompt.md"
CANONICAL_MARKDOWN = "15_Canonical_Prompt.md"

# Roles whose prompt is the copyable deliverable. Video first; a still-only
# delivery falls back to the candidate image.
DELIVERABLE_ROLES = ("video_candidate", "candidate_image")

# Unlanded upstream references. In this stage no reference image exists, so
# the copyable text must not name a node that was never produced.
_NODE_LIST = re.compile(r"(?:^|\s+)引用[：:]\s*\{\{Node[^}]*\}\}(?:\s*/\s*\{\{Node[^}]*\}\})*\s*$")

_COPYABLE_HEADER = """# 最终提示词（可直接复制投喂）

> 正本：`prompt-package/v1`，由 `scripts/compile_prompt_packages.py` 编译生成；本文件由同一份正本派生，未另手写。
> 交付边界（阶段一 · prompt_only）：本文件只交付提示词正文。**未生成任何参考图或素材，未创建平台画布，未生成媒体**。
> 正文里不写不存在的参考图；若后续要走图生视频，须先按 `references/production-compiler.md` 补齐场景/构图/候选图素材，
> 那一步不在本次交付范围内。
"""


def _write_json(path: Path, payload: Any) -> None:
    write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _clean_block_value(value: Any) -> str:
    """Render one prompt block as plain text, without control information.

    * Remove generated reference lists only. An unresolved reference embedded
      in an action must stay visible to the independent verifier.
    * list values become one line per entry.
    """

    if isinstance(value, list):
        parts = []
        for item in value:
            text = _clean_block_value(item)
            if text:
                parts.append(text)
        return "\n".join(parts)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    text = str(value or "")
    lines: list[str] = []
    for raw in text.splitlines():
        cleaned = _NODE_LIST.sub("", raw).strip()
        if not cleaned:
            continue
        lines.append(cleaned)
    return "\n".join(lines)


def build_standard_markdown(prompts: list[dict[str, Any]]) -> str:
    try:
        from scripts.canonical_prompt import render_many
    except ImportError:
        from canonical_prompt import render_many
    rows = []
    for package in prompts:
        if package.get("role") not in DELIVERABLE_ROLES:
            continue
        blocks = package.get("blocks") or {}
        if isinstance(blocks, dict):
            cleaned = {k: _clean_block_value(v) for k, v in blocks.items()}
        else:
            cleaned = [dict(b, text=_clean_block_value(b.get("text"))) for b in blocks if isinstance(b, dict)]
        rows.append(dict(package, blocks=cleaned))
    return render_many(rows)


def build_copyable_markdown(prompts: list[dict[str, Any]], *, reviewed: bool = False) -> str:
    """Build the final copyable prompt document from the canonical packages.

    The document is derived from the same canonical packages the platform
    would receive — nothing is re-written by hand. The delivery settings
    (aspect ratio / duration) come out of the packages' own
    ``delivery_settings`` block, so the copyable text carries the decision
    instead of leaving it in the contract.
    """

    chosen: list[dict[str, Any]] = []
    for role in DELIVERABLE_ROLES:
        chosen = [package for package in prompts if package.get("role") == role]
        if chosen:
            break
    header = _COPYABLE_HEADER if reviewed else _COPYABLE_HEADER.replace("# 最终提示词（可直接复制投喂）", "# 提示词草稿（创作审阅证据未完成，不是正式交付）", 1)
    lines = [header, ""]
    for package in chosen:
        lines.append("## %s" % (package.get("node_id") or package.get("role")))
        lines.append("")
        blocks = package.get("blocks") or {}
        if isinstance(blocks, dict):
            items = list(blocks.items())
        else:
            items = [
                (block.get("name") or "未命名", block.get("text") or "")
                for block in blocks
                if isinstance(block, dict)
            ]
        # The delivery settings come first: they are what the operator has to
        # be able to copy without scrolling.
        ordered = sorted(
            items,
            key=lambda item: 0 if str(item[0]) == "delivery_settings" else 1,
        )
        for name, value in ordered:
            text = _clean_block_value(value)
            if not text:
                continue
            label = "可复制设置" if name == "delivery_settings" else name
            lines.append("【%s】" % label)
            lines.append(text)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _constraint_evidence(prompts: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate where each declared constraint actually landed."""

    per_constraint: dict[str, dict[str, Any]] = {}
    for package in prompts:
        for item in package.get("constraint_evidence") or []:
            cid = item.get("constraint_id")
            if not cid:
                continue
            record = per_constraint.setdefault(
                cid,
                {
                    "constraint_id": cid,
                    "kind": item.get("kind"),
                    "delivery": item.get("delivery"),
                    "blocks": [],
                    "nodes": [],
                    "status": "consumed",
                    "reason": None,
                },
            )
            record["nodes"].append(package.get("node_id"))
            if item.get("block"):
                record["blocks"].append(item.get("block"))
            if item.get("delivery") == "pending":
                record["status"] = "pending"
                record["reason"] = item.get("reason")
    return per_constraint


def build_delivery_package(
    handoff: dict[str, Any],
    compiler_input: dict[str, Any],
    result: dict[str, Any],
    out_dir: Path,
    rendered: dict[str, Any],
) -> dict[str, Any]:
    """Assemble the delivery package: decisions, evidence, and the stop point."""

    contract = result.get("contract") or {}
    gate = result.get("gate") or {}
    evidence = _constraint_evidence(result.get("prompts") or [])
    pending = [item for item in evidence.values() if item.get("status") != "consumed"]

    delivery = {
        "intent_format": FORMAT,
        "prompt_package_format": PROMPT_PACKAGE_FORMAT,
        "task_id": "INTENT-DELIVERY-01",
        "goal": compiler_input.get("goal"),
        "task_type": contract.get("task_type"),
        "mode": contract.get("production_mode"),
        "deliverable": contract.get("deliverable"),
        "stop_point": "graph_plan_ready" if contract.get("task_type") == "prompt_only" else contract.get("task_type"),
        "decisions": contract.get("decision_log") or [],
        "proposed_decisions": contract.get("proposed_decisions") or [],
        "contract_status": contract.get("status"),
        "contract_questions": list(result.get("contract_result", {}).get("questions") or []),
        "gate_status": gate.get("status"),
        "gate_failures": list(gate.get("failures") or []),
        "constraint_evidence": sorted(evidence.values(), key=lambda item: item["constraint_id"]),
        "pending_constraints": pending,
        "rendered_markdown": sorted(rendered.get("generated") or {}),
        "artifacts": [],
        "no_media_generated": True,
        "no_platform_write": True,
        "no_ignition": True,
        "claims": {
            "creative_decisions_locked": bool(contract.get("decision_log")) and not contract.get("proposed_decisions"),
            "media_quality_verified": False,
            "note": "本包只证明结构、约束兑现与产物存在；未生成媒体，不声称画面效果已验证。",
        },
    }
    return delivery


def _retire_delivery(out_dir: Path) -> None:
    """Retain previous work, but never mix its status with a new compilation."""
    if (out_dir / "16_production_ir.json").exists() and (out_dir / CANONICAL_MARKDOWN).exists():
        raise RuntimeError("Production IR and its view already exist; use a separate output directory")
    final = out_dir / COPYABLE_MARKDOWN
    if final.exists() and not final.read_text(encoding="utf-8-sig").startswith("# 最终提示词（可直接复制投喂）"):
        raise RuntimeError("Existing Final is not a recognised generated artifact; use a new output directory")
    previous = [out_dir / name for name in (DELIVERY_PACKAGE, VERIFICATION_REPORT, DRAFT_MARKDOWN, CANONICAL_MARKDOWN)
                if (out_dir / name).is_file()]
    if final.exists():
        backup = out_dir / "13_Previous_Final_Prompt.unverified.md"
        index = 1
        while backup.exists():
            backup = out_dir / ("13_Previous_Final_Prompt.%d.unverified.md" % index)
            index += 1
        final.rename(backup)
    if previous:
        archive = Path(tempfile.mkdtemp(prefix=".previous-delivery-", dir=out_dir))
        for item in previous:
            item.rename(archive / item.name)


def _read_compilation(out_dir: Path, result: dict[str, Any]) -> dict[str, str]:
    """Check the actual 01–04 before rendering, including reused output folders."""
    if result["claim_gate"]["status"] != "PASS":
        raise RuntimeError("claim gate failed; see 10_claim_gate.json")
    hashes = {}
    for name, key in (("01_production_contract.json", "contract"), ("02_asset_graph_plan.json", "assets"),
                      ("03_shot_graph_plan.json", "graph"), ("04_prompt_packages.jsonl", "prompts")):
        raw = (out_dir / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        if key == "prompts":
            actual = [json.loads(line) for line in raw.splitlines() if line.strip()]
        else:
            actual = json.loads(raw)
        if key == "contract":
            result["contract_result"] = actual
            actual = actual.get("production_contract")
        if not actual or actual != result[key]:
            raise RuntimeError("Current compilation differs from readback: %s" % name)
        result[key] = actual
    return hashes


def compile_intent_delivery(handoff: dict[str, Any], out_dir: Path, previous_graph: dict[str, Any] | None = None, *, review=None, capture_root=None, session_id=None, draft=False, canonical_13=False) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _retire_delivery(out_dir)
    validate_intent_handoff(handoff)
    intake_check = intake_readiness(handoff)
    compiler_input = to_compiler_input(handoff)
    result = compile_production(compiler_input, out_dir, previous_graph=previous_graph)
    hashes = _read_compilation(out_dir, result)

    # One-way adapter: canonical prompt packages -> legacy offline renderer.
    packages_path = out_dir / "04_prompt_packages.jsonl"
    legacy_dir = out_dir / "rendered"
    legacy_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(packages_path, legacy_dir / "03_Prompt_Packages.jsonl")
    manifest_path, generated = render(str(legacy_dir))

    delivery = build_delivery_package(
        handoff, compiler_input, result, out_dir, {"generated": generated}
    )

    try:
        from scripts.delivery_review import evaluate_delivery_review
    except ImportError:
        from delivery_review import evaluate_delivery_review
    canonical = json.dumps(result.get("prompts") or [], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    review_check = evaluate_delivery_review(_SKILL_ROOT, handoff, {"prompt_packages": canonical}, review, capture_root=capture_root, session_id=session_id)
    evidence_ready = review_check["delivery_ready"] and not draft and intake_check["status"] == "OK"
    prompts = result["prompts"]
    view = build_standard_markdown(prompts)
    (out_dir / CANONICAL_MARKDOWN).write_text(view, encoding="utf-8")

    def document(reviewed: bool) -> str:
        if not canonical_13:
            return build_copyable_markdown(prompts, reviewed=reviewed)
        title = "# 最终提示词（可直接复制投喂）" if reviewed else "# 提示词草稿（创作审阅证据未完成，不是正式交付）"
        return title + "\n" + view.partition("\n")[2]

    copyable = out_dir / DRAFT_MARKDOWN
    copyable.write_text(document(False), encoding="utf-8")
    delivery["canonical_13"] = canonical_13
    delivery["delivery_readiness"] = "DRAFT_REVIEW_REQUIRED"
    delivery["review_evidence"] = review_check
    delivery["intake_check"] = intake_check
    delivery["claims"]["material_decision_provenance_locked"] = delivery["claims"].pop("creative_decisions_locked")
    delivery["claims"]["creative_quality_verified"] = False

    # Independent acceptance: the delivered text is judged against the
    # authoritative intent. It runs on the real artefacts, never on the
    # generator's self-report.
    def inspect(path: Path) -> tuple[dict[str, Any], str]:
        data = path.read_bytes()
        text = data.decode("utf-8").replace("\r\n", "\n")
        check = verify_delivery(handoff, prompts, result["graph"], text)
        return check, hashlib.sha256(data).hexdigest()

    verification, body_hash = inspect(copyable)
    target = DRAFT_MARKDOWN
    if evidence_ready and verification["status"] == "PASS" and result["gate"]["status"] == "PASS" and result["contract"].get("status") == "READY":
        # Check the bytes before publishing them under a Final name.
        with tempfile.TemporaryDirectory(dir=out_dir) as staging:
            target = COPYABLE_MARKDOWN
            pending = Path(staging) / target
            pending.write_text(document(True), encoding="utf-8")
            verification, body_hash = inspect(pending)
            if verification["status"] == "PASS":
                copyable = out_dir / target
                pending.rename(copyable)
                delivery["delivery_readiness"] = "REVIEW_EVIDENCE_READY"
    verification["checked_markdown"] = target
    verification["verified_artifacts_sha256"] = {**hashes, target: body_hash}
    delivery["verification_scope"] = "Declared constraint semantics; not all creative quality or actual media"
    _write_json(out_dir / VERIFICATION_REPORT, verification)
    delivery["verification_status"] = verification["status"]
    delivery["verification_failures"] = verification["failures"]
    delivery["verification_report"] = VERIFICATION_REPORT
    delivery["claims"]["delivery_semantics_verified"] = verification["status"] == "PASS"
    delivery["claims"]["note"] = (
        "本包只证明结构、约束兑现与产物存在；未生成媒体，不声称画面效果已验证。"
        "约束语义验收由 scripts/verify_delivery_semantics.py 独立执行，结果见 %s。"
        % VERIFICATION_REPORT
    )
    current = set(hashes) | {"06_gate_results.json", "07_regression_ledger.json", "09_claims.jsonl",
                             "10_claim_gate.json", "11_task_profile.json", DRAFT_MARKDOWN,
                             CANONICAL_MARKDOWN, VERIFICATION_REPORT, copyable.name, DELIVERY_PACKAGE}
    if result["contract"].get("task_type") not in ("prompt_only", "single_shot"):
        current.update({"05_platform_execution_plan.json", "08_libtv_command_plan.json"})
    delivery["artifacts"] = sorted(current)
    _write_json(out_dir / DELIVERY_PACKAGE, delivery)

    return {
        "gate": result["gate"],
        "contract": result["contract"],
        "prompts": result["prompts"],
        "graph": result.get("graph"),
        "delivery": delivery,
        "render_manifest": manifest_path,
        "copyable_markdown": str(copyable),
        "verification": verification,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="intent handoff -> prompt package -> Markdown")
    parser.add_argument("intent", nargs="?", help="intent-handoff/v1 JSON 文件")
    parser.add_argument("--out", help="输出目录")
    parser.add_argument("--previous-graph", help="Existing record graph for offline local rework")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--draft", action="store_true", help="Explicit offline engineering draft; not a reviewed creative delivery")
    parser.add_argument("--canonical-13", action="store_true",
                        help="把 13 号写成 12 块 Canonical 形态（实验；默认旧排法）")
    parser.add_argument("--review", help="Current creative-review/v1 JSON")
    parser.add_argument("--capture-root")
    parser.add_argument("--session")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if not args.intent or not args.out:
        parser.print_help()
        return 2
    try:
        try:
            def load_input(path):
                return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=_no_duplicate_pairs)
            handoff = load_input(args.intent)
            previous = load_input(args.previous_graph) if args.previous_graph else None
            review = load_input(args.review) if args.review else None
        except (OSError, ValueError):
            if (Path(args.out) / DELIVERY_PACKAGE).is_file():
                _retire_delivery(Path(args.out))
            raise
        result = compile_intent_delivery(handoff, Path(args.out), previous_graph=previous, review=review, capture_root=args.capture_root, session_id=args.session, draft=args.draft, canonical_13=getattr(args, "canonical_13", False))
    except IntentHandoffError as exc:
        sys.stderr.write("intent handoff invalid: %s\n" % exc)
        return 2
    except UnsupportedPackageFormat as exc:
        sys.stderr.write("unsupported prompt package format: %s\n" % exc)
        return 3
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        sys.stderr.write("%s\n" % exc)
        return 1
    print(json.dumps({
        "gate_status": result["gate"]["status"],
        "contract_status": result["contract"].get("status"),
        "proposed_decisions": result["contract"].get("proposed_decisions"),
        "copyable_markdown": result["copyable_markdown"],
        "verification_status": result["verification"]["status"],
        "delivery_readiness": result["delivery"]["delivery_readiness"],
    }, ensure_ascii=False, indent=2))
    if result["gate"]["status"] == "FAIL":
        return 1
    if result["verification"]["status"] != "PASS":
        # A delivery that cannot prove it honours the constraints is not a
        # delivery — the compiler must not report success anyway.
        sys.stderr.write(
            "delivery verification: %s\n%s\n"
            % (
                result["verification"]["status"],
                json.dumps(result["verification"]["failures"], ensure_ascii=False, indent=2),
            )
        )
        return 1
    intake = result["delivery"].get("intake_check") or {}
    if not args.draft and intake.get("status") != "OK":
        intake_code = {"MISSING": "REQUIRED", "UNRESOLVED": "UNRESOLVED", "INVALID": "INVALID"}.get(intake.get("status"), "REQUIRED")
        sys.stderr.write(
            "INTENT_INTAKE_%s: %s\n"
            % (intake_code, "; ".join(intake.get("reasons") or ["pre-creation clarification record required"]))
        )
        return 1
    if not args.draft and result["delivery"]["delivery_readiness"] != "REVIEW_EVIDENCE_READY":
        sys.stderr.write("DRAFT_REVIEW_REQUIRED: full current source and decision evidence required before formal delivery\n")
        return 1
    return 0


def self_test() -> int:
    import tempfile

    handoff = {
        "intent_format": FORMAT,
        "goal": "剪纸空镜",
        "task_type": "prompt_only",
        "decisions": {
            "duration_sec": {"value": 5, "source": "user_explicit", "locked": True},
            "aspect_ratio": {"value": "9:16", "source": "user_explicit", "locked": True},
            "visual_style": {
                "value": {"text": "剪纸风格", "register": "stylized"},
                "source": "user_explicit",
                "locked": True,
            },
        },
        "shots": [{"id": "s1", "duration_sec": 5, "description": "白色纸制时钟的影子扫过蓝色墙面", "shot_kind": "empty"}],
        "constraints": [
            {
                "id": "c_camera",
                "kind": "camera",
                "text": "相机固定俯拍。",
                "delivery": "prompt",
                "source": "user_explicit",
                "locked": True,
                "semantics": {"required_any": ["俯拍"], "forbidden": ["平视"]},
            }
        ],
        "entities": [],
    }
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp) / "out"
        result = compile_intent_delivery(handoff, out, draft=True)
        if result["gate"]["status"] != "PASS":
            print("gate FAIL", result["gate"]["failures"])
            return 1
        if result["verification"]["status"] != "PASS":
            print("verification", result["verification"]["status"], result["verification"]["failures"])
            return 1
        if (out / "05_platform_execution_plan.json").exists():
            print("prompt_only must not write an execution plan")
            return 1
        if (out / "08_libtv_command_plan.json").exists():
            print("prompt_only must not write a libtv command plan")
            return 1
        text = (out / DRAFT_MARKDOWN).read_text(encoding="utf-8")
        if "俯拍" not in text:
            print("constraint did not reach the markdown")
            return 1
        if "{{Node" in text:
            print("copyable markdown still carries unlanded node references")
            return 1
        if not (out / VERIFICATION_REPORT).exists():
            print("verification report missing")
            return 1
    print("self-test 通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
