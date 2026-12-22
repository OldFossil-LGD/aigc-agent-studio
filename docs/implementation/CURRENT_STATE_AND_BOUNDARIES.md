# 当前事实与边界（CURRENT_STATE_AND_BOUNDARIES）

> 依据：《架构审查 2026-10-31》《Codex 标准化实施任务书 v1.0》。
> 本文件先固定"本仓库实际有什么"，避免把审查对象（zip）与本仓库混为一谈。

## 1 · 基线核对：审查对象 ≠ 本仓库（必须先说）

| 审查/任务书提到的文件 | 本仓库 | 处理 |
|---|---|---|
| `scripts/grill_session.py` / `grill_bank.py` / `grill_ledger.py` | **不存在** | P2-02（GrillMe 会话）标 `N/A_IN_THIS_REPO`；本仓库的意图入口是 `intent-handoff/v1` |
| `schemas/creative_intent_contract.schema.json` | **不存在** | 同上；现有等价物是 `schemas/intent_handoff.schema.json` |
| `scripts/compile_production_contract.py` | 存在 | 复用 |
| `graph_plan_lint.py` / `compile_libtv_commands.py` / `apply_libtv_plan.py` | 存在 | 本轮修复对象 |
| `schemas/shot_graph_plan.schema.json` | 存在 | 保留为 v1；新增 v2 图权威 |

结论：两份文档的 **P0/P1/P2-03** 可直接落地；**P2-02（GrillMe）** 因文件缺失不适用；
**P3/P4** 依赖真实 LibTV 与媒体生成，本轮一律 `BLOCKED_EXTERNAL_DEPENDENCY`。

## 2 · 本轮实际执行过的检查

```text
python -m compileall -q scripts tests              PASS（新增文件后可编译）
python -m unittest tests.test_graph_video_reference_actions   6/6 OK（先红后绿）
python -m unittest tests.test_libtv_binding_uniqueness        6/6 OK（先红后绿）
python -m unittest tests.test_graph_ir_v2                     8/8 OK
python scripts/workflow_graph_ir.py --self-test               10/10 OK
python scripts/prompt_ast.py --self-test                      7/7 OK
python scripts/rule_registry.py --self-test                   5/5 OK
python scripts/error_contract.py --self-test                  4/4 OK
```

## 3 · 状态口径

`IMPLEMENTED`（代码在）｜`TESTED_OFFLINE`（离线测试通过）｜`BLOCKED_EXTERNAL_DEPENDENCY`（需真实平台/媒体）。
本仓库本轮**没有任何** `TESTED_SANDBOX` 或 `TESTED_PRODUCTION` 的结论——没有连过真实 LibTV。

## 4 · 禁止事项（本轮遵守情况）

- 未写真实画布、未执行付费生成、未上传素材、未删除生产数据。
- 未把历史测试或 Mock 结果当作当前证据。
- 新增协议均为**新增文件 + 兼容适配**，未推翻旧 Schema 与 CLI。
