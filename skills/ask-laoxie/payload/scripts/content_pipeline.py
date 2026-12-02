#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""content_pipeline.py · 问问老谢 3.6.1 · 内容+转化流水线编排器

粉丝要的是「成品」不是「工具」，更要的是「收到钱」不只是「做出来」。
本模块把高频需求编成标准流水线：
  内容线（选题→文案→视觉→成品） → 转化线（获客→成交→复购），每一环只调用老板自己的同门。

硬约束：所有 pipeline / part 节点必须来自 references/roster.json（只扫两个账号），
        物理上不可能推荐到外部技能。若某节点同门不存在，标记「待补」而非外引。

3.6.1 新增：
  1) 3 条转化线（引流获客 / 私域成交 / 客户经营），可单独用，也可自动接在内容线尾部；
  2) 小号零件库 PARTS——工序零件按工序编目，粉丝点名某工序直接派；
  3) 智能派线——一句话自动命中「流水线 + 相关零件」，含转化意图时自动接转化线。

用法:
    python3 scripts/content_pipeline.py "做个短视频"
    python3 scripts/content_pipeline.py "内容发出去怎么获客"
    python3 scripts/content_pipeline.py "去水印"
    python3 scripts/content_pipeline.py --list         # 列出所有流水线
    python3 scripts/content_pipeline.py --parts        # 列出零件库
    python3 scripts/content_pipeline.py --check        # 校验所有节点是否都是同门
