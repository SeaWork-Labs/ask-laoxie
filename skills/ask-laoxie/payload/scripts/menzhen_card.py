#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
门诊单渲染器 · 问问老谢 v3.5.0
==============================
一张 A4 竖版，四块：定位 / 3–7 条动作 / 本周只做一件 / 回来报什么数。

用法：
    python3 scripts/menzhen_card.py --json 门诊单.json -o 门诊单.png
    python3 scripts/menzhen_card.py --door 流量门 --verdict "你在第三段：有量无质" \
        --items "开头删掉寒暄|原句→改后句;;前3秒没有信息|…" \
        --one "把第 01 条重拍一条" --report "播放过 1000 了吗" -o 门诊单.png

JSON 字段：
    door     门名（选题门/制作门/流量门/获客门/转化门）
    verdict  定位结论，一句话（必填，没有定位就没有这张单）
    items    [{"t": 动作标题, "d": 原句→改后句}]，3–7 条
    one      本周只做一件
    report   回来报什么数
    name     学员称呼（可选）
    date     日期（可选）
"""
import argparse
import datetime
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))

# ── 颜色：墨底金线，和老谢的卡片一套 ──
BG = (24, 22, 20)
FG = (238, 233, 224)
GOLD = (198, 160, 82)
SUB = (150, 142, 130)
LINE = (70, 64, 56)
W, H = 1240, 1754
M = 92

NO_HEAD = "，。、；：？！）》」』”’」』"
NO_TAIL = "（《「『“‘"


def _font_path(kind):
    """先借拆书那边的跨平台解析器，借不到就用 fc-match。"""
    try:
        p = os.path.join(HERE, "..", "..", "chaishu", "scripts")
        if os.path.isdir(p):
            sys.path.insert(0, p)
            from font_resolver import find
            f = find(kind)
            if f and os.path.exists(f):
                return f
    except Exception:
        pass
    import subprocess
    q = {"sans_regular": "sans", "sans_bold": "sans:bold",
         "serif_bold": "serif:bold", "serif_regular": "serif"}.get(kind, "sans")
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", q], capture_output=True, text=True)
        if out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    raise SystemExit("找不到中文字体，先装思源黑体/宋体")


def wrap(d, text, font, maxw):
    """按像素宽度折行，带中文禁则：标点不落行首，前括号不留行尾。"""
    lines, cur = [], ""
    for ch in str(text):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if d.textlength(cur + ch, font=font) <= maxw or not cur:
            cur += ch
            continue
        if ch in NO_HEAD and cur:
            cur += ch
            if d.textlength(cur, font=font) > maxw:
                k = len(cur) - 2
                while k > 0 and cur[k] in NO_TAIL:
                    k -= 1
                lines.append(cur[:k + 1])
                cur = cur[k + 1:]
            continue
        k = len(cur)
        while k > 0 and cur[k - 1] in NO_TAIL:
            k -= 1
        if k <= 0:
            k = len(cur)
        lines.append(cur[:k])
        cur = cur[k:] + ch
    if cur:
        lines.append(cur)
    return lines


def build(d, sc, data):
    """sc = 整体缩放。返回 (draw_fn, height) 列表；用于试排后定字号。"""
    blocks = []
    fs_v = int(34 * sc)
    fs_t = int(29 * sc)
    fs_d = int(25 * sc)
    fs_lab = int(21 * sc)

    # 定位块
    f_v = ImageFont.truetype(_font_path("serif_bold"), fs_v)
    v_lines = wrap(d, data["verdict"], f_v, W - M * 2)
    vh = len(v_lines) * int(fs_v * 1.5)

    def draw_verdict(dd, y):
        dd.text((M, y), "定  位", font=ImageFont.truetype(_font_path("sans_bold"), fs_lab), fill=GOLD)
        yy = y + int(38 * sc)
        for ln in v_lines:
            dd.text((M, yy), ln, font=f_v, fill=FG)
            yy += int(fs_v * 1.5)
        dd.line([(M, yy + int(14 * sc)), (W - M, yy + int(14 * sc))], fill=LINE, width=2)

    blocks.append((draw_verdict, vh + int(84 * sc)))

    # 条目块
    items = data["items"]
    f_t = ImageFont.truetype(_font_path("sans_bold"), fs_t)
    f_d = ImageFont.truetype(_font_path("sans_regular"), fs_d)
    f_n = ImageFont.truetype(_font_path("sans_bold"), int(24 * sc))

    rows = []
    for i, it in enumerate(items, 1):
        tl = wrap(d, it.get("t", ""), f_t, W - M * 2 - int(70 * sc))
        dl = wrap(d, it.get("d", ""), f_d, W - M * 2 - int(70 * sc)) if it.get("d") else []
        h = len(tl) * int(fs_t * 1.5) + len(dl) * int(fs_d * 1.55) + int(26 * sc)
        rows.append((i, tl, dl, h))

    def draw_items(dd, y):
        yy = y
        for i, tl, dl, h in rows:
            dd.text((M, yy + int(4 * sc)), "%02d" % i, font=f_n, fill=GOLD)
            ty = yy
            for ln in tl:
                dd.text((M + int(70 * sc), ty), ln, font=f_t, fill=FG)
                ty += int(fs_t * 1.5)
            for ln in dl:
                dd.text((M + int(70 * sc), ty), ln, font=f_d, fill=SUB)
                ty += int(fs_d * 1.55)
            yy += h
        return yy

    blocks.append((draw_items, sum(r[3] for r in rows) + int(10 * sc)))

    # 底部两块
    fs_o = int(27 * sc)
    f_o = ImageFont.truetype(_font_path("sans_bold"), fs_o)
    one_lines = wrap(d, data["one"], f_o, W - M * 2 - int(40 * sc))
    rep_lines = wrap(d, data["report"], ImageFont.truetype(_font_path("sans_regular"), int(25 * sc)),
                     W - M * 2 - int(40 * sc))
    bh = len(one_lines) * int(fs_o * 1.5) + len(rep_lines) * int(25 * sc * 1.55) + int(96 * sc)

    def draw_bottom(dd, y):
        dd.rectangle([M, y, W - M, y + bh], outline=GOLD, width=2)
        yy = y + int(26 * sc)
        dd.text((M + int(24 * sc), yy), "本 周 只 做 一 件", font=ImageFont.truetype(_font_path("sans_bold"), fs_lab), fill=GOLD)
        yy += int(40 * sc)
        for ln in one_lines:
            dd.text((M + int(24 * sc), yy), ln, font=f_o, fill=FG)
            yy += int(fs_o * 1.5)
        for ln in rep_lines:
            dd.text((M + int(24 * sc), yy), ln, font=ImageFont.truetype(_font_path("sans_regular"), int(25 * sc)), fill=SUB)
            yy += int(25 * sc * 1.55)

    blocks.append((draw_bottom, bh))
    return blocks


def render(data, out):
    d0 = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    # 试排：从 100% 往下缩，最多到 82%
    chosen = None
    for k in (1.15, 1.12, 1.09, 1.06, 1.03, 1.0, 0.97, 0.94, 0.91, 0.88, 0.85, 0.82):
        sc = (W / 1080.0) * 1.05 * k
        blocks = build(d0, sc, data)
        h = int(300 * sc) + sum(b[1] for b in blocks) + int(110 * sc)
        chosen = (k, sc, blocks, h)
        if h <= H:
            break
    k, sc, blocks, need = chosen

    img = Image.new("RGB", (W, max(H, need)), BG)
    d = ImageDraw.Draw(img)
    blocks = build(d, sc, data)
    blocks_draw = blocks

    # 页眉
    f_tag = ImageFont.truetype(_font_path("sans_bold"), int(26 * sc))
    title = "老谢门诊 · %s" % data["door"]
    d.text((M, int(96 * sc)), title, font=f_tag, fill=GOLD)
    date = data.get("date") or datetime.date.today().strftime("%Y.%m.%d")
    d.text((W - M - d.textlength(date, font=ImageFont.truetype(_font_path("sans_regular"), int(22 * sc))),
            int(100 * sc)), date,
           font=ImageFont.truetype(_font_path("sans_regular"), int(22 * sc)), fill=SUB)
    d.line([(M, int(150 * sc)), (W - M, int(150 * sc))], fill=LINE, width=2)

    y = int(196 * sc)
    for fn, h in blocks_draw:
        fn(d, y)
        y += h + int(26 * sc)

    # 页脚
    f_f = ImageFont.truetype(_font_path("sans_regular"), int(21 * sc))
    foot = "才赋书院 · 问老谢"
    d.text((M, img.height - int(70 * sc)), foot, font=f_f, fill=SUB)
    tip = "照着做，别改别的"
    d.text((W - M - d.textlength(tip, font=f_f), img.height - int(70 * sc)), tip, font=f_f, fill=SUB)

    img.save(out, quality=95)
    tag = "" if abs(k - 1.0) < 1e-6 else ("（放大到 %.0f%%）" % (k * 100) if k > 1 else "（缩到 %.0f%%）" % (k * 100))
    print("✓ 门诊单：%s（%d×%d）%s" % (out, img.width, img.height, tag))
    return out


def main():
    ap = argparse.ArgumentParser(description="门诊单：一页纸四块")
    ap.add_argument("--json", default="")
    ap.add_argument("--door", default="")
    ap.add_argument("--verdict", default="")
    ap.add_argument("--items", default="", help="标题|详情;;标题|详情")
    ap.add_argument("--one", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--date", default="")
    ap.add_argument("-o", "--out", default="门诊单.png")
    a = ap.parse_args()

    if a.json:
        data = json.load(open(a.json, encoding="utf-8"))
    else:
        items = []
        for seg in [s for s in a.items.split(";;") if s.strip()]:
            if "|" in seg:
                t, dd = seg.split("|", 1)
            else:
                t, dd = seg, ""
            items.append({"t": t.strip(), "d": dd.strip()})
        data = {"door": a.door or "门诊", "verdict": a.verdict, "items": items,
                "one": a.one, "report": a.report, "name": a.name, "date": a.date}

    for k in ("door", "verdict", "items", "one", "report"):
        if not data.get(k):
            raise SystemExit("缺字段：%s（定位和「只做一件」不能空，空着就是没诊断）" % k)
    if not (3 <= len(data["items"]) <= 7):
        raise SystemExit("条目要 3–7 条，现在是 %d 条（宁可少，不许凑）" % len(data["items"]))

    render(data, a.out)


if __name__ == "__main__":
    main()
