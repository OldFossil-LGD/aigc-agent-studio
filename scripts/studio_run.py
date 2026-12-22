#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一句话到交付：一条命令跑完「拆解 → 编译 → IR → 12 块视图」，不暴露内部术语。

为什么要有它（用户视角）：用户不该知道什么是 IR、12 块、FilmDSL。
他只会说"做一条 X 秒的片子"。所以入口只留**一条命令**，中间产物（10–17 号）
按标准自动落盘；任何一环 BLOCK 就停并说明"缺什么、回哪一站"，而不是让他读 JSON。

流水线（全部只读/离线，不点火）：
  ① 有剧本 → `breakdown_compile`（拆解单 10 / 编译输入 11 / 分镜表 12）
  ② `compile_production`（01–08 计划与提示词包）
  ③ `production_ir` build（16 IR）+ validate（17 报告）
  ④ `production_ir` render（15 十二块视图）
  ⑤ 汇总 `00_run_report.json`（每步退出码 + BLOCK 摘要）

退出码：0 已跑完（详见报告 PASS/WARN） ｜ 1 有站 BLOCK ｜ 2 用法错误

用法：
  python scripts/studio_run.py --script 剧本.md --out projects/P1 [--duration 90] [--aspect 16:9] [--style 写实电影纪录片] [--asset-spec 资产描述.json]
  python scripts/studio_run.py --artifacts out/ --out projects/P1     # 接已有 01–04
  python scripts/studio_run.py --self-test
