---
name: aigc-agent-studio
description: AI影视工作室。适用于影视剧本、资产与角色一致性、分镜、表演、单镜或合并提示词、声音设计、镜头制作、剪辑、音画审片、交付、返工、作品反推、LibTV 影视画布及工作室自身维护。独立单张图片、纯音频、一般写作或数据分析请优先用对应专项技能。
metadata:
  agent_created: "true"
---

# AIGC 影视工作室

先确认用户要停在哪里；只交提示词就停在提示词，不自动变成画布或成片任务。
用户不用填写JSON：Agent理解原话并形成现有intent交接，脚本负责校验和机械派生。
**每次任务读完本文件立即读 references/workflow-delivery-discipline.md（任务执行纪律：读齐闭包 · 逐项核对 · 固定六段输出 · 自检表；强制生效）。**

## 高质量交付默认流程（时间可以慢，证据不能少）

除非用户明确只要快速草稿或口述速答，默认按高质量交付执行：

1. **先问再读、再动手**：先确认交付终点、范围以及会改变结果的关键参数与锁定项。**任何创作任务动笔前强制过 `references/opening-confirm.md`**：新故事 / 新建分镜 / 故事改视频发确认卡并等回复，同轮按 §1·补过创作意图八维（目标 / 故事意图 / 叙事 / 风格 / 人物 / 规格 / 约束 / 自主权），结果写入 `intent-handoff` 顶层 `intake`（`intent-intake/v1`）；只问会改变结果的问题，已确认条件不重复问，brief 已完整可 0 问（L0）。**正式交付缺 `intake` 或缺维报 `INTENT_INTAKE_REQUIRED`，八维有 `unresolved` 报 `INTENT_INTAKE_UNRESOLVED`。**只有用户明确说“不用前置确认 / 跳过确认”才免问；“直接完整版 / 按推荐 / 其余你定”不免确认，不要把未回答项当作已确认。
2. **把回答落成 intent**：把用户原话与确认回复转成现有 intent-handoff（用户不填 JSON）；未知、矛盾与未锁项保留在 `unresolved`，不得自行补成事实。
3. **按需求决定读哪些来源**：用 `scripts/knowledge_routes.py` 联合任务 profile、全部适用 features 与完整 intent 生成 `plan_context`；先全文读计划内所有来源及其直接依赖/例外，再按原文补 `extra_refs`。不得凭目录、关键词或哈希假装已读；也不要求读与当前任务无关的全库文件。
4. **按证据正式交付**：高质量交付不走 `--draft` 捷径；按 `references/delivery-review.md` 完成任务 / 来源 / 决策 / 产物证据绑定与独立约束复核。只有 `REVIEW_EVIDENCE_VALID`、`unresolved` 为空且约束复核通过才算正式交付；未达到时只交草稿并列出缺口。
5. **质量优先于速度**：时间不够时缩小范围或停在草稿 / 待确认，不跳过问询、全文阅读或复核来赶进度。

## 共同边界

- 每个新任务先核对交付终点、当前版本与用户锁定项。按工序复查本次模型实际可接收的模态和已启用工具，组合 Studio 规范与适用专项技能。换会话、模型或工具后重新确认可用性。区分“可调用、已调用、实际返回了证据”，不要沿用旧任务的能力假设。
- 运行脚本前用同一 Python 确认依赖。若本机有专用环境 `~/.codex/venvs/aigc-agent-studio`，可用其中的解释器直接运行。其他环境按 README.md 安装 requirements.txt，避免依赖上个项目的临时目录。
- 先读唯一治理源 references/governance-law.md 的L1/L2/L6–L8；读取方法见 references/context-reading.md。
- 用户显式值、参考素材用途及适用例外必须进入当前任务的实际交付，不能被默认模板替换。
- 结构/工程、文本创作判断、实际媒体效果分别报告；未验证就保留未验证。
- 点火、媒体生成或其他付费动作必须有对应显式批准；已发起任务先只读回查，不重复提交。
- 交换视图（`filmdsl/v1`）与后端作业单（`vimax-job/v1`）都是**派生件**：不授权生成、不替代 01–04 与 08；其 `origin.artifacts` 与权威 sha256 不一致即视为过期。

## 制作执行链（按已确定的交付终点进入）

