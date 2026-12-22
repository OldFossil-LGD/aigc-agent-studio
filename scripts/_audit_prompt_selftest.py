# -*- coding: utf-8 -*-
"""Internal self-test body extracted from audit_prompt.py.

The body resolves the host module globals via _source_globals so standalone execution and
package imports keep the exact same regression behavior.
"""

import io
import os
import tempfile


def run_self_test(_source_globals):
    globals().update({k: v for k, v in _source_globals.items()
                      if k not in ("__name__", "__package__", "__spec__", "__loader__")})
    """内建回归：每条断言"这个输入必须得到这个退出码"。

    为什么要有它：这两个脚本是**唯一会自动运行的把关**，但它们自己被改坏时没人知道
    （真出过：块内思考残留漏检、空扫描假 PASS）。改脚本后必跑这一条。
    """
    # ★ 2026-09-17 升级为**模板版 12 块**：基线样本必须代表现行契约
    #   （旧样本是"写实 | 单人 | 固定机位 | 3 秒"的冒号式极简写法，
    #    新检查会判"不是模板版块名"，与新契约冲突 → 一并改写）。
    OK_INNER = ("分镜头脚本，单人单镜，时长5秒，画幅16:9。\n"
                "【全片通用 · 后期特效】\n大气透视：越远越灰；颗粒：暗部颗粒簇。\n"
                "【全片通用 · 统一提质层】\n摄影与印片：35mm 胶片质感；痕迹：暗部颗粒簇与高光滚降。\n"
                "【全片通用 · 风险移除 + 禁止出现】\n禁止出现：第二个人，字幕，水印。\n"
                "【本镜目的】施加戏剧压力：他从坐着变成站起来，这一下就是他被逼到的那一步。\n"
                "【镜头规格】起始景别中景（框到腰部以上）；63°（35mm，中等广角：人物与房间的关系保留，"
                "背景仍可辨认，他前倾时前后景有自然视差），光圈 f2.0。\n"
                "【构图】主体位于画面左侧三分之一，右侧留白。\n"
                "【人物与环境】老陈，52岁男性，短发；他坐着，手平放在桌面；"
                "眉内端先压下去、随后下唇往里咬住；呼吸起伏一次，眨眼一次，重心在两脚之间换过一次。\n"
                "【光位与影调】光源是窗光，从左上进入，影子落在桌面右侧；皮肤哑光，\n"
                "面部平滑、只有很浅的皮沟；鬓角有少量白发、发际线在额角略后退。\n"
                "【时间线】起始：他已经在往前倾了——一只手已经压到桌沿、重心已经偏到右脚，呼吸起伏很浅但不停；"
                "主动作：他抬起头，视线从桌面移到门口；"
                "反应与呼吸：呼吸加深一次；定格：他保持坐姿，呼吸仍在、视线停在门口。\n"
                "【运镜】起始观察点：肩后；主运动：极缓推近约0.3米；"
                "全程锁死：构图关系；结尾落点：停在桌面。\n"
                "【声音】NO BGM（no background music），只留现场音：挂钟秒针、远处车流。\n"
                "【进入下一镜的过渡压力】下一镜切到他抬头的视线落点。\n"
                "【结尾留白】他不动，目光停在门口。")
    OK_BLOCK = "# 镜\n\n```\n" + OK_INNER + "\n```\n"
    # 配对反例①：抽掉【构图】整块 → 缺块即 FAIL
    BLOCK_MISSING = ("# 镜\n\n```\n"
                     + "\n".join(ln for ln in OK_INNER.split("\n")
                                 if not ln.startswith("【构图】"))
                     + "\n```\n")
    # 配对反例②：块齐但元素缺（时间线只剩起始 / 运镜缺锁死项与结尾落点）→ WARN
    BLOCK_THIN = "# 镜\n\n```\n" + OK_INNER.replace(
        "【时间线】起始：他已经在往前倾了——一只手已经压到桌沿、重心已经偏到右脚，呼吸起伏很浅但不停；"
        "主动作：他抬起头，视线从桌面移到门口；"
        "反应与呼吸：呼吸加深一次；定格：他保持坐姿，呼吸仍在、视线停在门口。",
        "【时间线】起始：他坐着。").replace(
        "【运镜】起始观察点：肩后；主运动：极缓推近约0.3米；"
        "全程锁死：构图关系；结尾落点：停在桌面。", "【运镜】起始观察点：肩后。") + "\n```\n"
    META_BLOCK = ("# 镜\n\n```\n另注：这里风格可以调整\n"
                  "声音：无配乐\n结尾留白：他不动\n```\n")
    TIMELINE_OK = ("| 镜号 | 时间 |\n|---|---|\n| SH01 | 0–5 |\n| SH02 | 5–12 |\n| SH03 | 12–18 |\n")
    TIMELINE_GAP = ("| 镜号 | 时间 |\n|---|---|\n| SH01 | 0–5 |\n| SH02 | 7–12 |\n")
    TIMELINE_OVERLAP = ("| 镜号 | 时间 |\n|---|---|\n| SH01 | 0–6 |\n| SH02 | 5–12 |\n")
    TIMELINE_START_LATE = ("| 镜号 | 时间 |\n|---|---|\n| SH01 | 2–5 |\n| SH02 | 5–12 |\n")
    # ★ 段落式排镜表（载体已由「镜几」扩到「段落 / 组合」）——认不出就是静默失效（RC_EMPTY=3）
    TIMELINE_PARA_OK = ("| 段落 | 时间 |\n|---|---|\n| 段落A | 0–5 |\n| 段落B | 5–12 |\n"
                        "| 段落C | 12–18 |\n")
    # 反例：认「段落」不等于放行——有「段落」列但**没有时间区**，仍是"没验到"（3），不许混进 0
    TIMELINE_PARA_NORANGE = ("| 段落 | 景别 | 时长 |\n|---|---|---|\n| 段落A | 中景 | 5 |\n"
                             "| 段落B | 特写 | 3 |\n")

    def _blk(inner):
        return "# 镜\n\n```\n" + inner + "\n```\n"

    OK_INNER = "声音：无配乐，只留现场音\n结尾留白：他不动"
    # 资产块：**没有时间轴**，本就不该有声音行与结尾留白（→ block-playbook-asset.md）
    ASSET_BLOCK = ("# 角色设定板\n\n```\n一张完整的角色设定板，超宽横版排布十个编号分区，"
                   "分区之间用细白线分隔，浅灰白色背景。\n"
                   "分区4 色板：六列两行网格色块，即全片调色基准。\n"
                   "逐处写脏：底座边缘一圈掉漆，露出黄铜色。\n```\n")
    # 镜头块故意缺声音行与结尾留白 —— 用来证明 --asset 没有把镜头侧的检查一并卸掉
    SHOT_NO_AUDIO = ("# 镜\n\n```\n写实 | 单人 | 固定机位 | 3 秒\n"
                     "人物与环境：老陈坐在桌边，手平放在桌面。\n"
                     "光位与影调：窗光从左上进入，光池边缘发脏。\n```\n")
    # 故事板块：**静帧**，同样没有时间轴（→ storyboard-frame.md）
    STORYBOARD_BLOCK = ("# 故事板 2/4\n\n```\n单镜黑白故事板，铅笔速写，纯黑白灰，无任何颜色。\n"
                        "超宽横幅构图，21:9。景别：中近景，人物偏画面右侧三分之一。\n"
                        "明暗结构：硬光从左上来，背景接近全白，人物是深灰剪影。\n```\n")
    # ★ 资产登记层两条新检查的配对用例（`asset-registry.md` §3 / §4·补）
    #   ① 角色锁定串项数：反例只有 4 项 → WARN；正例 8 项 → 0
    _CHAR_SHORT = ("# 角色资产\n\n```\n一张角色资产设定图，画幅16:9，纯中性灰底。\n"
                   "全图仅展示同一名角色，严格统一人物身份、脸型、五官、发型、服装、配饰、比例与材质。\n"
                   "分区1 锁定串：28岁男性，窄长脸，内双细长眼，青灰麻衫立领。\n"
                   "分区2 背景：纯中性灰底，无投影。\n"
                   "逐处写脏：袖口磨白起毛，腰间布绳沾着干泥。\n```\n")
    _CHAR_FULL = ("# 角色资产\n\n```\n一张角色资产设定图，画幅16:9，纯中性灰底。\n"
                  "全图仅展示同一名角色，严格统一人物身份、脸型、五官、发型、服装、配饰、比例与材质。\n"
                  "分区1 锁定串：28岁男性，窄长脸，眉骨低平，内双细长眼，鼻梁中段有旧断痕，"
                  "发际线偏高呈M形，左眉尾一道浅疤，肩窄背直，青灰麻衫立领、袖口磨白。\n"
                  "分区2 背景：纯中性灰底，无投影。\n"
                  "逐处写脏：袖口磨白起毛，腰间布绳沾着干泥。\n```\n")
    #   ② 五格版式去头/带头写反 → WARN；写对 → 0
    _GRID_WRONG = ("# 角色资产\n\n```\n一张角色资产设定图，画幅16:9，五格版式，纯中性灰底。\n"
                   "全图仅展示同一名角色，严格统一人物身份、脸型、五官、发型、服装、配饰、比例与材质。\n"
                   "分区1 锁定串：28岁男性，窄长脸，眉骨低平，内双细长眼，鼻梁中段有旧断痕，"
                   "发际线偏高呈M形，左眉尾一道浅疤，肩窄背直，青灰麻衫立领、袖口磨白。\n"
                   "分区2 正面全身照：带头，从头顶到鞋底全入镜。\n"
                   "分区3 背面全身照：无头，从颈部截断。\n"
                   "逐处写脏：袖口磨白起毛，腰间布绳沾着干泥。\n```\n")
    _GRID_RIGHT = ("# 角色资产\n\n```\n一张角色资产设定图，画幅16:9，五格版式，纯中性灰底。\n"
                   "全图仅展示同一名角色，严格统一人物身份、脸型、五官、发型、服装、配饰、比例与材质。\n"
                   "分区1 锁定串：28岁男性，窄长脸，眉骨低平，内双细长眼，鼻梁中段有旧断痕，"
                   "发际线偏高呈M形，左眉尾一道浅疤，肩窄背直，青灰麻衫立领、袖口磨白。\n"
                   "分区2 正面全身照：无头，从颈部截断。\n"
                   "分区3 背面全身照：带头，从发冠顶部到鞋底全入镜。\n"
                   "逐处写脏：袖口磨白起毛，腰间布绳沾着干泥。\n```\n")
    # ★ 人物块真实性下限的两条配对用例（2026-09-17 补）：最小镜头提示词，
    #   只保留触发判据所需结构（有【人物与环境】+ 有声音行，避免其他项干扰）。
    MINI_SHOT_INNER = ("分镜头脚本，单人单镜，时长5秒，画幅21:9。\n"
                       "【全片通用 · 后期特效】\n颗粒：暗部颗粒簇。\n"
                       "【全片通用 · 统一提质层】\n摄影与印片：35mm 胶片质感；痕迹：暗部颗粒簇。\n"
                       "【全片通用 · 风险移除 + 禁止出现】\n禁止出现：第二个人，字幕。\n"
                       "【本镜目的】施加戏剧压力：他从坐着变成站起来，这一下就是他被逼到的那一步。\n"
                       "【镜头规格】起始景别中景（框到腰部以上）；63°（35mm，中等广角：人物与房间的关系保留，"
                       "背景仍可辨认，他前倾时前后景有自然视差），光圈 f2.0。\n"
                       "【构图】主体位于画面左侧三分之一，右侧留白。\n"
                       "【人物与环境】他52岁男性，站着，手放在桌沿上；"
                       "眉内端先压下去、随后下唇往里咬住。\n"
                       "【光位与影调】光源是窗光，从左上进入；皮肤哑光，面部平滑、只有很浅的皮沟。\n"
                       "【时间线】起始：他已经在往前倾了——重心已经偏到右脚，呼吸起伏很浅但不停；"
                       "主动作：他抬起头，视线移向门口；"
                       "反应与呼吸：呼吸加深一次；定格：他保持站姿，呼吸仍在、视线停在门口。\n"
                       "【运镜】起始观察点：肩后；主运动：极缓推近约0.3米；"
                       "全程锁死：构图关系；结尾落点：停在桌面。\n"
                       "【声音】NO BGM（no background music），只保留现场音：房间里的空调声。\n"
                       "【进入下一镜的过渡压力】下一镜切到他抬头的视线落点。\n"
                       "【结尾留白】他不动，目光停在门口。")
    MINI_SHOT = "# 镜\n\n```\n" + MINI_SHOT_INNER + "\n```\n"
    MINI_SHOT_BIO = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "他52岁男性，站着，手放在桌沿上；",
        "他52岁男性，站着，呼吸起伏一次、眨了一次眼；重心在两脚之间换过一次；手放在桌沿上；") + "\n```\n"
    # 配对反例③：抽掉面部肌肉级证据（只留生理活性与静息微动）→ 必须报 WARN
    #   —— 这正是 2026-09-17 用户第三次反馈"微表情又没了"的那个缺口
    FACIAL_MISSING = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "眉内端先压下去、随后下唇往里咬住。", "") + "\n```\n"
    # 配对反例④：道具只写"有些旧了"（真实感下限不足、且无材质受光响应）→ WARN
    #   —— 2026-09-17 用户反馈"道具、场景都比较假"的那个缺口（资产模式此前内容一概不查）
    PROP_FAKE = ("# 道具资产\n\n```\n【道具资产设定图】一张完整的道具资产设定图，"
                 "超宽横版排布五个编号分区。\n"
                 "分区1 搪瓷杯：白色搪瓷杯，有些旧了。\n"
                 "分区3 摆位：四件物并排。\n"
                 "统一摄影棚暗调布光，背景深灰褐渐变。\n```\n")
    # 配对反例⑤：出现风格化词却没有显式风格声明 → WARN（默认应走写实）
    STYLE_NODECL = ("# 镜\n\n```\n分镜头脚本，单人单镜，时长5秒，画幅21:9。\n"
                    "粗黑描边、平涂色块、纯色底，人物站在窗前。\n"
                    "【人物与环境】他站着。\n"
                    "【声音】NO BGM（no background music），只留现场音：空调声。\n```\n")
    # 配对反例⑧：把"表情性皱纹"写成常态（"鼻唇沟很深"）→ WARN
    #   （2026-09-17 用户看片后指出："真实人物只有在一些情绪下才会特别明显"）
    WRINKLE_FLAT = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "面部平滑、只有很浅的皮沟。", "鼻唇沟很深，两条刻在嘴边。") + "\n```\n"
    # 配对反例⑨：只丢型号、没写"拍出来什么样" → WARN（2026-09-17 用户追问"提质层真的是电影感的真实吗"）
    GEAR_NO_EFFECT = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "摄影与印片：35mm 胶片质感；痕迹：暗部颗粒簇。",
        "摄影与印片：ARRI Alexa Mini · Cooke S4/i · 柯达 2383 印片。") + "\n```\n"
    # 配对反例⑩：自编风格编号（库里没有 B99）→ WARN（引用优先律 L5）
    STYLE_ID_FAKE = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。",
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。风格：B99。") + "\n```\n"
    # 配对反例⑪：人物被写死（起始"几乎不动"、无眼落点）→ WARN
    #   （2026-09-17 用户看片后指出：开头几秒一直不动、动作后才呼吸、目光也不对）
    PERSON_LOCKED = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "【时间线】起始：他已经在往前倾了——重心已经偏到右脚，呼吸起伏很浅但不停；"
        "主动作：他抬起头，视线移向门口；"
        "反应与呼吸：呼吸加深一次；定格：他保持站姿，呼吸仍在、视线停在门口。",
        "【时间线】起始：他站着几乎不动；主动作：他抬起头；"
        "反应与呼吸：呼吸加深一次；定格：他不动。") + "\n```\n"
    # 回归用例⑫：正文里出现"见【时间线】"这类**交叉引用**时，块提取必须仍取到**行首的块**
    #   （2026-09-17 实测：早期用 find 取第一次出现 → 取到引用处 → 眼落点检查恒报 WARN）
    XREF_OK = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "他52岁男性，站着，手放在桌沿上；",
        "他52岁男性，站着，呼吸起伏一次、眨了一次眼；重心在两脚之间换过一次；手放在桌沿上；").replace(
        "眉内端先压下去、随后下唇往里咬住。",
        "眉内端先压下去、随后下唇往里咬住（收放时点 → 见【时间线】）。") + "\n```\n"
    # 配对反例⑫：起始相写成"待机位"（站得端正 / 等他开始）→ WARN
    #   （2026-09-17 用户："人物在前几秒呆着不动、**似乎在等指令**"）
    #   注：直接复用 MINI_SHOT_BIO（它自带围栏），不要再套一层 fence。
    WAITING_START = MINI_SHOT_BIO.replace(
        "起始：他已经在往前倾了——重心已经偏到右脚，呼吸起伏很浅但不停；",
        "起始：他站得端正，等他开始；")
    # 配对反例⑬：块内出现装饰符号（markdown 强调 / 星号 / 圈号）→ FAIL
    #   （2026-09-17 用户："请你不要随便加这种符号"；实测我自己的稿子塞了 142 处 `**`）
    DECO_IN_BLOCK = MINI_SHOT_BIO.replace(
        "【本镜目的】施加戏剧压力：他从坐着变成站起来，这一下就是他被逼到的那一步。",
        "【本镜目的】**施加戏剧压力**：他从坐着变成站起来。")
    # 配对反例⑭：填表式【本镜目的】（只写"施加戏剧压力"、没有变化与代价）→ WARN
    #   （2026-09-17 用户："模块内容明明有但不思考直接写"；实测我 9 份稿的本镜目的同为一句式、45–54 字）
    PURPOSE_FILLER = MINI_SHOT_BIO.replace(
        "【本镜目的】施加戏剧压力：他从坐着变成站起来，这一下就是他被逼到的那一步。",
        "【本镜目的】施加戏剧压力。")
    # 配对反例⑮：影子方向与光源位置反向矛盾（光在下、影却朝下）→ WARN
    SHADOW_WRONG = MINI_SHOT_BIO.replace(
        "光源是窗光，从左上进入；", "光源是桌面显示器从下方偏左打上来；影子方向向下投射到地面；")
    # 配对反例㊲：动作戏写了击打却没写**接触三选一**（命中/格挡/落空）→ WARN
    #   依据 `fight-craft.md` §1 硬约束 1：接触不写，模型默认按命中演。
    #   ★ 必须**对抗语境**齐备才报——"打一拳"不是打斗，否则误报率会飙升（E23）。
    #   ★ 锚点必须取 **MINI_SHOT_BIO 里真实存在的字串**——它已被改过一轮
    #     （加进了生理活性与静息微动），拿改前的原文去 replace 会**静默不替换**：
    #     实测踩过：用错锚点时三条新用例全部"期望 WARN、实得 0"，因为样本根本没被改。
    _PERSON_LINE = ("【人物与环境】他52岁男性，站着，呼吸起伏一次、眨了一次眼；"
                    "重心在两脚之间换过一次；手放在桌沿上；")
    _FIGHT_LINE = ("【人物与环境】他52岁男性，站着，呼吸起伏一次、眨了一次眼；"
                   "重心在两脚之间换过一次；手里握着一根短棍，与对方在仓库里交手；")
    FIGHT_NO_CONTACT = MINI_SHOT_BIO.replace(
        "主动作：他抬起头，视线移向门口；",
        "主动作：他出拳砸向对方的肩。").replace(_PERSON_LINE, _FIGHT_LINE)
    FIGHT_WITH_CONTACT = MINI_SHOT_BIO.replace(
        "主动作：他抬起头，视线移向门口；",
        "主动作：他出拳砸向对方的肩，拳锋撞上对方小臂被格挡开。").replace(
        _PERSON_LINE, _FIGHT_LINE)
    # 配对反例㊳：正向句出现**美型/抛光族词**（网红脸 / 冷白皮 / 磨皮）→ WARN
    BEAUTY_WORD = MINI_SHOT_BIO.replace(
        _PERSON_LINE,
        "【人物与环境】他52岁男性，网红脸，皮肤冷白皮，磨皮质感，站着，呼吸起伏一次；")
    # 配对正例㊴：同样的话写在**负面清单**里 → 0（证明豁免生效，不是全篇搜）
    BEAUTY_NEGATIVE = MINI_SHOT_BIO.replace(
        "【全片通用 · 风险移除 + 禁止出现】禁止出现：第二个人，字幕。",
        "【全片通用 · 风险移除 + 禁止出现】禁止出现：第二个人，字幕，网红脸，冷白皮。")
    # 配对反例㊵：**复制测试**——正文里出现指向正文之外的指代（"同上"）→ WARN
    #   依据 `workflow-delivery-discipline.md` §二.4：一段提示词单独复制出去必须自足。
    XREF_EXTERNAL = MINI_SHOT_BIO.replace(
        _PERSON_LINE,
        "【人物与环境】他52岁男性，站着，呼吸起伏一次、眨了一次眼；重心在两脚之间换过一次；"
        "身上是同上所述的深灰外套，手放在桌沿上；")
    # 配对正例㊶：块内交叉引用（"见【时间线】"）→ 0（12 块整份一起投喂，块内引用合法）
    XREF_INTERNAL_OK = MINI_SHOT_BIO.replace(
        "眉内端先压下去、随后下唇往里咬住。",
        "眉内端先压下去、随后下唇往里咬住（收放时点 → 见【时间线】）。")
    # ── 第五轮新增：占位符残留 / 修复通道缺关键句 ──
    # 配对反例㵎：资产母版含占位符残留 → WARN（`master-skeleton-and-receipts.md` §3）
    PLACEHOLDER_BAD = ("# 角色资产\n\n```\n【角色资产设定图】一张角色资产设定图，画幅16:9，五格版式，"
                       "纯中性灰底。\n"
                       "分区1 锁定串：<此处插入 Z02 一致性锁定串>\n"
                       "分区2 正面全身照：无头，从颈部截断。\n"
                       "分区3 背面全身照：带头，从发冠顶部到鞋底全入镜。\n"
                       "分区2 磨损：护手处铜绿剥落，刀镡有磕痕。\n"
                       "逐处写脏：袖口磨白起毛，腰间布绳沾着干泥。\n```\n")
    # 配对正例㵏：占位符已替换 → 0
    PLACEHOLDER_OK = PLACEHOLDER_BAD.replace(
        "<此处插入 Z02 一致性锁定串>",
        "28岁男性，窄长脸，眉骨低平，内双细长眼，鼻梁中段有旧断痕，发际线偏高呈M形，左眉尾一道浅疤")
    # 配对反例㵐：走修复通道但缺"保留血色/不擅自添加" → WARN（`master-skeleton-and-receipts.md` §5）
    REPAIR_BAD = ("# 角色资产\n\n```\n【角色资产设定图】一张角色资产设定图，画幅16:9，五格版式，"
                  "纯中性灰底。\n"
                  "分区1 锁定串：28岁男性，窄长脸，眉骨低平，内双细长眼，鼻梁中段有旧断痕，发际线偏高呈M形，左眉尾一道浅疤，肩窄背直，青灰麻衫立领、袖口磨白。\n"
                  "分区2 正面全身照：无头，从颈部截断。\n"
                  "分区3 背面全身照：带头，从发冠顶部到鞋底全入镜。\n"
                  "分区2 磨损：护手处铜绿剥落，刀镡有磕痕。\n"
                  "逐处写脏：袖口磨白起毛。\n"
                  "在保持以上版式与人物设定的前提下做画质修复：去除噪点、颗粒与过度锐化。\n```\n")
    # 配对正例㵑：修复通道写全关键句 → 0
    REPAIR_OK = REPAIR_BAD.replace(
        "在保持以上版式与人物设定的前提下做画质修复：去除噪点、颗粒与过度锐化。",
        "在保持以上版式与人物设定的前提下做画质修复：去除噪点、颗粒与过度锐化，修正景深；"
        "不擅自添加雀斑、痣、疤痕或皮肤瑕疵。保留原图的皮肤血色与自然油光，不把肤色修白、不做磨皮。")

    # ── 第四轮新增：正交正视 / 场景含人 / 接触动作缺支撑 ──
    # 配对反例㵆：道具资产写"正交正视" → WARN（`scene-and-prop-plates.md` §1·2）
    ORTHO_BAD = ("# 道具资产\n\n```\n【道具资产设定图】一张完整的道具资产设定图，"
                 "超宽横版排布五个编号分区。\n"
                 "分区1 短刀：刀身长约70厘米，正交正视，刀尖朝画右。\n"
                 "分区3 摆位：四件物并排。\n"
                 "统一摄影棚暗调布光，背景深灰褐渐变。\n```\n")
    # 配对正例㵇：斜侧轻俯视全景 → 0
    ORTHO_OK = ("# 道具资产\n\n```\n【道具资产设定图】一张完整的道具资产设定图，"
                "超宽横版排布五个编号分区。\n"
                "分区1 短刀：斜侧轻俯视全景，刀身长约70厘米，刀尖朝画右、握持段朝画左。\n"
                "分区3 摆位：四件物并排。\n"
                "逐处写脏：刀身有崩口与旧血痕，握柄缠布起毛。\n"
                "分区2 磨损：护手处铜绿剥落，刀镡有磕痕。\n"
                "刀身哑光不反光，柄下有接触阴影。\n"
                "统一摄影棚暗调布光，背景深灰褐渐变。\n```\n")
    # 配对反例㵈：场景资产里出现人 → WARN（`scene-and-prop-plates.md` §1·1）
    SCENE_PEOPLE_BAD = ("# 场景资产\n\n```\n【场景空镜设定图】一张场景空镜，16:9，"
                        "微俯四分之三侧面。\n"
                        "分区1 前景：一把旧木椅。\n"
                        "分区2 中景：三个人站在门廊下。\n"
                        "分区3 远景：院墙止于转角。\n```\n")
    # 配对正例㵉：场景资产绝对无人 → 0
    SCENE_PEOPLE_OK = ("# 场景资产\n\n```\n【场景空镜设定图】一张场景空镜，16:9，"
                       "微俯四分之三侧面。\n"
                       "分区1 前景：一把旧木椅。\n"
                       "分区2 中景：门廊与两根立柱。\n"
                       "分区3 远景：院墙止于转角。\n"
                       "画面中不要出现任何人、不要人影、不要文字水印。\n"
                       "逐处写脏：墙根起皮，地面砖缝积泥。\n```\n")
    # 配对反例㵊：接触动作缺支撑/重心 → WARN（`generation-and-splice.md` §1·2）
    CONTACT_NO_SUPPORT = MINI_SHOT_BIO.replace(
        "起始：他已经在往前倾了——重心已经偏到右脚，呼吸起伏很浅但不停；",
        "起始：他已经在往前倾了，呼吸起伏很浅但不停；").replace(
        "主动作：他抬起头，视线移向门口；",
        "主动作：他抓住她的手腕，往门口拖；")
    # 配对正例㵋：接触动作带支撑与重心 → 0
    CONTACT_WITH_SUPPORT = MINI_SHOT_BIO.replace(
        "主动作：他抬起头，视线移向门口；",
        "主动作：他抓住她的手腕，重心压低往后拖，后足蹬地借力，她脚步被迫跟上；")

    # ── 文戏四层新增的三条检查：混音参数 / 内部机位代号 / 触发锚点缺秒点 ──
    # 配对反例⑳：**混音台参数**（Hz / 分贝 / EQ）写进【声音】→ WARN
    #   依据 `light-and-sound-stage.md` §2.3：模型不读这些参数，写了也不产生对应混音。
    MIX_PARAM_BAD = MINI_SHOT_BIO.replace(
        "【声音】NO BGM（no background music），只保留现场音：房间里的空调声。",
        "【声音】NO BGM（no background music），只保留现场音：房间里的空调声，"
        "混音按 500Hz 低通处理，响度 -18dB。")
    # 配对正例㵁：同样写了声音但**不写参数** → 0（证明不是「有声音就报」）
    MIX_PARAM_OK = MINI_SHOT_BIO.replace(
        "【声音】NO BGM（no background music），只保留现场音：房间里的空调声。",
        "【声音】NO BGM（no background music），只保留现场音：房间里的空调声，"
        "脚步踩碎玻璃的脆响先收、空调嗡鸣随后散开。")
    # 配对反例㵂：**内部机位代号**写进【镜头规格】→ WARN
    #   依据 `spatial-blueprint.md` §1·补：代号只用于内部核对，执行块内必须展开为地标描述。
    CAM_CODE_BAD = MINI_SHOT_BIO.replace(
        "【镜头规格】起始景别中景（框到腰部以上）；63°（35mm，中等广角：人物与房间的关系保留，"
        "背景仍可辨认，他前倾时前后景有自然视差），光圈 f2.0。",
        "【镜头规格】起始景别中景（框到腰部以上）；机位A，63°（35mm，中等广角：人物与房间的关系保留，"
        "背景仍可辨认，他前倾时前后景有自然视差），光圈 f2.0。")
    # 配对正例㵃：机位写成"地标·哪侧，朝主体" → 0
    CAM_CODE_OK = MINI_SHOT_BIO.replace(
        "【镜头规格】起始景别中景（框到腰部以上）；63°（35mm，中等广角：人物与房间的关系保留，"
        "背景仍可辨认，他前倾时前后景有自然视差），光圈 f2.0。",
        "【镜头规格】起始景别中景（框到腰部以上）；机位：窗边·右前，朝他，"
        "63°（35mm，中等广角：人物与房间的关系保留，"
        "背景仍可辨认，他前倾时前后景有自然视差），光圈 f2.0。")
    TRIGGER_NO_SEC = MINI_SHOT_BIO.replace("主动作：", "主动作：触发——脚步声，")
    TRIGGER_WITH_SEC = MINI_SHOT_BIO.replace("主动作：", "主动作：触发——脚步声@2秒，")
    TRIGGER_PHASE = MINI_SHOT_BIO.replace("主动作：", "主动作：门外脚步声刚停，")
    RECEIPT_OK = ("【条件回执】确认：已确认｜语言：中文（用户指定）｜时长：5秒（用户指定）｜节奏：标准（用户确认推荐）\n"
                  "｜风格：写实（本任务沿用）｜画幅：16:9（用户指定）｜分段：不分段（技能判断）｜锚点：关（用户指定）\n"
                  "｜处理：先预览（技能默认）\n")
    # 配对反例㊼：**归属律**——群发物（群剑/箭雨）无归属线索 → WARN
    #   依据 `fight-craft.md` §1·补·3 法则 3：无主飞行物乱飞是模型默认行为。
    SWARM_NO_OWNER = MINI_SHOT_BIO.replace(
        "主动作：他抬起头，视线移向门口；",
        "主动作：群剑从四面八方飞向对方，箭雨落下。").replace(_PERSON_LINE, _FIGHT_LINE)
    # 配对正例㊽：同样写群发，但写明操控者与数量 → 0
    SWARM_WITH_OWNER = MINI_SHOT_BIO.replace(
        "主动作：他抬起头，视线移向门口；",
        "主动作：他抬手一引，袖中射出十余支飞针，针尖齐指对方肩头。").replace(
        _PERSON_LINE, _FIGHT_LINE)
    # 配对反例⑯：二级动作缺因（"椅子被带翻"没写被什么带翻）→ WARN（现实逻辑 轴四）
    NO_CAUSE = MINI_SHOT_BIO.replace(
        "反应与呼吸：呼吸加深一次；", "反应与呼吸：呼吸加深一次；椅子被带翻在地；")
    # 配对反例⑰：光源过多（四种光源＝等于没布光）→ WARN（现实逻辑 轴一）
    MANY_LIGHTS = MINI_SHOT_BIO.replace(
        "光源是窗光，从左上进入；", "光源是顶灯、台灯、显示器与走廊路灯；")
    # 配对反例⑱：镜内位移超限（六步约四点五米 > 约两米的上限）→ WARN（现实逻辑 轴五）
    TOO_MANY_STEPS = MINI_SHOT_BIO.replace(
        "起始：他已经在往前倾了——重心已经偏到右脚，呼吸起伏很浅但不停；",
        "起始：他已经走了六步，重心已经偏到右脚，呼吸起伏很浅但不停；")
    # 配对正例⑲：位移超限但**稿内已声明「参考视频驱动」** → 不算 WARN（本库明文的例外路径）
    #   （2026-09-17 实测 `复杂运镜_6秒单镜.md` B 版：4 步约 3.0 米、首行已写"以参考视频驱动主体步态"，
    #    门禁却报 WARN ＝ 误报。误报比漏报更隐蔽（E23）——用户会因此不信门禁、开始无视 WARN。
    #    本库两条写明的例外：① 参考视频/首尾帧驱动（周期动作与长位移禁止纯文字求解）
    #    ② 机位代走。声明在这两种路径下，位移检查降级为 INFO。）
    STEPS_REFVIDEO = MINI_SHOT_BIO.replace(
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。",
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。以参考视频驱动主体步态，保持镜头结构不变。").replace(
        "起始：他已经在往前倾了——重心已经偏到右脚，呼吸起伏很浅但不停；",
        "起始：他正在走第六步、重心已经偏到右脚，呼吸起伏很浅但不停；")
    #   ★ 第二处替换不是为了位移，是**保住「已在途中」证据**——直接复用 TOO_MANY_STEPS 会顺带
    #   丢掉"已经在往前倾"（换成了"已经走了六步"，`IN_PROGRESS` 要的是"已经在/正在"），
    #   于是样本会因**另一条**检查报 WARN，正例就跑不成。配对用例必须只改一个变量。
    # 配对反例⑳ / 正例㉑：参考图角色分工有没有写"不许它供什么"（2026-09-17 立 · 外部学习）
    #   依据 `asset-prompt-spec.md` §11（八类角色，每种都要写"不许它供什么"）。
    #   ★ 这一对**必须同时存在**：只写反例会把"只在声明点附近找排除句"退化成"全篇搜"，
    #     而全篇必然搜到【风险移除】里的「禁止出现」→ 恒不报（假阴）。正例证明窗口判据没退化。
    REF_NO_DENY = MINI_SHOT_BIO.replace(
        "【人物与环境】", "【人物与环境】\n参考图：图1 只供脸，图2 只供配色。")
    REF_WITH_DENY = MINI_SHOT_BIO.replace(
        "【人物与环境】",
        "【人物与环境】\n参考图：图1 只供脸、不许供姿态与背景；图2 只供配色、不许供主体与构图。")
    # 配对反例㉒ / 正例㉓：焦段有没有译成「空间结果」（2026-09-17 立 · 与「器材要译成效果」同源）
    #   ★ 两个都必须有：反例证明"只写毫米数"会被抓到；正例**故意换一套措辞**（压缩感／拔出来），
    #     证明判据不是只认基线那一句，而是真的在查"有没有焦段专属结果词"。
    #   ⚠️ 反例**不能**靠删掉景深来构造——景深是光圈的事、本就不算焦段结果（`LENS_EFFECT` 已排除它）。
    LENS_NO_EFFECT = MINI_SHOT_BIO.replace(
        "63°（35mm，中等广角：人物与房间的关系保留，背景仍可辨认，他前倾时前后景有自然视差）",
        "35毫米")
    LENS_OK_ALT = MINI_SHOT_BIO.replace(
        "63°（35mm，中等广角：人物与房间的关系保留，背景仍可辨认，他前倾时前后景有自然视差）",
        "63°（35mm，背景有轻微压缩感，人物像从背景里被拔出来）")
    # 配对反例㉔ / 正例㉕：焦段有没有写成「度打头」（2026-09-17 立 · 一手源 `cinema-director-v3` §SLOT 8）
    #   "The model latches onto degrees as a snap value; millimetres read as suggestion."
    NO_DEGREE = MINI_SHOT_BIO.replace("63°（35mm，中等广角", "35毫米（中等广角")
    # 配对反例㉖ / 正例㉗：无配乐有没有写成精确术语 `NO BGM`（同源 §SLOT 15）
    #   裸的 "no music" 会被读成弱偏好，被"生成的视频就该有配乐"的先验覆盖。
    WEAK_NO_BGM = MINI_SHOT_BIO.replace(
        "【声音】NO BGM（no background music），只保留现场音", "【声音】无配乐，只保留现场音")
    # 配对反例㉘ / 正例㉙：方向有没有标注参照系（同源 §SLOT 6 · unlabelled direction inverts about half the time）
    NO_DIR_ANCHOR = MINI_SHOT_BIO.replace("【构图】主体位于画面左侧三分之一", "【构图】主体位于左侧三分之一")
    # 配对反例㉚ / 正例㉛：有台词有没有配声线（2026-09-17 立 · 一手源 `acting-skill` §8）
    #   ★ 判据只认"台词出现"——没台词的镜头不该报（否则每镜恒 WARN，久了没人看 WARN）。
    _SND = "【声音】NO BGM（no background music），只保留现场音：房间里的空调声。"
    VOICE_NO_LINE = MINI_SHOT_BIO.replace(_SND, _SND + "他说：“把门关上。”")
    VOICE_OK_ALT = MINI_SHOT_BIO.replace(
        _SND, _SND + "他说：“把门关上。” —— 他的声线：低、干、语速慢，受压时尾音往上飘。")
    # 配对反例㉜ / 正例㉝：有音乐有没有让它"让路"（2026-09-18 立 · 多源收敛 `mix-loudness.md` §3）
    #   ★ 两个样本都必须**整块替换**——基线那块含「NO BGM / 只保留现场音」，属否定写法，会把样本变成"无音乐"而测不到。
    MUSIC_NO_YIELD = MINI_SHOT_BIO.replace(
        _SND, "【声音】配乐：一段低频弦乐持续铺展，随他起身稍推。现场音：空调声、脚步。")
    MUSIC_OK_YIELD = MINI_SHOT_BIO.replace(
        _SND, "【声音】配乐是一段低频弦乐，比对白低一档、始终不进前景。现场音：空调声、脚步。")
    # 配对反例㉞ / 正例㉟：环境层是否缺失（2026-09-18 立 · `sound-prompt-craft.md` §1/§3）
    NO_AMBIENT = MINI_SHOT_BIO.replace(
        _SND, "【声音】无配乐。事件声：脚步声、关门声、铁椅翻倒在地的一声闷响。")
    HAS_AMBIENT = MINI_SHOT_BIO.replace(
        _SND, "【声音】无配乐。Ambient: 走廊里顶灯的极细电流嗡鸣、远处车流；"
              "事件声：脚步声、关门声、铁椅翻倒的一声闷响。")
    # 配对反例㊱ / 正例㊲：首行画幅与包的画幅是否同值（2026-09-18 立）
    AR_BAD = MINI_SHOT_BIO.replace(
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。",
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。" + "\n"
        + "摄影与印片：ARRI Alexa Mini LF · 变形宽银幕镜头（40 / 50 / 75mm）· 数字底 · 画幅 2.39:1。")
    AR_OK = MINI_SHOT_BIO.replace(
        "分镜头脚本，单人单镜，时长5秒，画幅21:9。",
        "分镜头脚本，单人单镜，时长5秒，画幅2.39:1（21:9 落地）。" + "\n"
        + "摄影与印片：ARRI Alexa Mini LF · 变形宽银幕镜头（40 / 50 / 75mm）· 数字底 · 画幅 2.39:1。")
    # 配对反例㊳/㊴ 与正例㊵/㊶：形态专属检查（2026-09-19 立 · 多形态 12 轮压测后补）
    SEG_NO_COUNT = MINI_SHOT_BIO.replace(
        "【构图】", "段落 A：起始景别全景，段内改为中景（跨 ≥2 级）。\n【构图】")
    SEG_WITH_SEC = MINI_SHOT_BIO.replace(
        "【构图】", "全局约束：恰好 3 个段落、2 个切换点。\n段落 A：第 3 秒切到中景。\n"
                    "段落 B：跨 ≥2 级；段落 C：跨 ≥2 级。\n【构图】")
    MULTI_NO_SINGLE = MINI_SHOT_BIO.replace(
        "【构图】", "A（主动）—— 他先动；B（从动）—— 她也在动。\n【构图】")
    MULTI_OK_ONE = MINI_SHOT_BIO.replace(
        "【构图】", "A（主动）—— 他先动，B 只做一次吞咽。\n"
                    "主动作：只有 A 动——他伸手把杯子推回一寸。\n【构图】")
    # 配对反例㊷：包是固定光圈却写了 f 值（2026-09-19 立 · 用户"检查是否有提示词被写死默认"）
    P01_FIXED_APERTURE = MINI_SHOT_BIO.replace(
        "摄影与印片：35mm 胶片质感；痕迹：暗部颗粒簇。",
        "摄影与印片：现代手机主摄（等效 26mm，固定光圈）· 机内直出，不套胶片模拟 · 画幅 4:3。痕迹：暗部颗粒簇。")
    # 配对反例⑦：镜头规格没声明景别 → WARN（2026-09-17 用户指出"景别是不是又没了"）
    SHOT_NO_SIZE = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "起始景别中景（框到腰部以上）；", "") + "\n```\n"
    # 配对反例⑥：模块归属错——【人物与环境】里写了动作过程与皮肤句 → WARN
    OWNER_BAD = "# 镜\n\n```\n" + MINI_SHOT_INNER.replace(
        "他52岁男性，站着，手放在桌沿上；眉内端先压下去、随后下唇往里咬住。",
        "他52岁男性，从门外走过来两步、扑到桌边；皮肤哑光，毛孔可见；眉内端先压下去。") + "\n```\n"
    # ★ 原先这里有一句 `_io.open("tmpXREF_debug.md","w").write(XREF_OK)`——**纯遗留调试，没有任何用例读它**
    #   （用例直接用 `XREF_OK` 字符串），却**每跑一次 --self-test 就往 CWD 扔一个文件、从不清理**：
    #   实测在技能根目录与 outputs/ 各留过一份。**自检是"随时会跑"的动作，不许有副作用**（2026-09-17 删）。
    # ★ 配对用例㊸㊹：**块提取器本身**（2026-09-19 立 · 一次段落版交付暴露出两处）
    #   ① 段落版的块名是 `【本段共用 · 人物与环境】`/`【时间线 · 段内变化】`，
    #      而调用方传 `【人物与环境】`/`【时间线】` —— 旧实现逐字匹配 → 一律取空 →
    #      **段落版形态下七项逐块检查静默失效**（假阴）。
    #   ② 正文里的交叉引用（"变焦只按【时间线】写明的那一次"）—— 旧实现在"没有行首出现"时
    #      用 `body.find` 兜底 → 取到**引用处那一段** → 眼落点检查对着垃圾报假警（假阳）。
    #   **两处都是"检查器不报错、只是看错了地方"，所以必须直接测提取器，不能只测最终 rc。**
    SEG_BLOCKNAMES = ("【本段共用 · 时间线】她先在桌边站着；随后把手收回。\n"
                      "【本段共用 · 人物与环境】她从门外走过来两步。\n"
                      "【本段共用 · 声音】无配乐。\n")
    XREF_ONLY = ("【风险移除】禁止出现：无来由的变焦（变焦只按【时间线】写明的那一次）。\n"
                 "【本段目的】施加压力。\n")

    def _probe_seg_names(path):
        b = read(path)
        tl, pe = _sub_block(b, "【时间线】"), _sub_block(b, "【人物与环境】")
        return RC_OK if ("她先在" in tl and "走过来" in pe) else RC_FAIL

    def _probe_xref(path):
        b = read(path)
        return RC_OK if _sub_block(b, "【时间线】") == "" else RC_FAIL

    cases = [
        # (名称, 函数, 输入, 期望 rc)
        ("blocks·段落版块名（本段共用 · X）能被取到 → 0", _probe_seg_names, SEG_BLOCKNAMES, RC_OK),
        ("blocks·交叉引用（变焦只按【时间线】…）不许当块起点 → 0", _probe_xref, XREF_ONLY, RC_OK),
        ("blocks·合格块（模板版 12 块齐 + 元素齐）→ 0", cmd_blocks, OK_BLOCK, RC_OK),
        ("blocks·抽掉【构图】整块 → 1（缺块即 FAIL）", cmd_blocks, BLOCK_MISSING, RC_FAIL),
        ("blocks·块齐但元素缺（时间线四相不全 / 运镜缺锁死与落点）→ WARN", cmd_blocks, BLOCK_THIN, RC_WARN),
        ("blocks·含人物块但**无面部肌肉级证据**（微表情缺）→ WARN", cmd_blocks, FACIAL_MISSING, RC_WARN),
        ("blocks·道具只写「有些旧了」（真实感下限不足）→ WARN", lambda p: cmd_blocks(p, asset=True), PROP_FAKE, RC_WARN),
        ("blocks·出现风格化词却无风格声明（默认应走写实）→ WARN", cmd_blocks, STYLE_NODECL, RC_WARN),
        ("blocks·【人物与环境】写了动作过程与皮肤句（模块归属错）→ WARN", cmd_blocks, OWNER_BAD, RC_WARN),
        ("blocks·【镜头规格】没声明景别 → WARN", cmd_blocks, SHOT_NO_SIZE, RC_WARN),
        ("blocks·把表情性皱纹写成常态（鼻唇沟很深，无静息态）→ WARN", cmd_blocks, WRINKLE_FLAT, RC_WARN),
        ("blocks·只丢型号、没译成效果 → WARN", cmd_blocks, GEAR_NO_EFFECT, RC_WARN),
        ("blocks·自编风格编号（库里没有 B99）→ WARN", cmd_blocks, STYLE_ID_FAKE, RC_WARN),
        ("blocks·人物被写死（起始几乎不动 / 缺眼落点）→ WARN", cmd_blocks, PERSON_LOCKED, RC_WARN),
        ("blocks·正文含交叉引用「见【时间线】」时块提取仍正确 → 0", cmd_blocks, XREF_OK, RC_OK),
        ("blocks·起始相写成「待机位」（站得端正 / 等他开始）→ WARN", cmd_blocks, WAITING_START, RC_WARN),
        ("blocks·块内出现装饰符号（** 强调）→ 1", cmd_blocks, DECO_IN_BLOCK, RC_FAIL),
        ("blocks·填表式【本镜目的】（无变化与代价）→ WARN", cmd_blocks, PURPOSE_FILLER, RC_WARN),
        ("blocks·影子方向与光源位置矛盾（光在下、影朝下）→ WARN", cmd_blocks, SHADOW_WRONG, RC_WARN),
        ("blocks·二级动作缺因（椅子被带翻但没说被什么带翻）→ WARN", cmd_blocks, NO_CAUSE, RC_WARN),
        ("blocks·光源过多（四种光源）→ WARN", cmd_blocks, MANY_LIGHTS, RC_WARN),
        ("blocks·镜内位移超限（六步约 4.5 米）→ WARN", cmd_blocks, TOO_MANY_STEPS, RC_WARN),
        ("blocks·位移超限但已声明「参考视频驱动」→ 0（既定例外，防误报）", cmd_blocks, STEPS_REFVIDEO, RC_OK),
        ("blocks·参考图给了角色却没说「不许它供什么」→ WARN", cmd_blocks, REF_NO_DENY, RC_WARN),
        ("blocks·参考图角色带明文排除 → 0（证明不是全篇搜「禁止」）", cmd_blocks, REF_WITH_DENY, RC_OK),
        ("blocks·只写毫米数、没译成空间结果 → WARN", cmd_blocks, LENS_NO_EFFECT, RC_WARN),
        ("blocks·焦段配了空间结果（换了措辞）→ 0（证明不是只认基线那一句）", cmd_blocks, LENS_OK_ALT, RC_OK),
        ("blocks·焦段只写毫米、没写视场角（度）→ WARN", cmd_blocks, NO_DEGREE, RC_WARN),
        ("blocks·焦段写成「63°（35mm）」度打头 → 0", cmd_blocks, MINI_SHOT_BIO, RC_OK),
        # ── 动作戏接触三选一 / 三防正向词 / 复制测试（三条新检查，各带反例 + 正例）──
        ("blocks·动作戏写了击打却没写接触三选一 → WARN", cmd_blocks, FIGHT_NO_CONTACT, RC_WARN),
        ("blocks·动作戏写明了接触结果（格挡）→ 0", cmd_blocks, FIGHT_WITH_CONTACT, RC_OK),
        ("blocks·正向句出现美型/抛光族词（网红脸/冷白皮/磨皮）→ WARN", cmd_blocks, BEAUTY_WORD, RC_WARN),
        ("blocks·同样的话写在负面清单里 → 0（证明豁免生效）", cmd_blocks, BEAUTY_NEGATIVE, RC_OK),
        ("blocks·复制测试：出现指向正文之外的指代（同上）→ WARN", cmd_blocks, XREF_EXTERNAL, RC_WARN),
        ("blocks·块内交叉引用（见【时间线】）→ 0（块内引用合法）", cmd_blocks, XREF_INTERNAL_OK, RC_OK),
        # ── 第五轮：占位符残留 / 修复通道缺关键句 ──
        ("blocks·资产母版含占位符残留 → WARN", lambda p: cmd_blocks(p, asset=True), PLACEHOLDER_BAD, RC_WARN),
        ("blocks·占位符已替换 → 0", lambda p: cmd_blocks(p, asset=True), PLACEHOLDER_OK, RC_OK),
        ("blocks·修复通道缺「保留血色/不擅自添加」→ WARN", lambda p: cmd_blocks(p, asset=True), REPAIR_BAD, RC_WARN),
        ("blocks·只保留血色仍缺其他修复保护 → WARN", lambda p: cmd_blocks(p, asset=True),
         REPAIR_BAD.replace("做画质修复", "保留血色，做画质修复"), RC_WARN),
        ("blocks·修复通道写全关键句 → 0", lambda p: cmd_blocks(p, asset=True), REPAIR_OK, RC_OK),
        # ── 第四轮：正交正视 / 场景含人 / 接触动作缺支撑 ──
        ("blocks·道具资产写「正交正视」→ WARN", lambda p: cmd_blocks(p, asset=True), ORTHO_BAD, RC_WARN),
        ("blocks·道具资产写「斜侧轻俯视全景」→ 0", lambda p: cmd_blocks(p, asset=True), ORTHO_OK, RC_OK),
        ("blocks·场景资产里出现人 → WARN", lambda p: cmd_blocks(p, asset=True), SCENE_PEOPLE_BAD, RC_WARN),
        ("blocks·场景资产绝对无人 → 0", lambda p: cmd_blocks(p, asset=True), SCENE_PEOPLE_OK, RC_OK),
        ("blocks·接触动作缺支撑/重心 → WARN", cmd_blocks, CONTACT_NO_SUPPORT, RC_WARN),
        ("blocks·接触动作带支撑与重心 → 0", cmd_blocks, CONTACT_WITH_SUPPORT, RC_OK),
        # ── 文戏四层：混音参数 / 内部机位代号 / 触发锚点秒点 ──
        ("blocks·【声音】写了混音台参数（Hz/分贝）→ WARN", cmd_blocks, MIX_PARAM_BAD, RC_WARN),
        ("blocks·【声音】写了可听结果但无参数 → 0（证明不是「有声音就报」）", cmd_blocks, MIX_PARAM_OK, RC_OK),
        ("blocks·【镜头规格】写了内部机位代号（机位A）→ WARN", cmd_blocks, CAM_CODE_BAD, RC_WARN),
        ("blocks·机位写成「地标·哪侧，朝主体」→ 0", cmd_blocks, CAM_CODE_OK, RC_OK),
        ("blocks·时间线混入触发标签 → WARN", cmd_blocks, TRIGGER_NO_SEC, RC_WARN),
        ("blocks·时间线混入排镜秒点 → WARN", cmd_blocks, TRIGGER_WITH_SEC, RC_WARN),
        ("blocks·时间线用可听事件衔接动作 → 0", cmd_blocks, TRIGGER_PHASE, RC_OK),
        ("blocks·秒点只在块外 → 0", cmd_blocks, TRIGGER_PHASE + "排镜：触发——脚步声@2秒", RC_OK),
        ("blocks·内部机位与中文紧接 → WARN", cmd_blocks, CAM_CODE_BAD.replace("机位A，", "机位B拍摄，"), RC_WARN),
        ("blocks·参考职责向外指代 → WARN", cmd_blocks, OK_BLOCK.replace("【本镜目的】", "【参考职责】见设定卡\n【本镜目的】"), RC_WARN),
        ("blocks·参考职责含内部机位 → WARN", cmd_blocks, OK_BLOCK.replace("【本镜目的】", "【参考职责】从A位拍摄\n【本镜目的】"), RC_WARN),
        ("blocks·完整回执 → 0", cmd_blocks, OK_BLOCK + RECEIPT_OK, RC_OK),
        ("blocks·回执仅一项漏来源 → WARN", cmd_blocks, OK_BLOCK + RECEIPT_OK.replace("16:9（用户指定）", "16:9"), RC_WARN),
        ("blocks·其他行不补锁定串项数 → WARN", lambda p: cmd_blocks(p, asset=True),
         _CHAR_SHORT.replace("分区2", "分区3 灰底，柔光，平视，全身，纯色，横图\n分区2"), RC_WARN),
        # ── 归属律（fight-craft §1·补·3 法则 3）──
        ("blocks·群发物（群剑/箭雨）无归属线索 → WARN", cmd_blocks, SWARM_NO_OWNER, RC_WARN),
        ("blocks·群发物写明操控者与数量 → 0", cmd_blocks, SWARM_WITH_OWNER, RC_OK),
    # 〔已撤回〕"blocks·无配乐没写成精确术语 NO BGM → WARN" —— 见上方〔已撤回〕注释（CINEDANCE V4 已改用 no music）。
        ("blocks·方向没标注参照系（只写「左侧」）→ WARN", cmd_blocks, NO_DIR_ANCHOR, RC_WARN),
        ("blocks·有台词却没写声线 → WARN", cmd_blocks, VOICE_NO_LINE, RC_WARN),
        ("blocks·有台词且配了声线母档 → 0", cmd_blocks, VOICE_OK_ALT, RC_OK),
        ("blocks·有配乐却没写它与对白的关系 → WARN", cmd_blocks, MUSIC_NO_YIELD, RC_WARN),
        ("blocks·写了配乐且明确让它路（比对白低）→ 0", cmd_blocks, MUSIC_OK_YIELD, RC_OK),
        ("blocks·有事件声却无环境层（声场是死的）→ WARN", cmd_blocks, NO_AMBIENT, RC_WARN),
        ("blocks·环境层在前、事件声在后 → 0", cmd_blocks, HAS_AMBIENT, RC_OK),
        ("blocks·首行画幅 21:9 与包内 2.39:1 不同值 → WARN", cmd_blocks, AR_BAD, RC_WARN),
        ("blocks·首行画幅写 2.39:1（21:9 落地）→ 0", cmd_blocks, AR_OK, RC_OK),
        ("blocks·分段镜没写死「恰好 N 段 N-1 切换点」→ WARN", cmd_blocks, SEG_NO_COUNT, RC_WARN),
        ("blocks·分段镜段内写了「第 N 秒」→ WARN", cmd_blocks, SEG_WITH_SEC, RC_WARN),
        ("blocks·多人物没声明「一次一人动」→ WARN", cmd_blocks, MULTI_NO_SINGLE, RC_WARN),
        ("blocks·多人物写明「只有 A 动」→ 0", cmd_blocks, MULTI_OK_ONE, RC_OK),
        ("blocks·包是固定光圈却写了 f 值 → WARN", cmd_blocks, P01_FIXED_APERTURE, RC_WARN),
        ("blocks·块内思考残留 → 1", cmd_blocks, META_BLOCK, RC_FAIL),
        ("blocks·没有围栏（贴错文件）→ 3", cmd_blocks, "# 只是正文，没有代码块\n", RC_EMPTY),
        ("blocks·空文件 → 3", cmd_blocks, "", RC_EMPTY),
        ("blocks·围栏未闭合 → 1", cmd_blocks, "# x\n\n```\n有开头没结尾\n", RC_FAIL),
        ("timeline·连续时间轴 → 0", cmd_timeline, TIMELINE_OK, RC_OK),
        ("timeline·有空档 → 1", cmd_timeline, TIMELINE_GAP, RC_FAIL),
        ("timeline·有重叠 → 1", cmd_timeline, TIMELINE_OVERLAP, RC_FAIL),
        ("timeline·首镜不从 0 起 → 1", cmd_timeline, TIMELINE_START_LATE, RC_FAIL),
        ("timeline·没有镜头行 → 3", cmd_timeline, "# 无表格\n", RC_EMPTY),
        # ★ 载体「段落 / 组合」：认得出（→0）／但没时间区仍得判"没验到"（→3，不许混进 0）
        ("timeline·段落式表（段落A/B/C）→ 0", cmd_timeline, TIMELINE_PARA_OK, RC_OK),
        ("timeline·段落式表但无时间区 → 3（认载体 ≠ 放行）", cmd_timeline,
         TIMELINE_PARA_NORANGE, RC_EMPTY),

        # --- 否定式：真正该报的（否定词 + 祈使/排除型动作）---
        ("否定式·该报[不要出现六根手指] → WARN", cmd_blocks,
         _blk("风险移除：不要出现六根手指\n" + OK_INNER), RC_WARN),
        ("否定式·该报[禁止使用塑料皮肤] → WARN", cmd_blocks,
         _blk("禁止使用塑料皮肤\n" + OK_INNER), RC_WARN),

        # --- 否定式：**正确写法，必须放行**（实测误伤过，这几条是真正的防回退）---
        ("否正例·持续状态[没有停] 放行 → 0", cmd_blocks,
         _blk("倒影里的他不举手，双手仍在敲键盘；没有停\n" + OK_INNER), RC_OK),
        ("否正例·状态描述[没有任何人] 放行 → 0", cmd_blocks,
         _blk("人物与环境：画面里只有他一个人，身后办公室里没有任何人\n" + OK_INNER), RC_OK),
        ("否正例·现象清单[禁止出现：A、B] 放行 → 0", cmd_blocks,
         _blk("禁止出现：换脸、疤痕消失、左右翻转\n" + OK_INNER), RC_OK),
        ("否正例·现象清单[【禁止出现】A、B] 放行 → 0", cmd_blocks,
         _blk("【禁止出现】换脸、疤痕消失、左右翻转\n" + OK_INNER), RC_OK),
        ("否正例·环境层[无配乐/无声] 放行 → 0", cmd_blocks,
         _blk("无配乐，无声源进入画面\n" + OK_INNER), RC_OK),
        ("否正例·词内字[景别与焦距不变] 放行 → 0", cmd_blocks,
         _blk("景别与焦距全程不变\n" + OK_INNER), RC_OK),
        ("否正例·词内字[区别/分别] 放行 → 0", cmd_blocks,
         _blk("前后景要有区别，分别处理明暗\n" + OK_INNER), RC_OK),

        # --- 资产模式（--asset）/ 故事板模式（--storyboard）：静帧类没有时间轴，不查声音行与结尾留白 ---
        ("blocks·含人物块但生理活性与静息微动都缺 → WARN", cmd_blocks, MINI_SHOT, RC_WARN),
        ("blocks·含人物块且生理活性≥2种+静息微动齐 → 0", cmd_blocks, MINI_SHOT_BIO, RC_OK),
        ("blocks·资产块（无声音行 / 无结尾留白）→ 0", lambda p: cmd_blocks(p, asset=True),
         ASSET_BLOCK, RC_OK),
        ("blocks·故事板块（无声音行 / 无结尾留白）→ 0", lambda p: cmd_blocks(p, storyboard=True),
         STORYBOARD_BLOCK, RC_OK),
        ("blocks·镜头块缺声音行与结尾留白 → WARN（--asset / --storyboard 不许卸掉镜头侧检查）",
         lambda p: cmd_blocks(p, asset=False), SHOT_NO_AUDIO, RC_WARN),
        # 漏报守卫：`印片收尾` 是器材术语，不能当成"结尾留白"（旧版用子串匹配 → 这条检查永久失效）
        ("blocks·'印片收尾'不算结尾留白 → WARN", cmd_blocks,
         _blk("柯达 2383 印片收尾，对比扎实\n声音：无配乐，只留现场音"), RC_WARN),
        # ── 资产登记层两条（asset-registry.md §3 / §4·补）──
        ("blocks·角色锁定串只有 4 项 → WARN", lambda p: cmd_blocks(p, asset=True), _CHAR_SHORT, RC_WARN),
        ("blocks·角色锁定串 8 项齐 → 0", lambda p: cmd_blocks(p, asset=True), _CHAR_FULL, RC_OK),
        ("blocks·五格版式去头/带头写反（正面带头、背面去头）→ WARN",
         lambda p: cmd_blocks(p, asset=True), _GRID_WRONG, RC_WARN),
        ("blocks·五格版式去头/带头写对（正面去头、背面带头）→ 0",
         lambda p: cmd_blocks(p, asset=True), _GRID_RIGHT, RC_OK),
    ]

    ok = bad = 0
    for name, fn, text, expect in cases:
        got, _out = _run(fn, text)
        if got == expect:
            ok += 1
            print("  [OK]   %s" % name)
        else:
            bad += 1
            print("  [NG]   %s —— 期望 rc=%d，实得 rc=%d" % (name, expect, got))
            # ★ 失败时把被检出的那几行也打出来（2026-09-17 加）——**自检失败必须说清"为什么"**，
            #   否则只能靠人肉复现样本才知道是哪条判据在报（实测：我为此白跑了三轮）。
            _lines = [l for l in (_out or "").split("\n")
                      if l[:2] == "  " or l.startswith(("[WARN]", "[FAIL]", "[INFO]"))]
            for l in _lines[:6]:
                print("         | %s" % l.strip()[:150])

    # 真实库仍查索引结构；长度 WARN 如实保留，不把 WARN 误报成检查器失效。
    here = os.path.dirname(os.path.abspath(__file__))
    skill_dir = os.path.dirname(here)
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cmd_index(skill_dir)
    index_rc = rc
    if rc == RC_OK:
        ok += 1
        print("  [OK]   index·本 skill 自身 → 0（无幻影 / 无孤立 / 无超长）")
    elif rc == RC_WARN:
        ok += 1
        print("  [WARN] index·本 skill 自身 → 4（无结构 FAIL，长度 WARN 仍待处理；不是全库 PASS）")
        print(buf.getvalue())
    else:
        bad += 1
        print("  [NG]   index·本 skill 自身 —— 期望 0 或纯 WARN 4，实得 %d\n%s" % (rc, buf.getvalue()))

    # 余量语义用隔离的 291 行参考册验证，避免真实库的超长 WARN 污染断言。
    with tempfile.TemporaryDirectory() as index_fixture:
        ref_dir = os.path.join(index_fixture, "references")
        os.makedirs(ref_dir)
        with io.open(os.path.join(index_fixture, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("# Index fixture\n\n`references/near.md`\n")
        with io.open(os.path.join(ref_dir, "near.md"), "w", encoding="utf-8") as f:
            f.write("# Near limit\n" + "fixture\n" * 290)
        for headroom, expect, label in (
            (False, RC_OK, "291 行隔离册·默认余量 INFO → 0"),
            (True, RC_WARN, "291 行隔离册·--headroom → 4"),
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cmd_index(index_fixture, headroom=headroom)
            if rc == expect:
                ok += 1
                print("  [OK]   %s" % label)
            else:
                bad += 1
                print("  [NG]   %s —— 期望 %d，实得 %d\n%s" % (label, expect, rc, buf.getvalue()))

        # 同一真实 fixture 加孤立文件：结构 FAIL 必须压过默认 INFO 与 headroom WARN。
        with io.open(os.path.join(ref_dir, "orphan.md"), "w", encoding="utf-8") as f:
            f.write("# Orphan\n")
        for headroom in (False, True):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cmd_index(index_fixture, headroom=headroom)
            if rc == RC_FAIL:
                ok += 1
                print("  [OK]   index·孤立文件（headroom=%s）→ 1（结构门禁仍生效）" % headroom)
            else:
                bad += 1
                print("  [NG]   index·孤立文件（headroom=%s）—— 期望 1，实得 %d\n%s"
                      % (headroom, rc, buf.getvalue()))

    # ---- claims（O1）：**先验"能抓出错数字"，再验"自己不误报"** ----
    # 只验不误报是不够的——一个永远返回 PASS 的检查器同样能通过那条。
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cmd_claims(skill_dir)
    if rc == RC_OK:
        ok += 1
        print("  [OK]   claims·本 skill 自身 → 0（数字断言与实测一致）")
    else:
        bad += 1
        print("  [NG]   claims·本 skill 自身 —— 期望 0，实得 %d\n%s" % (rc, buf.getvalue()))

    # 造一个"全库 999 条"的假 SKILL.md，必须判 FAIL（否则说明检查器根本没在查）
    import shutil
    tmpd = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(tmpd, "references"))
        with io.open(os.path.join(tmpd, "references", "pitfalls.md"), "w", encoding="utf-8") as f:
            f.write("### PF1 · x\n")
        with io.open(os.path.join(tmpd, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("**全库 999 条分属三个量级系**\n\n`references/pitfalls.md`\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cmd_claims(tmpd)
        if rc == RC_FAIL:
            ok += 1
            print("  [OK]   claims·假的「全库 999 条」→ 1（**证明它真的在查**）")
        else:
            bad += 1
            print("  [NG]   claims·假数字没被抓到 —— 期望 1，实得 %d" % rc)
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)

    # ── `claims --refs`（2026-10-01 新增）两条用例：一条锁默认不误报，一条证明它真能抓 ──
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        rc_refs = cmd_claims_refs(skill_dir, strict=False)
    if rc_refs == RC_OK:
        ok += 1
        print("  [OK]   claims --refs·默认 → 0（**只报 INFO、不误报** —— E23：误报比漏报更隐蔽）")
    else:
        bad += 1
        print("  [NG]   claims --refs 默认应恒为 0（普查模式不得进退出码），实得 %d" % rc_refs)

    with tempfile.TemporaryDirectory() as probe, contextlib.redirect_stdout(io.StringIO()):
        probe_ref = os.path.join(probe, "references")
        os.makedirs(probe_ref)
        with io.open(os.path.join(probe_ref, "book.md"), "w", encoding="utf-8") as f:
            f.write("one\ntwo")
        outcomes = []
        for count in (2, 3):
            with io.open(os.path.join(probe_ref, "index.md"), "w", encoding="utf-8") as f:
                f.write("book.md %d 行" % count)
            outcomes.append(cmd_claims_refs(probe, strict=True))
    if outcomes == [RC_OK, RC_FAIL]:
        ok += 1
        print("  [OK]   claims --refs-strict 正确行数通过，错误行数拦截")
    else:
        bad += 1
        print("  [NG]   claims --refs-strict 退出码异常 %r" % outcomes)

    print("\n自检：%d 通过 / %d 失败" % (ok, bad))
    if index_rc == RC_WARN:
        print("本库 index：WARN（rc=4）；自检通过不等于全库 PASS。")
    return RC_OK if bad == 0 else RC_FAIL
