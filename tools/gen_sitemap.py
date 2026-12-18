#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成站点地图 sitemap.xml、robots.txt，并同步各页面的 canonical 链接。

用法：
    python tools/gen_sitemap.py                 # 用默认站点地址（https://wangaijun.click/）
    python tools/gen_sitemap.py https://xxx/    # 指定站点地址
    python tools/gen_sitemap.py --no-canonical  # 只出 sitemap/robots，不动页面

规则：
    * 收录仓库内全部 *.html 页面，排除 *_bak.html（注入脚本的备份）、admin.html（管理后台）、
      404.html（错误页，带 noindex）
      以及 .agents / workers / lib / tools / node_modules 等非站点目录；
    * <lastmod> 取该文件最后一次 git 提交日期，取不到时用文件修改时间；
    * 首页 priority=1.0，其余 0.8；不写 changefreq（搜索引擎已忽略，避免给出不实信息）；
    * 规范地址用 Cloudflare Pages 的干净 URL：index.html → /，其它 x.html → /x；
    * canonical 与 sitemap 的 <loc> 保持完全一致（同一脚本生成，避免两边漂移）；
      页面若已有 canonical 则就地改写，没有则插到 </head> 前。
"""

import io
import os
import re
import subprocess
import sys
from urllib.parse import quote

DEFAULT_BASE = "https://wangaijun.click/"

_args = [a for a in sys.argv[1:] if not a.startswith("--")]
_flags = {a for a in sys.argv[1:] if a.startswith("--")}
WRITE_CANONICAL = "--no-canonical" not in _flags

BASE = (_args[0] if _args else DEFAULT_BASE).rstrip("/") + "/"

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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CANON_RE = re.compile(r'<link\b[^>]*\brel=["\']canonical["\'][^>]*>[ \t]*', re.I)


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


def canonical_for(rel):
    """页面相对路径 → 规范 URL（与 sitemap <loc> 完全一致）。

    Cloudflare Pages 对目录首页会把 /x/index 308 重定向到 /x/，
    所以 xxx/index.html 统一写成目录形式 /x/。
    """
    if rel == "index.html":
        return BASE
    if rel.endswith("/index.html"):
        return BASE + quote(rel[: -len("index.html")], safe="/")
    return BASE + quote(rel[:-5] if rel.endswith(".html") else rel, safe="/")


def sync_canonical(rel, url):
    """就地写入/更新 canonical，保留原文件换行与编码。"""
    path = os.path.join(ROOT, rel)
    try:
        raw = io.open(path, "r", encoding="utf-8", newline="").read()
    except Exception as e:
        return "read-error: %s" % e

    tag = '<link rel="canonical" href="%s">' % url
    if CANON_RE.search(raw):
        new = CANON_RE.sub(tag, raw, count=1)
    else:
        m = re.search(r"([ \t]*)</head>", raw, re.I)
        if not m:
            return "no-head"
        indent = m.group(1) or ""
        new = raw[: m.start()] + indent + tag + "\n" + raw[m.start() :]

    if new == raw:
        return "unchanged"
    io.open(path, "w", encoding="utf-8", newline="").write(new)
    return "written"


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
        loc = canonical_for(rel)
        # 取 git 提交日期与文件修改日期中较晚者：页面刚改、尚未提交时也能给出准确 lastmod
        last = max(
            [d for d in (git_date(rel), mtime_date(os.path.join(ROOT, rel))) if d]
        )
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

    print("sitemap.xml: %d 个页面（%s）" % (len(pages), BASE))
    print("robots.txt: Sitemap -> %ssitemap.xml" % BASE)

    if WRITE_CANONICAL:
        stats = {}
        for rel in pages:
            st = sync_canonical(rel, canonical_for(rel))
            stats[st] = stats.get(st, 0) + 1
        print(
            "canonical:", ", ".join("%s=%d" % (k, v) for k, v in sorted(stats.items()))
        )

    for p in pages[:5]:
        print("  " + canonical_for(p))


if __name__ == "__main__":
    main()
