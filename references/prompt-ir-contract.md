# Production IR 契约（12 块的上游唯一事实源）

> **何时读**：要改提示词系统本身（块契约、编译器、校验规则）；或发现"同一条事实在两个块里不一样"；
> 或要把旧产物接进新链路。**写一条具体镜头的提示词，不用读本册**——那走 `block-spec.md` 与站 6。
> **本册是口径册**：定义谁权威、谁能改、缺证据怎么写。

## 1 · 一句话口径

**按入口区分权威文件。** `studio_run.py` 读取同版 01–04，生成 16 号 `production-ir/v1`。这条链的 15 号制作视图和 18 号约束检查从 16 派生，19 号图来自同版 03。修改先回到产生该事实的合同、资产或镜头，再重编下游。
阶段一 `compile_intent_delivery.py` 的 13 号正文和 15 号标准视图直接从 04 正本派生，见 `stage1-delivery-entry.md`。两条链分目录输出，禁止互相覆盖或用视图替代源文件。
审计证据与缺口清单见 `docs/prompt_audit.md`。

## 2 · 数据形状（`schemas/production_ir.schema.json`）

```text
project   delivery{aspect_ratio, fps, duration_sec} · quality_profile · postproduction_plan · audio_policy
requirements[]   每条带 scope / field_path / operator / strength / source_type / locked
assets    characters[character_id, identity_version, look_id] · locations · props
shots[]   purpose · delivery · camera_spec · composition · lighting · camera_movement
          timeline.beats[] · asset_refs · audio_policy · transition · craft · prompt_constraints
```

每个需要追溯的值都是 `ValueWithProvenance`：
`{value, source_type, source_ref, locked, approval_status, confidence, reason}`。
`source_type` 只认七种：`user_explicit / user_derived / script / approved_project_policy /
library_default / agent_proposed / tool_observation`。

**`library_default` 与 `agent_proposed` 不得伪装成用户要求**——这条是本册存在的第一原因。

## 3 · 来源与锁定的执行方式

| 情况 | 行为 |
|---|---|
| 用户原话（`user_explicit`） | 默认 `locked=true`；被改动 → `REQ_LOCK_OVERRIDDEN`（BLOCK） |
| Agent 补的（`agent_proposed`） | 只能留在自己字段里；批准后写 `approval_status=approved`，**不回写来源** |
| 库默认（`library_default`） | 必须带 `source_ref`（哪一册/哪一预设）；缺 → 视为未给 |
| 缺证据 | 值写 `null` + `reason`；渲染成 `N/A（原因）`，不编 |
| 空镜 | `character_refs=[]`；块 7 写 `人物：不适用`；禁止再写人物/局部/影子 |

## 4 · 12 块从哪来（编译映射）

| 块 | IR 字段 | 缺省写法 |
|---|---|---|
| 1 | `project.postproduction_plan` | `N/A（站 3 裁决）` |
| 2 | `project.quality_profile` | `N/A（全片质感未给）` |
| 3 | `requirements[operator=prohibits]` | `N/A（未登记禁止项）` |
| 4 | `shot.purpose` | `N/A` |
| 5 | `shot.delivery` + `shot.camera_spec`，分别写成片时长、生成时长和素材裁切区间 | 焦段 `未给（lens_status=…）` |
| 6 | `shot.composition` | `N/A` |
| 7 | `shot.asset_refs` | 无角色 → `人物：不适用` |
| 8 | `shot.lighting` | `N/A` |
| 9 | `shot.timeline.beats` | `N/A` |
| 10 | `shot.camera_movement` | `N/A` |
| 11 | `shot.audio_policy` | 允许/禁止/对白逐项 |
| 12 | `shot.transition` | 末镜允许 `END` |

块名：**第 10 块写作【摄影机】，与【运镜】视为同一块**（门禁 `BLOCK_ALIAS`）。
【结尾留白】不再是第 13 块，归入第 12 块的 `end_state`。

## 5 · 命令

```text
python scripts/studio_run.py --artifacts plan/ --out work/
python scripts/production_ir.py build --artifacts plan/ --intent intent.json --out out/16_production_ir.json --report out/17_validation_report.json
python scripts/production_ir.py validate --ir out/16_production_ir.json
python scripts/production_ir.py render   --ir out/16_production_ir.json --out out/15_Canonical_Prompt.md
python scripts/prompt_ast.py build --ir out/16_production_ir.json --out out/18_prompt_ast.json
python scripts/prompt_ast.py coverage --ast out/18_prompt_ast.json --ir out/16_production_ir.json
python scripts/production_ir.py --self-test
```

