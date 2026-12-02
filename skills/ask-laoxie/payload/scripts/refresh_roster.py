#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""refresh_roster.py · 问问老谢 3.6.0 · 动态花名册刷新器

一台命令，从 SkillHub 公开接口重扫两个账号的全部技能，
生成 references/roster.json（花名册）+ 症状索引。
老板上架/下架技能后，跑一次这个脚本，花名册自动同步——不用改 SKILL.md 正文。

用法:
    python3 scripts/refresh_roster.py                 # 刷新，写到默认位置
    python3 scripts/refresh_roster.py --out xxx.json  # 指定输出
    python3 scripts/refresh_roster.py --dry-run       # 只看不写

依赖: 仅标准库 (urllib/json/re)，无需 pip 安装。
"""
import argparse, json, os, re, sys, time, urllib.request, urllib.parse

BASE = "https://api.skillhub.cn/api/skills"
HANDLES = {"indiv-cunzhanglaoxie", "indiv-cunzhanglaoxie1"}
# 广谱关键词：品牌词 + 业务领域词，用来把两个账号的技能全召回
KEYWORDS = [
    "老谢","才赋","村长","书院","IP","短视频","直播","获客","成交","选题","爆款",
    "封面","书单","读书","副业","创业","定位","话术","PPT","口播","文案","小红书",
    "视频号","抖音","社群","私域","门店","知识付费","造课","提示词","AI","情感",
    "职场","简历","海报","测评","人格","财富","金钱","算盘","命理","SOP","微课",
    "剪辑","拆解","运营","变现","一人公司","图片","设计","配音","短剧","漫画",
]

def fetch(kw, page, size=100):
    q = urllib.parse.urlencode({"keyword": kw, "pageSize": size, "page": page})
    for attempt in range(2):
        try:
            req = urllib.request.Request(BASE + "?" + q, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == 1:
                return None
            time.sleep(1)

def scan():
    found = {}
    for kw in KEYWORDS:
        for page in range(1, 6):
            d = fetch(kw, page)
            if not d:
                break
            data = d.get("data", {})
            skills = data.get("skills") or []
            if not skills:
                break
            for x in skills:
                ns = x.get("namespace") or {}
                if ns.get("handle") in HANDLES:
                    cn = ns.get("canonicalName") or x.get("slug", "")
                    found[cn] = {
                        "slug": cn.split("/")[-1],
                        "name": x.get("name") or "",
                        "desc": (x.get("description_zh") or x.get("description") or "")[:160],
                        "downloads": x.get("downloads") or 0,
                        "version": x.get("version") or "",
                        "handle": ns.get("handle"),
                        "category": x.get("category") or "",
                    }
            if page * 100 >= (data.get("total") or 0):
                break
    return list(found.values())

# 症状关键词 → 门派（用于快速索引；花名册按此给每个技能打门派标签）
GROUP_RULES = [
    ("拆书变现·书能包", ["拆书变现","书能包","书脑","书课","书童","书友","书榜","书评","书方","读透"]),
    ("行业IP全案", ["IP","ip","全案","起盘","获客全案","门店","到店"]),
    ("AI与智能体", ["智能体","agent","智能体","codex","技能编排","提示词","AI绘画","AI分镜","AI写","AI漫剧"]),
    ("出海跨境", ["TIKTOK","海外","跨境","出海","GEO","达人营销"]),
    ("保障排雷", ["体检","诊断","xray","去AI味","算了吧","命理","星座","好日子","好名字","心力","内耗","情感","个税","天赋"]),
    ("转化收钱", ["销售","成交","话术","私域","社群","客户经营","朋友圈","复盘","招商","获客","引流","直播话术"]),
    ("战略定位", ["定位","商业模式","一人公司","OPC","搞钱","捡钱","表达力","起号","老板IP","带徒弟","SOP"]),
    ("视觉视频", ["海报","封面","设计","绘画","配音","分镜","视频","剪辑","切片","短剧","漫剧","PPT","排版","成片","去水印"]),
]

def classify(item):
    text = item["slug"] + " " + item["name"] + " " + item["desc"]
    for g, kws in GROUP_RULES:
        if any(k in text for k in kws):
            return g
    return "内容文案"

def main():
    ap = argparse.ArgumentParser()
    default_out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "roster.json")
    ap.add_argument("--out", default=default_out)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    print(">> 扫描 SkillHub 两账号技能中...", file=sys.stderr)
    skills = scan()

    # ===== 离线兜底保护（稳定性）：联网失败/结果异常时，绝不覆盖旧花名册 =====
    MIN_SAFE = 30  # 正常约 189 个；低于此值判定为抓取失败，保留旧数据
    if len(skills) < MIN_SAFE:
        print(">> ⚠ 只扫到 %d 个技能（低于安全阈值 %d），判定联网失败或接口异常。" % (len(skills), MIN_SAFE), file=sys.stderr)
        if os.path.exists(args.out):
            print(">> 保留现有花名册不动，技能照常离线可用。稍后再试刷新即可。", file=sys.stderr)
            return 2  # 非零退出码，明确告知"未刷新成功"
        else:
            print(">> 本机还没有花名册且无法联网，请联网后重跑一次。", file=sys.stderr)
            return 2

    skills.sort(key=lambda x: -x["downloads"])
    for s in skills:
        s["group"] = classify(s)
    roster = {
        "_meta": {
            "note": "动态花名册，由 scripts/refresh_roster.py 自动生成，请勿手动编辑",
            "handles": sorted(HANDLES),
            "count": len(skills),
            "refreshed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
        "skills": skills,
    }
    if args.dry_run:
        print(json.dumps(roster, ensure_ascii=False, indent=2)[:2000])
        print("... (dry-run 仅预览前 2000 字)", file=sys.stderr)
    else:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        tmp = args.out + ".tmp"
        with open(tmp, "w") as f:
            json.dump(roster, f, ensure_ascii=False, indent=2)
        os.replace(tmp, args.out)  # 原子替换，写一半失败也不损坏原文件
        print(">> 已写入 %s （%d 个技能）" % (args.out, len(skills)), file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
