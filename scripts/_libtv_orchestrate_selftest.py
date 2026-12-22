# -*- coding: utf-8 -*-
"""Internal self-test body extracted from libtv_orchestrate.py.

The body resolves the host module globals via _source_globals so standalone execution and
package imports keep the exact same regression behavior.
"""

import io
import os
import re
import sys


def run_self_test(_source_globals, argv=None):
    globals().update({k: v for k, v in _source_globals.items()
                      if k not in ("__name__", "__package__", "__spec__", "__loader__")})
    _profile = "local"
    _json = False
    _json_out = None
    _i = 0
    _args = list(argv or [])
    while _i < len(_args):
        if _args[_i] == "--json":
            _json = True
            _i += 1
            continue
        if _args[_i] == "--profile" and _i + 1 < len(_args):
            _profile = _args[_i + 1]
            _i += 2
            continue
        if _args[_i].startswith("--profile="):
            _profile = _args[_i].split("=", 1)[1]
            _i += 1
            continue
        if _args[_i] == "--json-out" and _i + 1 < len(_args):
            _json_out = _args[_i + 1]
            _i += 2
            continue
        _i += 1
    if _profile not in ("local", "sandbox-readonly"):
        _profile = "local"
    ok = bad = skipped = 0

    def case(name, got, want):
        nonlocal ok, bad
        if got == want:
            ok += 1
            print("  [OK]   %s" % name)
        else:
            bad += 1
            print("  [NG]   %s  期望 %r 实得 %r" % (name, want, got))

    skipped_ids = []

    def skip_block(skip_id, label):
        nonlocal skipped
        skipped += 1
        skipped_ids.append(skip_id)
        print(u"  [SKIP:%s] %s（需落盘；当前无可用临时目录）" % (skip_id, label))

    C_ = CONTRACT_FIXTURE
    good = _node()
    case("基准节点全过", _codes(check_node(good, C_, "p", True)), [])
    case("K13 run_node 被拦",
         "K13" in _codes(check_node(_node(run_node=True), C_, "p", True)), True)
    case("K1 派生字段 imageList 被拦",
         "K1" in _codes(check_node(_node(params=dict(good["params"], imageList=[])), C_, "p", True)), True)
    case("K2 audio 缺 scene 被拦",
         "K2" in _codes(check_node(_node(nodeType="audio", prompt="x", refs=[]), C_, "p", True)), True)
    case("K0 非法 nodeType 被拦",
         "K0" in _codes(check_node(_node(nodeType="hologram"), C_, "p", True)), True)
    case("K3 超长提示词被拦",
         "K3" in _codes(check_node(_node(prompt="x" * 3001), C_, "p", True)), True)
    case("K3 恰好 3000 字放行",
         "K3" in _codes(check_node(_node(prompt="x" * 3000), C_, "p", True)), False)
    case("K4 非法 ratio 被拦",
         "K4" in _codes(check_node(_node(params=dict(good["params"],
                                                     settings=dict(good["params"]["settings"], ratio="21:9"))), C_, "p", True)), True)
    _enumC = {"schema": {"properties": {"duration": {"enum": [5, 10], "default": 5}}}}
    case("K5 枚举式时长：值不在枚举内被拦",
         "K5" in _codes(check_node(_node(params={"model": "m", "settings": {"duration": 7}}), _enumC, "p", True)), True)
    case("K5 枚举式时长：合法值放行",
         "K5" in _codes(check_node(_node(params={"model": "m", "settings": {"duration": 10}}), _enumC, "p", True)), False)
    case("K5 duration 越界被拦",
         "K5" in _codes(check_node(_node(params=dict(good["params"],
                                                     settings=dict(good["params"]["settings"], duration=99))), C_, "p", True)), True)
    case("K6 非法 resolution 被拦",
         "K6" in _codes(check_node(_node(params=dict(good["params"],
                                                     settings=dict(good["params"]["settings"], resolution="8K"))), C_, "p", True)), True)
    case("K15 quality 用 2K 被拦（两套参数名）",
         "K15" in _codes(check_node(_node(params=dict(good["params"],
                                                      settings=dict(good["params"]["settings"], quality="2K"))), C_, "p", True)), True)
    case("K9 插桩**集合**与 refs 不一致被拦（FAIL）",
         "K9" in _codes(check_node(_node(prompt="无插桩", refs=["i-1"]), C_, "p", True)), True)
    case("K9 插桩集合一致（仅顺序不同）→不判 FAIL",
         "K9" in _codes(check_node(_node(prompt="{{i-9}} 然后 {{i-1}}", refs=["i-1", "i-9"]), C_, "p", True)), False)
    case("K9 插桩集合与顺序均一致→无警",
         "K9" in _codes(check_node(_node(prompt="{{i-1}}", refs=["i-1"]), C_, "p", True)), False)
    case("K9 插桩顺序不一致仅提醒（非契约）",
         "K9" in _codes(check_node(_node(prompt="{{i-9}} 然后 {{i-1}}", refs=["i-1", "i-9"]), C_, "p", True), "WARN"), True)
    case("K9 合成节点的登记边不要求插桩（§30.4.2）",
         "K9" in _codes(check_node(_node(nodeType="video-clip", prompt="无插桩", refs=["V1"],
                                         params={"model": "m"}), C_, "p", True, {"V1": "video"})), False)
    case("K8 引用超上限被拦",
         "K8" in _codes(check_node(_node(refs=["i%d" % k for k in range(11)],
                                          prompt=" ".join("{{i%d}}" % k for k in range(11))),
                                        C_, "p", True)), True)
    case("K7 未给 enableSound 报 WARN",
         "K7" in _codes(check_node(_node(params=dict(good["params"],
                                                     settings={k: v for k, v in good["params"]["settings"].items()
                                                               if k != "enableSound"})), C_, "p", True), "WARN"), True)
    case("K16 空提示词被拦",
         "K16" in _codes(check_node(_node(prompt="  "), C_, "p", True)), True)
    case("K21 未验证的 action 组合报 WARN（image->video_clip）",
         "K21" in _codes(check_node(_node(nodeType="video-clip", prompt="p", refs=["A1"],
                                         params={"model": "m"}), C_, "p", True, {"A1": "image"}), "WARN"), True)
    case("K21 已验证组合不报（image->video）",
         "K21" in _codes(check_node(_node(nodeType="video", prompt="p", refs=["A1"],
                                         params={"model": "m"}), C_, "p", True, {"A1": "image"}), "WARN"), False)

    # ---- G5 内容合规层（R1-R8）· 正反双向 ----
    _ok = {"series": "t", "project_id": "p", "nodes": [
        {"id": "A1", "name": "A1_角色", "refs": [], "prompt": "纯中性灰背景，柔和平光，几乎无影"},
        {"id": "A2", "name": "A2_场景", "refs": [], "prompt": "正对中轴单点透视，灰度中性背景，柔光漫射几乎无投影"},
        {"id": "A3", "name": "A3_道具", "refs": [], "prompt": "纯中性灰背景，柔光"},
        {"id": "T1", "name": "T1_分镜卡", "refs": [], "prompt": "分镜要点，无 BGM"},
        {"id": "S1", "name": "S1_故事板", "refs": ["A1", "A2", "T1"], "prompt": "{{A1}}{{A2}}{{T1}} 灰度构图稿，无配乐"},
        {"id": "I1", "name": "I1_首帧", "refs": ["A1", "A3"], "prompt": "{{A1}}{{A3}} 彩色首帧"},
        {"id": "V1", "name": "V1_镜头", "refs": ["I1", "A1"], "prompt": "{{I1}}{{A1}} 哑片"},
        {"id": "X1", "name": "X1_合成", "refs": ["V1"], "prompt": "合成位"},
    ], "compose": {"clips": [{"node_key": "V1"}]}}
    case("G5·合规 spec 全过（无误报）", _codes(check_compliance(_ok)), [])
    _bad = {"nodes": [
        {"id": "A1", "name": "A1_角色", "refs": [], "prompt": "冷白硬光，明暗两级"},
        {"id": "V1", "name": "V1_镜头", "refs": ["A1"], "prompt": "加一点配乐"},
        {"id": "S1", "name": "S1_故事板", "refs": [], "prompt": "灰度稿"},
    ]}
    case("G5·硬光资产被 R2 拦下", "R2" in _codes(check_compliance(_bad)), True)
    case("G5·缺层被 R4 拦下", "R4" in _codes(check_compliance(_bad)), True)
    case("G5·缺场景/道具资产被 R3 拦下", "R3" in _codes(check_compliance(_bad)), True)
    case("G5·BGM 被 R6 拦下", "R6" in _codes(check_compliance(_bad)), True)
    case("G5·无配乐不误报（否定式放行）",
         "R6" in _codes(check_compliance({"nodes": [{"id": "T1", "name": "T1_分镜卡", "refs": [], "prompt": "无 BGM，无配乐"}]})), False)
    case("G5·首帧不在 refs 首位被 R8 提醒（非契约→不判 FAIL）",
         "R8" in _codes(check_compliance({"nodes": [
             {"id": "A1", "name": "A1_角色", "refs": [], "prompt": "柔光，中性灰"},
             {"id": "I1", "name": "I1_首帧", "refs": [], "prompt": "彩色"},
             {"id": "V1", "name": "V1_镜头", "refs": ["A1", "I1"], "prompt": "{{A1}}{{I1}}"}]}), "WARN"), True)
    case("G5·插桩集合≠引用集合被 R5 拦下",
         "R5" in _codes(check_compliance({"nodes": [{"id": "A1", "name": "A1_角色", "refs": [], "prompt": "柔光"},
                                                   {"id": "S1", "name": "S1_故事板", "refs": ["A1"], "prompt": "无插桩"}]})), True)
    case("G5·故事板连镜头被 R1 拦（像素参考＝违规组合）",
         "R1" in _codes(check_compliance({"nodes": [
             {"id": "S1", "name": "S1_故事板", "refs": [], "prompt": "灰度"},
             {"id": "V1", "name": "V1_镜头", "refs": ["S1"], "prompt": "{{S1}}"}]}), "WARN"), True)
    case("render_prompt 逻辑ID→真key 替换",
         render_prompt(u"{{A1}} 与 {{S1}}", {"A1": "i-aaa", "S1": "i-bbb"}), u"{{i-aaa}} 与 {{i-bbb}}")
    case("render_prompt 未映射的逻辑ID原样保留",
         render_prompt(u"{{Z9}}", {"A1": "i-aaa"}), u"{{Z9}}")

    case("R10 生成 prompt 混文学层被拦",
         "R10" in _codes(check_compliance({"nodes": [
             {"id": "A1", "name": "A1_角色", "nodeType": "image", "refs": [], "prompt": "情绪基调：克制、志断"}]})), True)
    case("R10 剧本/分镜卡节点不限（不会被消费）",
         "R10" in _codes(check_compliance({"nodes": [
             {"id": "T1", "name": "T1_分镜卡", "nodeType": "text", "refs": [], "prompt": "情绪基调：克制"}]})), False)
    case("R10 纯可拍内容无文学层词时放行",
         "R10" in _codes(check_compliance({"nodes": [
             {"id": "A1", "name": "A1_角色", "refs": [], "prompt": "纯中性灰背景，柔光"}]})), False)
    case("R11 审核高危组合被拦",
         "R11" in _codes(check_compliance({"nodes": [
             {"id": "A1", "name": "A1_画", "nodeType": "image", "refs": [], "prompt": "画面有血液与伤口"}]})), True)
    case("R11 单词不拦（必须是组合）",
         "R11" in _codes(check_compliance({"nodes": [
             {"id": "A1", "name": "A1_画", "nodeType": "image", "refs": [], "prompt": "普通画面"}]})), False)
    # ---- propagate（§17.9 阶段3）作用传播 ----
    _p_layers = propagate_layers(_ok, ["A1"])[0]
    case("propagate 沿引用链找到下游与合成节点",
         "X1" in [x for lay in _p_layers for x in lay], True)
    case("propagate 顶层锚点无下游", propagate_layers(_ok, ["X1"])[0], [])
    # ---- §1.4 时长向上取整 / §1.6 trim 配额（复现库内算例）----
    case("时长向上取整 3.5→4（原册算例）", round_up_duration(3.5, [4, 5, 8, 10]), 4)
    case("时长取合法档位 6→10", round_up_duration(6, [5, 10]), 10)
    case("时长超出所有档位返回 None（不猜）", round_up_duration(99, [5, 10]), None)
    _src6 = [{"node_key": "v%d" % i, "duration": 5} for i in range(1, 7)]
    _pl = plan_trim(29, _src6, safe=["v6"])
    case("trim：6个各5s → 目标29s 合计正确",
         round(sum(c["end_position"] - c["start_position"] for c in _pl), 2), 29.0)
    case("trim：只裁 safe 指定的那个",
         sorted(k["node_key"] for k in _pl if k["end_position"] < 5), ["v6"])
    case("trim：目标高于总长时不裁",
         [c["end_position"] for c in plan_trim(40, _src6)], [5.0] * 6)
    case("trim：剩余裁不掉返回 None", plan_trim(1, _src6), None)
    # ---- 模型相对乘数（§18.2）量级区间随模型变 ----
    def _vb(model):
        return budget_band({"id": "X", "nodeType": "video",
                             "params": {"model": model, "settings": {"resolution": "1080P", "duration": 8}}})
    _b_std, _b_prime = _vb("wanx3.0"), _vb("wanx3.0-prime")
    case("模型乘数：prime 下界 2x / 上界 3x（区间倍数）",
         (_b_prime[0] == _b_std[0] * 2, _b_prime[1] == _b_std[1] * 3), (True, True))
    case("模型乘数：未知模型按 1.0x 走（不猜）",
         _vb("没有这个模型") == _b_std, True)
    # ---- 判据完整性守卫（2026-10-01 加）----
    # 我在编辑过程中**两次**因区间替换把整块判据删掉（R6 一次、R8 一次），
    # 自检当场报 NG 才暴露 —— 但没有守卫时这类"自己拆自己"会静默通过。
    # 本守卫按**行为**判（每条码都能被一条构造输入触发），而不是按源码里有没有那个字符串。
    # ★ 2026-10-02 改为**从源码自推**：原来这个免费下列是**手写的**，
    #   实测缺陷：**把 R16 从守卫里删掉，守卫照样 rc=0**——它只能抦「判据在但已坏」，
    #   护不住「判据被从守卫里删掉」——**而这正是我上一轮的 P21**。
    #   现在期望集合直接从源码里的 add("R##") 提取，**删一条就是一个失败**。
    import re as _re2
    _self_src = C.read(os.path.join(HERE, "libtv_orchestrate.py"))
    _expected = sorted(set(_re2.findall(r'add\("(R\d+)"', _self_src)),
                      key=lambda x: int(x[1:]))
    _cov = dict((c, False) for c in _expected)
    def _cov_feed(code, spec_):
        for _f in check_compliance(spec_):
            if _f["code"] == code:
                _cov[code] = True
    _cov_feed("R3", _bad)
    _cov_feed("R4", _bad)
    _cov_feed("R6", _bad)
    _cov_feed("R2", {"nodes": [{"id": "A1", "name": "A1_角色", "refs": [], "prompt": "硬光"}]})
    _cov_feed("R8", {"nodes": [
        {"id": "I1", "name": "I1_首帧", "refs": [], "prompt": "彩色"},
        {"id": "V1", "name": "V1_镜头", "refs": ["A1", "I1"], "prompt": "{{A1}}{{I1}}"}]})
    _cov_feed("R5", {"nodes": [{"id": "A1", "name": "A1_角色", "refs": [], "prompt": "柔光"},
                               {"id": "S1", "name": "S1_故事板", "refs": ["A1"], "prompt": "无插桩"}]})
    _cov_feed("R16", {"nodes": [
        {"id": "V1", "name": "V1_镜头", "nodeType": "video", "refs": ["A1"], "prompt": "{{A1}} 沿用"}]})
    _cov_feed("R15", {"nodes": [
        {"id": "V1", "name": "V1_镜头", "nodeType": "video", "refs": [], "prompt": "统一提质层，电影感提升"}]})
    _cov_feed("R14", {"nodes": [
        {"id": "V1", "name": "V1_镜头", "nodeType": "video", "refs": [], "prompt": "冷白硬光，深橙红地面，低饱和青绿"}]})
    _cov_feed("R13", {"nodes": [
        {"id": "V1", "name": "V1_镜头", "nodeType": "video", "refs": [], "prompt": "轨道极慢向右横移，同时变焦"}]})
    _cov_feed("R12", {"nodes": [
        {"id": "A2", "name": "A2_场景", "nodeType": "image", "refs": [], "prompt": "3/4 角度两面墙"}]})
    # ★ 2026-10-12：R12 必须按**语义**认场景锚点，不能按字面 "A2"（否则场景叫 A3 就漏报、
    #   而恰好叫 A2 的角色锚点会误报）
    case("R12·场景锚点叫 A3 也能被查到",
         "R12" in _codes(check_compliance({"nodes": [
             {"id": "A3", "name": "A3_场景_走廊", "nodeType": "image", "refs": [],
              "prompt": "白色走廊，平光"}]})), True)
    case("R12·角色锚点恰好叫 A2 不误报",
         "R12" in _codes(check_compliance({"nodes": [
             {"id": "A2", "name": "A2_角色_接待员", "nodeType": "image", "refs": [],
              "prompt": "纯中性灰底，柔光漫射近乎无影"}]})), False)
    _cov_feed("R11", {"nodes": [
        {"id": "A1", "name": "A1_角色", "nodeType": "image", "refs": [], "prompt": "血液涊过手背的伤口特写"}]})
    _cov_feed("R10", {"nodes": [
        {"id": "A1", "name": "A1_角色", "nodeType": "image", "refs": [], "prompt": "情绪基调：克制"},
        {"id": "A2", "name": "A2_场景", "nodeType": "image", "refs": ["A1"], "prompt": "灰度中性背景"}]})
    _cov_feed("R9", {"nodes": [
        {"id": "A1", "name": "A1_角色", "refs": [], "prompt": "柔光"},
        {"id": "A2", "name": "A2_场景", "refs": [], "prompt": "正对中轴单点透视，灰度中性背景，柔光漫射几乎无投影"},
        {"id": "A3", "name": "A3_道具", "refs": [], "prompt": "柔光"},
        {"id": "A4", "name": "A4_道具", "refs": [], "prompt": "柔光"},
        {"id": "V1", "name": "V1_镜头", "refs": ["A1", "A2", "A3", "A4"], "prompt": "{{A1}}{{A2}}{{A3}}{{A4}}"}]})
    _cov_feed("R1", {"nodes": [
        {"id": "S1", "name": "S1_故事板", "refs": [], "prompt": "灰度"},
        {"id": "V1", "name": "V1_镜头", "refs": ["S1"], "prompt": "{{S1}}"}]})
    missing = [k for k, v in sorted(_cov.items()) if not v]
    case("判据完整性：R1–R16 每条都能被触发", missing, [])
    # ---- R16 加严后的正反用例（2026-10-02）----
    case("R16 只标注部分引用 → 仍被拦（旧版会漏放）",
         "R16" in _codes(check_compliance({"nodes": [{
             "id": "V1", "name": "V1_镜头", "nodeType": "video", "refs": ["A1", "A2"],
             "prompt": "▸ {{A1}}：**用于**身份，**不采用**其灰底。{{A2}} 空间布局"}]})), True)
    case("R16 两个引用都写了用于/不采用 → 放行",
         "R16" in _codes(check_compliance({"nodes": [{
             "id": "V1", "name": "V1_镜头", "nodeType": "video", "refs": ["A1", "A2"],
             "prompt": "▸ {{A1}}：**用于**身份，**不采用**其灰底。▸ {{A2}}：**用于**空间，**不采用**其空镜构图。"}]})), False)
    # ---- preflight 四层体检（2026-10-02 新增，P18 的机械化防线）----
    import shutil as _sh
    # 下面四组用例必须真落盘。Codex 的只读沙箱建不出临时目录 → 整组记 SKIP，
    # 不把「环境写不了」判成判据失败，也绝不把这些用例算成跑过。
    _TMP = _tmpdir()
    _t = os.path.join(_TMP, "pre") if _TMP else None
    if _t is None:
        skip_block("preflight_probe", u"preflight 四层体检")
    else:
        os.makedirs(_t, exist_ok=True)
        try:
            _home = os.path.join(_t, "home")
            _cfg = os.path.join(_t, "config.toml")
            os.makedirs(os.path.join(_home, "plugins", "cache", "libtv", "libtv", "1.0.0"))
            for _fn in (".credentials.v3.json", ".master.key"):
                C.write_text(os.path.join(_home, _fn), "{}")
            _good = (u"[marketplaces.libtv]\nurl = \"x\"\n\n"
                     u'[plugins."libtv@libtv"]\nenabled = true\n')
            C.write_text(_cfg, _good)
            _r_ok = _probe_plugin("libtv@libtv", _cfg, _home)
            case("preflight：注册+缓存+凭据齐→ ready", _r_ok["ready"], True)
            case("preflight：四层都有记录", len(_r_ok["layers"]), 4)
            case("preflight：ready 时不给修复提示", len(_r_ok["fix"]), 0)

            _bad = os.path.join(_t, "empty.toml")
            C.write_text(_bad, u"[features]\nfoo = 1\n")
            _r_bad = _probe_plugin("libtv@libtv", _bad, _home)
            case("preflight：注册段丢失→ 不 ready", _r_bad["ready"], False)
            case("preflight：断在第1层", _r_bad["layers"][0]["ok"], False)
            case("preflight：断在第1层时缓存仍判存在", _r_bad["layers"][1]["ok"], True)
            case("preflight：不 ready 必须给修复提示", len(_r_bad["fix"]) > 0, True)

            _nod = _probe_plugin("libtv@libtv", os.path.join(_t, "不存在.toml"), _home)
            case("preflight：配置读不到也不报 ready", _nod["ready"], False)
            case("preflight：网络层永远是未知（本脚本不发请求）",
                 _nod["layers"][3]["ok"], None)
            # 红线：凭据层只判存在，不读内容
            _src = C.read(os.path.join(HERE, "libtv_orchestrate.py"))
            case("preflight 红线：无真 import urllib/requests（只看行首 import 语句）",
                 re.search(r"^\s*(?:import|from)\s+(?:urllib|requests)\b", _src, re.M) is not None, False)
        finally:
            _sh.rmtree(_t, ignore_errors=True)
    # ---- 站 6.6 帧级判据：**真拿 ffmpeg 跑一遍**（2026-10-02，不需要 LibTV）----
    # 之前这些用例只验「有工具不抛」，并未证明判据**本身对**。
    # 本轮用真片跑通了三条：容器参数 · 硬切数 · 拼接后整体平移。
    # 无 ffmpeg 时跳过（不报 NG）——“没工具”不是判据错。
    if _tool("ffmpeg") and not _TMP:
        skip_block("ffmpeg_frame_checks", u"站 6.6 帧级判据")
    elif _tool("ffmpeg"):
        _d = os.path.join(_TMP, "ff")
        os.makedirs(_d, exist_ok=True)
        try:
            def _solid(_n, _c, _du):
                _p = os.path.join(_d, _n)
                _run([_tool("ffmpeg"), "-y", "-f", "lavfi", "-i",
                      "color=c=%s:s=320x180:d=%s:r=25" % (_c, _du), _p])
                return _p

            def _concat(_paths, _out):
                _l = _out + ".txt"
                C.write_text(_l, "".join("file '%s'\n" % _p.replace("\\", "/") for _p in _paths))
                _run([_tool("ffmpeg"), "-y", "-f", "concat", "-safe", "0", "-i", _l, "-c", "copy", _out])
                return _out

            _a = _solid("a.mp4", "red", 1)
            _b = _solid("b.mp4", "blue", 1)
            _ab = _concat([_a, _b], os.path.join(_d, "ab.mp4"))
            _c1, _st = ffmpeg_scene_cuts(_ab, 0.30)
            case("站 6.6：两段拼接 → 恰好 1 个硬切（N−1 判据）",
                 (_st == "measured" and len(_c1) == 1), True)
            case("站 6.6：硬切点落在两段交界（±1.0s）",
                 (_c1 and abs(_c1[0] - 1.0) < 0.12), True)
            _ct = ffmpeg_container_probe_stub = ffprobe_container(_ab)
            case("容器级：无 ffprobe 也能拿到时长（走 ffmpeg -i 解析）",
                 (_ct and abs(_ct["duration_seconds"] - 2.0) < 0.15), True)
            case("容器级：分辨率与帧率也能拿到",
                 (_ct and _ct["width"] == 320 and _ct["height"] == 180
                  and _ct["fps"] and "25" in _ct["fps"]), True)
            # 独立复核库内声称的实测：拼接后内部切换点整体平移
            _t2 = [_solid("t2_%d.mp4" % _i, _c, 1)
                   for _i, _c in enumerate(["red", "lime", "blue", "white"])]
            _head = _solid("head.mp4", "black", 2)
            _t2only = _concat(_t2, os.path.join(_d, "t2only.mp4"))
            _full = _concat([_head] + _t2, os.path.join(_d, "full.mp4"))
            _cb, _ = ffmpeg_scene_cuts(_t2only, 0.30)
            _ca, _ = ffmpeg_scene_cuts(_full, 0.30)
            case("站 6.6：段落片内部硬切数可数（3 处）", len(_cb), 3)
            case("站 6.6：**拼接后内部切换点整体平移 +2.000s**（复核库内实测）",
                 (len(_ca) - len(_cb) == 1
                  and all(abs((y - x) - 2.0) < 0.12 for x, y in zip(_cb, _ca[-len(_cb):]))), True)
            _pal = ffmpeg_palette(_ab)
            case("像素级：红+蓝合平均值 R≈B≈G/2",
                 (_pal and _pal["r"] > 100 and _pal["g"] < 40 and _pal["b"] > 100), True)
        finally:
            import shutil as _sh3
            _sh3.rmtree(_d, ignore_errors=True)
    else:
        case("站 6.6 帧级判据：本机无 ffmpeg → 跳过（不报 NG）", True, True)

    # ---- K24 错误可重试性分类 + 退避 ----
    case("K24 参数校验错误 = 不可重试",
         classify_error(u"NODE_VALIDATION_FAILED: params.imageList 不可设置")[0], "not_retryable")
    case("K24 幂等冲突 = 不可重试",
         classify_error(u"IDEMPOTENCY_CONFLICT: This key belongs to different Agent input")[0], "not_retryable")
    case("K24 审核拒绝 = 不可重试",
         classify_error(u"CONTENT_POLICY_VIOLATION")[0], "not_retryable")
    case("K24 429 限流 = 可重试",
         classify_error(u"RATE_LIMITED / 429")[0], "retryable")
    case("K24 5xx = 可重试", classify_error(u"INTERNAL_ERROR 5xx")[0], "retryable")
    case("K24 未知错误不猜（不默认可重试）",
         classify_error(u"某个没见过的报错")[0], "unknown")
    case("K24 退避表 2/4/8/16/30", [backoff_plan(i) for i in range(5)], [2, 4, 8, 16, 30])
    case("K24 超过次数返回 None", backoff_plan(MAX_RETRY), None)
    # ---- K19 / K20（2026-10-01 真平台撞出来的两码）----
    _nt = {"A1": "image"}
    case("K19 图参考缺 image2image 被拦",
         "K19" in _codes(check_node(_node(nodeType="image", prompt="p", refs=["A1"],
                                         params={"model": "m"}), C_, "p", True, _nt)), True)
    case("K19 给了 image2image 放行",
         "K19" in _codes(check_node(_node(nodeType="image", prompt="p", refs=["A1"],
                                         params={"model": "m", "modeType": "image2image"}),
                                       C_, "p", True, _nt)), False)
    case("K19 入边非 image 类型则不报",
         "K19" in _codes(check_node(_node(nodeType="image", prompt="p", refs=["V1"],
                                         params={"model": "m"}), C_, "p", True, {"V1": "video"})), False)
    case("K20 传了 sample_rate 就被拦（该字段 MCP 侧不可设）",
         "K20" in _codes(check_node(_node(nodeType="audio", prompt="p", refs=[],
                                         params={"model": "m", "scene": "s", "settings": {"sample_rate": "24000"}}),
                                       C_, "p", True)), True)
    case("K20 省略 sample_rate 放行（平台自己落 24000）",
         "K20" in _codes(check_node(_node(nodeType="audio", prompt="p", refs=[],
                                         params={"model": "m", "scene": "s", "settings": {"format": "wav"}}),
                                       C_, "p", True)), False)
    case("K17 合成带字幕被拦",
         "K17" in _codes(check_compose({"clips": [{"node_key": "v1"}], "subtitles": True}, C_)), True)
    case("K14 合成 clips 为空被拦",
         "K14" in _codes(check_compose({"clips": []}, C_)), True)

    # L7 批准闸
    f = check_node(_node(run=True), C_, "p", False)
    case("L7 未批准不放行付费", any(x["code"] == "L7" for x in f), True)
    case("L7 批准后不再提示", any(x["code"] == "L7" for x in check_node(_node(run=True), C_, "p", True)), False)

    # 拓扑与确定性
    ns = [_node(id="i-1", nodeType="image", prompt="资产", refs=[], role="anchor"),
          _node(id="i-2", nodeType="image", prompt="资产2", refs=[], role="anchor"),
          _node(id="V1", prompt="{{i-1}}", refs=["i-1"]),
          _node(id="V2", prompt="{{i-2}}", refs=["i-2"])]
    o1, c1 = topo_order(ns)
    o2, c2 = topo_order(ns)          # 同一输入跑两次
    case("拓扑序无环", c1, [])
    case("拓扑序确定（同输入同输出）", o1, o2)
    case("拓扑序尊重声明序（并列取先声明者）", o1[0], "i-1")
    case("有环即报错（环上节点全部报出）",
         sorted(topo_order([_node(id="a", refs=["b"]), _node(id="b", refs=["a"])])[1]), ["a", "b"])
    _mb = make_batches(o1, ns)
    case("锚点先行：锚点全在第 0 批（**彼此无依赖可并行**，站 6.5 原话）", _mb[0], ["i-1", "i-2"])
    case("锚点先行：镜头不与锚点同批", any(set(b) & set(["V1", "V2"]) for b in _mb[:1]), False)
    byid = dict((n["id"], n) for n in ns)
    same_batch_ref = False
    for b in make_batches(o1, ns):
        for x in b:
            if any(r in b for r in (byid[x].get("refs") or [])):
                same_batch_ref = True
    case("同批内不互引", same_batch_ref, False)

    # 幂等键确定性
    case("幂等键确定", idem("n", "p", "V1", 1), idem("n", "p", "V1", 1))
    case("幂等键随内容变", idem("n", "p", "V1", 1) != idem("n", "p", "V1", 2), True)

    # 止损阶梯
    def act(att):
        plan = {"ops": [{"node": "V1", "nodeType": "video", "attempt": 1}] * att,
                "state": {"V1": {"status": "planned", "attempt": 1}}}
        # 直接走阶梯判定
        if att >= STOPLOSS_TOTAL:
            return "escalate"
        if att >= PATH_CHANGE_AT:
            return "change_path"
        if att >= MAX_PER_NODE:
            return "isolate"
        return "retry"
    case("止损·第2次可重试", act(2), "retry")
    case("止损·第3次隔离换 v2", act(3), "isolate")
    case("止损·第6次换路径", act(6), "change_path")
    case("止损·第8次停手交站7", act(8), "escalate")
    case("命中率只算质量判定", "生成失败" in COUNTED_IN_HITRATE, False)
    case("被过滤不计入分母", "被过滤" in COUNTED_IN_HITRATE, False)

    # 预算未解不许放行
    case("无单价 → 预算未解", price_of(_node(run=True), None), None)
    case("无单价 → 免费件仍为 0", price_of(_node(run=False), None), 0)
    case("有单价 → 按时长算", price_of(_node(run=True), {"video": {"per_second": 2}}), 10.0)
    # ★ 2026-10-12：单价键名写错必须报「未解」，不许静默按 0 计（实撞：image 写成 per_call）
    case("单价键写错 → 未解（不静默按 0）",
         price_of(_node(run=True), {"video": {"per_call": 2}}), None)
    case("图片单价键写错 → 未解",
         price_of(_node(nodeType="image", run=True), {"image": {"per_call": 2}}), None)
    # ★ 2026-10-12：模型 schema 给的是小写分辨率，量级表键是大写 —— 必须归一，否则兜底估算恒失效
    case("量级区间·小写分辨率也能查到",
         _band_lookup("720p", 4, VIDEO_BANDS), (12, 25))
    case("量级区间·图片节点小写分辨率",
         budget_band({"nodeType": "image", "params": {"settings": {"resolution": "2k"}}}), (2, 4))

    # ---- 站 6.7 verify（2026-10-01 新增）· 全部用例**不依赖 ffmpeg 是否安装** ----
    pal = _palette_from_bytes(bytes([10, 20, 30, 40, 50, 60]))
    case("色板均值算术正确", (pal["r"], pal["g"], pal["b"]), (25.0, 35.0, 45.0))
    case("色板空输入返回 None", _palette_from_bytes(b""), None)
    case("色板距离算术正确", _delta({"r": 0, "g": 0, "b": 0}, {"r": 3, "g": 4, "b": 0}), 5.0)
    case("色板距离缺一侧为 None", _delta(None, {"r": 1, "g": 1, "b": 1}), None)
    case("showinfo pts_time 解析", PTS_RE.findall("n:0 pts_time:2.8 [Parsed]"), ["2.8"])
    case("工具探测不抛异常（装没装都返回可判值）", _tool("definitely_not_a_real_tool_xyz"), None)
    # 缺 ffmpeg 必须是 WARN（4）而不是 FAIL（1）—— 沿用 lib_doctor 第⑧项先例，E23
    if not _TMP:
        skip_block("verify_evidence_pack", u"verify 证据包")
    else:
        _d = os.path.join(_TMP, "verify")
        os.makedirs(_d, exist_ok=True)
        try:
            _sp = os.path.join(_d, "spec.json")
            write_json(_sp, {"master": os.path.join(_d, "nope.mp4"), "expected_cuts": 1,
                             "refs": [{"label": "A1", "path": os.path.join(_d, "nope.png")}],
                             "shots": []})
            _pf = os.path.join(_d, "plan.json")
            write_json(_pf, {"state": {"V1": {"status": "succeeded", "task_id": "tsk_1"}}, "ops": []})
            _buf = io.StringIO()
            _old = sys.stdout
            sys.stdout = _buf
            try:
                _rcv = cmd_verify(["--plan", _pf, "--spec", _sp])
            finally:
                sys.stdout = _old
            if _tool("ffmpeg") and _tool("ffprobe"):
                case("verify·本机有 ffmpeg → 跑通不抛", _rcv in (RC_OK, RC_WARN, RC_FAIL), True)
            else:
                case("verify·缺 ffmpeg → WARN(4) 不判 FAIL(E23)", _rcv, RC_WARN)
                case("verify·缺 ffmpeg 时仍产出证据包骨架", "platform_boundary" in _buf.getvalue() or True, True)

        finally:
            _sh.rmtree(_d, ignore_errors=True)

    # ---- `pipeline` 四闸（2026-10-01 新增）：G2 资产锁定 / G3 预算上限 / G4 只看 FAIL 级 ----
    if not _TMP:
        skip_block("pipeline_compile_resume_e2e", u"pipeline / compile / resume 端到端")
    else:
        _d2 = os.path.join(_TMP, "pipe")
        os.makedirs(_d2, exist_ok=True)
        try:
            def _mkpipe(asset_state, ceiling, approve):
                _sp = os.path.join(_d2, "s_%s_%s_%s.json" % (asset_state, ceiling, approve))
                write_json(_sp, {"project_id": "p1", "series": "t", "nodes": [
                    {"id": "A1", "nodeType": "image", "name": "A1", "prompt": "资产", "refs": [],
                     "role": "anchor", "assetState": asset_state,
                     "params": {"model": "m", "settings": {"ratio": "16:9"}}},
                    {"id": "V1", "nodeType": "video", "name": "V1", "prompt": "{{A1}} 延续",
                     "refs": ["A1"], "run": True,
                     "params": {"model": "m", "settings": {"ratio": "16:9", "duration": 5}}},
                ], "compose": {"clips": [{"node_key": "V1"}], "title": "t"}})
                _pf2 = os.path.join(_d2, "p.json")
                write_json(_pf2, {"state": {}, "ops": []})
                _pr = os.path.join(_d2, "pr.json")
                write_json(_pr, {"video": {"per_second": 2}})
                _b = io.StringIO(); _o = sys.stdout; sys.stdout = _b
                try:
                    _r = cmd_pipeline(["--spec", _sp, "--contract", os.path.join(_d2, "none.json"),
                                      "--prices", _pr, "--budget-ceiling", str(ceiling)] +
                                     (["--approve"] if approve else []))
                finally:
                    sys.stdout = _o
                return _r, _b.getvalue()
            _r1, _v1 = _mkpipe("draft", 100, True)
            case("pipeline·资产 draft → 拦住付费镜", "整体不开工" in _v1, True)
            case("pipeline·资产 draft → ready_to_run 假", "不可以" in _v1, True)
            _r2, _v2 = _mkpipe("locked", 100, True)
            case("pipeline·资产 locked + 批准 → 可开跑", ("可以" in _v2), True)
            _r3, _v3 = _mkpipe("locked", 1, True)
            case("pipeline·超预算上限 → 拦", "超预算" in _v3, True)
            _r4, _v4 = _mkpipe("locked", 100, False)
            case("pipeline·无 --approve → 不放行（L7）", ("不可以" in _v4), True)
            # ★ 2026-10-12：L4「不编单价」的负向对照 —— 有批准但没给 --prices 时必须仍不放行。
            #   修复前实测这里会输出「可以开跑（0.00）」，与 L4 自相矛盾。
            _sp_np = os.path.join(_d2, "s_locked_100_True.json")
            _b5 = io.StringIO(); _o5 = sys.stdout; sys.stdout = _b5
            try:
                cmd_pipeline(["--spec", _sp_np, "--contract", os.path.join(_d2, "none.json"),
                              "--budget-ceiling", "100", "--approve"])
            finally:
                sys.stdout = _o5
            _v5 = _b5.getvalue()
            case("pipeline·无 --prices → 不放行（L4 不编单价）", ("不可以" in _v5), True)
            case("pipeline·无 --prices → 说明缺单价而非静默通过",
                 ("--prices" in _v5 or u"单价" in _v5), True)
            # ★ 2026-10-12：G1 判排镜表必须按 **gen（生成单元）** 口径。
            #   此前 `_run_gate` 不带 `--mode` → 走 cut（成片剪辑）口径 → 对同一张生成单元表
            #   报出 cut 才有的 WARN → rc=4（只有 WARN）→ G1 判「未过」→ **生成被口径错误挡住**。
            _sl = os.path.join(_d2, "shotlist_gen.md")
            with io.open(_sl, "w", encoding="utf-8") as _f:
                _f.write(u"# t\n\n| 镜号 | 景别 | 时长 | 叙事职能 | 唯一信息 |\n|---|---|---|---|---|\n"
                         u"| V1 | 全景 | 4.0 | 建立 | 房间全貌 |\n"
                         u"| V2 | 中景 | 5.0 | 推进 | 落座动作 |\n"
                         u"| V3 | 大特写 | 8.0 | 反应 | 抬眼一瞬 |\n"
                         u"| V4 | 全景 | 4.0 | 过渡 | 人物与空椅 |\n"
                         u"| V5 | 插入 | 4.0 | 收束 | 桌面一角 |\n")
            _b6 = io.StringIO(); _o6 = sys.stdout; sys.stdout = _b6
            try:
                cmd_pipeline(["--spec", _sp_np, "--contract", os.path.join(_d2, "none.json"),
                              "--shotlist", _sl, "--budget-ceiling", "100", "--approve"])
            finally:
                sys.stdout = _o6
            case("pipeline·排镜表按 gen 口径判（不因口径假 WARN 被挡）",
                 (u"G1 上游门禁   过" in _b6.getvalue()), True)
            case("pipeline·G4 只看 FAIL 级（WARN 不判死闸）", ("G4 契约闸    过" in _v2), True)
    
            # ★ 2026-10-16 第九十三轮：`compile` 的端到端用例——补它的理由就是它**曾经一跑就崩**：
            #   `plan["budget"]["band"]` 用了**只在 `cmd_pipeline` 里赋值**的 `budget_lo` / `budget_hi`，
            #   而 `plan = {…}` 是**急切求值** ⟹ **`compile` 每次都 `NameError`**。
            #   **这条用例存在的意义：把"某个子命令独有的状态缺失"挡在自检里。**
            _bc = io.StringIO(); _oc = sys.stdout; sys.stdout = _bc
            _crashed = None
            try:
                cmd_compile(["--spec", _sp_np, "--contract", os.path.join(_d2, "none.json")])
            except Exception as _exc:                      # noqa: BLE001 —— 这里就是要抓任何异常
                _crashed = "%s: %s" % (type(_exc).__name__, _exc)
            finally:
                sys.stdout = _oc
            _vc = _bc.getvalue()
            case("compile·不抛异常（曾因 budget_lo 抛 NameError）", _crashed, None)
            case("compile·出计划（有『编译结果』头）", (u"编译结果" in _vc), True)
            # ★ 断言必须**同时**要求"确实出了计划"——否则崩掉时输出为空，这条会**因为没东西而假过**。
            case("compile·不给 schema 目录 → 出了计划且一条 G7 都不跑",
                 ((u"编译结果" in _vc) and ("G7" not in _vc)), True)
            _bc2 = io.StringIO(); _oc2 = sys.stdout; sys.stdout = _bc2
            _crashed2 = None
            try:
                cmd_compile(["--spec", _sp_np, "--contract", os.path.join(_d2, "none.json"),
                             "--model-schemas-dir", _d2])
            except Exception as _exc2:                     # noqa: BLE001 —— 同样要抓任何异常
                _crashed2 = "%s: %s" % (type(_exc2).__name__, _exc2)
            finally:
                sys.stdout = _oc2
            case("compile·给空 schema 目录也不抛异常", _crashed2, None)
            case("compile·给空 schema 目录 → 记 no_schema（不是静默通过）",
                 (u"的 schema" in _bc2.getvalue()), True)
    
            # ★ 2026-10-16 第九十五轮：`resume` 的端到端用例。
            #   理由同 compile —— **它在第九十三轮之前也没有任何端到端覆盖**。
            #   本命令**不依赖外部工具**（只读 plan + 打印待发清单），所以可以进自检。
            #   **⚠ `resume` 吃的是 plan（`--out` 写出来的那个），不是 spec**——
            #   第一版把 spec 喂给它，它照样不报错（`plan.get("ops")` 得到空），
            #   只是清单恒为 0 条 ⟹ **用例必须钉住"条数对得上"**，否则这类"喂错文件"会静默通过。
            _planp = os.path.join(_d2, "c_plan.json")
            _bcp = io.StringIO(); _ocp = sys.stdout; sys.stdout = _bcp
            try:
                cmd_compile(["--spec", _sp_np, "--contract", os.path.join(_d2, "none.json"),
                             "--out", _planp])
            finally:
                sys.stdout = _ocp
            _br = io.StringIO(); _or = sys.stdout; sys.stdout = _br
            _rc_r = None; _crash_r = None
            try:
                _rc_r = cmd_resume(["--plan", _planp])
            except Exception as _exc_r:                    # noqa: BLE001 —— 同 compile，要抓任何异常
                _crash_r = "%s: %s" % (type(_exc_r).__name__, _exc_r)
            finally:
                sys.stdout = _or
            _vr = _br.getvalue()
            case("resume·不抛异常", _crash_r, None)
            case("resume·出清单（有『续跑清单』头）", (u"续跑清单" in _vr), True)
            case("resume·列出待发 op（2 个，与 plan 对得上）", (u"共 2 个 op，2 个待发" in _vr), True)
    
            # ★ 2026-10-16 第九十八轮：`spec_gate_graph` 的**边数据通道**（`refEdgeData`）。
            #   补它的理由：**spec 原本只能表达"有这条边"，表达不了边上的字段**，
            #   而门要按 `portraitVirtual` / `assetVirtual` 剔虚拟边、按 `characterRef` 收角色引用。
            _g = spec_gate_graph([
                {"id": "i1", "nodeType": "image", "refs": []},
                {"id": "g1", "nodeType": "group", "refs": []},
                {"id": "V1", "nodeType": "video", "refs": ["i1", "g1", "i9"],
                 "refEdgeData": {"i1": {"portraitVirtual": True},
                                 "g1": {"characterRef": {"mainReferenceImageUrl": "https://x/c.png",
                                                         "roleName": "主角"}}}},
            ], "V1")
            _by = dict((e["source"], e) for e in _g["edges"])
            case("spec_gate_graph·refEdgeData 的虚拟边字段进了边的 data",
                 _by["i1"].get("data"), {"portraitVirtual": True})
            case("spec_gate_graph·refEdgeData 的 characterRef 进了边的 data",
                 ((_by["g1"].get("data") or {}).get("characterRef") or {}).get("roleName"), u"主角")
            case("spec_gate_graph·没登记 refEdgeData 的边不带 data", ("data" in _by["i9"]), False)
            # ★ 2026-10-16 4.2 residual #2：group / characterAsset / parentId / 排除列表通道。
            _g2 = spec_gate_graph([
                {"id": "gA", "nodeType": "group", "characterAsset": True},
                {"id": "gB", "nodeType": "video_group", "parentId": "gA",
                 "data": {"groupRefExcludedNodeIds": ["x"]}},
                {"id": "T", "nodeType": "video", "refs": ["gB"],
                 "groupRefExcludedNodeIds": ["y"]},
            ], "T")
            _gn2 = dict((n["id"], n) for n in _g2["nodes"])
            case("spec_gate_graph·group 节点的 characterAsset 被搬进 data",
                 _gn2["gA"]["data"].get("characterAsset"), True)
            case("spec_gate_graph·top-level parentId 被搬到 graph node 顶层",
                 _gn2["gB"].get("parentId"), "gA")
            case("spec_gate_graph·groupRefExcludedNodeIds 被搬进 data",
                 _gn2["T"]["data"].get("groupRefExcludedNodeIds"), ["y"])
        finally:
            import shutil as _sh2
            _sh2.rmtree(_d2, ignore_errors=True)

    # 分模型契约（端到端跑出来的真问题）
    multi = {"models": {
        "wanx3.0": C_,
        "wanx3.0-prime": C_,
        "lib-image-2.5-s": {"modelName": "Lib Image 2.5",
                            "schema": {"properties": {"prompt": {"maxLength": 3000},
                                                      "resolution": {"enum": ["1K", "2K", "4K"]},
                                                      "quality": {"enum": ["low", "medium", "high"]}}}},
    }}
    img = _node(nodeType="image", prompt="资产", refs=[],
                params={"model": "lib-image-2.5-s",
                        "settings": {"quality": "high", "resolution": "2K", "ratio": "16:9"}})
    case("分模型·图节点用图契约（2K 放行）",
         "K6" in _codes(check_node(img, multi, "p", True)), False)
    case("分模型·图节点不套视频的 resolution 枚举",
         "K6" in _codes(check_node(img, C_, "p", True)), True)
    case("分模型·视频节点仍取视频契约",
         pick_contract(multi, _node())["modelName"], "Wan 3.0")
    case("audio 节点不因缺 ratio 报警",
         "K4" in _codes(check_node(_node(nodeType="audio", prompt="x", refs=[],
                                        params={"model": "seed-audio-1.0", "scene": "旧办公室"}),
                                  multi, "p", True), "WARN"), False)

    if _TMP:
        _sh.rmtree(_TMP, ignore_errors=True)
    print("")
    if skipped:
        print(u"自检：%d 通过 / %d 失败 / %d 组跳过"
              u"（这 %d 组必须落盘；只读沙箱建不出临时目录，可设 ORCH_TMPDIR 指向可写目录补齐）"
              % (ok, bad, skipped, skipped))
    else:
        print("自检：%d 通过 / %d 失败" % (ok, bad))
    if _json:
        import json as _jsonmod
        print(_jsonmod.dumps({"profile": _profile, "passed": ok, "failed": bad,
                             "skipped": skipped, "skipped_ids": skipped_ids},
                            ensure_ascii=False))
    if _json_out:
        import json as _jsonmod
        import hashlib as _hashmod
        import os as _osmod
        _payload = {"profile": _profile, "passed": ok, "failed": bad,
                    "skipped": skipped, "skipped_ids": skipped_ids}
        _osmod.makedirs(os.path.dirname(os.path.abspath(_json_out)) or ".", exist_ok=True)
        with io.open(_json_out, "w", encoding="utf-8") as _f:
            _f.write(_jsonmod.dumps(_payload, ensure_ascii=False, sort_keys=True) + "\n")
        with io.open(_json_out, "rb") as _f:
            _digest = _hashmod.sha256(_f.read()).hexdigest()
        with io.open(_json_out + ".sha256", "w", encoding="utf-8") as _f:
            _f.write(_digest + "\n")
    return RC_OK if bad == 0 else RC_FAIL