已确定交付终点包含**画布就绪或完整制作**时，执行：
拆解（`breakdown_compile`）→ 补资产事实 → **`libtv_canvas_build --compose`（资产描述由脚本组装）** → `asset_manifest` 对账 → 建节点＋**两类边**（L2←L1 派生边、镜头←引用计划顺序）→ `--verify` 回读。
剧本审阅、文本改写、资产清单和提示词分别停在用户要求的交付物；提示词任务使用 prompt_only。
“不要生成”只限制媒体生成，不自动改变交付类型；画布操作按用户要求进入。终点不明确时先确认。生成始终单独批准。
**已进入的制作站出口跑 `scripts/stage_gate.py --stage Sx`；适用站的跳过按 `references/default-standard.md` §4 记录用户原话。** 文本任务与终点之后的站不适用，未进入不记为通过。

## 按交付终点进入

| 用户要什么 | 必读入口与真实执行路径 |
|---|---|
| 可复制提示词，含空镜/风格化/人物镜 | references/stage1-delivery-entry.md → scripts/compile_intent_delivery.py；工艺消费见 references/craft-delivery-entry.md。**块序由 block-spec.md 裁决，用户不选模板**：一次出 13（交付正文）+ 15（统一 12 块标准视图，scripts/canonical_prompt.py） |
| 用户只给一句目标，需要制作计划 | 先由导演落实剧本和约束。已有剧本用 `scripts/studio_run.py --script`，已有同版 01–04 用 `--artifacts`。读 00 运行报告与 17 校验报告，解释实际缺口。此入口只做离线规划 |
| 要改提示词系统本身（块契约 / 编译器 / 校验规则） | 先读 references/prompt-ir-contract.md 与 docs/prompt_audit.md。区分 04 号正本派生的交付正文和 16 号制作视图，改 13 号排法前先看审计 §6 |
| 单镜或完整影视生产 | 完整读 references/studio-workflow.md 与 references/run-sheet.md，再用 references/production-compiler.md 的主编译链 |
| 影视任务内的角色/道具/场景资产 | **先读 references/asset-standard.md（四层 / 版本 / 状态 / 数量的唯一裁决）**，再读 references/asset-pipeline.md（引用计划与四层 QC）与 references/asset-prompt-spec.md；**清单→画布用 scripts/libtv_canvas_build.py（七件＋两类边，默认 dry-run）**；先按 references/style-library.md 确定风格，不给空镜补人物 |
| 资产清单要出、资产该不该建、建到多细、编号怎么给、变体何时生效 | **先读 references/asset-registry.md**（三条筛查判据与四条否决项 · 四类分级与变体预算 · 锁定串五条硬要求 · 视图分流与五格版式 · 三套标识 · 状态生效点表 · 漂移五问）；分层与状态机仍以 references/asset-standard.md 为准 |
| 反推、复刻、蒸馏或盲测 | 先读唯一 references/reverse-fidelity-contract.md，分别声明mode、deliverable、source_access；副本不能升格原项目，未解不编 |
| 局部返工、版本变化、审片回执 | references/offline-continuity-entry.md 与 references/review-passes.md；图失效建议不等于已执行返工，绑定PASS不等于媒体已审 |
| 成片或生成素材审片、配音、字幕、屏幕合成 | 用 `--feature review` 选取审片规范，按内容加声音、表演、连续性等专项。按 references/review-passes.md 在同一文件和时间轴上看画面、听原声，分别记录实听实看范围、工程结果与未验证项 |
| 剧本要拆成资产与分镜（"哪些资产、多少镜、每镜什么景别"） | **唯一入口 references/script-breakdown-bridge.md**（认哪三种版式、字段契约、未解怎么记），再用 scripts/breakdown_compile.py 出 10/11/12 三件；站 5 用 asset_manifest 对账，站 6 用 compile_production 编译 |
| 与外部 crew / 别的 agent 系统交换分镜契约 | **唯一入口 references/filmdsl-interchange.md**（派生视图与权威分界、五层归属、crew 角色换算、回修梯度），再用 scripts/filmdsl_bridge.py 导出与对账；`filmdsl/v1` 不是新权威 |
| 交给 agent 后端跑到成片（ViMax / 同类 runtime） | **先读 references/vimax-runtime.md**（工作流点名闸门、会话产物权威、十阶段绑定、跳过≠通过），再用 scripts/vimax_backend_compile.py 出**不执行**的作业单；点火仍须显式批准 |
| 动作戏 / 打斗 / 追逐 / 器械交锋的镜头 | **先读 references/fight-craft.md**（七槽因果链 · 接触三选一 · 动作量红线 · 受力与受击级 · 机位三判据 · 动作场连续性八项 · 角色动作档案）；特效去水/强度速度/高危词转译读 references/fight-pacing-effects-safety.md；再按 references/motion-control.md 选动作路径、references/physical-feedback.md 算受力 |
| 要给动作戏定打法 / 分流派 / 选结构类型 | **先读 references/fight-routing.md**（四流派按胜负机制分流 · 七类结构 · 六大底层法则 · 空间推进骨架 · 环境三层）；再按 references/fight-craft.md 拆拍 |
| 要改写已有打戏段落 / 换招 / 同一结果出多版本 | **先读 references/fight-revision.md**（三层锁定：结果/对象/状态 · 招式重设计五步 · 详细度分级 · 锁定声明区） |
| 要给人物表演定幅度（演多狠）· 失焦怎么写 · 说话时脸怎么动 · 镜内秒轴怎么统一 | **先读 references/performance-depth.md**（幅度档收/常/放 · 微反应预算 · 可读证据按景别分档 · 失焦三件 · 发声克制三档 · 触发锚点与发声窗同轴）；表演方法与量表见 references/performance-craft.md |
| 要给一场对白切几刀 · 每刀切在哪 · 谁在演 · 多段怎么接 | **先读 references/coverage-and-staging.md**（单视点承载上限 · 覆盖镜型职责表 · 施动与承受双线 · 群演三层 · 站位锁与纵深三层 · 段界机位必变）；空间底稿见 references/spatial-blueprint.md |
| 多人场要先定空间底稿 · 机位怎么挂地标 · 观众与角色各自知道什么 | **先读 references/spatial-blueprint.md**（内部世界蓝图十项 · 机位挂地标 · 知情与观察中心）；轴线与越轴见 references/character-continuity.md |
| 要写声音有在场感 · 布光服务信息 · 角色戴面具仍要说话 | **先读 references/light-and-sound-stage.md**（声音沉浸四律 · 饱满三件与环境床 · 对白场谁亮谁暗 · 视觉中心与光岛 · 遮挡类角色口型三条）；光影方法见 references/lighting-philosophy.md |
| 新故事第一轮要定参数与意图 · 免确认怎么判 · 条件回执怎么写 | **先读 references/opening-confirm.md**（七项参数卡 · **§1·补 创作意图八维澄清** · 免确认与回复语义 · 六类合法来源 · 平台参数不是能力证据 · 卡片形态 · 三条任务路径） |
| 每张参考图供什么不供什么 · 这稿子算不算能投喂 · 四组槽位 | **先读 references/reference-slots.md**（四项证据与三种稿件状态 · 四组参考职责 · 继承维度与隔离边界 · 按镜生效与状态变化） |
| 动作有承重抓握 · 多段拼接 · 交付正文怎么复制 | **先读 references/generation-and-splice.md**（接触物理五项 · 非人主体约束 · 段尾锚点镜 · 复制测试 · 段界对照 · 冲突排查顺序；**正式交付仍按 12 块/13/15号，两区仅可选转换稿**） |
| 动笔前要把导演决策想清楚 | **先读 references/director-design-basis.md**（22 项必填清单 · 质量铁律无档 · 各项的交接口径） |
| 情绪名怎么换成能拍的动作 · 混合情绪怎么排 | **先读 references/emotion-translation.md**（翻译公式 · 十种情绪对照 · 支配性笑 · 混合情绪主行动+泄露通道 · 非人角色按结构分类） |
| 出场景 / 道具 / 载具设定图 | **先读 references/scene-and-prop-plates.md**（仅人审概念卡：微俯四分之三 + 三层纵深 · 可选四方位 · 道具视图参考 · 禁正交正视；**L1 平面图/L2 机位库与正式套件仍以 asset-standard.md 为准**） |
| 写资产母版提示词 · 修复已有资产图 · 出片后记回执 · 本次交付的质检 | **先读 references/master-skeleton-and-receipts.md**（视觉定调四行 · 五段正文的七项检查 · 负面词池 · 修复通道 · 出片回执与证据强度 · 一轮适用质检） |
| 用户要一份能拍板的镜头清单（时间总览）· 引用平台参数 · 光的叙事反用 · 资产出场统计 | **先读 references/preview-and-evidence.md**（时间总览四列与画面重点四段 · 固定提醒 · 平台参数证据口径 · 光的叙事反用 · 出场统计表） |
| 给全片定时长、切段、估每段几秒 | **先读 references/timing-and-segmentation.md**（自然长度先于分段 · 上限不是目标 · 双时钟 · 反注水十二项 · 固定总长冲突）；段数档位仍查 references/segmented-shot.md §四 |
| 角色资产的脸不像活人、记不住、撞脸 | **先读 references/asset-realism.md**（三防 · 血色五区 · 活体六质感 · 介质档 · 三测试）；分层与投喂纪律仍以 references/asset-standard.md 为准 |

