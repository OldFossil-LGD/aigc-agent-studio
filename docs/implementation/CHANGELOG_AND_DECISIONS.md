# 变更与决策记录（CHANGELOG_AND_DECISIONS）

## 2026-10-31

### 修复
- `graph_plan_lint.py`：video→video 引用边改为 `_video_action()` 三态判定，消除 `NameError`；
  未知 action → `UNDET`（不推定安全）。
- `compile_libtv_commands.py`：`binding_map`（单射、确定性、带哈希后缀）+ `logical_node_id`；
  `{{Node "..."}}` 与建图共用同一映射；只有 `data_reference` 落 `node_link`，其余进 `skipped_links`。

### 新增
- `scripts/error_contract.py`（统一错误契约）
- `schemas/workflow_graph_ir.v2.schema.json` + `scripts/workflow_graph_ir.py`
  （build/validate/summary/diff/linkable）
- `schemas/prompt_ast.v2.schema.json` + `scripts/prompt_ast.py`（build/coverage/12 块渲染）
- `scripts/rule_registry.py` + `docs/implementation/rule_registry.json`（13 条）
- `scripts/studio_run.py` 增 18 号 Prompt AST、19 号 Graph IR 两个产物
- 测试：`test_graph_video_reference_actions.py`、`test_libtv_binding_uniqueness.py`、`test_graph_ir_v2.py`

### 决策
1. **边语义不猜**：旧 `purpose` 未登记 → `unknown` + `loss_report`，绝不默认成引用边（I-04/I-05）。
2. **端口未知不落线**：`GRAPH_TARGET_PORT_UNKNOWN` 只 WARN，落线闸门只认 `data_reference`。
3. **命名不做先来后到**：同基名冲突时**全部**加哈希后缀，保证同一输入多次编译映射稳定。
4. **错误契约只新增不批量改造**：旧模块保持返回结构，新模块统一 `code/severity/path/...`，避免破坏消费者。
5. **GrillMe 不做代替实现**：本仓库缺该模块，标 `N/A_IN_THIS_REPO`，不凭空重写并宣称完成。

### 兼容性
- 旧 CLI 参数与既有 JSON 文件名不变；新增字段（`binding_map`、`skipped_links`、`logical_node_id`）为增量。
- v1 Schema 未改动；v2 为新增文件。

### 未验证（明确）
- 未连接真实 LibTV；未做平台读回、写前指纹、PARTIAL_APPLY 恢复。
- 未做真实媒体生成与人工评审；`media_qc.py` 仅归一 + 计划，不自动重跑。

## 2026-12-19（代码 / 结构优化轮）

### 结构
- `scripts/_common.py` 扩为唯一共享原语层：文本/JSON 读写、错误行、稳定摘要、文件 SHA-256、时间戳格式化；保留各入口脚本直接执行的回退导入。
- 从 `audit_prompt.py` 与 `libtv_orchestrate.py` 各抽出一个内嵌 700+ 行自检体到 `_audit_prompt_selftest.py` / `_libtv_orchestrate_selftest.py`；CLI 入口与输出保持不变。

### 清理
- 合并跨文件逐字重复的 `read` / `load` / `_err` / `_write` / `_write_json` / `sha256` / `_state_digest` / `task_fingerprint` / `digest` / 围栏切分 / 时间戳助手；清理迁移后失效的标准库导入。
- 清理 35 处裸 `open(...).read()/write()` 句柄泄漏：生产路径 5 处（`compile_libtv_commands.py` / `lib_doctor.py` / `libtv_orchestrate.py` / `sound_lint.py` / `workflow_graph_ir.py` 主逻辑）+ 自检夹具 30 处。

### 新增守护
- `tests/test_common_primitives.py`（8 项）与 `tests/test_code_structure.py`（4 项：脚本可解析、重复函数体为 0、共享原语契约、无裸 `open` 泄漏）。
- 实测：`audit_prompt --self-test` 106/0、`libtv_orchestrate --self-test` 145/0，抽取前后输出逐字一致；见 `docs/implementation/CODE_OPTIMIZATION_REPORT.md`。

## 2026-12-20（用户更新后的二次代码质量审计）

- 安全：`reverse_shotlist` 下载文件名/协议/原子流加固；`work_units` 缓存路径哈希收敛、无 HOME 时不走 cwd 可执行文件；`_common` 原子写支持流式、只读目标拒绝、权限保留与短临时名；ZIP 成员/总量上限。
- 门禁：`production_capability_gate.evaluate` 拆为 `_production_role_failures` + `_timing_and_ratio_failures`，并增加畸形嵌套结构 fail-closed 校验（`INVALID_TERMINAL_NODES` / `INVALID_LINK_GRAMMAR`）。
- 结构：可选媒体依赖统一 `MissingOptionalDependency(ImportError)` + CLI 安装提示；72 个 CLI 统一 `--help` 契约；核心产物写迁移到共享原子写；`reverse_regression` 支持包式导入；`script_lint` 非 UTF-8 输入返回可读错误。
- 测试/CI：新增 5 个回归测试文件；严格 ResourceWarning 下 725 tests OK 且 0 警告；CI 在 `unittest` 前校验 catalog。
- 三路独立子智能体审计（security / structure / acceptance）已完成并处置其发现；详见 `docs/implementation/CODE_QUALITY_AUDIT_2026-12-20.md`。
