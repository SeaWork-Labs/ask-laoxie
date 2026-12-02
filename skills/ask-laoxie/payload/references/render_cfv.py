#!/usr/bin/env python3.11
# -*- coding: utf-8 -*-
"""
CFV 报告(财富报告/才赋报告) 长图渲染助手（确定性脚本，替代「智能体手工检测品红裁切线」）

用法：
    python3.11 render_cfv.py <输入html> <输出png> [窗口高度，默认6000]

做了什么：
    1. 用 chromium headless 把填好内容的 html 截成 PNG（宽 1080）；
    2. 自动从底向上扫描品红裁切线（#ff00ff，规则 R>190 且 B>190 且 G<110）；
    3. 裁到品红线上缘为止（品红线本身不进成品），输出干净长图；
    4. 若窗口高度不够导致品红线没出现（内容被截断），自动加倍高度重渲一次。

这样智能体只需「跑这条命令」，无需自己做像素级图像分析，避免卡图/出半张图。
依赖：chromium（系统 PATH 内，符号名 chromium / google-chrome 均可）、Pillow。
"""
import sys, os, subprocess, tempfile

MAGENTA_R_MIN, MAGENTA_B_MIN, MAGENTA_G_MAX = 190, 190, 110
WIDTH = 1080


def find_chromium():
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        from shutil import which
        p = which(name)
        if p:
            return p
    return None


def render_once(chromium, html_path, tmp_png, height):
    """截一次图，返回是否成功生成文件。"""
    cmd = [
        chromium, "--headless", "--no-sandbox", "--disable-gpu",
        "--hide-scrollbars", "--force-device-scale-factor=1",
        "--window-size=%d,%d" % (WIDTH, height),
        "--screenshot=%s" % tmp_png,
        "file://" + os.path.abspath(html_path),
    ]
    # dbus 报错无害，吞掉 stderr
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    return os.path.exists(tmp_png) and os.path.getsize(tmp_png) > 0


def detect_magenta_top(img):
    """从下往上找第一条（最低的）品红横线，返回其 y 上缘；找不到返回 None。"""
    import PIL.Image
    w, h = img.size
    px = img.load()
    step = 2  # 细扫，确保不跳过 10px 品红裁切线
    for y in range(h - 1, -1, -step):
        magenta_cnt = 0
        total = 0
        x = 0
        while x < w:
            r, g, b = px[x, y][:3]
            total += 1
            if r > MAGENTA_R_MIN and b > MAGENTA_B_MIN and g < MAGENTA_G_MAX:
                magenta_cnt += 1
            x += max(1, w // 200)
        if total and magenta_cnt / total > 0.5:
            top = y
            for yy in range(y, max(-1, y - 40), -1):
                cnt = 0
                xx = 0
                while xx < w:
                    r, g, b = px[xx, yy][:3]
                    if r > MAGENTA_R_MIN and b > MAGENTA_B_MIN and g < MAGENTA_G_MAX:
                        cnt += 1
                    xx += max(1, w // 200)
                if cnt / max(1, (w // (max(1, w // 200)))) < 0.5:
                    break
                top = yy
            return top
    return None


def main():
    if len(sys.argv) < 3:
        print("用法: python3.11 render_cfv.py <输入html> <输出png> [窗口高度]")
        sys.exit(2)
    html_path, out_png = sys.argv[1], sys.argv[2]
    height = int(sys.argv[3]) if len(sys.argv) > 3 else 6000
    chromium = find_chromium()
    if not chromium:
        print("ERROR: 找不到 chromium，无法渲染。请确认 chromium 已安装且在 PATH。")
        sys.exit(3)
    if not os.path.exists(html_path):
        print("ERROR: 输入 html 不存在: %s" % html_path)
        sys.exit(4)

    import PIL.Image
    tmp = tempfile.mktemp(suffix=".png")
    try:
        if not render_once(chromium, html_path, tmp, height):
            print("ERROR: chromium 渲染失败，未生成图片。")
            sys.exit(5)
        img = PIL.Image.open(tmp)
        top = detect_magenta_top(img)
        if top is None:
            print("WARN: 未检测到品红裁切线，内容可能超窗，加倍高度重渲……")
            bigger = height * 2
            if not render_once(chromium, html_path, tmp, bigger):
                print("ERROR: 重渲仍然失败。")
                sys.exit(5)
            img = PIL.Image.open(tmp)
            top = detect_magenta_top(img)
            if top is None:
                print("WARN: 重渲后仍无品红线，交付全图（可能含裁切线，需人工确认）。")
                img.save(out_png)
                print("OK: 已输出（未裁剪）-> %s 尺寸 %s" % (out_png, img.size))
                sys.exit(0)
        cropped = img.crop((0, 0, WIDTH, top))
        cropped.save(out_png)
        print("OK: 已渲染并裁到品红线上缘 -> %s 尺寸 %s" % (out_png, cropped.size))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    main()