prompt_only停在Prompt Package与草稿/受审阅门控的正式Markdown：不产05/08执行计划，不建画布、不生成媒体。
正本是prompt-package/v1，最终文档从同一正本派生；未知格式或未支持task_type不得静默换成full_film。

### 合并镜头、精简提示词及返工

- 先读 references/segmented-shot.md §一、三、四。逐个取景判断能否合并，精确对口型、跨地点、复杂手部等先拆。用户锁定条数时优先用同场反应镜、画外声或既有素材承接，说明取舍。若同时锁定可见口型等冲突要求，列出冲突请用户裁决。总时长写首行，分秒和帧率换算留在排镜表；触发线索、可见变化、终态与谁开口必须进入实际正文。
- 先按剧本和锁定项独立列出各段验收依据，再编译。逐条核对说听双方、首字与嘴部、声音来源、道具起止、动作负荷、可剪余量。每段只分配一个主要表演变化。后期声轨与模型应出声部分分开。按实际素材帧率重算切点。
- 按 references/stage1-delivery-entry.md §4 复核最后导出的合并稿。用 `python scripts/check_merged_delivery.py 交付包.zip 包外审阅清单.json --require-views` 逐取景对账，也可直接传单份 TXT。每次压缩、改写、换格式或重新打包后重验。TEXT_MATCH_ONLY 仅证明文本核对结果，复制操作、逐段语义和实际视听另验。
- 返工先核对实际提交版本、参考图、生成素材和剪辑时间线，分别定位。未获提交记录标明只核本地稿。将反例纳入下次验收。按当前工具能力组合专业技能、原生音画联合检查与工程复测，明确抽样范围。后期避开缺陷不能算生成端已验证。

