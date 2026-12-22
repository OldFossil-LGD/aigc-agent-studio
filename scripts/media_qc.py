#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""媒体 QC 与定向修复计划：把成片检查结果统一成 issue 格式，并给出最小影响域。

为什么要有它（改造书 §6）：结构 PASS 不等于画面成立。此前 `film_qc_gate.py` 能测
黑帧/静音/时长/画幅/fps/切点，但它的结论停在一份独立报告里，跟 IR 的镜头对不上，
于是"哪一镜要重做"仍靠人翻时间线。

本模块只做三件事：
  ① 跑既有的 `film_qc_gate.py`（不重复实现检测），把结果归一成统一 issue 结构；
  ② 按 IR 的镜头时长表把问题**映射到 shot_id**（时间点 → 镜头）；
  ③ 给**定向修复计划**：影响域（哪一镜/哪些下游）+ 建议动作 + 成本口径（不做自动重跑）。

永不自动重生成：`--repair-plan` 只打印计划；真实重跑仍要显式批准（站 6.5 纪律）。

退出码：0 通过 ｜ 1 有 BLOCK/检查失败 ｜ 2 用法错误 ｜ 3 未验证（缺文件/缺预期） ｜ 4 工具不可用

用法：
  python scripts/media_qc.py --video out/final.mp4 --ir out/16_production_ir.json [--repair-plan]
  python scripts/media_qc.py --self-test
