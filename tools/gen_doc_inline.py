#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B5 / C10：把实验文档预渲染进仿真页的 #docContent，并在页面加 <noscript> 摘要。

做三件事（幂等，可反复运行）：
  1) 用 tools/gen_docs_html.cjs 生成好的 _doc_render.json（stem → HTML），
     替换 #docContent 里的占位符「加载实验文档中…」→ 文档正文整段内联（带 <!--doc-inline--> 标记）；
     这样不执行 JS 也能被搜索引擎读到全文；用户点「实验文档」时 JS 会再次 fetch 覆盖，无副作用。
  2) 在内联文档末尾追加「相关链接」：本文网页版（docs/<title>.html）、所属专题页、同分区相关仿真。
  3) 在 <body> 开头插入 <noscript> 面包屑 + 摘要 + 链接（带 <!--noscript--> 标记，重跑时替换）。

用法： python tools/gen_doc_inline.py
"""

import io
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_PATH = os.path.join(os.environ.get("TEMP", "/tmp"), "_doc_render.json")

SKIP_DIRS = {
    ".git",
    ".agents",
    ".wrangler",
    "node_modules",
    "workers",
    "lib",
    "tools",
    "assets",
    "temp",
}
SKIP_FILES = {"admin.html", "404.html"}

TOPIC = {
    "chief": ("chief", "大管轮评估项目"),
    "third": ("third", "三管轮评估项目"),
    "ethird": ("ethird", "电子员评估项目"),
    "motor": ("electrical", "电子电气技能库"),
    "elec": ("electrical", "电子电气技能库"),
    "transmitter": ("automation", "自动化技能库"),
    "control": ("automation", "自动化技能库"),
}

INLINE_START = "<!--doc-inline:start-->"
INLINE_END = "<!--doc-inline:end-->"
NS_ATTR = 'data-doc-noscript="1"'
NS_RE = re.compile(
    r"<noscript[^>]*" + re.escape(NS_ATTR) + r"[^>]*>.*?</noscript>\s*", re.S
)

INLINE_RE = re.compile(
    r'(<div id="docContent">\s*)<div class="doc-inline"[^>]*>.*?</div>\s*(</div>)',
    re.S,
)
PLACEHOLDER = '<p style="text-align:center;color:#9a937f;padding:60px 0;font-size:15px;">加载实验文档中...</p>'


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
    return pages


def esc(s):
    return (
        s.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def main():
    if not os.path.exists(MAP_PATH):
        raise SystemExit("缺少 %s，请先运行 node tools/gen_docs_html.cjs" % MAP_PATH)
    rendered = json.load(io.open(MAP_PATH, encoding="utf-8"))

    pages = page_list()
    docs_by_zone = {}
    for f in pages:
        if "/docs/" in f:
            docs_by_zone.setdefault(f.split("/")[0], set()).add(f.split("/")[-1][:-5])

    changed = 0
    skipped = []
    for rel in pages:
        path = os.path.join(ROOT, rel)
        raw = io.open(path, "r", encoding="utf-8", errors="replace", newline="").read()
        if 'id="docView"' not in raw:
            continue

        m = re.search(r"<title>([^<]*)</title>", raw)
        if not m:
            continue
        title = m.group(1).strip()
        zone = rel.split("/")[0] if "/" in rel else ""
        rkey = zone + "|" + title
        if rkey not in rendered and title not in rendered:
            skipped.append(rel)
            continue
        topic_file, topic_name = TOPIC.get(zone, ("index", "专题"))
        depth = rel.count("/")

        # 处理文档图片路径：与 docview JS 的改写保持一致（docs-img/ → docs/docs-img/）
        body = rendered.get(rkey, rendered.get(title))
        body = body.replace('src="docs-img/', 'src="docs/docs-img/').replace(
            "src='docs-img/", "src='docs/docs-img/"
        )
        body = body.replace('src="images/', 'src="docs/docs-img/').replace(
            "src='images/", "src='docs/docs-img/"
        )

        doc_href = "docs/" + title
        doc_exists = title in docs_by_zone.get(zone, set())
        topic_href = ("../" if depth else "") + "topics/" + topic_file
        home_href = ("../" * depth) or "./"

        # 同分区相关仿真（最多 4 个）
        rel_sims = []
        fixed = [
            r
            for r in pages
            if r.startswith(zone + "/")
            and "/docs/" not in r
            and r != rel
            and r.endswith(".html")
        ]
        for r in fixed[:4]:
            _rs = os.path.relpath(
                os.path.join(ROOT, r), os.path.dirname(path)
            ).replace(os.sep, "/")
            if _rs.endswith(".html"):
                _rs = _rs[:-5]
            rel_sims.append(_rs)

        rel_links = []
        if doc_exists:
            rel_links.append(
                '<a href="%s">本文网页版（实验文档全文）</a>' % esc(doc_href)
            )
        rel_links.append('<a href="%s">%s</a>' % (esc(topic_href), esc(topic_name)))
        for r in rel_sims[:3]:
            nm = os.path.basename(r)
            if nm.endswith(".html"):
                nm = nm[:-5]
            rel_links.append('<a href="%s">%s</a>' % (esc(r), esc(nm)))

        inline = (
            '<div class="doc-inline" data-doc-inline="1">\n%s\n<hr>\n'
            '<p style="font-size:14px;color:#6b6250;margin-top:14px;">相关链接：%s</p>\n</div>'
            % (body, " · ".join(rel_links))
        )

        # 1) 替换旧的 inline 块 或 占位符
        if INLINE_RE.search(raw):
            new = INLINE_RE.sub(
                lambda mm: mm.group(1) + inline + "\n    " + mm.group(2), raw, count=1
            )
        elif PLACEHOLDER in raw:
            new = raw.replace(PLACEHOLDER, inline, 1)
        else:
            skipped.append(rel + "(no placeholder)")
            continue

        # 2) noscript：先删后插到 <body> 之后
        new = NS_RE.sub("", new)
        desc_m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', new)
        desc = desc_m.group(1) if desc_m else title
        ns = (
            '<noscript %s><div style="padding:10px 16px;background:#fff;color:#333;font-size:14px;line-height:1.8;border-bottom:1px solid #ddd;">'
            '<div>当前位置：<a href="%s">首页</a> › <a href="%s">%s</a> › <span>%s</span></div>'
            '<p style="margin:6px 0 0">%s</p>'
            '<p style="margin:6px 0 0">相关：%s</p></div></noscript>\n'
            % (
                NS_ATTR,
                home_href,
                esc(topic_href),
                esc(topic_name),
                esc(title),
                esc(desc),
                " · ".join(
                    '<a href="%s">%s</a>' % (a, b)
                    for a, b in [
                        (
                            esc(doc_href) if doc_exists else esc(topic_href),
                            "实验文档" if doc_exists else topic_name,
                        )
                    ]
                ),
            )
        )

        bm = re.search(r"<body[^>]*>\s*", new)
        if bm:
            new = new[: bm.end()] + ns + new[bm.end() :]

        if new != raw:
            io.open(path, "w", encoding="utf-8", newline="").write(new)
            changed += 1

    print("处理仿真页: %d，已修改: %d" % (len(pages), changed))
    if skipped:
        print("跳过: %d" % len(skipped), skipped[:5])


if __name__ == "__main__":
    main()