## 最小状态链

定义与停止点见 references/studio-workflow.md 开篇“最小状态链”及 references/run-sheet.md §一。

## 交付前自检

按 references/studio-workflow.md 的分镜交付检查及 references/run-sheet.md 对应工位执行；提示词交付另按 references/stage1-delivery-entry.md §4 独立验收；输出格式按 references/workflow-delivery-discipline.md §四，缺段不算交付。

## 任务读取计划

用 scripts/knowledge_routes.py 联合任务、全部适用features与结构化intent，不能在空镜/无声/固定机位/风格间任选一个。
合并镜头显式加 `--feature segmented`，新故事需要确认参数时加 `--feature opening`，明确有打戏时加 `--feature fight`。有表演、道具交互、声音或资产引用时，按 references/context-reading.md 校对各自的来源与适用例外。
原文中发现额外直接依赖或例外时加入extra_refs；未覆盖的需求必须保留未解。
完整原文只在同会话、来源未变且实际读过有证据时复用；hash或路由命中不能当作已读。
该工具仅规划来源和核对机械证据，不解析任意散文、不证明理解或生产就绪、不授生成权限。

调用示例与回执格式统一见 references/context-reading.md。

## 正式交付门禁

先按 references/delivery-review.md 完成全目录知识域的情境适用性判断，相关来源全文阅读并记录简短创作依据与实际产物落实位置。目录、字节捕获和工程绿灯均不证明已经理解。
未具备当前任务与产物绑定的审阅证据时，只能给明确草稿，不能报正式交付；compile_intent_delivery 的 --draft 是离线调试入口，正式 Final 还须独立约束复核通过。纯文字审阅使用同一证据边界，不强迫进入媒体生产链。
未识别的创作字段不得静默丢弃，相关知识、依赖或判断有缺口时保留未解；不得为过门禁自行刷新目录、虚构读回、捏造选择依据或给自己授予生成权限。

## 知识与事实

工艺、平台事实、用户偏好、库规、历史观察和例子按治理L8分型。
当前平台能力/参数需当前官方接口或回读；历史失败率、可用率、抽卡次数不是当前通用保证。
不确定的旧偏好保留待确认；明确风格、声音、机位与同框锁定项优先于工艺默认建议。
完整工作流、风格/动作/声音/剧作等全部原目录在下列唯一导航册；按任务选中后全文读，不截尾。
旧outputs/统一基准指针按stage1-delivery-entry.md的包内恢复索引解析，不依赖私人工作区。

<!-- library-index: references/studio-workflow.md -->
全库导航与完整片工作流：references/studio-workflow.md（旧入口迁移，旧活跃行号引用改指该册）。
改库/发布仍需全文件索引、数字、依赖、行号与既有回归核验，不以某任务计划代替全库审计。
