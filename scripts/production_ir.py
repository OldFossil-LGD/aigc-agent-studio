#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Production IR：提示词系统的唯一事实来源 + 12 块确定性编译 + 规则化校验。

为什么要有它（`references/prompt-ir-contract.md` / 通用化改造建议书 P1）：
此前 12 块是**多个 Agent 各自往提示词里填**，于是同一条事实能在两处被定义成两个值，
事后谁也说不清哪一处算数。本模块按"先数据、后视图"重排：

    artifacts(01–04) / intent  ──build──▶  production-ir/v1（字段级来源 + 锁定）
                                            │
                                            ├─ validate ──▶ issues（rule_id / severity / affected_paths）
                                            └─ render ────▶ 12 块 Canonical Markdown（确定性）

三条纪律：
  ① 12 块是**编译结果**，不是权威数据；下游不许反向覆盖 IR。
  ② 每个值带 `source_type`；用户原话（user_explicit）默认 locked，Agent 补的只能是 agent_proposed。
  ③ 缺证据就 `UNKNOWN` / N/A，不编。空镜写 `人物：不适用`（character_refs=[]），不补人。

退出码（与库内其它门禁一致）：0 通过 ｜ 1 有 BLOCK ｜ 2 用法错误 ｜ 3 没有镜头 ｜ 4 只有 WARN/UNKNOWN

用法：
  python scripts/production_ir.py build --artifacts out/ --out out/16_production_ir.json [--intent intent.json]
  python scripts/production_ir.py validate --ir out/16_production_ir.json
  python scripts/production_ir.py render --ir out/16_production_ir.json --out out/15_Canonical_Prompt.md
  python scripts/production_ir.py --self-test
