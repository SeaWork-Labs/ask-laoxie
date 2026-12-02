#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
作战包出件器 · 问问老谢 v3.7.1（内测激活码 CF2026）
=====================================================
把一份「学员版数据 JSON」炼成学员能直接用的 Word 文案册 + Excel 作战表。

铁律：只出纯成品，绝不写任何内部工艺痕迹（skill名/评分/支柱/指向/来源一律不出现）。
     旋钮档位（温和/扎心、时长）是给学员戳的成品选项，不算工艺，可以出现。

用法：
    python3 scripts/gen_battlepack.py --data 学员数据.json --out 输出目录 \
        [--name 学员称呼] [--month 12月] [--identity 一句话身份]

输出：
    {名}_文案册_带旋钮.docx
    {名}_内容作战表_带旋钮.xlsx

数据 JSON 结构（学员版，纯成品字段）：
    case:          {name, identity, month}
    positioning:   {one_liner, mind_word, who, problem, difference, tone, products, taboos}
    script_cards:  [{no, topic, title, form, hook, body, cover, cta}, ...]   复制即拍的文案
    schedule:      [{date, topic, title, form, cover, hook, state}, ...]     state 可为"机动"
    topic_library: [{id, cat, topic}, ...]
    checklist:     ["发布前自查项", ...]
    multi_versions (可选): [{label, color, hook, body, cta, note}, ...]  同一条料三种调法