"""
from __future__ import print_function

import argparse
import io
import json
import math
import os
import subprocess
import sys
from decimal import Decimal, InvalidOperation

try:
    from .filmdsl_bridge import RC_FAIL, RC_OK, RC_USAGE
    from .film_qc_gate import _fingerprint
except ImportError:
    from filmdsl_bridge import RC_FAIL, RC_OK, RC_USAGE
    from film_qc_gate import _fingerprint

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "film_qc_gate.py")
RC_EMPTY, RC_WARN = 3, 4


def _shots(ir):
    out = []
    t = Decimal(0)
    seen = set()
    if not isinstance(ir.get("shots", []), list):
        raise ValueError("shots must be a list")
    for s in ir.get("shots", []):
        sid = s.get("shot_id")
        if not isinstance(sid, str) or not sid.strip() or sid in seen:
            raise ValueError("missing or duplicate shot_id")
        seen.add(sid)
        value = (s.get("delivery") or {}).get("duration_sec")
        value = value.get("value") if isinstance(value, dict) else value
        try:
            duration = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"invalid duration for {sid}") from exc
        if not duration.is_finite() or not math.isfinite(float(duration)) or duration <= 0:
            raise ValueError(f"invalid duration for {sid}")
        start = float(t)
        t += duration
        if not math.isfinite(float(t)) or float(t) <= start:
            raise ValueError(f"invalid interval for {sid}")
        out.append({"shot_id": sid, "start": start, "end": float(t)})
    return out


def shot_at(shots, sec):
    for s in shots:
        if s["start"] <= sec < s["end"]:
            return s["shot_id"]
    return None


def run_gate(video, expect=None):
    if not os.path.isfile(video):
        return RC_EMPTY, {"error": "找不到视频：%s" % video}
    command = [sys.executable, GATE, "--video", os.path.abspath(video)]
    for key, flag in (("duration", "--expect-duration"), ("ratio", "--expect-ratio"),
                      ("fps", "--expect-fps"), ("cuts", "--expect-cuts")):
        if (expect or {}).get(key) is not None:
            command.extend([flag, str(expect[key])])
    try:
        r = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return RC_FAIL, {"error": str(exc)}
    try:
        payload = json.loads(r.stdout or "")
        json.dumps(payload, allow_nan=False)
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        payload = {"raw": ((r.stdout or "") + (r.stderr or ""))[-2000:]}
    return r.returncode, payload


def normalize(payload, shots):
    issues = []
    for item in payload.get("failures") or payload.get("issues") or []:
        if not isinstance(item, dict) or not isinstance(item.get("code"), str) or not item["code"].strip():
            raise ValueError("invalid gate failure")
        segments = item.get("segments", [item])
        if not isinstance(segments, list) or not segments:
            raise ValueError("invalid failure segments")
        for segment in segments:
            if not isinstance(segment, dict):
                raise ValueError("invalid failure segment")
            time = segment.get("time_sec", segment.get("time", segment.get("black_start", segment.get("start"))))
            end = segment.get("black_end", segment.get("end"))
            if time is not None:
                time = float(time)
                if not math.isfinite(time):
                    raise ValueError("invalid segment time")
            if end is not None:
                end = float(end)
                if time is None or not math.isfinite(end) or end <= time:
                    raise ValueError("invalid segment interval")
                # Half-open intervals avoid blaming the next shot at an exact cut.
                hits = [s["shot_id"] for s in shots if s["start"] < end and s["end"] > time]
            else:
                hits = [shot_at(shots, time)] if time is not None else []
            for sid in hits or [None]:
                issues.append({
                    "issue_id": "QC_%s_%d" % (item["code"], len(issues)),
                    "rule_id": item["code"],
                    "severity": "BLOCK", "affected_paths": ["media"], "shot_id": sid,
                    "evidence": [str(segment)[:300]],
                    "suggestion": "按检查原因修复受影响镜头或全片容器，重新核验",
                })
    return issues


def repair_plan(issues, shots):
    by_shot = {}
    for i in issues:
        by_shot.setdefault(i.get("shot_id") or "UNMAPPED", []).append(i["rule_id"])
    plan = []
    for sid, rules in by_shot.items():
        plan.append({"scope": sid, "rules": sorted(set(rules)),
                     "affected_downstream": ["assembly", "final_composite"] if sid == "UNMAPPED" else ["assembly"],
                     "action": ("检查母版、封装与导出设置，修正后复测" if sid == "UNMAPPED"
                                else "核对源素材、剪辑点和声轨，优先局部修复后复测"),
                     "auto_retry": False})
    return plan


def self_test():
    import tempfile
    bad = 0
    shots = [{"shot_id": "shot_01", "start": 0, "end": 6}, {"shot_id": "shot_02", "start": 6, "end": 12}]
    checks = [
        ("时间点映射到镜头", shot_at(shots, 7.5) == "shot_02" and shot_at(shots, 0.3) == "shot_01"),
        ("越界时间不给假镜头", shot_at(shots, 99) is None),
        ("空 payload 归零", normalize({}, shots) == []),
        ("修复计划不自动重跑", all(p["auto_retry"] is False for p in repair_plan(
            [{"rule_id": "BLACK_FRAME", "shot_id": "shot_01"}], shots))),
        ("不存在的视频判 EMPTY", run_gate(os.path.join(tempfile.gettempdir(), "no_such_media_xyz.mp4"))[0] == RC_EMPTY),
    ]
    for label, ok in checks:
        if not ok:
            bad += 1
            print("[FAIL] %s" % label)
        else:
            print("[PASS] %s" % label)
    print("自检：%d 项，%d 失败" % (len(checks), bad))
    return RC_OK if not bad else RC_FAIL


def main(argv=None):
    ap = argparse.ArgumentParser(description="媒体 QC 归一与定向修复计划")
    ap.add_argument("--video")
    ap.add_argument("--ir")
    ap.add_argument("--repair-plan", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.video:
        ap.print_help()
        return RC_USAGE
    ir = {}
    report = {"scope": "technical_only", "review_status": "NOT_VERIFIED", "issues": []}
    try:
        if args.ir is not None:
            with io.open(args.ir, encoding="utf-8-sig") as handle:
                ir = json.load(handle)
        delivery = ir.get("project", {}).get("delivery", {})
        if not isinstance(delivery, dict):
            raise ValueError("invalid delivery settings")
        shots = _shots(ir)
    except (ValueError, OSError, AttributeError, TypeError) as exc:
        print(json.dumps(dict(report, status="ERROR", exit_code=RC_USAGE, error=str(exc)), ensure_ascii=False))
        return RC_USAGE
    expect = {}
    for field, key in (("duration_sec", "duration"), ("aspect_ratio", "ratio"), ("fps", "fps"), ("cuts", "cuts")):
        value = delivery.get(field)
        value = value.get("value") if isinstance(value, dict) else value
        if value is not None:
            expect[key] = value
    try:
        initial = os.stat(args.video)
    except OSError:
        initial = None  # Preserve the gate's missing-file status unless it claims PASS.
    rc, payload = run_gate(args.video, expect)
    report.update(gate_exit_code=rc, gate_result=payload)
    statuses = {RC_OK: "PASS", RC_FAIL: "FAIL", RC_USAGE: "ERROR", RC_EMPTY: "NOT_VERIFIED", RC_WARN: "WARN"}
    try:
        if (not isinstance(payload, dict) or rc not in statuses
                or payload.get("status", statuses[rc] if rc >= RC_USAGE else None) != statuses[rc]
                or type(payload.get("exit_code", rc)) is not int or payload.get("exit_code", rc) != rc
                or payload.get("scope", "technical_only") != "technical_only"
                or payload.get("review_status", "NOT_VERIFIED") != "NOT_VERIFIED"
                or ("path" in payload and os.path.abspath(payload["path"]) != os.path.abspath(args.video))):
            raise ValueError("inconsistent technical gate report")
        report.update(status=statuses[rc], exit_code=rc)
        if rc in (RC_OK, RC_FAIL):
            failures = payload.get("failures", payload.get("issues"))
            if (not isinstance(failures, list) or bool(failures) != (rc == RC_FAIL)
                    or (rc == RC_OK and (payload.get("issues") or payload.get("error")))):
                raise ValueError("missing or contradictory technical findings")
            if rc == RC_OK:
                if not payload.get("path") or initial is None or not os.path.isfile(args.video):
                    raise ValueError("missing technical gate media identity")
                digest, size = _fingerprint(args.video)
                current = os.stat(args.video)
                if (not size or size != current.st_size or payload.get("media_sha256") != digest
                        or type(payload.get("media_byte_count")) is not int or payload["media_byte_count"] != size
                        or not os.path.samestat(initial, current) or initial.st_size != size
                        or initial.st_mtime_ns != current.st_mtime_ns):
                    raise ValueError("technical gate media identity mismatch")
            issues = normalize(payload, shots)
            for issue in issues:
                if issue["rule_id"] in {"INVALID_EXPECTATION", "MEDIA_ANALYSIS_FAILED", "MEDIA_CHANGED_DURING_QC"}:
                    raise ValueError(issue["rule_id"])
            report.update(status="BLOCK" if issues else "PASS", issues=issues)
            if args.repair_plan:
                report["repair_plan"] = repair_plan(issues, shots)
    except (ValueError, TypeError, OverflowError, OSError) as exc:
        report.update(status="ERROR", exit_code=RC_FAIL, error=str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
