# 代码质量审计与二次优化报告（2026-12-20）

> 范围：用户 12/20 更新后的 `aigcstudio` 插件（`<HOME>/.codex/skills/aigc-agent-studio`）。目标：在不改变规则语义与生成权限的前提下，提升安全性、健壮性、结构清晰度与验证强度。
> 基线快照：`<HOME>/AppData/Local/Temp/aigcstudio_before_dec20_round`（本轮改动前，689 tests 通过）。

## 1 · 本轮结果摘要

| 指标 | 本轮前 | 本轮后 |
|---|---:|---:|
| 脚本模块（不含 `__init__.py`） | 83 | 83 |
| 引用 `_common` 的脚本数 | 36 | 46 |
| 顶层函数体逐字重复组（≥40 字符） | 0 | 0 |
| 失效导入（脚本顶层 AST 扫描） | 0 | 0 |
| 未关闭的裸 `open(...).read()/write()` | 0 | 0 |
| `production_capability_gate.evaluate` 行数 / 圈复杂度 | 536 / 183 | 278 / 64 |
| 全量 `unittest` | 689 tests OK | **725 tests OK**（严格 ResourceWarning 下 0 条警告） |
| 新增独立回归测试 | — | 5 个测试文件（安全、可选依赖、CLI 契约、门禁 fail-closed、work_units 路径） |

## 2 · 已落地的安全与健壮性修复

1. **下载路径穿越与半截文件（`scripts/reverse_shotlist.py`）**：`safe_download_name` 对百分号解码后的 `/`、`\\`、NUL、Windows 保留名（含 `CONIN$`/`CONOUT$`/`CLOCK$`/`COM¹`/`LPT¹`）做净化与 200 字符截断，截断后再次去掉尾部点/空格；`fetch` 只接受 http(s)，目标必须落在 workdir 内，并通过 `_common.atomic_write_stream` 下载完成后原子替换，失败不留下 `.part` 或被误当缓存的部分文件。
2. **原子写入（`scripts/_common.py`）**：新增 `atomic_write_stream`；`write_text` / `write_json` / `write_bytes` 全部改为同目录临时文件 + fsync + `os.replace`；写入前拒绝只读目标；失败清理前先恢复可写权限，避免残留含新内容的隐藏临时文件；短临时名 `.t<8hex>` 规避 Windows `MAX_PATH` 回归（含深父目录）；文本模式固定 UTF-8/LF；保留既有文件权限位。
3. **ZIP 解压上限（`scripts/check_merged_delivery.py`）**：读取前校验每个成员与总解压大小上限（64 MiB / 256 MiB），超限直接 `ValueError` → CLI 输出 `BLOCK` JSON。
4. **`work_units` 安全（`scripts/work_units.py`）**：HOME 缺失时不再回退到 cwd 相对路径，也不再通过会预置当前目录的 `shutil.which`；仅扫描绝对 PATH 条目，找不到则给出可操作错误。node id 不再直接拼缓存文件名：普通安全 id 兼容旧名，含分隔符/绝对路径/`..` 的 id 使用 SHA-256 文件名并强制留在 cache 目录内。`run_cli` 对缺失/不可执行 CLI 返回结构化错误而非 traceback。
5. **畸形门禁输入的 fail-closed 处理（`scripts/production_capability_gate.py`）**：`evaluate` 及抽出的两个职责函数对非对象节点/边、非列表 shots、非字典 policy/link_grammar 等嵌套畸形输入做防御；当 `terminal_nodes` 存在但类型非法时追加 `INVALID_TERMINAL_NODES` 失败并继续，而不是静默回退默认值或崩溃；缺省字段仍保持原有默认语义；另对畸形 `contract.delivery` / `contract.constraints` 追加 `INVALID_DELIVERY` / `INVALID_CONSTRAINTS` 失败（不再静默 PASS），并固定缺失链接检查的 asset 顺序。
6. **其他健壮性**：`reverse_regression.py` 支持 `scripts.reverse_regression` 包式导入；`script_lint.py` 遇非 UTF-8 输入返回 rc=2 的可读错误而非 traceback；`_common.require_modules` 抛出 `MissingOptionalDependency(ImportError)`（库调用方可捕获），CLI 入口统一转成友好退出信息。

## 3 · 结构与可维护性改进

### 3.1 `production_capability_gate.evaluate` 拆分
- 抽出 `_production_role_failures`（资产迭代/链接/提示词包义务）与 `_timing_and_ratio_failures`（时长/时序投影/节点设置）。
- `evaluate`：536 → 278 行，复杂度 183 → 64；公开签名、返回结构、通过/失败顺序保持不变。
- 独立审计对拆分前后做了 **5,436 例差分测试，0 差异**；随后加入的畸形输入防御只影响非法输入（由 fuzz 与新增测试验证）。

