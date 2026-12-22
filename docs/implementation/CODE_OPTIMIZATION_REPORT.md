# 代码与结构优化报告（2026-12-19 轮）

> 后续轮次（2026-12-20 用户更新后的安全/结构审计）见 `docs/implementation/CODE_QUALITY_AUDIT_2026-12-20.md`。

> 范围：`scripts/` 的共享代码、模块边界与测试守护。目标是不改变既有规则语义、CLI 退出码、JSON 字段和真实执行权限，只降低重复与维护成本。
> 证据：`scripts/_common.py`、两个 `_*_selftest.py`、`tests/test_common_primitives.py`、`tests/test_code_structure.py`，以及下方复跑记录。

## 1 · 结果摘要

| 指标 | 优化前 | 优化后 |
|---|---:|---:|
| `scripts/*.py` 文件数 | 82 | 84（+2 个内部自检模块） |
| 顶层函数体逐字重复组（≥40 字符） | 10 | 0 |
| 失效导入（AST 扫描） | 11 | 0 |
| 裸 `open(...).read()/write()` 未关闭句柄 | 35 | 0 |
| 引用 `_common` 的脚本数 | 4 | 36 |
| `audit_prompt.py` 行数 | 2789 | 2025 |
| `libtv_orchestrate.py` 行数 | 3460 | 2751 |
| 全量 `unittest` | 基线通过 | 678 tests OK（0 ResourceWarning） |

说明：全库 >80 行函数数仍为 75——两个 700+ 行自检函数只是从主模块迁到独立测试模块，没有把它拆成更小的测试函数；超长生产函数（如 `cmd_blocks` 812 行）列入下方边界，不在本轮冒险改写。

## 2 · 已落地改动

### 2.1 共享原语层（`scripts/_common.py`）
- 统一 `read` / `read_json` / `write_text` / `write_json` / `write_bytes` / `err` / `stable_digest` / `sha256_file` / `format_timestamp`。
- 保留原有 `die` / `run` / `blocks_with_flags` / `blocks_with_lineno` / `cells` / 数值解析合约；`blocks_with_lineno` 与 `blocks_with_flags` 的差异由测试显式钉住。
- 入口脚本保持可独立执行：包内相对导入失败时回退为同目录导入，不需要安装或改 `PYTHONPATH`。
- 迁移了 `read` / `load` / `_err` / `_write` / `_write_json` / `sha256` / `_state_digest` / `task_fingerprint` / `digest` / 代码围栏切分 / 时间戳等逐字重复实现。

### 2.2 巨型自检从主模块外移
- `audit_prompt.py` 的 732 行内嵌自检 → `scripts/_audit_prompt_selftest.py`；主文件只留 7 行委托入口。
- `libtv_orchestrate.py` 的 716 行内嵌自检 → `scripts/_libtv_orchestrate_selftest.py`；主文件只留 7 行委托入口。
- 抽取前后直接比对 CLI `--self-test` 输出：`audit_prompt` 106/0、`libtv_orchestrate` 145/0，输出逐字一致。
- 自检体通过调用时注入宿主模块 globals 解析原函数与常量，并为自身使用的标准库补显式 import，避免『主模块删一个暂时没用的 import 就把自检打坏』。

### 2.3 清理
- 清理迁移后失效的标准库导入；当前 AST 扫描 0 条未使用导入。
- 修复 35 处裸 `open(...).read()/write()` 句柄泄漏：生产路径 5 处（`compile_libtv_commands.py` / `lib_doctor.py` / `libtv_orchestrate.py` / `sound_lint.py` / `workflow_graph_ir.py`）+ 自检夹具 30 处；改写为 `with` 或 `_common` 写入器。

### 2.4 回归守护
- `tests/test_common_primitives.py`（8 项）：I/O 往返、确定性 JSON、错误行、NaN 拒绝、哈希、围栏切分、表格单元、二进制写。
- `tests/test_code_structure.py`（4 项）：全部脚本可解析、顶层重复函数体为 0、共享原语契约齐全、不存在裸 `open(...).read()/write()`。
- `references/governance-law-part3.md` 的已知边界第 4 条已更新为『已收敛』；本报告为完整证据。

## 3 · 验证记录

```text
python -m compileall -q scripts tests           rc 0
python -m unittest discover -s tests             Ran 678 tests ... OK
python scripts/knowledge_catalog.py              CATALOG_VALID（731 files）
python scripts/lib_doctor.py                     rc 0 · 全过（十项）
python scripts/fidelity_regression.py            PASS（failed=[]）
python scripts/verify_recovery_index.py          status PASS / 22 books
python scripts/lib_health.py refs                rc 0 · 越界：无
python scripts/audit_prompt.py --self-test       106 通过 / 0 失败
python scripts/libtv_orchestrate.py --self-test  145 通过 / 0 失败
```

运行环境：`<HOME>/.venvs/aigc-agent-studio/Scripts/python.exe`（Python 3.12.14，jsonschema 4.26.0）。

## 4 · 未改动的已知边界

1. `audit_prompt.py:cmd_blocks`（812 行）、`verify_delivery_semantics.py:verify_delivery`（631 行）、`production_capability_gate.py:evaluate`（536 行）、`libtv_orchestrate.py:check_compliance`（315 行）仍是长函数；拆分会碰大量局部状态与回归面，留待接口冻结后逐函数处理。
2. 全库错误对象仍有 32 种键组合，诊断码与规则登记表覆盖也不完整——与 2026-12-19 审核轮的登记一致；改动需同步 30+ 个脚本与下游消费者，不在本轮共享原语迁移中顺手改。
3. `scripts/_common.py` 只收无业务语义的原语，不承载报告、知识路由或门禁规则；业务规则仍留在各 owner 模块。
4. 真实 LibTV / 媒体生成 / 付费平台动作未执行；本轮全部为离线验证。