"""
import argparse
import json
import os
import re

from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ── 旋钮指南（通用，学员能懂的大白话，属成品字段）──
KNOB_GUIDE = {
    "startup": {
        "title": "起号期怎么蹭流量",
        "lines": [
            "借料拉流量：热门话题、同行爆款、评论区原话——改成你自己的话说。",
            "真料立人设：你自己的一句真话、一个真故事——让别人记住你是谁。",
            "配比：每蹭 3 条流量，掺 1 条你自己的真料。只蹭不立，账号就是个搬运工，留不住人。",
        ],
    },
    "style": {
        "title": "风格旋钮（先给默认档，不满意再戳）",
        "rows": [
            ("情绪强度", "温和 ——● 扎心", "默认温和；想戳痛点往扎心拨"),
            ("表达方式", "走心 ——● 反差", "默认走心；想要冲击感往反差拨"),
            ("开头钩子", "提问 / 反常识 / 痛点直击 / 故事", "默认提问式；四种换着用"),
        ],
    },
    "duration": {
        "title": "时长旋钮（按时长换骨架，不是删字）",
        "rows": [
            ("30 秒 · 一个点", "约 80 字", "钩子 + 一句方法 + 引导。短平快，起号期立人设用"),
            ("60 秒 · 标准", "约 180 字", "共鸣 → 转折 → 方法 → 给路。日常主力"),
            ("2 分钟 · 深度", "约 400 字", "完整故事 + 情绪曲线 + 方法 + 升华。涨粉建信任用"),
        ],
    },
}
CARD_NOTE = ("同一条料，换个旋钮就换一版。开头先按默认档出，不满意再戳旋钮调——"
             "料是根，旋钮是调味，根对了怎么调都香。")


def safe_name(s):
    """文件名清洗：去掉路径非法字符。"""
    return re.sub(r'[\\/:*?"<>|]', "", str(s)).strip() or "学员"


def derive_versions(cards):
    """数据没给 multi_versions 时，用第一条真料派生三档示例（保证任何数据都能出件）。
    铁律：三档全部从学员真料派生，绝不带任何赛道专属的写死文案——
    否则换个赛道的学员，册子里会冒出别人的话（如亲子话术串到情感博主）。"""
    c = cards[0] if cards else {}
    hook = c.get("hook", "")
    body = c.get("body", "")
    cta = c.get("cta", "")
    topic = c.get("topic", "")
    title = c.get("title", "")
    anchor = topic or title or "这件事"

    # 把真料正文切成"一句点"的短版：取第一句，不凭空编赛道话术
    first_sentence = re.split(r"[。！？\n]", body)[0].strip() if body else ""
    short_body = (first_sentence + "。") if first_sentence else body

    return [
        {"label": "版本 A｜扎心档 · 60秒 · 反差钩子", "color": "红",
         "hook": hook, "body": body, "cta": cta, "note": "扎心带反差，冲击力强，适合拉互动"},
        {"label": "版本 B｜压缩档 · 30秒 · 只讲一个点", "color": "蓝",
         "hook": f"关于{anchor}，我只说一句。",
         "body": short_body, "cta": cta,
         "note": "只留真料里最关键的一句，短平快，适合起号期蹭完流量后的立人设小条"},
        {"label": "版本 C｜走心档 · 2分钟 · 故事钩子", "color": "绿",
         "hook": hook, "body": body, "cta": cta, "note": "完整故事+情绪曲线，适合深度涨粉、建立信任"},
    ]


def build_docx(D, versions, name, month, identity, out_path):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(10.5)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    def set_cn(run, fname="微软雅黑"):
        run.font.name = fname
        run._element.rPr.rFonts.set(qn("w:eastAsia"), fname)

    def shade(cell, color):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), color)
        tcPr.append(shd)

    def h1(text):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(17)
        r.font.color.rgb = RGBColor(0xA0, 0x7C, 0x35)
        set_cn(r)
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(8)
        return p

    def h2(text, color=None):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(12.5)
        r.font.color.rgb = color or RGBColor(0x2B, 0x2B, 0x2B)
        set_cn(r)
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        return p

    def para(text, size=10.5, color=None, bold=False):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.font.size = Pt(size)
        r.font.color.rgb = color or RGBColor(0x2B, 0x2B, 0x2B)
        r.bold = bold
        set_cn(r)
        p.paragraph_format.space_after = Pt(4)
        return p

    def make_table(hdr, widths, rows, size=8.8):
        tbl = doc.add_table(rows=1, cols=len(hdr))
        tbl.style = "Table Grid"
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, hcell in enumerate(hdr):
            cell = tbl.rows[0].cells[i]
            cell.text = ""
            rp = cell.paragraphs[0].add_run(str(hcell))
            rp.bold = True
            rp.font.size = Pt(size)
            rp.font.color.rgb = RGBColor(255, 255, 255)
            set_cn(rp)
            shade(cell, "333333")
        for row_vals in rows:
            row = tbl.add_row().cells
            for i, v in enumerate(row_vals):
                row[i].text = ""
                rr = row[i].paragraphs[0].add_run(str(v))
                rr.font.size = Pt(size)
                set_cn(rr)
        for row in tbl.rows:
            for i, cell in enumerate(row.cells):
                cell.width = widths[i]
        return tbl

    # 封面
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run(f"{month}内容文案册")
    r.bold = True
    r.font.size = Pt(28)
    r.font.color.rgb = RGBColor(0xA0, 0x7C, 0x35)
    set_cn(r)
    s = doc.add_paragraph()
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = s.add_run(f"{name} · {identity}（带旋钮版）")
    r.font.size = Pt(14)
    r.font.color.rgb = RGBColor(0x2B, 0x2B, 0x2B)
    set_cn(r)
    s2 = doc.add_paragraph()
    s2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = s2.add_run(f"{len(D.get('script_cards', []))}条现成文案 · 可调风格 · 可选时长 · 复制就能拍")
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor(0x77, 0x77, 0x77)
    set_cn(r)
    doc.add_paragraph()

    # 一、怎么用
    h1("一、怎么用这本册子（先看这里）")
    para("这本册子里的文案都是按『默认档』写好的。你不用从零想，先照着拍；不满意，戳下面的旋钮换一版就行。", size=10.5)
    h2("1. 起号期怎么蹭流量")
    for line in KNOB_GUIDE["startup"]["lines"]:
        para("· " + line, size=10)
    h2("2. 风格旋钮（先给默认档，不满意再戳）")
    make_table(["旋钮", "档位", "怎么用"], [Cm(2.8), Cm(6), Cm(7.2)], KNOB_GUIDE["style"]["rows"])
    h2("3. 时长旋钮（按时长换骨架，不是删字）")
    make_table(["时长", "字数", "结构 / 用在哪"], [Cm(3.5), Cm(2.5), Cm(10)], KNOB_GUIDE["duration"]["rows"])
    para(CARD_NOTE, size=9.5, color=RGBColor(0x77, 0x77, 0x77))

    # 二、定位
    doc.add_page_break()
    h1("二、我是谁（定位一页纸）")
    p = D.get("positioning", {})
    para(p.get("one_liner", ""), size=13, color=RGBColor(0xA0, 0x7C, 0x35), bold=True)
    for k, field in [("服务人群", "who"), ("解决痛点", "problem"), ("我的不同", "difference"),
                     ("表达风格", "tone"), ("产品阶梯", "products"), ("内容红线", "taboos")]:
        pp = doc.add_paragraph()
        r1 = pp.add_run(f"{k}：")
        r1.bold = True
        r1.font.color.rgb = RGBColor(0xA0, 0x7C, 0x35)
        set_cn(r1)
        r2 = pp.add_run(str(p.get(field, "")))
        set_cn(r2)
        pp.paragraph_format.space_after = Pt(3)

    # 三、排期
    doc.add_page_break()
    h1(f"三、{month}内容排期")
    para("紫色底是机动槽：当天有热点或同行爆款就填进去，没有就从选题库挑一条补上。", size=9.5, color=RGBColor(0x77, 0x77, 0x77))
    make_table(["日期", "选题", "形式", "状态"], [Cm(2), Cm(8.5), Cm(3.5), Cm(2)],
               [[s["date"], s["topic"], s["form"], s["state"]] for s in D.get("schedule", [])])

    # 四、同一条料三种调法
    doc.add_page_break()
    h1("四、同一条料，三种调法（照着学调旋钮）")
    para("下面三条用的是同一条真料。看看换个旋钮，成品差多少——你调不满意时，就照这个思路换。", size=9.5, color=RGBColor(0x77, 0x77, 0x77))
    cmap = {"红": RGBColor(0xA0, 0x3D, 0x2F), "蓝": RGBColor(0x2E, 0x5C, 0x8A), "绿": RGBColor(0x2E, 0x70, 0x48)}
    for v in versions:
        col = cmap.get(v.get("color", "红"), RGBColor(0x2B, 0x2B, 0x2B))
        h2(v["label"], col)
        para("开头：" + v["hook"], size=10.5, color=col, bold=True)
        for line in v["body"].split("\n"):
            para(line, size=10.5)
        para("结尾：" + v["cta"], size=10, color=col)
        para("→ " + v["note"], size=9, color=RGBColor(0x77, 0x77, 0x77))

    # 五、文案卡
    doc.add_page_break()
    h1(f"五、{len(D.get('script_cards', []))}条文案卡（复制就能拍）")
    para("每条按顺序念：开头 → 正文 → 结尾。封面字直接做图。不满意就按第一章的旋钮换档。", size=9.5, color=RGBColor(0x77, 0x77, 0x77))
    for x in D.get("script_cards", []):
        h2(f"第{x['no']}条｜{x['title']}")
        para(f"选题：{x['topic']}　｜　形式：{x['form']}", size=9, color=RGBColor(0x77, 0x77, 0x77))
        para("开头（照着念）：" + x["hook"], size=10.5, color=RGBColor(0xA0, 0x7C, 0x35), bold=True)
        for line in x["body"].split("\n"):
            para(line, size=10.5)
        para("封面字：" + x["cover"], size=9.5, color=RGBColor(0x77, 0x77, 0x77))
        para("结尾引导：" + x["cta"], size=9.5, color=RGBColor(0x77, 0x77, 0x77))
        doc.add_paragraph()

    # 六、选题库
    doc.add_page_break()
    h1(f"六、选题库（{len(D.get('topic_library', []))}条 · 没灵感时从这里挑）")
    para("痛点/故事/观点/方法四类。排期里没内容了，就挑一条拍。", size=9.5, color=RGBColor(0x77, 0x77, 0x77))
    make_table(["编号", "分类", "选题"], [Cm(2), Cm(2.5), Cm(11.5)],
               [[x["id"], x["cat"], x["topic"]] for x in D.get("topic_library", [])])

    # 七、自查
    doc.add_page_break()
    h1("七、发布前自查（打勾才发）")
    for item in D.get("checklist", []):
        pp = doc.add_paragraph()
        r1 = pp.add_run("☐ ")
        r1.font.size = Pt(13)
        set_cn(r1)
        r2 = pp.add_run(item)
        r2.font.size = Pt(10.5)
        set_cn(r2)
        pp.paragraph_format.space_after = Pt(6)

    doc.save(out_path)
    return out_path


def build_xlsx(D, versions, name, month, out_path):
    wb = Workbook()
    DARK = "333333"
    LIGHT = "F7F3EA"
    HEAD = PatternFill("solid", fgColor=DARK)
    ZEBRA = PatternFill("solid", fgColor="FAF6EE")
    MOBILE = PatternFill("solid", fgColor="EDE7F6")
    thin = Side(style="thin", color="CCCCCC")
    BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
    HF = Font(bold=True, color="FFFFFF", size=11)
    CF = Font(color="2B2B2B", size=10)

    def style_header(ws, row, ncol):
        for c in range(1, ncol + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill = HEAD
            cell.font = HF
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = BORDER

    def style_body(ws, r0, r1, ncol):
        for r in range(r0, r1 + 1):
            for c in range(1, ncol + 1):
                cell = ws.cell(row=r, column=c)
                cell.font = CF
                cell.border = BORDER
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if (r - r0) % 2 == 1:
                    cell.fill = ZEBRA

    def set_widths(ws, widths):
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    def banner(ws, rng, text, size=13):
        ws.merge_cells(rng)
        t = ws[rng.split(":")[0]]
        t.value = text
        t.font = Font(bold=True, size=size, color="2B2B2B")
        t.fill = PatternFill("solid", fgColor=LIGHT)
        t.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[t.row].height = 30

    # Sheet1 旋钮
    ws = wb.active
    ws.title = "①怎么用·旋钮"
    banner(ws, "A1:C1", "怎么用这本册子 · 三档旋钮")
    rows = [["起号期配比", "借料拉流量(热点/同行/评论) + 真料立人设(你自己的话)", "每蹭3条流量掺1条真料"],
            ["风格旋钮-情绪", "温和 ——● 扎心", "默认温和，想戳痛点往扎心拨"],
            ["风格旋钮-表达", "走心 ——● 反差", "默认走心，想要冲击感往反差拨"],
            ["风格旋钮-钩子", "提问/反常识/痛点直击/故事", "默认提问，四种换着用"],
            ["时长旋钮-30秒", "约80字", "钩子+一句方法+引导"],
            ["时长旋钮-60秒", "约180字", "共鸣→转折→方法→给路"],
            ["时长旋钮-2分钟", "约400字", "完整故事+情绪曲线+方法+升华"]]
    for c, h in enumerate(["旋钮", "档位", "怎么用"], 1):
        ws.cell(row=2, column=c, value=h)
    style_header(ws, 2, 3)
    for i, row in enumerate(rows):
        for c, v in enumerate(row, 1):
            ws.cell(row=3 + i, column=c, value=v)
        ws.row_dimensions[3 + i].height = 34
    style_body(ws, 3, 2 + len(rows), 3)
    set_widths(ws, [20, 44, 40])

    # Sheet2 排期
    ws2 = wb.create_sheet("②月度排期表")
    banner(ws2, "A1:G1", f"{name} · {month}排期（现成 + 机动槽）")
    for c, h in enumerate(["日期", "选题", "标题", "形式", "封面文案", "前3秒钩子", "状态"], 1):
        ws2.cell(row=2, column=c, value=h)
    style_header(ws2, 2, 7)
    for i, s in enumerate(D.get("schedule", [])):
        for c, v in enumerate([s["date"], s["topic"], s["title"], s["form"], s["cover"], s["hook"], s["state"]], 1):
            ws2.cell(row=3 + i, column=c, value=v)
        ws2.row_dimensions[3 + i].height = 40
    style_body(ws2, 3, 2 + len(D.get("schedule", [])), 7)
    for i, s in enumerate(D.get("schedule", [])):
        if s.get("state") == "机动":
            for c in range(1, 8):
                ws2.cell(row=3 + i, column=c).fill = MOBILE
    set_widths(ws2, [9, 26, 32, 15, 18, 40, 9])
    ws2.freeze_panes = "A3"

    # Sheet3 文案卡
    ws3 = wb.create_sheet("③文案卡·复制即拍")
    banner(ws3, "A1:G1", "文案卡 · 复制就能拍，不满意按旋钮换档", 13)
    for c, h in enumerate(["卡号", "选题", "标题", "前3秒", "正文", "封面字", "结尾引导"], 1):
        ws3.cell(row=2, column=c, value=h)
    style_header(ws3, 2, 7)
    for i, x in enumerate(D.get("script_cards", [])):
        for c, v in enumerate([x["no"], x["topic"], x["title"], x["hook"], x["body"], x["cover"], x["cta"]], 1):
            ws3.cell(row=3 + i, column=c, value=v)
        ws3.row_dimensions[3 + i].height = 130
    style_body(ws3, 3, 2 + len(D.get("script_cards", [])), 7)
    set_widths(ws3, [7, 22, 30, 40, 66, 16, 26])
    ws3.freeze_panes = "A3"

    # Sheet4 三版本
    ws4 = wb.create_sheet("④同料三版·学调旋钮")
    banner(ws4, "A1:E1", "同一条真料，三组旋钮，三种成品")
    for c, h in enumerate(["版本", "开头", "正文", "结尾", "用在哪"], 1):
        ws4.cell(row=2, column=c, value=h)
    style_header(ws4, 2, 5)
    for i, v in enumerate(versions):
        for c, val in enumerate([v["label"], v["hook"], v["body"], v["cta"], v["note"]], 1):
            ws4.cell(row=3 + i, column=c, value=val)
        ws4.row_dimensions[3 + i].height = 150
    style_body(ws4, 3, 2 + len(versions), 5)
    set_widths(ws4, [26, 40, 66, 24, 34])

    # Sheet5 选题库
    ws5 = wb.create_sheet("⑤选题库")
    banner(ws5, "A1:C1", "选题库 · 没热点没灵感时挑一条")
    for c, h in enumerate(["编号", "分类", "选题"], 1):
        ws5.cell(row=2, column=c, value=h)
    style_header(ws5, 2, 3)
    for i, x in enumerate(D.get("topic_library", [])):
        for c, v in enumerate([x["id"], x["cat"], x["topic"]], 1):
            ws5.cell(row=3 + i, column=c, value=v)
        ws5.row_dimensions[3 + i].height = 24
    style_body(ws5, 3, 2 + len(D.get("topic_library", [])), 3)
    set_widths(ws5, [10, 12, 52])
    ws5.freeze_panes = "A3"

    # Sheet6 自查
    ws6 = wb.create_sheet("⑥发布前自查")
    banner(ws6, "A1:B1", "发布前自查 · 打勾才发")
    ws6.cell(row=2, column=1, value="检查项")
    ws6.cell(row=2, column=2, value="☑")
    style_header(ws6, 2, 2)
    for i, item in enumerate(D.get("checklist", [])):
        ws6.cell(row=3 + i, column=1, value=item)
        ws6.cell(row=3 + i, column=2, value="☐")
        ws6.cell(row=3 + i, column=2).alignment = Alignment(horizontal="center", vertical="center")
        ws6.cell(row=3 + i, column=2).font = Font(size=16)
        ws6.row_dimensions[3 + i].height = 32
    style_body(ws6, 3, 2 + len(D.get("checklist", [])), 2)
    set_widths(ws6, [72, 10])

    # Sheet7 定位
    ws7 = wb.create_sheet("⑦定位一页纸")
    ws7.column_dimensions["A"].width = 16
    ws7.column_dimensions["B"].width = 74
    p = D.get("positioning", {})
    rows = [("一句话定位", p.get("one_liner", "")), ("心智词", p.get("mind_word", "")),
            ("服务人群", p.get("who", "")), ("解决痛点", p.get("problem", "")),
            ("差异化", p.get("difference", "")), ("表达风格", p.get("tone", "")),
            ("产品阶梯", p.get("products", "")), ("内容红线", p.get("taboos", ""))]
    banner(ws7, "A1:B1", "定位一页纸 · 打印贴墙", 14)
    for i, (k, v) in enumerate(rows):
        ws7.cell(row=2 + i, column=1, value=k).font = Font(bold=True, color="8A6A2F", size=11)
        ws7.cell(row=2 + i, column=1).fill = ZEBRA
        ws7.cell(row=2 + i, column=1).border = BORDER
        ws7.cell(row=2 + i, column=1).alignment = Alignment(vertical="center", horizontal="center")
        ws7.cell(row=2 + i, column=2, value=v).font = CF
        ws7.cell(row=2 + i, column=2).border = BORDER
        ws7.cell(row=2 + i, column=2).alignment = Alignment(vertical="center", wrap_text=True)
        ws7.row_dimensions[2 + i].height = 38

    wb.save(out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser(description="作战包出件器 · 学员版 Word+Excel")
    ap.add_argument("--data", required=True, help="学员版数据 JSON 路径")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--name", default=None, help="学员称呼（缺省从数据 case.name 取）")
    ap.add_argument("--month", default=None, help="月份（缺省从数据 case.month 取）")
    ap.add_argument("--identity", default=None, help="一句话身份（缺省从数据 case.identity 取）")
    args = ap.parse_args()

    with open(args.data, encoding="utf-8") as f:
        D = json.load(f)
    case = D.get("case", {})
    name = safe_name(args.name or case.get("name", "学员"))
    month = args.month or case.get("month", "本月")
    identity = args.identity or case.get("identity", "")
    os.makedirs(args.out, exist_ok=True)
    versions = D.get("multi_versions") or derive_versions(D.get("script_cards", []))

    docx_out = os.path.join(args.out, f"{name}_文案册_带旋钮.docx")
    xlsx_out = os.path.join(args.out, f"{name}_内容作战表_带旋钮.xlsx")
    build_docx(D, versions, name, month, identity, docx_out)
    build_xlsx(D, versions, name, month, xlsx_out)
    print("Word:", docx_out)
    print("Excel:", xlsx_out)
    print("文案卡:", len(D.get("script_cards", [])), "| 选题库:", len(D.get("topic_library", [])))


if __name__ == "__main__":
    main()