### 3.2 共享 I/O 与 CLI 契约
- `_common.atomic_write_stream` 同时服务 `_atomic_write` 与流式下载，移除 `fetch` 的重复 `os.replace` 实现。
- `compile_production`、`compile_intent_delivery`、`knowledge_catalog` 与 `libtv_orchestrate.write_json` 迁移到共享原子写，保留各自原 JSON 排版。
- 72 个 CLI 入口统一支持 `-h/--help`：退出 0、纯 stdout 输出、无 traceback、`--help` 不触发业务动作；`mutation_check` 也支持帮助。
- 可选媒体依赖（`consensus_cuts` / `film_contact_sheets` / `reverse_shotlist` / `subtitle_bands`）：模块可导入、`--help` 可用，功能路径缺失依赖时由 CLI 输出安装提示；`pyproject.toml` 增加 `[project.optional-dependencies].media`，README 明确 skill-folder 安装口径。

### 3.3 测试与门禁
- 新增：`test_reverse_shotlist_paths.py`、`test_work_units_paths.py`、`test_optional_dependencies.py`、`test_cli_contracts.py`、`test_gate_policy_validation.py`；扩展 `test_common_primitives.py`、`test_code_structure.py`、`test_merged_delivery.py`。
- 结构测试新增：`_common` 仅依赖标准库、裸 `open().read()/write()` 禁用、重复顶层函数体为 0、共享原语契约。
- 临时目录清理改用 `addCleanup`；严格 `PYTHONWARNINGS=always::ResourceWarning` 全量运行 0 条 ResourceWarning。
- CI（`.github/workflows/tests.yml`）将 `knowledge_catalog.py` 校验提前到 `unittest` 之前，并保留 `compileall` 与 `lib_doctor.py`。

## 4 · 独立子智能体审计与处置

共派出 3 个只读子智能体并行审计本轮改动：
- `audit-security`（安全与健壮性）：确认路径穿越修复、ZIP 上限、可选依赖与 refactor 成立；发现并促使修复：只读目标临时文件残留、`work_units` 相对可执行文件回退、Windows 长路径临时名、`work_units` 缓存路径穿越。增量复核确认前三类已解决，仅余深父目录的长路径 Low 项；后续以 `.t<8hex>` 与深路径测试收口。
- `audit-structure`（架构与可维护性）：确认差分与 CLI 帮助契约成立；发现并促使修复：`terminal_nodes` 静默默认会放宽门禁、`require_modules` 抛 `SystemExit`、`safe_download_name` 截断后尾点、测试契约偏弱、CI 顺序；增量复核结论为 **PASS — top-tier readiness for this optimization pass**。
- `audit-acceptance`（对抗验收）：确认 5,436 例差分中的 5,408 例逐字节一致、其余为预期的畸形输入 fail-closed 变化，72/72 CLI help、新测试非空转；增量复核为 accept-with-conditions，唯一条件是畸形 `contract.delivery` 的 fail-closed 处置，现已以 `INVALID_DELIVERY` / `INVALID_CONSTRAINTS` 与测试关闭。

## 5 · 验证记录（最终状态）

```text
python -m compileall -q scripts tests                                  rc 0
python -m unittest discover -s tests                                  Ran 725 tests ... OK
PYTHONWARNINGS=always::ResourceWarning python -m unittest discover   Ran 725 tests ... OK ｜ 0 ResourceWarning
python scripts/knowledge_catalog.py                                   CATALOG_VALID（740 files）
python scripts/lib_doctor.py                                          rc 0 ｜ 十项全过
python scripts/fidelity_regression.py                                 PASS（failed=[]）
python scripts/verify_recovery_index.py                               PASS ｜ 22 books
python scripts/lib_health.py refs                                     rc 0 ｜ 越界 0
python scripts/audit_prompt.py --self-test                            115 通过 / 0 失败
python scripts/libtv_orchestrate.py --self-test                       145 通过 / 0 失败
```

## 6 · 保留的边界 / 后续建议

1. 仍有若干 CLI 输出路径直接写文件（未全部接入原子写）及少数私有助手重复；本轮优先保护共享原语与核心编译产物，剩余 79 处原始写调用建议后续分批迁移。
2. 超大生产函数（`audit_prompt.cmd_blocks` 799 行、`verify_delivery_semantics.verify_delivery` 631 行等）仍待进一步按职责拆分。
3. 全库错误对象键组合不统一、规则登记表仅覆盖代表性规则码，这是既有治理边界，未在本轮强改。
4. 未执行真实 LibTV / 媒体生成 / 付费平台动作；POSIX/Linux、Python 3.11/3.13 与远程 GitHub Actions 结果未在本机执行。
5. `.snapshots/` 为本地运行快照（.gitignore 已排除），未删除以免破坏用户本地历史。