"""
import argparse, json, os, sys

REF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "roster.json")

# ============ 流水线：每条 = 触发词 + 有序工序，每道工序 = (动作, 同门slug, 交付物) ============
# stage: content=内容生产 / convert=转化收钱。所有 slug 必须能在 roster.json 找到（--check 校验）
PIPELINES = [
    # ---------- 内容生产（8 条，3.6.0 已验证，原样保留） ----------
    {
        "name": "短视频一条龙", "stage": "content",
        "keys": ["短视频", "拍视频", "做视频", "视频怎么拍", "短视频怎么拍", "拍什么视频"],
        "steps": [
            ("选题", "xuanti-gongchang", "7天选题表"),
            ("钩子", "hook-lab", "前3秒钩子3个"),
            ("文案", "douyin-engine", "口播稿"),
            ("出镜", "chujing-baodian", "出镜提词卡"),
            ("封面", "fengmian-dianji-lv", "封面文案"),
            ("剪辑", "miaochupian", "成片"),
        ],
        "note": "从没素材到能发，六道工序全用自家兵。",
    },
    {
        "name": "PPT/演示一条龙", "stage": "content",
        "keys": ["ppt", "PPT", "演示", "课件", "汇报", "路演", "做个ppt"],
        "steps": [
            ("定位", "pptx-engine", "PPT大纲"),
            ("文案", "wenan-gaoshou", "每页文案"),
            ("视觉", "paiban-dashi", "排版规范"),
            ("成品", "ppt-pro", "PPT成品"),
        ],
        "note": "先定结构再填文案，最后排版出片。",
    },
    {
        "name": "公众号/长文一条龙", "stage": "content",
        "keys": ["公众号", "长文", "写文章", "图文", "种草笔记"],
        "steps": [
            ("选题", "ride-hot", "热点选题"),
            ("结构", "wechat-oa-engine", "文章框架"),
            ("文案", "zouxin-wenan", "正文成稿"),
            ("封面", "image-prompt-master", "封面图提示词"),
            ("分发", "wechat-xiaolvshu", "多平台改写"),
        ],
        "note": "一篇长文拆成多平台素材，一鱼多吃。",
    },
    {
        "name": "直播带货一条龙", "stage": "content",
        "keys": ["直播", "开播", "带货", "直播间"],
        "steps": [
            ("定位", "live-script-engine", "整场脚本"),
            ("讲品", "sales-script-engine", "讲品话术"),
            ("贴片", "gongfu-haibao", "直播贴片"),
            ("引流", "wechat-channels-pro", "预热短视频"),
        ],
        "note": "从脚本到贴片到预热，开播前全套备齐。",
    },
    {
        "name": "造课/知识付费一条龙", "stage": "content",
        "keys": ["造课", "做课", "课程", "知识付费"],
        "steps": [
            ("定位", "knowledge-ip-builder", "知识付费全案"),
            ("大纲", "course-builder", "课程大纲"),
            ("逐节稿", "weike-studio", "逐节口播稿"),
            ("课件", "pptx-engine", "课程PPT"),
            ("海报", "gongfu-haibao", "发售海报文案"),
        ],
        "note": "从专长到能卖的课，全链路。",
    },
    {
        "name": "IP起盘一条龙", "stage": "content",
        "keys": ["起号", "做IP", "个人IP", "定位", "人设"],
        "steps": [
            ("定位", "pickme-ip", "定位卡"),
            ("选题", "xuanti-gongchang", "首批选题"),
            ("内容", "duanshipin-zenmepai", "可拍包"),
            ("体检", "content-health-checker", "账号诊断"),
            ("获客", "jingzhun-huoke", "引流路径"),
        ],
        "note": "从零立人设到第一波线索。",
    },
    {
        "name": "小红书一条龙", "stage": "content",
        "keys": ["小红书", "红薯", "种草", "笔记"],
        "steps": [
            ("选题", "ride-hot", "热点选题"),
            ("笔记", "zhongcao-note", "爆款种草笔记"),
            ("封面", "image-prompt-master", "封面图"),
            ("文案", "zouxin-wenan", "走心正文"),
            ("卡位", "note-search-huoke", "搜索关键词卡位"),
            ("分发", "content-recycle", "多平台改写"),
        ],
        "note": "从选题到搜索卡位，一篇笔记吃透红薯流量。",
    },
    {
        "name": "小绿书一条龙", "stage": "content",
        "keys": ["小绿书", "绿书", "贴图号", "图片消息", "微信图文"],
        "steps": [
            ("选题", "xuanti-biaoti-fengmian", "选题+标题+封面"),
            ("素材", "neirong-sucaiku", "有趣素材"),
            ("生成", "wechat-xiaolvshu", "图片消息成稿"),
            ("排版", "paiban-dashi", "版式规范"),
            ("分发", "content-recycle", "多平台改写"),
        ],
        "note": "公众号图片消息全流程，从小选题到能发的一屏图。",
    },
    # ---------- 转化收钱（3 条，3.6.1 新增） ----------
    {
        "name": "引流获客一条龙", "stage": "convert",
        "keys": ["获客", "引流", "涨粉", "找客户", "要线索", "搞流量", "怎么找客户"],
        "steps": [
            ("诊断", "content-health-checker", "账号体检报告"),
            ("拆解", "account-teardown-doctor", "爆款参照表"),
            ("分发", "content-recycle", "多平台矩阵"),
            ("精准", "jingzhun-huoke", "痛点选题库"),
            ("全域", "quanyu-huoke", "引流路径图"),
        ],
        "note": "内容发出去之后，把人引过来——从诊断到全域引流。",
    },
    {
        "name": "私域成交一条龙", "stage": "convert",
        "keys": ["私域", "成交", "转化", "销售", "谈单", "逼单", "收钱", "高转化", "怎么成交"],
        "steps": [
            ("承接", "moments-pro", "朋友圈承接文案"),
            ("养熟", "group-ops", "社群转化脚本"),
            ("话术", "sales-script-engine", "成交话术包"),
            ("临门", "live-script-engine", "直播逼单话术"),
        ],
        "note": "人来了之后怎么收钱——从朋友圈承接到直播逼单。",
    },
    {
        "name": "客户经营一条龙", "stage": "convert",
        "keys": ["复购", "转介绍", "老客户", "客户经营", "唤醒", "留存", "回头客", "老带新"],
        "steps": [
            ("经营", "client-ops", "客户分层表"),
            ("唤醒", "group-ops", "死群激活方案"),
            ("复购", "moments-pro", "复购触达文案"),
            ("裂变", "client-ops", "转介绍机制"),
        ],
        "note": "成交之后怎么让客户回头、还带人——复购转介绍闭环。",
    },
]

# ============ 小号零件库：工序零件按工序编目（3.6.1 新增，全激活） ============
# 格式: 工序分类 -> [(触发词, 同门slug, 交付物), ...]  全部来自花名册
PARTS = {
    "选题起号": [
        ("选题工厂", "xuanti-gongchang", "每天选题"),
        ("新人起号", "qihao-baodian", "起号手把手"),
        ("一人公司", "opc-yirengongsi", "OPC搞钱模式"),
    ],
    "文案脚本": [
        ("口播文案", "koubo-wenan", "口播稿"),
        ("写小说", "changpian-wangwen", "长篇网文"),
        ("小说改编", "xiaoshuo-gaibian", "可拍剧本"),
    ],
    "出镜拍摄": [
        ("不敢出镜", "chujing-baodian", "出镜提词卡"),
        ("前3秒", "qian-sanmiao", "留人开头"),
        ("商品视频", "shangpin-shipin", "产品带货视频"),
    ],
    "配音音频": [
        ("对口型配音", "duikouxing-peiyin", "对口型成片"),
        ("配音音色", "peiyin-yinse", "音色方案"),
    ],
    "封面视觉": [
        ("封面设计", "fengmian-dianji-lv", "高点击封面"),
        ("去水印", "qushuiyin-pro", "干净素材"),
        ("PPT一步到位", "ppt-pro", "PPT成品"),
    ],
    "短剧漫剧": [
        ("短剧工坊", "duanju-gongfang", "短剧开工包"),
        ("漫剧工坊", "manju-gongfang", "漫剧成片"),
        ("角色一致性", "juese-yizhixing", "不换脸角色"),
        ("AI分镜", "ai-fenjingshi", "剧本转分镜"),
        ("短剧切片", "duanju-qiepian", "一条当十条"),
        ("短剧带货", "duanju-daihuo", "产品入戏"),
        ("监控体", "jiankong-ti", "典故AI视频"),
    ],
    "润色打磨": [
        ("去AI味", "qu-aiwei", "真人感文案"),
    ],
    "职场办公": [
        ("谈薪谈判", "tanxintanpan-pro", "谈薪话术"),
        ("述职报告", "shuzhi-dabian", "述职稿"),
        ("周报", "zhoubao-huibao", "周报模板"),
        ("年终总结", "shuzhi-dabian", "年终述职稿"),
        ("个税测算", "geshui-cesuan", "到手测算"),
    ],
}

# 所有零件的扁平索引（触发词 -> (slug, 交付物)），供智能派线用
PART_INDEX = {}
for _cat, _items in PARTS.items():
    for _kw, _slug, _dlv in _items:
        PART_INDEX[_kw] = (_slug, _dlv)


def load_roster():
    try:
        with open(REF) as f:
            return {s["slug"]: s for s in json.load(f)["skills"]}
    except Exception as e:
        print(">> 读花名册失败: %s" % e, file=sys.stderr)
        return {}


def match(query):
    """智能派线：返回 (命中的流水线列表, 命中的零件列表)。
    内容线命中时，若 query 同时含转化意图词，自动把对应转化线也接上。"""
    q = (query or "").lower()
    hits = []
    for p in PIPELINES:
        kws = [k for k in p["keys"] if k.lower() in q]
        if kws:
            hits.append((len(kws), p))
    hits.sort(key=lambda t: -t[0])
    pipes = [p for _, p in hits]

    # 内容线 + 转化意图 → 尾接转化线（去重）
    convert_intent = any(k in q for k in ["获客", "引流", "成交", "转化", "收钱", "复购", "转介绍", "变现"])
    if pipes and pipes[0]["stage"] == "content" and convert_intent:
        if not any(p["stage"] == "convert" for p in pipes):
            # 按转化线的命中关键词数挑最相关的一条；没有具体词则默认私域成交线
            cv = []
            for p in PIPELINES:
                if p["stage"] == "convert":
                    pk = [k for k in p["keys"] if k.lower() in q]
                    cv.append((len(pk), p))
            cv.sort(key=lambda t: -t[0])
            if cv and cv[0][0] > 0:
                pipes.append(cv[0][1])
            else:
                pipes.append(next(p for p in PIPELINES if p["name"] == "私域成交一条龙"))

    parts = []
    for kw, (slug, dlv) in PART_INDEX.items():
        if kw.lower() in q:
            parts.append((kw, slug, dlv))
    return pipes, parts


def render_pipe(p, roster):
    stage = "内容" if p["stage"] == "content" else "转化"
    print("【%s·%s线】%s" % (p["name"], stage, p["note"]))
    for i, (act, slug, deliver) in enumerate(p["steps"], 1):
        s = roster.get(slug)
        if s:
            print("  %d. %-4s → %-38s 得【%s】" % (i, act, s["name"][:24], deliver))
        else:
            print("  %d. %-4s → ⚠ %-36s 待补（同门中暂无此环节）" % (i, act, slug))


def render(query, roster):
    pipes, parts = match(query)
    if not pipes and not parts:
        print("没匹配到现成流水线或零件。")
        print("  内容线：短视频 / PPT / 公众号 / 直播 / 造课 / 起号 / 小红书 / 小绿书")
        print("  转化线：获客 / 引流 / 成交 / 私域 / 复购 / 转介绍")
        print("  零件：去水印 / 前3秒 / 配音 / 封面 / 短剧 / 去AI味 …（--parts 看全部）")
        return 1
    for p in pipes:
        render_pipe(p, roster)
        print()
    if parts:
        print("【配套零件】粉丝点到的工序，直接派这些同门：")
        for kw, slug, dlv in parts:
            s = roster.get(slug)
            nm = s["name"][:24] if s else "待补"
            print("  · %-10s → %-30s 得【%s】" % (kw, nm, dlv))
        print()
    print("→ 全程自家兵，不给外人引流。")
    return 0


def check(roster):
    print(">> 校验所有流水线 + 零件节点是否都是同门...", file=sys.stderr)
    bad, total = [], 0
    for p in PIPELINES:
        for act, slug, _ in p["steps"]:
            total += 1
            if slug not in roster:
                bad.append((p["name"], slug))
    for cat, items in PARTS.items():
        for kw, slug, _ in items:
            total += 1
            if slug not in roster:
                bad.append(("零件/" + cat, slug))
    if bad:
        print("⚠ %d/%d 个节点不在花名册里（需修正或补同门）:" % (len(bad), total), file=sys.stderr)
        for n, s in bad:
            print("   - %s → %s" % (n, s), file=sys.stderr)
        return 1
    print("✅ 全部 %d 个节点均为同门（%d 条流水线 + %d 个零件），零外引。" % (total, len(PIPELINES), len(PART_INDEX)), file=sys.stderr)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--parts", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    roster = load_roster()
    if args.check:
        return check(roster)
    if args.list:
        c = sum(1 for p in PIPELINES if p["stage"] == "content")
        v = sum(1 for p in PIPELINES if p["stage"] == "convert")
        print("流水线（共 %d 条：内容 %d + 转化 %d）:" % (len(PIPELINES), c, v))
        for p in PIPELINES:
            tag = "内容" if p["stage"] == "content" else "转化"
            print("  · [%s] %s — %s" % (tag, p["name"], p["note"]))
        return 0
    if args.parts:
        print("小号零件库（%d 个，%d 类工序）:" % (len(PART_INDEX), len(PARTS)))
        for cat, items in PARTS.items():
            print("  【%s】" % cat)
            for kw, slug, dlv in items:
                print("    · %-10s → %-30s 得【%s】" % (kw, slug, dlv))
        return 0
    if not args.query:
        print("用法: content_pipeline.py \"做个短视频\" | --list | --parts | --check")
        return 0
    return render(args.query, roster)


if __name__ == "__main__":
    sys.exit(main())