退出码：0 通过 ｜ 1 有 BLOCK ｜ 2 用法错误 ｜ 4 只有 WARN/UNKNOWN。
`validate` 输出按《改造书》附录 A：`issue_id / rule_id / severity / affected_paths / evidence / suggestion`。

`studio_run.py` 接受剧本、已有 01–04 目录或只有 11 号编译输入的旧目录。发现已有计划时先核同源与版本，缺失或冲突时停止，不能静默退回 11 重做。00 号报告中的 WARN 表示运行结束仍有待核事项，检查 17 号报告与各步输出。流程退出 0 不代表生成批准。

制作计划和阶段一交付分别使用独立输出目录，避免两种 15 号视图互相覆盖。`coverage` 从当前 16 号重算并逐项比较 18 号，未指定 `--ir` 时只找同目录的标准文件名。源文件缺失、镜头为空或重算不一致时停止。来源匹配只说明两份文件一致，17 号的风险和实际媒体效果仍须另查。

## 6 · 规则清单（本册登记，脚本实现）

BLOCK：`REQ_SOURCE_MISSING` · `REQ_LOCK_OVERRIDDEN` · `BLOCK_DUPLICATE_AUTHORITY` ·
`SHOT_DURATION_INVALID` · `PROJECT_DURATION_MISMATCH` · `SHOT_PRESENCE_CONFLICT` ·
`CAMERA_MOTION_CONFLICT` · `AUDIO_POLICY_VIOLATION` · `ASSET_REF_UNRESOLVED` ·
`TRANSITION_TARGET_INVALID` · `SHOT_ID_INVALID` · `PROJECT_DURATION_INVALID` · `REQ_TARGET_MISSING`
WARN：`EQUIPMENT_UNRESOLVED` · `CRAFT_VAGUE_LANGUAGE`

**校验以结构化字段为主**。检查镜头 ID、有限正时长、时间线的顺序与连续覆盖。人物、运镜和声音的文字判断区分否定与肯定语境，仍须结合画面核实。抽象语言只给 WARN。物理或审美问题证据不足时保留 `UNKNOWN`。

## 7 · 迁移（旧产物 → IR）

`build` 只读 `01–04` 与 `intent-handoff/v1`，单向生成 IR，**不写回**任何既有产物；
不存在的字段写 `null` 并给 `reason`，由 `validate` 报 `REQ_SOURCE_MISSING` / `EQUIPMENT_UNRESOLVED`。

从 01 的决策记录与约束恢复来源。另给 intent 时不得覆盖已锁定值。设置类约束按声明范围复核，未指镜头的全片时长不逐镜重复。只解析明确的单值时长或画幅，其余继续核对。每镜表演、声音与连续性等工艺从 01 提取，核对该镜各候选的实际 04 正文后写入制作视图。只有来源标记、出现在其他镜头或只写在禁用块中都不足以证明兑现。

决策记录要与合同实值相符。全片锁定的画幅与帧率也核到逐镜。03 的 `shot_timing` 传入 16 和 18 的镜头 `delivery`，保留 `generation_duration_sec` 与 `cut_range`。裁切范围不能越过生成素材，截取长度须等于本镜成片时长。第 9 块时间线从该镜剪入点起算，不把源素材入点直接当作成片时间。

实跑样例（`C:/tmp/chain2/prod`）：3 镜 / 10 条要求 / 状态 BLOCK，
命中 `SHOT_PRESENCE_CONFLICT`（03 无逐镜角色引用）与 `PROJECT_DURATION_MISMATCH`（intent 5s vs 产物 15s）。
—— 这两条是真实缺口，不是误报。

## 7.5 · 下游三段（P3）

| 段 | 脚本 | 判据 |
|---|---|---|
| 能力预检 | `scripts/model_adapter.py`（配 `schemas/model_capability.schema.json`） | 能力 `no`／超时长上限 → BLOCK；`unknown` → WARN；**永不发请求** |
| 媒体 QC | `scripts/media_qc.py` | 复用 `film_qc_gate.py`，把问题映射到 shot_id，输出统一 issue |
| 定向修复 | `media_qc.py --repair-plan` | 只给影响域与建议；`auto_retry=false`，真实重跑须再批准 |

## 8 · 不做什么

- 不把 12 块当权威；不手改渲染结果（要改改 IR 再重编）。
- 不把 `library_default` 写成"用户要求"；不为了填满块而编器材/人物。
- 不在本册替代 `block-spec.md`（块内写法）与 `shot-craft.md`（镜头工艺）。
- 不宣称 P2/P3 已完成：资产版本冻结、`story_time/screen_order`、模型能力注册与媒体 QC
  仍是缺口，清单见 `docs/prompt_audit.md` §6。