"""
from __future__ import print_function

import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys

try:
    from ._common import write_json as _write
except ImportError:
    from _common import write_json as _write

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
RC_OK, RC_FAIL, RC_USAGE = 0, 1, 2


def _run(script, args):
    r = subprocess.run([PY, os.path.join(HERE, script)] + args, capture_output=True,
                       text=True, encoding="utf-8", env=ENV)
    return {"script": script, "exit": r.returncode,
            "stdout_tail": (r.stdout or "").strip().splitlines()[-6:],
            "stderr_tail": (r.stderr or "").strip().splitlines()[-3:]}


def _check_plan(folder):
    """Reconcile all four supplied files, without changing or replacing them."""
    if __package__:
        from . import compile_production as compiler
        from .filmdsl_bridge import load_artifacts, contract_of
        from .production_records import validate_records
    else:
        import compile_production as compiler
        from filmdsl_bridge import load_artifacts, contract_of
        from production_records import validate_records
    art = load_artifacts(folder)
    contract, assets, graph, prompts = contract_of(art), art["assets"], art["shots"], art["prompts"]
    if not contract or not assets or not graph or not prompts or contract.get("deliverable") == "mirror":
        raise ValueError("需要同一批次的 01–04 生产计划，镜像图不能代替分镜计划")
    compiler.validate_contract_result(art["contract"])
    compiler.validate_shot_graph(graph)
    validate_records(graph)
    if compiler.compile_asset_graph(contract) != assets:
        raise ValueError("02 资产与 01 合同不一致")
    source = compiler.compile_shot_graph(contract, assets)
    if compiler.task_type_for(contract) in ("prompt_only", "single_shot"):
        source = compiler.project_task_graph(contract, source)
    if source.get("shots") != graph.get("shots"):
        raise ValueError("03 镜头与 01–02 不一致")
    expected = compiler.compile_prompt_packages(contract, assets, graph)
    if compiler.bind_record_packages(graph, expected) != prompts:
        raise ValueError("04 正文或绑定与 01–03 不一致")
    for package in prompts:
        compiler.validate_prompt_package(package)
        if graph["production_records"][package["node_id"]]["source_prompt_package"] != {
                key: value for key, value in package.items() if key != "record_binding"}:
            raise ValueError("03 记录与 04 正文不一致")
    gate = compiler.evaluate(contract, assets, graph, prompts)
    if gate["status"] != "PASS":
        raise ValueError("01–04 门禁失败：%s" % gate["failures"][:2])
    for name in ("06_gate_results.json", "10_claim_gate.json"):
        path = Path(folder) / name
        if path.exists() and json.loads(path.read_text(encoding="utf-8")).get("status") != "PASS":
            raise ValueError("%s 未通过" % name)


def _inventory(out):
    return {p.name: p.stat().st_mtime_ns for p in Path(out).iterdir()
            if p.name != "00_run_report.json"}


def run(script=None, artifacts=None, out=".", duration=None, aspect=None, style=None,
        asset_spec=None):
    if bool(script) == bool(artifacts):
        raise ValueError("--script 与 --artifacts 须且仅须指定一项")
    os.makedirs(out, exist_ok=True)
    steps = []
    before = _inventory(out)

    def finish(blk=None):
        return _finish(out, steps, before, blk)

    if any((Path(out) / name).exists() for name in ("12_intent_delivery_package.json", "13_Draft_Prompt.md",
                                                    "13_Final_Prompt.md", "14_delivery_verification.json")):
        return finish("输出目录已有阶段一交付，制作计划应另选 --out，保留原 15 号视图")

    if script:
        args = ["--script", script, "--out", out]
        for flag, value in (("--duration", duration), ("--aspect", aspect), ("--style", style),
                            ("--asset-spec", asset_spec)):
            if value:
                args += [flag, str(value)]
        steps.append(_run("breakdown_compile.py", args))
        if steps[-1]["exit"] not in (0, 4):
            return finish("剧本拆解未通过")
        artifacts = out
    plan = os.path.join(out, "plan")
    plan_names = ("01_production_contract.json", "02_asset_graph_plan.json", "03_shot_graph_plan.json",
                  "03_mirror_graph.json", "04_prompt_packages.jsonl")
    if not script and any((Path(artifacts) / name).exists() for name in plan_names):
        plan = os.path.abspath(artifacts)
        try:
            _check_plan(plan)
        except Exception as exc:  # Includes JSON Schema errors and missing validator dependencies.
            return finish("已有 01–04 计划核对失败：%s" % str(exc)[:500])
    else:
        steps.append(_run("compile_production.py", [os.path.join(artifacts, "11_compiler_input.json"),
                                                    "--out", plan]))
        if steps[-1]["exit"] != 0:
            return finish("计划编译未通过，请核对 11_compiler_input.json 和本次门禁结果")
    steps.append(_run("production_ir.py", ["build", "--artifacts", plan,
                                           "--out", os.path.join(out, "16_production_ir.json"),
                                           "--report", os.path.join(out, "17_validation_report.json")]))
    if steps[-1]["exit"] not in (0, 4):
        return finish("IR 校验 BLOCK")
    steps.append(_run("production_ir.py", ["render", "--ir", os.path.join(out, "16_production_ir.json"),
                                           "--out", os.path.join(out, "15_Canonical_Prompt.md")]))
    if steps[-1]["exit"] != 0:
        return finish("提示词渲染未通过")
    # 提示词语义层（Prompt AST v2）+ 锁定项消费证明
    steps.append(_run("prompt_ast.py", ["build", "--ir", os.path.join(out, "16_production_ir.json"),
                                        "--out", os.path.join(out, "18_prompt_ast.json")]))
    if steps[-1]["exit"] != 0:
        return finish("Prompt AST 校验未通过")
    # 图权威（Workflow Graph IR v2）：由 03 号图迁移，供落线闸门与差异分析使用
    plan_graph = os.path.join(plan, "03_shot_graph_plan.json")
    if os.path.isfile(plan_graph):
        steps.append(_run("workflow_graph_ir.py", ["build", "--in", plan_graph,
                                                   "--out", os.path.join(out, "19_graph_ir.json")]))
        if steps[-1]["exit"] not in (0, 4):
            return finish("Workflow Graph IR 校验未通过")
    return finish()


def _finish(out, steps, before, blk=None):
    status = "BLOCK" if blk else "WARN" if any(s["exit"] == 4 for s in steps) else "PASS"
    report = {"status": status, "blocked_at": blk, "steps": steps,
              "generation_authorized": False, "media_quality_verified": False,
              "artifacts": sorted(n for n, stamp in _inventory(out).items() if stamp != before.get(n))}
    _write(os.path.join(out, "00_run_report.json"), report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return RC_FAIL if blk else RC_OK


def self_test():
    import shutil
    import tempfile

    bad = 0
    root = tempfile.mkdtemp(prefix="studiorun_")
    try:
        script = os.path.join(root, "script.txt")
        with io.open(script, "w", encoding="utf-8") as f:
            f.write("人物：林\n道具：玻璃门\n\n场景一 便利店门口 雨夜 外\n\n"
                    "近景 固定 5秒 林站在雨棚下，抬手抹掉眉骨上的雨水。\n")
        spec_path = os.path.join(root, "asset_spec.json")
        with io.open(spec_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"char_01": "24 岁短发青年，湿透的深色夹克",
                                "loc_01": "便利店门头，雨棚与霓虹招牌，雨夜",
                                "prop_01": "玻璃门，门轴干涩，门框有冷凝水珠"}, ensure_ascii=False))
        out = os.path.join(root, "proj")
        rc = run(script=script, out=out, duration=5, aspect="16:9", style="写实电影纪录片",
                 asset_spec=spec_path)
        arts = set(os.listdir(out)) if os.path.isdir(out) else set()
        checks = [
            ("一条命令跑通", rc == RC_OK),
            ("拆解单在", "10_breakdown.json" in arts),
            ("编译输入在", "11_compiler_input.json" in arts),
            ("IR 在", "16_production_ir.json" in arts),
            ("IR 校验报告在", "17_validation_report.json" in arts),
            ("12 块视图在", "15_Canonical_Prompt.md" in arts),
            ("Prompt AST 在", "18_prompt_ast.json" in arts),
            ("Graph IR 在", "19_graph_ir.json" in arts),
            ("运行报告在", "00_run_report.json" in arts),
        ]
        view = os.path.join(out, "15_Canonical_Prompt.md")
        text = ""
        if os.path.isfile(view):
            with io.open(view, encoding="utf-8") as f:
                text = f.read()
        checks.append(("视图含 12 块头", sum(1 for l in text.splitlines() if l.startswith("【") and " · " in l) == 12))
        with io.open(os.path.join(out, "00_run_report.json"), encoding="utf-8") as f:
            checks.append(("不点火", "run\": true" not in json.dumps(json.load(f))))
        for label, ok in checks:
            if not ok:
                bad += 1
                print("[FAIL] %s" % label)
            else:
                print("[PASS] %s" % label)
        print("自检：%d 项，%d 失败" % (len(checks), bad))
        return RC_OK if not bad else RC_FAIL
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="一句话到交付（拆解→编译→IR→12 块）")
    ap.add_argument("--script")
    ap.add_argument("--artifacts")
    ap.add_argument("--out", default=".")
    ap.add_argument("--duration", type=float)
    ap.add_argument("--aspect")
    ap.add_argument("--style")
    ap.add_argument("--asset-spec")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if not (args.script or args.artifacts):
        ap.print_help()
        return RC_USAGE
    try:
        return run(args.script, args.artifacts, args.out, args.duration, args.aspect,
                   args.style, args.asset_spec)
    except ValueError as exc:
        print("用法错误：%s" % exc)
        return RC_USAGE


if __name__ == "__main__":
    sys.exit(main())
