#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成站点地图 sitemap.xml（以及 robots.txt）。

用法：
    python tools/gen_sitemap.py                 # 用默认站点地址
    python tools/gen_sitemap.py https://xxx/    # 指定站点地址

规则：
    * 收录仓库内全部 *.html 页面，排除 *_bak.html（注入脚本的备份）、admin.html（管理后台）
      以及 .agents / workers / lib / tools / node_modules 等非站点目录；
    * <lastmod> 取该文件最后一次 git 提交日期，取不到时用文件修改时间；
    * 首页 priority=1.0，其余 0.8；不写 changefreq（搜索引擎已忽略，避免给出不实信息）。
"""

import io
import os
import re
import subprocess
import sys

BASE = (
    sys.argv[1] if len(sys.argv) > 1 else "https://lab-simulator-pay.pages.dev/"
).rstrip("/") + "/"

SKIP_DIRS = {
    ".git",
    ".agents",
    ".wrangler",
    ".ruff_cache",
    "node_modules",
    "workers",
    "lib",
    "tools",
    "docs",
    "assets",
    "temp",
}
SKIP_FILES = {"admin.html"}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git_date(path):
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cI", "--", path],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout.strip()
        return out[:10] if out else None
    except Exception:
        return None


def mtime_date(path):
    import datetime

    return datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def main():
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
            rel = (fn if rel_dir == "." else rel_dir + "/" + fn).replace(os.sep, "/")
            pages.append(rel)

    pages.sort(key=lambda p: (p != "index.html", p.count("/"), p))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for rel in pages:
        # Cloudflare Pages 走"干净 URL"：/x.html 会 308 跳到 /x，故 sitemap 直接给无扩展名的规范地址
        if rel == "index.html":
            loc = BASE
        else:
            loc = BASE + (rel[:-5] if rel.endswith(".html") else rel)
        last = git_date(rel) or mtime_date(os.path.join(ROOT, rel))
        prio = "1.0" if rel == "index.html" else "0.8"
        lines += [
            "  <url>",
            "    <loc>%s</loc>" % loc,
            "    <lastmod>%s</lastmod>" % last,
            "    <priority>%s</priority>" % prio,
            "  </url>",
        ]
    lines.append("</urlset>")

    out = os.path.join(ROOT, "sitemap.xml")
    io.open(out, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

    robots = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin.html",
        "",
        "Sitemap: %ssitemap.xml" % BASE,
    ]
    io.open(
        os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8", newline="\n"
    ).write("\n".join(robots) + "\n")

    print("sitemap.xml: %d 个页面" % len(pages))
    print("robots.txt: Sitemap -> %ssitemap.xml" % BASE)
    for p in pages[:5]:
        print("  " + (BASE if p == "index.html" else BASE + (p[:-5] if p.endswith(".html") else p)))


if __name__ == "__main__":
    main()