"""
from __future__ import print_function

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

try:
    from .constraint_semantics import evaluate_constraint
    from .filmdsl_bridge import RC_EMPTY, RC_FAIL, RC_OK, RC_USAGE, RC_WARN
    from .filmdsl_bridge import ARTIFACT_FILES, _tmpdir, load_artifacts, asset_index, contract_of
    from .production_timing import resolve_shot_timing
    from ._common import read_json as _load, write_text as _write
except ImportError:
    from constraint_semantics import evaluate_constraint
    from filmdsl_bridge import RC_EMPTY, RC_FAIL, RC_OK, RC_USAGE, RC_WARN
    from filmdsl_bridge import ARTIFACT_FILES, _tmpdir, load_artifacts, asset_index, contract_of
    from production_timing import resolve_shot_timing
    from _common import read_json as _load, write_text as _write

IR_VERSION = "1.0.0"
VALIDATOR_VERSION = "1.0.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PERSON_WORDS = ("他", "她", "人物", "面部", "手指", "人影", "孩子", "男人", "女人", "少年", "老人")
MOTION_WORDS = ("推", "拉", "摇", "移", "跟", "环绕", "变焦", "升降")
VAGUE_WORDS = ("电影感", "高级感", "氛围拉满", "大片感", "质感拉满", "震撼")
PERSON_FORBID = ("人声", "对白", "台词", "口型", "说话")
MUSIC_FORBID = ("音乐", "配乐", "BGM", "bgm")

CANON = [
    ("1", "后期特效"), ("2", "统一提质层"), ("3", "风险移除 + 禁止出现"),
    ("4", "本镜目的"), ("5", "镜头规格"), ("6", "构图"), ("7", "人物与环境"),
    ("8", "光位与影调"), ("9", "时间线"), ("10", "摄影机"), ("11", "声音"), ("12", "过渡压力"),
]


def _issue(rule_id, severity, message, paths=None, evidence=None, suggestion=None):
    return {
        "issue_id": "ISSUE_%s" % hashlib.sha256(("%s|%s" % (rule_id, message)).encode("utf-8")).hexdigest()[:8],
        "rule_id": rule_id,
        "severity": severity,
        "affected_paths": list(paths or []),
        "evidence": [str(x) for x in (evidence or [])],
        "suggestion": suggestion or "",
        "message": message,
        "validator_version": VALIDATOR_VERSION,
    }


def _v(value, source_type, source_ref=None, locked=False, reason=None):
    return {"value": value, "source_type": source_type, "source_ref": source_ref,
            "locked": bool(locked), "approval_status": "approved" if locked else "proposed",
            "confidence": None, "reason": reason}


def _num(x, default=None):
    if isinstance(x, bool):
        return default
    try:
        value = float(x)
        return value if math.isfinite(value) else default
    except (TypeError, ValueError, OverflowError):
        return default


# ───────────────────────── build ─────────────────────────

def _audio_policy(contract, shot=None):
    shot = shot or {}
    sound = shot.get("sound")
    if not isinstance(sound, dict):
        sound = contract.get("sound")
    legacy = contract.get("audio")
    legacy = legacy if isinstance(legacy, dict) else {}
    sound = sound if isinstance(sound, dict) else {}
    mode = sound.get("mode") or ("ambience_only" if legacy.get("no_dialogue") else "inherit_project")
    mode = {"dialogue_allowed": "custom", "unspecified": "inherit_project"}.get(mode, mode)
    deny = list(sound.get("forbidden", legacy.get("deny") or []))
    if legacy.get("no_dialogue") is True and "人声" not in deny:
        deny.append("人声")
    return {"mode": mode, "allow": list(sound.get("allowed", legacy.get("layers") or [])),
            "deny": list(dict.fromkeys(deny)),
            "dialogue": "none" if mode in ("silent", "ambience_only") or legacy.get("no_dialogue") else "unspecified",
            "sound_events": [], "source_type": sound.get("source") or "script"}


def _source(row):
    name = row.get("source") or "agent_proposed"
    return "library_default" if name == "default" else name


def applies_to_shot(req, shot_id):
    if req.get("status", "active") != "active":
        return False
    if req.get("shots") and shot_id not in req["shots"]:
        return False
    parts = str(req.get("field_path") or "").split(".")
    return not (len(parts) > 1 and parts[0] == "shots" and parts[1] not in ("*", shot_id))


def project_value(ir, path):
    """Resolve only fields represented in IR. An unknown equality is not evidence."""
    project = ir.get("project") or {}
    key = path.removeprefix("delivery.")
    if key == "shot_count":
        return len(ir.get("shots") or [])
    if key == "shot_kind":
        kinds = {shot.get("shot_kind") for shot in ir.get("shots") or []}
        return next(iter(kinds)) if len(kinds) == 1 else None
    if key == "sound_mode":
        return project.get("sound_mode") or (project.get("audio_policy") or {}).get("mode")
    if key == "delivery_scope":
        return project.get("task_type")
    value = project.get("quality_profile") if key == "visual_style" else (project.get("delivery") or {}).get(key)
    if isinstance(value, dict):
        value = value.get("value")
    return value.get("text") if isinstance(value, dict) else value


def _setting(req):
    """Interpret only explicit, singly valued settings in typed constraints."""
    if req.get("delivery") != "settings":
        return
    kind = req["field_path"].rsplit(".", 1)[-1]
    value = req["value"].strip()
    if kind == "duration":
        match = re.fullmatch(r"(?:全片|总时长|时长|单镜)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:秒|s)[。.]?", value, re.I)
        if not match:
            return
        key, parsed = "duration_sec", float(match.group(1))
    elif kind == "ratio":
        match = re.fullmatch(r"(?:画幅|比例)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*[:：]\s*(\d+)\s*(?:横屏|竖屏)?[。.]?", value)
        if not match:
            return
        key, parsed = "aspect_ratio", ":".join(match.groups())
    else:
        return
    prefix = "shots.*." if req["shots"] else ""
    req.update(scope="shot" if prefix else "project", field_path=prefix + "delivery." + key,
               operator="equals", value=parsed, source_text=value)


def shot_value(shot, path):
    row = (shot.get("delivery") or {}).get(path.rsplit(".", 1)[-1])
    return row.get("value") if isinstance(row, dict) else row


def _candidates(packages, sid):
    rows = [p for p in packages if p.get("shot_id") == sid]
    return [p for p in rows if p.get("role") == "video_candidate"] or [
        p for p in rows if p.get("role") == "candidate_image"]


_CRAFT_BLOCKS = {"performance": "action", "action_feedback": "action", "motion_path": "action",
                 "continuity_state": "continuity", "transition": "continuity", "sound_craft": "sound",
                 "style_detail": "visual", "style_notes": "visual"}


def _shot_craft(source, candidates):
    """Only named creative instructions may migrate. Never take audit or source notes."""
    result = {}
    for field, block in _CRAFT_BLOCKS.items():
        value = source.get(field)
        if isinstance(value, list):
            value = "；".join(str(x) for x in value if str(x).strip())
        if not isinstance(value, str) or not value.strip():
            continue
        text = value.strip()
        if not candidates or not all(text in str(p["blocks"].get(block) or "") for p in candidates):
            raise ValueError("CRAFT_CONSUMPTION_MISSING: %s / %s / %s" % (source.get("id"), field, block))
        result[field] = text
    return result


def _prompt_evidence(chosen, requirements, sid):
    """Keep a literal only if every selected candidate actually contains it."""
    evidence = []
    for req in requirements:
        if req["scope"] != "shot" or req["operator"] == "equals" or not applies_to_shot(req, sid) or not chosen:
            continue
        if req["delivery"] == "pending" or not req["value"].strip():
            continue
        matches = []
        for package in chosen:
            blocks = package.get("blocks") or {}
            for linked in package.get("constraint_evidence") or []:
                block = linked.get("block")
                if (linked.get("constraint_id") == req["source_ref"] and isinstance(blocks, dict)
                        and req["value"] in str(blocks.get(block) or "")):
                    matches.append({"node_id": package["node_id"], "block": block})
                    break
        if len(matches) == len(chosen):
            evidence.append({"requirement_id": req["requirement_id"], "text": req["value"],
                             "kind": req["field_path"].rsplit(".", 1)[-1], "sources": matches})
    return evidence


def check_contract_decisions(contract, decisions):
    """Compare each material decision with its independently stored compiler input."""
    for field in ("aspect_ratio", "fps", "duration_sec", "visual_style"):
        row = decisions.get(field)
        if not row or field not in contract:
            continue
        value = row.get("value")
        if field == "visual_style" and isinstance(value, dict):
            pairs = [(value.get("text"), contract[field])]
            for key in ("register", "technique"):
                if contract.get("visual_style_" + key) is not None:
                    pairs.append((value.get(key), contract["visual_style_" + key]))
        else:
            pairs = [(value, contract[field])]
        if any(a != b or isinstance(a, bool) != isinstance(b, bool) for a, b in pairs):
            raise ValueError("REQ_LOCK_OVERRIDDEN: %s 决策记录与合同实值不一致" % field)


def build(art_dir, intent=None, project_id=None):
    art = load_artifacts(art_dir)
    contract = contract_of(art)
    shots_doc = art.get("shots") or {}
    assets, chain_owner = asset_index(art)
    intent = intent or {}
    decisions = {row["field"]: row for row in contract.get("decision_log") or []}
    if len(decisions) != len(contract.get("decision_log") or []):
        raise ValueError("BLOCK_DUPLICATE_AUTHORITY: 合同存在同名决策")
    check_contract_decisions(contract, decisions)
    for field, row in (intent.get("decisions") or {}).items():
        old = decisions.get(field) or {}
        if old.get("locked") and (old.get("value") != row.get("value") or not row.get("locked")):
            raise ValueError("REQ_LOCK_OVERRIDDEN: %s 与 01 合同不一致" % field)
        decisions[field] = row
    if intent.get("decisions"):
        check_contract_decisions(contract, decisions)
    constraints = {c["id"]: c for c in contract.get("constraints") or []}
    for c in intent.get("constraints") or []:
        old = constraints.get(c["id"]) or {}
        if old.get("locked") and (not c.get("locked") or any(
                old.get(key) != c.get(key) for key in ("text", "kind", "delivery"))
                or (old.get("shots") or []) != (c.get("shots") or [])):
            raise ValueError("REQ_LOCK_OVERRIDDEN: %s 与 01 合同不一致" % c["id"])
        constraints[c["id"]] = c

    def decision(field, fallback=None, fb_source="library_default"):
        row = decisions.get(field)
        if isinstance(row, dict) and row.get("value") is not None:
            source_ref = "intent.json" if field in (intent.get("decisions") or {}) else "01_production_contract.json"
            return _v(row["value"], _source(row), row.get("evidence") or source_ref, bool(row.get("locked")))
        if fallback is not None:
            return _v(fallback, fb_source, "01_production_contract.json")
        return _v(None, "library_default", None, False, "未提供")

    aspect = decision("aspect_ratio", contract.get("aspect_ratio"))
    fps = decision("fps", contract.get("fps"))
    duration = decision("duration_sec", contract.get("duration_sec"))
    style = decision("visual_style", contract.get("visual_style"))

    requirements = []
    n = 0
    for field, row in decisions.items():
        n += 1
        value = row.get("value")
        if isinstance(value, dict):
            value = value.get("text") or ""
        requirements.append({
            "requirement_id": "REQ_%03d" % n,
            "scope": "project",
            "field_path": "delivery.%s" % field,
            "operator": "equals",
            "value": value,
            "strength": "hard" if row.get("locked") else "soft",
            "source_type": _source(row),
            "source_ref": row.get("evidence") or ("intent.json" if field in (intent.get("decisions") or {})
                                                   else "01_production_contract.json"),
            "locked": bool(row.get("locked")),
            "status": "active",
        })
    for c in constraints.values():
        n += 1
        requirements.append({
            "requirement_id": "REQ_%03d" % n,
            "scope": "shot",
            "field_path": "shots.*.%s" % (c.get("kind") or "other"),
            "operator": "prohibits" if c.get("kind") == "negative" else "contains",
            "value": c.get("text") or "",
            "strength": "hard" if c.get("locked") else "soft",
            "source_type": _source(c),
            "delivery": c.get("delivery", "prompt"),
            "source_ref": c.get("id") or "constraint",
            "shots": list(c.get("shots") or []),
            "locked": bool(c.get("locked")),
            "status": "active",
        })
        _setting(requirements[-1])

    chars = [{"character_id": aid, "identity_version": "v%03d" % v.get("version", 1), "look_id": None,
              "declared": bool(v.get("declared", True))}
             for aid, v in assets.items() if str(v.get("kind")).lower() == "character"]
    locs = [{"id": aid, "kind": v.get("kind"), "version": "v%03d" % v.get("version", 1)}
            for aid, v in assets.items() if str(v.get("kind")).lower() in ("scene", "location")]
    props = [{"id": aid, "kind": v.get("kind"), "version": "v%03d" % v.get("version", 1)}
             for aid, v in assets.items() if str(v.get("kind")).lower() == "prop"]

    shots = []
    source_shots = {s["id"]: s for s in contract.get("shots") or []}
    raw_shots = [s for s in (shots_doc.get("shots") or []) if isinstance(s, dict)]
    for i, shot in enumerate(raw_shots):
        sid = str(shot.get("id") or "shot_%02d" % (i + 1))
        candidates = _candidates(art.get("prompts") or [], sid)
        timing = shot.get("shot_timing") or {}
        dur = _num(shot.get("duration_sec", timing.get("duration_sec")))
        clocks = {}
        original = source_shots.get(sid, {})
        if not timing and ("generation_duration_sec" in original or "cut_range" in original):
            raise ValueError("SHOT_DURATION_INVALID: %s 缺少合同指定的素材时长和裁切信息" % sid)
        if timing:
            expected = resolve_shot_timing(timing)
            if expected["duration_sec"] != dur or (original.get("duration_sec") is not None
                                                    and expected != resolve_shot_timing(original)):
                raise ValueError("SHOT_DURATION_INVALID: %s 的合同与分镜时间不一致" % sid)
            clocks = {key: expected[key] for key in ("generation_duration_sec", "cut_range")}
        cam = shot.get("camera") if isinstance(shot.get("camera"), dict) else {}
        movement = cam.get("movement") or shot.get("camera_movement") or "未给"
        selected = []
        explicit_refs = shot.get("asset_refs")
        if isinstance(explicit_refs, list):
            for ref in explicit_refs:
                matches = [aid for aid, asset in assets.items()
                           if asset.get("base_entity_id", aid) == ref.get("entity_id")
                           and asset.get("version", 1) == ref.get("version")]
                if len(matches) != 1:
                    raise ValueError("Unresolved asset version reference: %r" % ref)
                selected.append(matches[0])
        else:
            for ent in shot.get("entities") or []:
                aid = ent.get("asset_id") if isinstance(ent, dict) else ent
                selected.append(chain_owner.get(aid, aid))
        char_refs = [{"character_id": c["character_id"],
                      "identity_version": c["identity_version"], "look_id": c["look_id"]}
                     for c in chars if c["character_id"] in selected]
        location_id = shot.get("environment_id") or next(
            (loc["id"] for loc in locs if loc["id"] in selected), None)
        prop_refs = [p["id"] for p in props
                     if p["id"] in selected or p["id"] in (shot.get("props") or [])]
        next_id = str(raw_shots[i + 1].get("id")) if i + 1 < len(raw_shots) else "END"
        shots.append({
            "shot_id": sid,
            "shot_kind": shot.get("shot_kind"),
            "prompt_constraints": _prompt_evidence(candidates, requirements, sid),
            "craft": _shot_craft(source_shots.get(sid, {}), candidates),
            "scene_id": location_id,
            "order": i,
            "screen_order": i,
            "story_time": shot.get("story_time"),
            "purpose": _v(shot.get("purpose") or shot.get("description") or "", "script",
                          "03_shot_graph_plan.json#%s.description" % sid,
                          False),
            "delivery": {"duration_sec": _v(dur if dur is not None else 0, "script",
                                            "03_shot_graph_plan.json#%s.duration_sec" % sid),
                         "aspect_ratio": aspect.get("value"), "fps": fps.get("value"), **clocks},
            "camera_spec": _v({
                "shot_size": cam.get("shot_scale") or "未给",
                "camera_angle": cam.get("angle") or "未给",
                "camera_movement": cam.get("movement"),
                "lens_status": "selected" if cam.get("lens") else "unknown",
                "lens": cam.get("lens"),
                "height_m": cam.get("height_m"),
            }, "script" if cam else "library_default",
                "03_shot_graph_plan.json#%s.camera" % sid, False,
                None if cam else "镜头参数未给：器材包须站 3 裁决"),
            "composition": _v(shot.get("composition"), "script" if shot.get("composition") else "library_default",
                              "03_shot_graph_plan.json#%s.composition" % sid),
            "lighting": _v(shot.get("lighting"), "script" if shot.get("lighting") else "library_default",
                           "03_shot_graph_plan.json#%s.lighting" % sid),
            "camera_movement": _v(movement, "script" if cam.get("movement") or shot.get("camera_movement") else "library_default",
                                  "03_shot_graph_plan.json#%s.camera.movement" % sid),
            "timeline": {"beats": [{"start_sec": 0, "end_sec": dur or 0,
                                    "action": shot.get("description") or ""}]},
            "asset_refs": {
                "character_refs": char_refs,
                "location_id": location_id,
                "prop_refs": prop_refs,
                "continuity_state_id": None,
            },
            "audio_policy": _audio_policy(contract, shot),
            "transition": {"kind": "cut", "target_shot_id": None if next_id == "END" else next_id,
                           "end_state": "END" if next_id == "END" else None},
        })

    ir = {
        "schema_version": IR_VERSION,
        "project": {
            "project_id": project_id or ("PRJ_%s" % hashlib.sha256(
                (contract.get("goal") or "untitled").encode("utf-8")).hexdigest()[:8]),
            "title": contract.get("goal"),
            "contract_status": contract.get("status"),
            "task_type": contract.get("task_type"),
            "sound_mode": (contract.get("sound") or {}).get("mode"),
            "delivery": {"duration_sec": duration.get("value"), "aspect_ratio": aspect,
                         "fps": fps, "resolution": contract.get("resolution")},
            "quality_profile": style,
            "postproduction_plan": _v(None, "library_default", None, False, "调色/后期未给：站 3 裁决"),
            "audio_policy": _audio_policy(contract),
        },
        "requirements": requirements,
        "assets": {"characters": chars, "locations": locs, "props": props},
        "shots": shots,
        "origin": {"artifacts": art.get("files") or {}, "artifacts_sha256": art.get("hashes") or {}},
    }
    return ir


# ───────────────────────── validate ─────────────────────────

def _affirmative(text, markers):
    return bool(evaluate_constraint(text, {"forbidden": markers})["forbidden"]["violations"])


def _person_present(text):
    # Match complete subject words before applying the shared negation rules.
    text = re.sub(r"吉他|其他|其它", "", text)
    text = re.sub(r"(?<![a-z])(?:wom[ae]n|m[ae]n|person|people|child(?:ren)?|boys?|girls?|actors?|actress(?:es)?)(?![a-z])",
                  "人物", text, flags=re.I)
    return _affirmative(text, PERSON_WORDS)


_AUDIO_NOUN = r"(?:(?:human\s+)?voices?|vocals?|dialog(?:ue)?|narration|music|lyrics?)"
_NO_AUDIO_LIST = re.compile(
    rf"\b(?:no|without)\s+{_AUDIO_NOUN}(?:\s*(?:,\s*(?:(?:and|or)\s+)?|(?:and|or)\s+){_AUDIO_NOUN})+"
    r"(?=\s*(?:[.;!?。\n]|$))", re.I)


def craft_conflicts(craft, empty, policy):
    """Check only applicable creative directions. Off-screen speech alone is not a visible person."""
    conflicts = set()
    visual = "。".join(str(craft.get(key) or "") for key in ("performance", "action_feedback", "motion_path"))
    if empty and _person_present(visual):
        conflicts.add("SHOT_PRESENCE_CONFLICT")
    # Ignore complete negated noun lists only. A new clause is still checked.
    sound = _NO_AUDIO_LIST.sub("", str(craft.get("sound_craft") or ""))
    deny = " ".join(policy.get("deny") or []).lower()
    mode = policy.get("mode")
    if (mode in ("silent", "ambience_only") or "人声" in deny) and _affirmative(
            sound, ("人声", "旁白", "对白", "台词", "说话")):
        conflicts.add("AUDIO_POLICY_VIOLATION")
    if mode == "silent" or any(w in deny for w in ("音乐", "配乐", "bgm", "music")):
        if _affirmative(sound, MUSIC_FORBID):
            conflicts.add("AUDIO_POLICY_VIOLATION")
    return conflicts


STORY_TIME_RE = re.compile(r"^(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?|\d+(?:\.\d+)?s?)$")


def validate(ir, registry=None):
    issues = []
    shots = ir.get("shots") or []
    assets = ir.get("assets") or {}
    char_ids = {c.get("character_id") for c in assets.get("characters") or []}
    shot_ids = [s.get("shot_id") for s in shots]

    if not shots:
        issues.append(_issue("SHOTS_EMPTY", "BLOCK", "IR 里没有镜头", ["shots"]))
        return issues
    if any(not isinstance(sid, str) or not sid.strip() for sid in shot_ids) or len(set(shot_ids)) != len(shot_ids):
        issues.append(_issue("SHOT_ID_INVALID", "BLOCK", "镜头 ID 缺失或重复", ["shots"]))

    delivery = (ir.get("project") or {}).get("delivery") or {}
    project_dur = (delivery.get("duration_sec") or {}).get("value") \
        if isinstance(delivery.get("duration_sec"), dict) else delivery.get("duration_sec")
    if project_dur is not None and _num(project_dur, 0) <= 0:
        issues.append(_issue("PROJECT_DURATION_INVALID", "BLOCK", "项目时长须为有限正数",
                             ["project.delivery.duration_sec"]))
        project_dur = None
    total = 0.0

    for shot in shots:
        sid = shot.get("shot_id")
        base = "shots.%s" % sid
        for field in ("purpose", "camera_spec"):
            row = shot.get(field) or {}
            if not row.get("source_type"):
                issues.append(_issue("REQ_SOURCE_MISSING", "BLOCK",
                                     "%s 的 %s 没有来源" % (sid, field), ["%s.%s" % (base, field)]))
        dur_row = (shot.get("delivery") or {}).get("duration_sec")
        dur = _num(dur_row.get("value") if isinstance(dur_row, dict) else dur_row)
        if not dur or dur <= 0:
            issues.append(_issue("SHOT_DURATION_INVALID", "BLOCK", "%s 时长无效" % sid,
                                 ["%s.delivery.duration_sec" % base]))
        else:
            total += dur
        local = shot.get("delivery") or {}
        if "generation_duration_sec" in local or "cut_range" in local:
            try:
                resolve_shot_timing({"duration_sec": dur, "generation_duration_sec": local.get("generation_duration_sec"),
                                     "cut_range": local.get("cut_range")})
            except ValueError as exc:
                issues.append(_issue("SHOT_DURATION_INVALID", "BLOCK", "%s 素材裁切无效：%s" % (sid, exc),
                                     [base + ".delivery"]))
        for key in ("aspect_ratio", "fps"):
            setting = delivery.get(key)
            if isinstance(setting, dict) and setting.get("locked") and shot_value(shot, key) != setting.get("value"):
                issues.append(_issue("REQ_LOCK_OVERRIDDEN", "BLOCK", "%s 与锁定的项目 %s 不一致" % (sid, key),
                                     ["project.delivery." + key, base + ".delivery." + key]))
        beats = ((shot.get("timeline") or {}).get("beats") or [])
        cursor = 0.0
        if not beats:
            issues.append(_issue("SHOT_DURATION_INVALID", "BLOCK", "%s 时间线为空" % sid,
                                 ["%s.timeline.beats" % base]))
        for b in beats:
            start, end = _num(b.get("start_sec")), _num(b.get("end_sec"))
            if (start is None or end is None or start < 0 or end <= start or
                    end > (_num(dur, 0) + 1e-6) or abs(start - cursor) > 1e-6):
                issues.append(_issue("SHOT_DURATION_INVALID", "BLOCK",
                                     "%s 的时间线越界、重叠、倒序或有空缺" % sid, ["%s.timeline.beats" % base]))
                break
            cursor = end
        if beats and dur:
            span = sum(max(0.0, _num(b.get("end_sec"), 0) - _num(b.get("start_sec"), 0)) for b in beats)
            if abs(span - dur) > 0.01:
                issues.append(_issue("BLOCK_DUPLICATE_AUTHORITY", "BLOCK",
                                     "%s 的时长在 delivery(%.2f) 与 beats(%.2f) 两处定义不一致" % (sid, dur, span),
                                     ["%s.delivery.duration_sec" % base, "%s.timeline.beats" % base]))
        refs = (shot.get("asset_refs") or {}).get("character_refs") or []
        for ref in refs:
            cid = ref.get("character_id") if isinstance(ref, dict) else ref
            if cid not in char_ids:
                issues.append(_issue("ASSET_REF_UNRESOLVED", "BLOCK",
                                     "%s 引用了不存在的角色 %s" % (sid, cid),
                                     ["%s.asset_refs.character_refs" % base]))
        text = " ".join([str((shot.get("purpose") or {}).get("value") or ""),
                         " ".join(str(b.get("action") or "") for b in beats)])
        if not refs and _person_present(text):
            issues.append(_issue("SHOT_PRESENCE_CONFLICT", "BLOCK",
                                 "%s 声明无角色（character_refs=[]），但动作里出现人物" % sid,
                                 ["%s.asset_refs.character_refs" % base, "%s.timeline.beats" % base],
                                 ["空镜不得要求人物/局部/影子出现；需要局部请标 partial_human_presence"]))
        cam = (shot.get("camera_spec") or {}).get("value") or {}
        move = str((shot.get("camera_movement") or {}).get("value") or "")
        locked_off = str(cam.get("camera_movement") or "").lower() in ("locked_off", "static", "fixed", "固定")
        if locked_off and _affirmative(move, MOTION_WORDS):
            issues.append(_issue("CAMERA_MOTION_CONFLICT", "BLOCK",
                                 "%s 镜头规格写固定机位，摄影机块却写了运动：%s" % (sid, move),
                                 ["%s.camera_spec" % base, "%s.camera_movement" % base]))
        ag = shot.get("audio_policy") or {}
        for rule in sorted(craft_conflicts(shot.get("craft") or {}, shot.get("shot_kind") == "empty", ag)):
            reason = "空镜的动作或表演要求人物出现" if rule == "SHOT_PRESENCE_CONFLICT" else "声音设计违反本镜声音策略"
            issues.append(_issue(rule, "BLOCK", "%s %s" % (sid, reason), [base + ".craft"]))
        deny = " ".join(ag.get("deny") or [])
        audio_text = " ".join(str(e.get("name") if isinstance(e, dict) else e)
                              for e in ag.get("sound_events") or []) + " " + text
        if (ag.get("mode") in ("silent", "ambience_only") or any(w in deny for w in PERSON_FORBID)) and _affirmative(audio_text, ("对白", "台词", "说话")):
            issues.append(_issue("AUDIO_POLICY_VIOLATION", "BLOCK",
                                 "%s 声音策略禁人声，但内容里出现对白/台词" % sid,
                                 ["%s.audio_policy.deny" % base]))
        if (ag.get("mode") == "silent" or any(w in deny for w in MUSIC_FORBID)) and _affirmative(audio_text, MUSIC_FORBID):
            issues.append(_issue("AUDIO_POLICY_VIOLATION", "BLOCK",
                                 "%s 声音策略禁音乐，但内容里出现配乐" % sid, ["%s.audio_policy.deny" % base]))
        tr = shot.get("transition") or {}
        tgt = tr.get("target_shot_id")
        if tgt and tgt != "END" and tgt not in shot_ids:
            issues.append(_issue("TRANSITION_TARGET_INVALID", "BLOCK",
                                 "%s 的过渡目标 %s 不存在" % (sid, tgt), ["%s.transition.target_shot_id" % base]))
        if not tr.get("target_shot_id") and not tr.get("end_state"):
            issues.append(_issue("TRANSITION_TARGET_INVALID", "BLOCK",
                                 "%s 既无过渡目标也未声明 END" % sid, ["%s.transition" % base]))
        if str(cam.get("lens_status")) == "unknown":
            issues.append(_issue("EQUIPMENT_UNRESOLVED", "WARN",
                                 "%s 器材未定（lens_status=unknown）：站 3 裁决前不落生成" % sid,
                                 ["%s.camera_spec" % base]))
        if any(w in text for w in VAGUE_WORDS):
            issues.append(_issue("CRAFT_VAGUE_LANGUAGE", "WARN",
                                 "%s 出现抽象审美词，缺可执行细节" % sid, ["%s.timeline.beats" % base]))

    for shot in shots:
        st = shot.get("story_time")
        if st not in (None, "") and not STORY_TIME_RE.match(str(st)):
            issues.append(_issue("STORY_TIME_INVALID", "WARN",
                                 "%s 的 story_time=%r 无法解析（要求 YYYY-MM-DD 或秒数）" % (shot.get("shot_id"), st),
                                 ["shots.%s.story_time" % shot.get("shot_id")]))
    if len(shots) > 1 and any((s.get("asset_refs") or {}).get("continuity_state_id") in (None, "")
                              for s in shots):
        issues.append(_issue("CONTINUITY_UNRESOLVED", "WARN",
                             "存在未绑定连续性状态的镜头：跨镜状态变更无法追踪",
                             ["shots.*.asset_refs.continuity_state_id"]))
    model_id = (ir.get("project") or {}).get("model_id")
    if registry and model_id:
        known = {m.get("model_id") for m in registry.get("models") or []}
        if model_id not in known:
            issues.append(_issue("CAPABILITY_UNREGISTERED", "WARN",
                                 "模型 %s 未登记能力卡：先行预检前请补注册表" % model_id,
                                 ["project.model_id"]))

    for req in ir.get("requirements") or []:
        if not req.get("locked") or req.get("status", "active") != "active":
            continue
        path = req.get("field_path") or ""
        if req.get("operator") == "equals" and path.startswith("delivery."):
            got = project_value(ir, path)
            if got is None or got != req.get("value"):
                issues.append(_issue("REQ_LOCK_OVERRIDDEN", "BLOCK",
                                     "锁定的 %s 为 %s，实际为 %s" % (path, req.get("value"), got),
                                     ["project." + path], [req.get("requirement_id")]))
            setting = delivery.get(path.split(".")[-1])
            if path in ("delivery.aspect_ratio", "delivery.fps") and not (isinstance(setting, dict) and setting.get("locked")):
                for shot in shots:
                    if shot_value(shot, path) != req.get("value"):
                        issues.append(_issue("REQ_LOCK_OVERRIDDEN", "BLOCK",
                                             "%s 的 %s 与项目锁定项不一致" % (shot.get("shot_id"), path),
                                             ["shots.%s.%s" % (shot.get("shot_id"), path)], [req.get("requirement_id")]))
        if req.get("operator") == "equals" and path.startswith("shots.") and ".delivery." in path:
            for shot in shots:
                if applies_to_shot(req, shot.get("shot_id")) and shot_value(shot, path) != req.get("value"):
                    issues.append(_issue("REQ_LOCK_OVERRIDDEN", "BLOCK",
                                         "%s 的锁定设置 %s 与本镜不一致" % (shot.get("shot_id"), path),
                                         [path], [req.get("requirement_id")]))
        if path.startswith("shots.") and (any(s not in shot_ids for s in req.get("shots") or [])
                                          or not any(applies_to_shot(req, s) for s in shot_ids)):
            issues.append(_issue("REQ_TARGET_MISSING", "BLOCK", "锁定要求找不到对应镜头",
                                 [path], [req.get("requirement_id")]))
    if project_dur and abs(total - float(project_dur)) > 0.01:
        issues.append(_issue("PROJECT_DURATION_MISMATCH", "BLOCK",
                             "全片时长锁定 %.2fs，镜头合计 %.2fs" % (float(project_dur), total),
                             ["project.delivery.duration_sec", "shots"],
                             ["调整镜头或显式修订锁定时长"]))
    return issues


def report(ir, issues, stage="pre_generation"):
    status = "BLOCK" if any(i["severity"] == "BLOCK" for i in issues) else (
        "WARN" if issues else "PASS")
    return {"schema_version": IR_VERSION, "validation_id": "VAL_%s" % hashlib.sha256(
        json.dumps(issues, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:8],
        "target_id": (ir.get("project") or {}).get("project_id"),
        "stage": stage, "status": status, "validator_version": VALIDATOR_VERSION,
        "issues": issues}


# ───────────────────────── render 12 blocks ─────────────────────────

def _na(reason):
    return "N/A（%s）" % reason


def render_shot(shot, ir):
    cam = (shot.get("camera_spec") or {}).get("value") or {}
    comp = (shot.get("composition") or {})
    light = (shot.get("lighting") or {})
    move = (shot.get("camera_movement") or {})
    refs = (shot.get("asset_refs") or {})
    chars = refs.get("character_refs") or []
    ag = shot.get("audio_policy") or {}
    tr = shot.get("transition") or {}
    beats = (shot.get("timeline") or {}).get("beats") or []
    dur = shot_value(shot, "duration_sec")
    project = ir.get("project") or {}
    style = (project.get("quality_profile") or {})
    style_text = style.get("value") if isinstance(style, dict) else None
    if isinstance(style_text, dict):
        style_text = style_text.get("text")

    def val(row):
        if isinstance(row, dict) and row.get("value") not in (None, ""):
            return str(row["value"])
        return None

    lines = []
    lines.append("【1 · 后期特效】\n" + (val(project.get("postproduction_plan")) or
                                       _na("调色与后期未给，站 3 裁决（postproduction_plan）")))
    lines.append("【2 · 统一提质层】\n" + (style_text or _na("全片质感未给，站 3 定风格编号后回填")))
    negatives = [r for r in ir.get("requirements") or [] if r.get("operator") == "prohibits"
                 and applies_to_shot(r, shot.get("shot_id")) and r.get("delivery") != "pending"]
    lines.append("【3 · 风险移除 + 禁止出现】\n" + (
        "\n".join(str(r.get("value")) if r.get("delivery") == "prompt" else "禁止出现：" + str(r.get("value"))
                  for r in negatives) if negatives
        else _na("未登记禁止项（requirements 里无 prohibits）")))
    lines.append("【4 · 本镜目的】\n" + (val(shot.get("purpose")) or _na("本镜目的未给")))
    spec_bits = []
    if cam.get("shot_size") and cam.get("shot_size") != "未给":
        spec_bits.append("景别 %s" % cam["shot_size"])
    if cam.get("lens"):
        spec_bits.append("镜头 %s" % cam["lens"])
    spec_bits.append("焦段 %s" % ("未给（lens_status=%s）" % cam.get("lens_status") if cam.get("lens_status") == "unknown" else "已定"))
    if cam.get("height_m"):
        spec_bits.append("机位高度 %s 米" % cam["height_m"])
    if cam.get("camera_angle") and cam["camera_angle"] != "未给":
        spec_bits.append("角度 %s" % cam["camera_angle"])
    if isinstance(dur, float) and dur.is_integer():
        dur = int(dur)
    spec_bits.append("成片时长 %ss" % dur if dur else "时长 未给")
    cut = (shot.get("delivery") or {}).get("cut_range")
    if cut:
        spec_bits += ["生成时长 %ss" % shot_value(shot, "generation_duration_sec"),
                      "素材裁切 %s–%ss" % (cut["start_sec"], cut["end_sec"])]
    spec_bits += ["画幅 %s" % (shot_value(shot, "aspect_ratio") or "未给"),
                  "fps %s" % (shot_value(shot, "fps") or "未给")]
    lines.append("【5 · 镜头规格】\n" + "；".join(spec_bits))
    lines.append("【6 · 构图】\n" + (val(comp) or _na("构图未给（composition）")))
    if chars:
        lines.append("【7 · 人物与环境】\n" + "；".join(
            "角色 %s（identity %s / look %s）" % (c.get("character_id"), c.get("identity_version"), c.get("look_id"))
            for c in chars) + ("；场景 %s" % refs.get("location_id") if refs.get("location_id") else ""))
    elif shot.get("shot_kind") in ("character", "dialogue"):
        lines.append("【7 · 人物与环境】\n人物引用未绑定，按本镜文字核实可见范围与资产。")
    else:
        lines.append("【7 · 人物与环境】\n人物：不适用（character_refs=[]）")
    if not chars and refs.get("location_id"):
        lines[-1] += "\n场景 %s" % refs["location_id"]
    if refs.get("prop_refs"):
        lines[-1] += "\n道具 " + "、".join(refs["prop_refs"])
    lines.append("【8 · 光位与影调】\n" + (val(light) or _na("光位未给（lighting）")))
    lines.append("【9 · 时间线】\n" + ("；".join(
        "%.1f–%.1fs %s" % (_num(b.get("start_sec"), 0), _num(b.get("end_sec"), 0), b.get("action"))
        for b in beats) or _na("时间线未给")))
    lines.append("【10 · 摄影机】\n" + (val(move) or _na("运镜未给（camera_movement）")))
    allow = "、".join(ag.get("allow") or []) or "无"
    deny = "、".join(ag.get("deny") or []) or "无"
    lines.append("【11 · 声音】\n模式 %s；允许 %s；禁止 %s；对白 %s" % (
        ag.get("mode"), allow, deny, ag.get("dialogue")))
    lines.append("【12 · 过渡压力】\n" + (
        ("接 %s（%s）" % (tr.get("target_shot_id"), tr.get("kind"))) if tr.get("target_shot_id")
        else ("END" if tr.get("end_state") == "END" else "END：%s" % (tr.get("end_state") or "结束画面未写"))))
    positions = {"style_detail": 1, "style_notes": 2, "action_feedback": 9, "motion_path": 9,
                 "continuity_state": 12, "style": 2, "negative": 3, "duration": 5, "ratio": 5, "composition": 6,
                 "visual": 7, "action": 9, "performance": 9, "camera": 10, "sound": 11,
                 "sound_craft": 11, "continuity": 12, "transition": 12}
    additions = [{"kind": key, "text": val} for key, val in (shot.get("craft") or {}).items()]
    for item in additions + (shot.get("prompt_constraints") or []):
        index = positions.get(item["kind"], 4) - 1
        if item["text"] not in lines[index]:
            if lines[index].partition("\n")[2].startswith(("N/A（", "未给")):
                lines[index] = lines[index].partition("\n")[0]
            lines[index] += "\n" + item["text"]
    return "## %s\n\n" % shot.get("shot_id") + "\n\n".join(lines)


def render(ir):
    head = ["# 12 块 Canonical Prompt（由 Production IR 编译，勿手改）", "",
            "> 权威：`production-ir/v1`（%s）。本文件是派生视图；改动必须回 IR 再重编。" % IR_VERSION, ""]
    body = [render_shot(s, ir) for s in ir.get("shots") or []]
    return "\n".join(head + body).rstrip() + "\n"


def output_conflicts(inputs, outputs):
    """Also catch a symlink or hard link to an input or another output."""
    sources = [Path(source) for source in inputs if source]
    for output in outputs:
        if not output:
            continue
        path = Path(output)
        if any(path.resolve() == src.resolve() or (src.exists() and path.exists() and path.samefile(src))
               for src in sources):
            return True
        sources.append(path)
    return False


def run_build(args):
    sources = [Path(args.artifacts) / name for names in ARTIFACT_FILES.values() for name in names]
    if output_conflicts(sources + [args.intent], [args.out, args.report]):
        print("IR 输出、报告和输入须使用不同文件", file=sys.stderr)
        return RC_USAGE
    try:
        intent = _load(args.intent) if args.intent else None
        ir = build(args.artifacts, intent, args.project_id)
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as exc:
        issue = _issue("IR_BUILD_FAILED", "BLOCK", str(exc))
        if args.report:
            _write(args.report, json.dumps(report({}, [issue]), ensure_ascii=False, indent=2) + "\n")
        print("[BLOCK] %s" % exc, file=sys.stderr)
        return RC_FAIL
    rep = report(ir, validate(ir))
    if args.report:
        _write(args.report, json.dumps(rep, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    if args.out:
        _write(args.out, json.dumps(ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print("IR：%s（%d 镜 / %d 条要求 / 状态 %s）" % (
        args.out or "-", len(ir["shots"]), len(ir["requirements"]), rep["status"]))
    for i in rep["issues"]:
        print("[%s] %-26s %s" % (i["severity"], i["rule_id"], i["message"]))
    return _rc(rep)


def run_validate(args):
    ir = _load(args.ir)
    reg = _load(args.registry) if getattr(args, "registry", None) else None
    rep = report(ir, validate(ir, reg))
    print(json.dumps(rep, ensure_ascii=False, indent=2, sort_keys=True))
    return _rc(rep)


def run_render(args):
    if output_conflicts([args.ir], [args.out]):
        print("渲染结果不能覆盖输入 IR", file=sys.stderr)
        return RC_USAGE
    ir = _load(args.ir)
    blocks = [i for i in validate(ir) if i["severity"] == "BLOCK"]
    if blocks:
        print(json.dumps(blocks, ensure_ascii=False), file=sys.stderr)
        return RC_FAIL
    text = render(ir)
    if args.out:
        _write(args.out, text)
    print(text)
    return RC_OK


def _rc(rep):
    if rep["status"] == "BLOCK":
        return RC_FAIL
    if not (rep.get("issues")):
        return RC_OK
    return RC_WARN


def self_test():
    base = {
        "schema_version": IR_VERSION,
        "project": {"project_id": "PRJ_T", "delivery": {
            "duration_sec": {"value": 6, "source_type": "user_explicit", "locked": True},
            "aspect_ratio": {"value": "2.39:1", "source_type": "user_explicit", "locked": True},
            "fps": {"value": 24, "source_type": "user_explicit", "locked": True}}},
        "requirements": [
            {"requirement_id": "REQ_001", "scope": "project", "field_path": "delivery.aspect_ratio",
             "operator": "equals", "value": "2.39:1", "strength": "hard",
             "source_type": "user_explicit", "source_ref": "input", "locked": True, "status": "active"},
            {"requirement_id": "REQ_002", "scope": "shot", "field_path": "shots.*.sound",
             "operator": "prohibits", "value": "人声", "strength": "hard",
             "source_type": "user_explicit", "source_ref": "input", "locked": True, "status": "active"},
        ],
        "assets": {"characters": [{"character_id": "char_01", "identity_version": "v001"}],
                   "locations": [], "props": []},
        "shots": [{
            "shot_id": "shot_01", "order": 0,
            "purpose": {"value": "让她看见车里有人", "source_type": "script"},
            "delivery": {"duration_sec": {"value": 6, "source_type": "script"},
                         "aspect_ratio": "2.39:1", "fps": 24},
            "camera_spec": {"value": {"shot_size": "MCU", "lens_status": "selected", "camera_movement": "static"},
                            "source_type": "script"},
            "composition": {"value": "主体画面左半", "source_type": "script"},
            "lighting": {"value": "顶灯为主", "source_type": "script"},
            "camera_movement": {"value": "固定", "source_type": "script"},
            "timeline": {"beats": [{"start_sec": 0, "end_sec": 6, "action": "擦镜面后停住"}]},
            "asset_refs": {"character_refs": [{"character_id": "char_01"}], "location_id": None},
            "audio_policy": {"mode": "ambience_only", "allow": ["水声"], "deny": ["人声"], "dialogue": "none"},
            "transition": {"kind": "cut", "target_shot_id": "END"},
        }],
    }
    import copy
    cases = []

    def case(name, mutate, expect):
        ir = copy.deepcopy(base)
        mutate(ir)
        cases.append((name, ir, expect))

    case("baseline", lambda ir: None, [])
    case("no_source", lambda ir: ir["shots"][0].pop("purpose"), ["REQ_SOURCE_MISSING"])
    case("dur_zero", lambda ir: ir["shots"][0]["delivery"]["duration_sec"].update({"value": 0}),
         ["PROJECT_DURATION_MISMATCH", "SHOT_DURATION_INVALID"])
    case("dup_authority", lambda ir: ir["shots"][0]["timeline"]["beats"][0].update({"end_sec": 5}),
         ["BLOCK_DUPLICATE_AUTHORITY"])
    case("presence", lambda ir: (ir["shots"][0]["asset_refs"].update({"character_refs": []}),
                                 ir["shots"][0]["timeline"]["beats"][0].update({"action": "她的手停住"})),
         ["SHOT_PRESENCE_CONFLICT"])
    case("motion", lambda ir: (ir["shots"][0]["camera_movement"].update({"value": "缓慢推近"}),
                               ir["shots"][0]["camera_spec"]["value"].update({"camera_movement": "locked_off"})),
         ["CAMERA_MOTION_CONFLICT"])
    case("audio", lambda ir: ir["shots"][0]["timeline"]["beats"][0].update({"action": "她说台词"}),
         ["AUDIO_POLICY_VIOLATION"])
    case("asset", lambda ir: ir["shots"][0]["asset_refs"].update(
        {"character_refs": [{"character_id": "char_99"}]}), ["ASSET_REF_UNRESOLVED"])
    case("transition", lambda ir: ir["shots"][0]["transition"].update({"target_shot_id": "shot_99"}),
         ["TRANSITION_TARGET_INVALID"])
    case("locked_aspect", lambda ir: ir["project"]["delivery"].update(
        {"aspect_ratio": {"value": "16:9", "source_type": "agent_proposed", "locked": False}}),
         ["REQ_LOCK_OVERRIDDEN"])
    case("project_dur", lambda ir: ir["project"]["delivery"].update(
        {"duration_sec": {"value": 20, "source_type": "user_explicit", "locked": True}}),
         ["PROJECT_DURATION_MISMATCH"])

    bad = 0
    for name, ir, expect in cases:
        got = sorted({i["rule_id"] for i in validate(ir)})
        if got != sorted(expect):
            bad += 1
            print("[FAIL] %-16s expected=%s got=%s" % (name, expect, got))
        else:
            print("[PASS] %-16s %s" % (name, got or "-"))
    # 确定性 + 渲染断言
    text1, text2 = render(base), render(copy.deepcopy(base))
    checks = [
        ("编译确定性", text1 == text2),
        ("12 块齐全", sum(1 for l in text1.splitlines() if re.match(r"^【\d+ · ", l)) == 12),
        ("空镜写 N/A", "人物：不适用" in render({**base, "shots": [{**base["shots"][0],
                                                                    "asset_refs": {"character_refs": []}}]})),
    ]
    for label, ok in checks:
        if not ok:
            bad += 1
            print("[FAIL] %s" % label)
        else:
            print("[PASS] %s" % label)
    print("自检：%d 项，%d 失败" % (len(cases) + len(checks), bad))
    return RC_OK if not bad else RC_FAIL


def main(argv=None):
    ap = argparse.ArgumentParser(description="Production IR（唯一事实来源 + 12 块编译 + 规则校验）")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build")
    b.add_argument("--artifacts", required=True)
    b.add_argument("--out")
    b.add_argument("--report", help="同时写出本次 IR 校验结果（含 WARN/BLOCK）")
    b.add_argument("--intent")
    b.add_argument("--project-id")
    v = sub.add_parser("validate")
    v.add_argument("--ir", required=True)
    v.add_argument("--registry")
    r = sub.add_parser("render")
    r.add_argument("--ir", required=True)
    r.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.cmd == "build":
        return run_build(args)
    if args.cmd == "validate":
        return run_validate(args)
    if args.cmd == "render":
        return run_render(args)
    ap.print_help()
    return RC_USAGE


if __name__ == "__main__":
    sys.exit(main())
