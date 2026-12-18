#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C9：按评估科目/技能库生成 5 个「专题页」topics/*.html，并在首页每个分区最后一排卡片下方（左下角）加「查看专题页 →」链接。

- 数据来源：index.html 里 5 个分区的卡片列表（href + 卡片文字）。
- 每个专题页：面包屑、H1、简介、分组清单、每个条目的描述（取该页 meta description）。
- 幂等：重跑覆盖 topics/*.html，首页链接按 class="section-more" 标记先删后插。
"""

import html
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SECTIONS = [
    (
        "chief",
        "chief",
        "大管轮评估项目",
        "轮机工程大管轮适任评估的交互式仿真：主机遥控、发电机负荷分配与并车、自动电站与应急配电、"
        "锅炉 / 分油机 / 空压机 / 舵机 / 空调等系统的功能测试与故障处理，以及仪表与电气元件识别、PLC 应用。",
        {"chief": "大管轮评估项目"},
    ),
    (
        "third",
        "third",
        "三管轮评估项目",
        "轮机工程三管轮适任评估的交互式仿真：电路识图、电源与蓄电池、发电机并车与变压器，"
        "温度与压力传感器、变送器、PID 调节器，以及分油机、燃油、辅锅炉、冷却水等自动控制系统的功能测试与报警处理。",
        {"third": "三管轮评估项目"},
    ),
    (
        "electronic",
        "ethird",
        "电子员评估项目",
        "船舶电子电气员适任评估的交互式仿真：电子电气元件与电工仪表使用、整流与直流电源、电动机与继电器、"
        "变频器、UPS、配电板、并电与自动电站操作、绝缘与接地检测、局域网与 PLC 系统。",
        {"ethird": "电子员评估项目"},
    ),
    (
        "automation",
        "automation",
        "自动化技能库：变送器与自动控制",
        "变送器技能库（热电偶/热电阻温度变送器、压力变送器、差动变压器式位移传感器、NTC 电源浪涌抑制）"
        "与自动控制技能库（空气压缩机双位控制、气动调节阀与电阀门定位器）。",
        {"transmitter": "变送器技能库", "control": "自动控制技能库"},
    ),
    (
        "electrical",
        "electrical",
        "电子电气技能库：电机控制与电工仪表",
        "电机与电气控制（三相异步电动机功能实验、典型控制电路 1～9）与电工仪表（MF47 指针式万用表、"
        "数字万用表的电压/电流/电阻/电容/二极管/电感测量、钳形电流表）。",
        {"motor": "电机与电气控制", "elec": "电工仪表"},
    ),
]

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f8f5ee;color:#333a42;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif;line-height:1.9}
a{color:#21618c}
.topbar{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.95);border-bottom:1px solid #e0d8c0;padding:10px 20px;font-size:14px;color:#8a8270}
.topbar a{color:#1a5276;text-decoration:none}
.wrap{max-width:980px;margin:0 auto;padding:26px 22px 60px}
h1{color:#1a5276;border-bottom:3px solid #d4a937;padding-bottom:12px;margin:0 0 16px;font-size:26px;line-height:1.5}
.lead{font-size:15px;margin:0 0 26px}
h2{color:#1c6e5a;border-bottom:1px solid #cdc19c;padding-bottom:8px;margin:34px 0 12px;font-size:20px}
ol.items{padding-left:22px;margin:0}
ol.items li{margin:10px 0}
ol.items a{font-size:16px;font-weight:600;text-decoration:none}
ol.items a:hover{text-decoration:underline}
.desc{display:block;font-size:13px;color:#6b6250;margin-top:2px}
footer{max-width:980px;margin:0 auto;padding:0 22px 40px;color:#8a8270;font-size:13px}
"""

CARD_RE = re.compile(r'<a href="([^"]+)" class="card">\s*(.*?)\s*</a>', re.S)


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def get_meta_desc(rel):
    p = os.path.join(ROOT, rel.replace("/", os.sep))
    try:
        t = io.open(p, encoding="utf-8", errors="ignore").read()
    except Exception:
        return ""
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', t, re.I)
    return html.unescape(m.group(1)) if m else ""


def section_cards(idx, sec_id):
    """返回 (start, cards_html)：定位 <div id="sec" ...> 后第一个 <div class="links"> 的内容。"""
    key = '<div id="%s" class="page' % sec_id
    i = idx.find(key)
    if i < 0:
        return -1, ""
    j = idx.find('<div class="links">', i)
    if j < 0:
        return -1, ""
    j += len('<div class="links">')
    k = idx.find("</div>", j)
    return j, idx[j:k]


def build_page(title, lead, groups, items):
    parts = []
    if len(groups) > 1:
        for gkey, gname in groups.items():
            sub = [it for it in items if it[0].split("/")[0] == gkey]
            if not sub:
                continue
            parts.append("<h2>%s（%d 项）</h2>" % (html.escape(gname), len(sub)))
            parts.append('<ol class="items">')
            for href, t in sub:
                parts.append(
                    '  <li><a href="../%s">%s</a><span class="desc">%s</span></li>'
                    % (
                        html.escape(href),
                        html.escape(t),
                        html.escape(get_meta_desc(href)),
                    )
                )
            parts.append("</ol>")
    else:
        parts.append("<h2>全部条目（%d 项）</h2>" % len(items))
        parts.append('<ol class="items">')
        for href, t in items:
            parts.append(
                '  <li><a href="../%s">%s</a><span class="desc">%s</span></li>'
                % (html.escape(href), html.escape(t), html.escape(get_meta_desc(href)))
            )
        parts.append("</ol>")
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>{css}</style>
</head>
<body>
<header class="topbar"><nav><a href="../index.html">自动控制仿真系统</a> › <span>{title}</span></nav></header>
<main class="wrap">
<h1>{title}</h1>
<p class="lead">{lead}</p>
{body}
</main>
<footer>自动控制仿真系统 · 海事电气与自动化仿真教学平台 · <a href="../index.html">返回首页</a></footer>
</body>
</html>
""".format(
        title=html.escape(title), css=CSS, lead=html.escape(lead), body="\n".join(parts)
    )


def main():
    idx = io.open(os.path.join(ROOT, "index.html"), encoding="utf-8", newline="").read()
    os.makedirs(os.path.join(ROOT, "topics"), exist_ok=True)

    # 1) 生成专题页
    for sec_id, fname, h1, lead, groups in SECTIONS:
        pos, cards_html = section_cards(idx, sec_id)
        if pos < 0:
            print("MISS section", sec_id)
            continue
        items = []
        for href, text in CARD_RE.findall(cards_html):
            items.append((href, re.sub(r"\s+", " ", strip_tags(text)).strip()))
        if not items:
            continue
        order = list(groups.keys())
        items.sort(
            key=lambda x: (
                order.index(x[0].split("/")[0]) if x[0].split("/")[0] in order else 99
            )
        )
        page = build_page(h1, lead, groups, items)
        io.open(
            os.path.join(ROOT, "topics", fname + ".html"),
            "w",
            encoding="utf-8",
            newline="\n",
        ).write(page)
        print("topics/%s.html" % fname, len(items), "项")

    # 2) 首页：删除旧的 section-more 段落，然后在每个分区 .links 的闭合 </div> 之后（最后一排卡片下方）插入
    #    链接样式写在 index.html 的 CSS 里（.section-more），与 .links 等宽左对齐（左下角）。
    import re as _re

    idx = _re.sub(r'[ \t]*<p class="section-more"[\s\S]*?</p>[ \t]*\n?', "", idx)
    # 归一化：上一版把 <div class="page"> 与 <div class="links"> 挤在同一行，这里拆回两行
    idx = _re.sub(
        r'(class="page[^"]*")><div class="links">', r'\1>\n<div class="links">', idx
    )

    for sec_id, fname, h1, lead, groups in SECTIONS:
        pos, cards_html = section_cards(idx, sec_id)
        if pos < 0:
            continue
        end_of_cards = pos + len(cards_html)
        close = idx.find("</div>", end_of_cards)
        if close < 0:
            continue
        n = len(CARD_RE.findall(cards_html))
        link = (
            '\n<p class="section-more"><a href="topics/%s.html">查看「%s」专题页（%d 项）→</a></p>'
            % (fname, html.escape(h1), n)
        )
        ins = close + len("</div>")
        idx = idx[:ins] + link + idx[ins:]

    io.open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8", newline="").write(
        idx
    )
    print("index.html 已加专题页链接")


if __name__ == "__main__":
    main()
