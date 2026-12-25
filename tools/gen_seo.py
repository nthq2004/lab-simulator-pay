#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给站内每个页面补全 SEO 元信息（description / keywords / Open Graph / Twitter）。

用法：
    python tools/gen_seo.py              # 写入（已存在 description 的页面保留其原文）
    python tools/gen_seo.py --dry-run    # 只看会改哪些页面
    python tools/gen_seo.py --force      # 连已有的人工 description 一起覆盖

做法：
    * 与 gen_sitemap.py 使用同一套页面清单与规范 URL 规则（index.html → /，x.html → /x）；
    * 生成内容包在 <!-- seo:start --> … <!-- seo:end --> 之间，重跑时整块替换，幂等；
    * 页面 head 里已有人工写的 <meta name="description"> 时，不带 --force 就不覆盖，
      Open Graph / Twitter 的 description 直接复用该原文；
    * admin.html、404.html 不参与 SEO，改为写入 <meta name="robots" content="noindex,nofollow">；
    * 保留原文件的换行风格与编码。
"""

import html as html_mod
import io
import json
import os
from urllib.parse import quote
import re
import sys

BASE = "https://wangaijun.click/"
SITE_NAME = "自动控制仿真系统"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_DESC = 118

SKIP_DIRS = {
    ".git",
    ".agents",
    ".wrangler",
    ".ruff_cache",
    "node_modules",
    "workers",
    "lib",
    "tools",
    "assets",
    "temp",
}
SKIP_FILES = {"admin.html", "404.html"}
NOINDEX_FILES = ("admin.html", "404.html")

# 分区 → (分区名, 分区描述, 关键词)
ZONES = {
    "motor": (
        "船舶电机与电气控制",
        "三相异步电动机起动、正反转、降压起动与保护电路的交互仿真与故障排查。",
        "船舶电机,电动机控制,三相异步电动机,接触器,继电器,控制电路",
    ),
    "chief": (
        "大管轮评估项目",
        "轮机工程大管轮适任评估的交互仿真：主机遥控、发电机负荷分配、起动失败与安全保护等实操训练。",
        "大管轮,轮机工程,船舶主机,适任评估",
    ),
    "third": (
        "三管轮评估项目",
        "轮机工程三管轮适任评估的交互仿真：分油机、辅锅炉、空压机、泵系与船舶电站等设备操作训练。",
        "三管轮,轮机工程,船舶辅机,适任评估",
    ),
    "ethird": (
        "电子电气评估项目",
        "船舶电子电气员适任评估的交互仿真：发电机保护、配电板、电气仪表与故障排查训练。",
        "电子电气员,船舶电气,配电板,适任评估",
    ),
    "transmitter": (
        "变送器技能库",
        "压力、温度、差压变送器的测量原理、校准与故障排查交互仿真。",
        "变送器,压力变送器,温度变送器,差压变送器,校准,故障排查",
    ),
    "elec": (
        "电工仪表技能库",
        "指针式与数字式万用表的测量原理、量程选择与读数训练。",
        "万用表,电工仪表,电压测量,电流测量,电阻测量",
    ),
    "control": (
        "自动控制技能库",
        "PID 调节、执行器、气动控制与双位控制的交互仿真训练。",
        "自动控制,PID,调节阀,执行器,气动控制",
    ),
}

SEO_OPEN = "<!-- seo:start -->"
SEO_CLOSE = "<!-- seo:end -->"
SEO_BLOCK_RE = re.compile(
    re.escape(SEO_OPEN) + r".*?" + re.escape(SEO_CLOSE) + r"[ \t]*\r?\n?", re.S
)
DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']*)["\'][^>]*>', re.I
)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
HEAD_END_RE = re.compile(r"([ \t]*)</head>", re.I)


def page_list():
    pages = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = os.path.relpath(dirpath, ROOT).replace(os.sep, "/")
        top = rel_dir.split("/")[0] if rel_dir != "." else ""
        if top in SKIP_DIRS:
            dirnames[:] = []
            continue
        dirnames[:] = [
            d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
        ]
        for fn in filenames:
            if not fn.endswith(".html"):
                continue
            if fn.endswith("_bak.html") or fn in SKIP_FILES:
                continue
            pages.append(
                (fn if rel_dir == "." else rel_dir + "/" + fn).replace(os.sep, "/")
            )
    pages.sort(key=lambda p: (p != "index.html", p.count("/"), p))
    return pages


def url_for(rel):
    """与 gen_sitemap.canonical_for 保持同一规则：xxx/index.html → /x/。"""
    if rel == "index.html":
        return BASE
    if rel.endswith("/index.html"):
        return BASE + quote(rel[: -len("index.html")], safe="/")
    return BASE + quote(rel[:-5] if rel.endswith(".html") else rel, safe="/")


def zone_of(rel):
    top = rel.split("/")[0] if "/" in rel else ""
    return ZONES.get(top)


def clean_title(title):
    return re.sub(r"^[\s\d.、\-]+", "", title).strip()


def clip(text, limit=MAX_DESC):
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in ("。", "，", "；", "、", "：", " "):
        i = cut.rfind(sep)
        if i >= int(limit * 0.6):
            return cut[: i + 1]
    return cut + "…"


def describe(title, rel):
    zone = zone_of(rel)
    if zone:
        zone_name, zone_desc, _ = zone
        text = "%s。%s：%s" % (title, zone_name, zone_desc)
    else:
        text = (
            "%s。海事电气与自动化仿真教学系统，提供压力变送器、温度变送器、PID 调节器与万用表等"
            "船舶自动化设备的交互式仿真教学与故障排除训练。" % title
        )
    # 太短的描述补充站点定位，避免在搜索结果里显得单薄
    if len(text) < 90 and "自动演示" not in text:
        text += "海事仿真教学，含自动演示与实验文档。"
    return clip(text)


def keywords_for(title, rel):
    zone = zone_of(rel)
    base = "海事,轮机工程,船舶电气,自动化,仿真教学"
    parts = [base]
    if zone:
        parts.append(zone[2])
    t = re.sub(r"[,，、;；]+", " ", clean_title(title)).strip()
    if t:
        parts.append(t)
    return ",".join(parts)


def esc(s):
    return (
        s.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


TOPIC_BY_ZONE = {
    "chief": ("大管轮评估项目", "chief"),
    "third": ("三管轮评估项目", "third"),
    "ethird": ("电子员评估项目", "ethird"),
    "transmitter": ("自动化技能库", "automation"),
    "control": ("自动化技能库", "automation"),
    "motor": ("电子电气技能库", "electrical"),
    "elec": ("电子电气技能库", "electrical"),
}


def _json_script(obj):
    s = json.dumps(obj, ensure_ascii=False)
    return s.replace("</", "<" + "\\" + "/")


def ld_for(rel, title, desc, url):
    """JSON-LD：BreadcrumbList + LearningResource / Article（首页为 WebSite + Organization）。"""
    base = BASE.rstrip("/")
    if rel == "index.html":
        data = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebSite",
                    "@id": base + "/#website",
                    "name": SITE_NAME,
                    "url": base + "/",
                    "description": desc,
                    "inLanguage": "zh-CN",
                },
                {
                    "@type": "Organization",
                    "@id": base + "/#org",
                    "name": SITE_NAME,
                    "url": base + "/",
                },
            ],
        }
        return _json_script(data)

    zone = zone_of(rel)
    items = [
        {
            "@type": "ListItem",
            "position": 1,
            "name": "自动控制仿真系统",
            "item": base + "/",
        }
    ]
    pos = 2
    if zone and rel.split("/")[0] in TOPIC_BY_ZONE:
        tname, tfile = TOPIC_BY_ZONE[rel.split("/")[0]]
        items.append(
            {
                "@type": "ListItem",
                "position": pos,
                "name": tname,
                "item": base + "/topics/" + tfile + ".html",
            }
        )
        pos += 1
    items.append({"@type": "ListItem", "position": pos, "name": title, "item": url})
    bc = {"@type": "BreadcrumbList", "itemListElement": items}

    is_doc = "/docs/" in rel
    is_topic = rel.startswith("topics/")
    if is_doc:
        main = {
            "@type": "Article",
            "headline": title,
            "description": desc,
            "url": url,
            "inLanguage": "zh-CN",
            "articleSection": (zone[0] if zone else "实验文档"),
            "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": base + "/"},
        }
    elif is_topic:
        main = {
            "@type": "CollectionPage",
            "name": title,
            "description": desc,
            "url": url,
            "inLanguage": "zh-CN",
        }
    elif zone:
        main = {
            "@type": "LearningResource",
            "name": title,
            "description": desc,
            "url": url,
            "inLanguage": "zh-CN",
            "learningResourceType": "交互式仿真实验",
            "educationalLevel": "职业教育",
            "teaches": title,
            "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": base + "/"},
        }
    else:
        main = {
            "@type": "WebPage",
            "name": title,
            "description": desc,
            "url": url,
            "inLanguage": "zh-CN",
        }

    return _json_script({"@context": "https://schema.org", "@graph": [bc, main]})


def build_block(title, desc, kw, url, include_desc=True, ld=None):
    lines = [SEO_OPEN]
    if include_desc:
        lines.append('<meta name="description" content="%s">' % esc(desc))
    lines += [
        '<meta name="keywords" content="%s">' % esc(kw),
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="%s">' % SITE_NAME,
        '<meta property="og:locale" content="zh_CN">',
        '<meta property="og:title" content="%s">' % esc(title),
        '<meta property="og:description" content="%s">' % esc(desc),
        '<meta property="og:url" content="%s">' % url,
        '<meta name="twitter:card" content="summary">',
        '<meta name="twitter:title" content="%s">' % esc(title),
        '<meta name="twitter:description" content="%s">' % esc(desc),
    ]
    if ld:
        lines.append('<script type="application/ld+json">%s</script>' % ld)
    # 访问人次统计：每个页面加载 /visit.js，向 Worker 上报一次访问（首页显示总/今日访问人次）
    lines.append('<script src="/visit.js" defer></script>')
    lines.append(SEO_CLOSE)
    return "\n".join(lines)


def process(rel, dry_run=False, force=False):
    path = os.path.join(ROOT, rel)
    raw = io.open(path, "r", encoding="utf-8", errors="replace", newline="").read()

    had_block = bool(SEO_BLOCK_RE.search(raw))
    stripped = SEO_BLOCK_RE.sub("", raw)

    m_title = TITLE_RE.search(stripped)
    if not m_title:
        return ("skip-no-title", raw)
    title = re.sub(r"\s+", " ", m_title.group(1)).strip()

    url = url_for(rel)
    manual = DESC_RE.search(stripped)
    if manual and not force:
        # 人工 description 取自 HTML 属性原文（可能已含 &amp; 等实体），先还原一次，避免写入 og/twitter/JSON-LD 时二次转义
        desc = html_mod.unescape(manual.group(1).strip())
        include_desc = False
    else:
        desc = describe(title, rel)
        include_desc = True

    block = build_block(
        title,
        desc,
        keywords_for(title, rel),
        url,
        include_desc,
        ld_for(rel, title, desc, url),
    )
    head_end = HEAD_END_RE.search(stripped)
    if not head_end:
        return ("skip-no-head", raw)

    indent = head_end.group(1) or ""
    new = (
        stripped[: head_end.start()]
        + indent
        + block
        + "\n"
        + stripped[head_end.start() :]
    )
    if new == raw:
        return ("unchanged", raw)
    if not dry_run:
        io.open(path, "w", encoding="utf-8", newline="").write(new)
    return ("updated-block" if had_block else "added", raw)


def process_noindex(rel, dry_run=False):
    """admin.html：明确告知搜索引擎不要收录。"""
    path = os.path.join(ROOT, rel)
    raw = io.open(path, "r", encoding="utf-8", errors="replace", newline="").read()
    if re.search(r'<meta[^>]+name=["\']robots["\']', raw, re.I):
        return "unchanged", raw
    m = HEAD_END_RE.search(raw)
    if not m:
        return "skip-no-head", raw
    tag = '<meta name="robots" content="noindex,nofollow">'
    new = raw[: m.start()] + (m.group(1) or "") + tag + "\n" + raw[m.start() :]
    if not dry_run:
        io.open(path, "w", encoding="utf-8", newline="").write(new)
    return "noindex-added", raw


def main():
    dry_run = "--dry-run" in sys.argv
    force = "--force" in sys.argv

    pages = page_list()
    stats = {}
    no_desc = []
    for rel in pages:
        st, raw = process(rel, dry_run, force)
        stats[st] = stats.get(st, 0) + 1
        if st.startswith("skip"):
            no_desc.append(rel)

    for _name in NOINDEX_FILES:
        if os.path.exists(os.path.join(ROOT, _name)):
            st, _ = process_noindex(_name, dry_run)
            stats["%s:%s" % (_name, st)] = stats.get("%s:%s" % (_name, st), 0) + 1

    print("页面数: %d%s" % (len(pages), "（dry-run，未写入）" if dry_run else ""))
    for k in sorted(stats):
        print("  %-22s %d" % (k, stats[k]))
    if no_desc:
        print("未处理的页面:", no_desc[:10])


if __name__ == "__main__":
    main()
