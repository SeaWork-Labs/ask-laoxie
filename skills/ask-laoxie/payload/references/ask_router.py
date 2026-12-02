#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ask_router.py · 问问老谢 · 症状→科室路由脚本

把 SKILL.md「路由图」章的速查表变成可执行、可测试的路由：
  python3 ask_router.py "直播没人买"        # 单症路由 → 科室 + 转交话术
  python3 ask_router.py "想做知识付费"      # 复合症状 → 组合方（含顺序）
  python3 ask_router.py --list              # 科室总览（十四款）
  python3 ask_router.py --demo              # 全流程演示（路由 + 自检）

路由规则与 SKILL.md「路由图」章同源：改速查表时同步改本文件的 ROUTES/COMBOS。
"""
import sys
import re

# ───────────────────────── 技能总表（与 SKILL.md 路由图同源） ─────────────────────────
SKILLS = {
    "商业IP增长引擎":   "从 0 搭商业 IP 的内容增长体系（定位/选题/人设/变现路径）",
    "对标爆款拆解跟拍": "拆解对标账号与爆款内容（抄什么、怎么抄、避什么坑）",
    "OPC商业模式设计器": "一人公司的赚钱系统设计（商业模式/产品阶梯/定价）",
    "知识IP造课引擎":   "把专长产品化成能卖的课（选题验证/大纲/逐节稿）",
    "种草笔记":         "图文笔记全链路（标题/正文/封面/发布）",
    "公众号一键生成":   "公众号长文全链路（选题/标题/结构/排版）",
    "视频号爆款文案":   "视频号内容与出片（脚本/封面/转化链路）",
    "PPT一键生成":      "各种场景的演示文稿（汇报/课件/路演/招商）",
    "AI绘画提示词大师": "给生图工具写精准提示词（封面/配图/插画/海报）",
    "销售话术一键生成": "一对一成交话术（破冰/挖需/报价/追单）",
    "直播话术一键生成": "整场直播脚本（排品/讲品/逼单/控场）",
    "账号体检诊断师":   "账号全科体检（限流风险/人设一致性/转化力）",
    "提示词大师":       "教人把需求说清楚（提示词诊断/优化/结构化提问）",
    "知识付费IP全案":   "从0搭知识付费生意（定位/产品阶梯/获客内容/成交变现全链路）",
    "才赋书院货架":     "书能包 100 本选书导览（按困扰开方/按书名直查，底档在 shujia.md）",
}

# ───────────────────────── 症状关键词 → 科室（与 SKILL.md 二、速查表 同源） ─────────────────────────
# 每条：(关键词列表, 科室, 触发词, 层)
ROUTES = [
    (["赛道", "做什么方向", "定位", "起号", "人设"],            "商业IP增长引擎",   "起号定位",  "战略层"),
    (["变现", "变不了现", "有粉没收入", "有粉丝没"],            "商业IP增长引擎",   "变现路径",  "战略层"),
    (["副业公司化", "一人公司", "商业模式"],                    "OPC商业模式设计器", "商业模式设计", "战略层"),
    (["定价", "怎么收费", "报多少钱"],                          "OPC商业模式设计器", "定价设计",  "战略层"),
    (["做课", "造课", "课程大纲", "把知识做成课", "做成课", "变成一门课"],              "知识IP造课引擎",   "造课",      "战略层"),
    (["知识付费怎么做", "知识变现", "知识生意", "知识付费全案", "想做知识付费"],  "知识付费IP全案", "知识付费全案", "战略层"),
    (["课卖不动", "课没人买"],                                 "OPC商业模式设计器", "产品阶梯",  "战略层"),
    (["什么内容能火", "爆款", "对标", "抄"],                    "对标爆款拆解跟拍",  "爆款拆解",  "生产层"),
    (["种草笔记", "图文笔记", "写笔记"],                        "种草笔记",         "种草笔记",   "生产层"),
    (["公众号", "长文"],                                       "公众号一键生成",   "公众号文章", "生产层"),
    (["视频号"],                                               "视频号爆款文案",   "视频号脚本", "生产层"),
    (["ppt", "课件", "演示", "汇报"],                          "PPT一键生成",      "做个PPT",   "生产层"),
    (["封面", "配图", "海报", "插画", "生图", "绘画"],          "AI绘画提示词大师",  "AI绘画",    "生产层"),
    (["私聊客户", "跟单", "成交话术", "破冰"],                  "销售话术一键生成",  "销售话术",  "转化层"),
    (["不敢报价", "报价", "报价丢单"],                          "销售话术一键生成",  "报价话术",  "转化层"),
    (["考虑考虑", "犹豫", "异议", "砍价"],                      "销售话术一键生成",  "异议处理",  "转化层"),
    (["直播", "开播", "直播间"],                                "直播话术一键生成",  "直播脚本",  "转化层"),
    (["限流", "数据不对劲", "数据下滑", "掉粉", "心里不踏实"],   "账号体检诊断师",   "账号体检",  "保障层"),
    (["发布前", "发之前"],                                     "账号体检诊断师",   "发布前体检", "保障层"),
    (["ai跑偏", "提示词", "ai不听话", "总跑偏", "提需求"],      "提示词大师",       "提示词诊断", "教练层"),
    (["读什么书", "书单", "选书", "书能包", "才赋书院", "推荐书", "看什么书", "该看"],  "才赋书院货架", "选书", "货架层"),
    (["内耗看什么书", "搞钱看什么书", "读书迷茫", "想读书", "看书提升", "读哪本"],      "才赋书院货架", "困扰开方", "货架层"),
]

# ───────────────────────── 组合路由（与 SKILL.md 三、组合路由 同源） ─────────────────────────
COMBOS = [
    (["啥都没有", "从零开始", "想做ip但"],       ("商业IP增长引擎", "种草笔记", "账号体检诊断师"),
     "先定位，再开产，再排雷"),
    (["有粉了", "有粉丝变不了现", "粉变不了现"], ("OPC商业模式设计器", "销售话术一键生成"),
     "先设计收钱结构，再造话术"),
    (["直播带货", "带货直播"],                  ("直播话术一键生成", "AI绘画提示词大师", "视频号爆款文案"),
     "先脚本，再贴片，再引流"),
    (["知识付费", "想做知识付费"],               ("知识付费IP全案", "知识IP造课引擎", "种草笔记"),
     "先全案定盘子，再造课出产品，再引流——全案管一门生意，造课只管产品环"),
    (["总违规", "老违规", "天天违规"],           ("账号体检诊断师", "对标爆款拆解跟拍"),
     "先体检排雷，再对着爆款校准"),
    (["用不好", "ai用不好"],                    ("提示词大师",),
     "先会提问，再干具体活（之后按具体症状挂对应专科）"),
]

HANDOFF = ("这事「{skill}」比你问我快——它是专门干这个的。\n"
           "  你跟它说：「{trigger}」+ 你的情况。\n"
           "  出来的东西直接能用，哪里看不懂截图回来问我。")


# ───────────────────────── 五门门诊（学员视角，与 references/menzhen.md 同源） ─────────────────────────
# 路由是「告诉学员找谁」，门诊是「替学员跑完」。学员永远只看到一个门。
DOORS = {
    "选题门": {
        "say": "不知道拍啥、想不出题、发了几条就断了",
        "keys": ["不知道拍什么", "不知道拍啥", "没选题", "想不出题", "不知道发什么", "选题荒", "拍什么"],
        "load": ["ride-hot", "xuanti-factory"],
        "alt": ["shubang-xuanshu", "gaozanerchuang"],
        "deliver": ["7 天选题表", "日期", "选题", "前 3 秒钩子", "为什么现在能火", "拍法一句"],
        "block": "",
    },
    "制作门": {
        "say": "拍了不好看、不会剪、讲得啰嗦、开头留不住",
        "keys": ["不会剪", "剪不好", "拍不好", "拍得难看", "讲不清", "啰嗦", "开头留不住", "不会拍", "怎么拍"],
        "load": ["duanshipin-zenmepai", "hook-lab", "caiku"],
        "alt": ["wechat-channels-pro"],
        "deliver": ["可拍包", "口播稿（带停顿）", "分镜表", "标题 3 个", "封面文案", "剪辑取舍 5 条"],
        "block": "",
    },
    "流量门": {
        "say": "发了没人看、播放卡住、限流、掉粉",
        "keys": ["没流量", "没人看", "播放低", "播放卡", "限流", "掉粉", "没播放", "数据下滑", "不推"],
        "load": ["content-health-checker", "account-checkup"],
        "alt": ["account-teardown-doctor"],
        "deliver": ["诊断单", "六科分数", "最致命 3 条", "原句 → 改后句", "一条重拍建议"],
        "block": "播放不到 1000，先别练转化话术——那是给有量的人用的。",
    },
    "获客门": {
        "say": "有播放但没人加、主页没人点、私域进不来",
        "keys": ["没人加", "不加微信", "没人私信", "主页没人", "引流", "获客", "加不到人", "私域没人"],
        "load": ["jingzhun-huoke", "quanyu-huoke", "moments-trust"],
        "alt": [],
        "deliver": ["引流路径", "内容里留人的那一句", "主页三件套", "私域第一句", "承接动作"],
        "block": "粉丝不到 500，先让人看见你——承接是有了人之后的事。",
    },
    "转化门": {
        "say": "有人问但不买、不敢报价、总被考虑考虑",
        "keys": ["不成交", "不买", "不敢报价", "考虑考虑", "太贵", "转化低", "问了不买", "成交不了"],
        "load": ["knowledge-ip-builder", "caishang-content-studio"],
        "alt": ["moments-trust"],
        "deliver": ["成交件", "三档报价", "三句异议回应", "七天跟进节奏", "成交后第一句"],
        "block": "从没人问过价，先让人开口问——报价单才有意义。",
    },
}

DOOR_ORDER = ["选题门", "制作门", "流量门", "获客门", "转化门"]


def locate(posts=None, plays=None, dm=None):
    """三问定位。返回 (门名, 理由)。判定顺序见 menzhen.md 第一节。"""
    n = posts or 0
    if posts is not None and n <= 10:
        return "选题门", "发过 %d 条，还没到谈流量的阶段，先解决「有没有东西发」" % n
    if dm == "经常":
        return "转化门", "已经有人经常问价，先接住需求——播放数据放一边"
    if dm == "偶尔" and plays is not None and plays >= 500:
        return "获客门", "有量、也零星有人问，卡在承接这一步"
    if plays is not None and plays < 500:
        return "流量门", "最近一条播放 %d，先解决「为什么没人看」" % plays
    if plays is not None and plays >= 500 and dm == "没有":
        return "获客门", "有播放但没人加，内容没给下一步动作"
    return None, "信息不够，至少给我一个数：最近一条播放多少"


def menzhen(query="", posts=None, plays=None, dm=None):
    q = _normalize(query)
    door, why = None, ""
    if q:
        best = []
        for name in DOOR_ORDER:
            hits = [k for k in DOORS[name]["keys"] if _normalize(k) in q]
            if hits:
                best.append((len(hits), name, hits))
        if best:
            best.sort(reverse=True)
            door = best[0][1]
            why = "命中症状：%s" % "、".join(best[0][2])
    if not door and (posts is not None or plays is not None or dm):
        door, why = locate(posts, plays, dm)

    print(SEP)
    print("门诊分诊：%s" % (query or "（按三问定位）"))
    print(SEP)
    if not door:
        print("  " + why)
        print("  三问：发过几条 / 最近一条播放多少 / 有人主动加你吗")
        print("  用法：python3 ask_router.py --menzhen 症状 --posts 20 --plays 300 --dm 没有")
        return 1
    d = DOORS[door]
    print("  → %s（%s）" % (door, why))
    print()
    print("【老谢开场】")
    print("  别急，先问三个数，十秒钟——发过几条、最近一条播放多少、有人主动加你吗？")
    print()
    print("【代跑清单】老谢自己加载，不转交：")
    for sk in d["load"]:
        print("  · %s" % sk)
    if d["alt"]:
        print("  （备选：%s）" % "、".join(d["alt"]))
    print()
    print("【交付物】%s" % d["deliver"][0])
    for f in d["deliver"][1:]:
        print("  - %s" % f)
    if d["block"]:
        print()
        print("【跳级拦截】%s" % d["block"])
    print()
    print("【落单】python3 scripts/menzhen_card.py --json 门诊单.json -o 门诊单.png")
    return 0


def door_detail(name=""):
    if name and name not in DOORS:
        name = name if name.endswith("门") else name + "门"
    print(SEP)
    print("五门总览（学员只看到门，看不到科室）")
    print(SEP)
    for n in DOOR_ORDER:
        d = DOORS[n]
        mark = "▶" if n == name else " "
        print("%s %s —— 学员说：%s" % (mark, n, d["say"]))
        print("     调：%s" % " + ".join(d["load"]))
        print("     给：%s" % d["deliver"][0])
        if d["block"]:
            print("     拦：%s" % d["block"])
        print()
    return 0


SEP = "═" * 52


def _normalize(text):
    return re.sub(r"\s+", "", str(text)).lower()


def route(query):
    """路由一个症状。返回 (正文, 退出码)。命中组合方优先于单科。"""
    q = _normalize(query)
    if not q:
        print("没给症状。", "用法：python3 ask_router.py \"直播没人买\"")
        return 2
    for keys, combo, order_note in COMBOS:
        if any(k in q for k in keys):
            print(SEP)
            print("复合症状：%s" % query)
            print(SEP)
            print("这是复合症状，开组合方（按顺序来，一次只跑一味主药）：")
            for i, sk in enumerate(combo, 1):
                print("  %d. %s —— %s" % (i, sk, SKILLS[sk]))
            print("开方原则：%s" % order_note)
            print("一次只开一味主药 + 一句嘱咐——一次推五款 = 一款都用不起来。")
            return 0
    scored = []
    for item in ROUTES:
        keys, skill, trigger, layer = item
        hits = [k for k in keys if k in q]
        if hits:
            scored.append((len(hits), skill, trigger, layer, hits))
    if not scored:
        print(SEP)
        print("没匹配到专科——两种可能：")
        print("  1. 这是常识/方法/情绪题，不用转科，老谢直接答（见 SKILL.md 三、三分钟问诊）；")
        print("  2. 症状描述太短，换个更具体的说法再试。")
        print("全部科室看：python3 ask_router.py --list")
        return 1
    scored.sort(reverse=True)
    n_hits, skill, trigger, layer, hits = scored[0]
    print(SEP)
    print("路由结果：%s" % query)
    print(SEP)
    print("  层：%s ｜ 科室：%s" % (layer, skill))
    print("  命中症状：%s" % "、".join(hits))
    if len(scored) > 1:
        alt = scored[1]
        print("  备选：%s（若主科方案不对症再试）" % alt[1])
    print()
    print("【转交话术】")
    print("  " + HANDOFF.format(skill=skill, trigger=trigger).replace("\n", "\n  "))
    return 0


def list_skills():
    print(SEP)
    print("科室总览（什么症状挂什么科）")
    print(SEP)
    layers = {"战略层": "方向问题", "生产层": "内容问题", "转化层": "收钱问题",
              "保障层": "排雷", "教练层": "提问能力"}
    for i, (sk, desc) in enumerate(SKILLS.items(), 1):
        print("  %02d | %s" % (i, sk))
        print("     %s" % desc)
    print()
    print("路由：python3 ask_router.py \"你的症状\"  ｜ 组合方自动识别")


def demo():
    print(SEP)
    print("路由演示（三例）")
    print(SEP)
    for q in ["直播没人买", "想做知识付费", "不知道怎么定价"]:
        route(q)
        print()
    print(SEP)
    print("自检：路由数据与 SKILL.md 同源")
    print(SEP)
    n_skills = len(SKILLS)
    n_routes = sum(1 for r in ROUTES if r[1])
    n_combos = len(COMBOS)
    ok = n_skills == 15
    print("  技能 %d 款（应 15）：%s" % (n_skills, "✓" if ok else "✗ 与总览表不一致，同步 SKILL.md"))
    print("  单症路由 %d 条 ｜ 组合方 %d 张 ｜ 门诊 %d 门" % (n_routes, n_combos, len(DOORS)))
    return 0 if ok else 1


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--list":
        list_skills()
        return 0
    if argv[0] == "--demo":
        return demo()
    if argv[0] == "--doors":
        return door_detail()
    if argv[0] == "--door":
        return door_detail(argv[1] if len(argv) > 1 else "")
    if argv[0] == "--menzhen":
        rest = argv[1:]
        kw, posts, plays, dm = [], None, None, None
        i = 0
        while i < len(rest):
            if rest[i] == "--posts" and i + 1 < len(rest):
                posts = int(rest[i + 1]); i += 2
            elif rest[i] == "--plays" and i + 1 < len(rest):
                plays = int(rest[i + 1]); i += 2
            elif rest[i] == "--dm" and i + 1 < len(rest):
                dm = rest[i + 1]; i += 2
            else:
                kw.append(rest[i]); i += 1
        return menzhen(" ".join(kw), posts, plays, dm)
    return route(" ".join(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
