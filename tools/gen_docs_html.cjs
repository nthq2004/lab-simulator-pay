#!/usr/bin/env node
/* 把各分区的实验文档（docs 子目录下的 .md）渲染成可被搜索引擎收录的静态 HTML 页：
 *   <zone>/docs/<name>.md  →  <zone>/docs/<name>.html
 * 同时输出 TEMP 下的 _doc_render.json（供 gen_doc_inline.py 预渲染进仿真页使用）。
 *
 * 用法： node tools/gen_docs_html.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const OUT_MAP = path.join(process.env.TEMP || '/tmp', '_doc_render.json');

// marked（UMD，用 Function 包一层避免其 exports 检测在 Node 下异常）
const code = fs.readFileSync(path.join(ROOT, 'lib', 'marked.min.js'), 'utf8');
const mod = { exports: {} };
new Function('module', 'exports', code + '\n;return module.exports;')(mod, mod.exports);
const marked = mod.exports;
const parse = marked.parse;

const TOPIC = {
  chief: ['chief', '大管轮评估项目'],
  third: ['third', '三管轮评估项目'],
  ethird: ['ethird', '电子员评估项目'],
  motor: ['electrical', '电子电气技能库'],
  elec: ['electrical', '电子电气技能库'],
  transmitter: ['automation', '自动化技能库'],
  control: ['automation', '自动化技能库'],
};

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function plain(md) {
  return md
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`#>|~]/g, '')
    .replace(/^\s*[-+*]\s+/gm, '')
    .replace(/\s+/g, ' ')
    .trim();
}
function clip(s, n = 130) {
  if (s.length <= n) return s;
  const cut = s.slice(0, n);
  const i = Math.max(cut.lastIndexOf('。'), cut.lastIndexOf('，'), cut.lastIndexOf('；'));
  return (i > n * 0.5 ? cut.slice(0, i + 1) : cut) + '…';
}

const CSS = `
*{box-sizing:border-box}
body{margin:0;background:#f8f5ee;color:#333a42;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif;line-height:1.9}
a{color:#21618c}
.topbar{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.95);border-bottom:1px solid #e0d8c0;padding:10px 20px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;font-size:14px}
.crumb{color:#8a8270}
.crumb a{color:#1a5276;text-decoration:none}
.crumb a:hover{text-decoration:underline}
.to-sim{background:#27ae60;color:#fff!important;text-decoration:none;padding:6px 16px;border-radius:6px;font-weight:600}
.wrap{max-width:920px;margin:0 auto;padding:26px 22px 60px}
.doc h1{color:#1a5276;border-bottom:3px solid #d4a937;padding-bottom:12px;margin:0 0 24px;font-size:26px;line-height:1.5}
.doc h2{color:#1c6e5a;border-bottom:1px solid #cdc19c;padding-bottom:8px;margin:36px 0 14px;font-size:21px}
.doc h3{color:#7d6608;margin:24px 0 10px;font-size:17px}
.doc p{margin:12px 0;font-size:15px}
.doc img{max-width:100%;border-radius:8px;margin:16px 0;border:1px solid #e2d9bd;background:#fff}
.doc strong{color:#a04000}
.doc code{background:#efe9d8;color:#7d3a1c;padding:2px 6px;border-radius:4px;font-size:13px}
.doc pre{background:#f2ecdb;border:1px solid #e0d8b6;padding:16px;border-radius:8px;overflow:auto}
.doc pre code{background:transparent;padding:0}
.doc table{width:100%;border-collapse:collapse;margin:16px 0}
.doc td,.doc th{border:1px solid #d5cdb8;padding:10px 14px;text-align:left;font-size:14px}
.doc th{background:#efe9da;color:#4a4a3a;font-weight:600}
.doc ul,.doc ol{padding-left:26px;margin:12px 0}
.doc li{margin:6px 0}
.doc blockquote{border-left:4px solid #c8a95c;padding:12px 20px;background:#f3ecdb;border-radius:0 8px 8px 0;margin:16px 0;color:#5c5542}
.doc hr{border:none;border-top:1px solid #e0d8c0;margin:28px 0}
.related{margin-top:44px;padding-top:18px;border-top:1px solid #e0d8c0}
.related h2{font-size:18px;color:#1a5276;margin:0 0 10px}
.related ul{padding-left:22px;margin:0}
.related li{margin:6px 0;font-size:14px}
footer{max-width:920px;margin:0 auto;padding:0 22px 40px;color:#8a8270;font-size:13px}
`;

function walk(dir, out) {
  for (const name of fs.readdirSync(dir)) {
    if (name.startsWith('.')) continue;
    const p = path.join(dir, name);
    const st = fs.statSync(p);
    if (st.isDirectory()) {
      if (['.git', 'node_modules', 'tools', 'lib', 'workers', '.agents'].includes(name)) continue;
      walk(p, out);
    } else out.push(p);
  }
}

const all = [];
walk(ROOT, all);

// 各分区的仿真页 title → 相对路径（用于从文档页跳回仿真）
const titleToPage = {};
for (const p of all) {
  if (!p.endsWith('.html')) continue;
  const rel = path.relative(ROOT, p).replace(/\\/g, '/');
  if (rel.includes('/docs/') || rel.endsWith('_bak.html')) continue;
  const t = fs.readFileSync(p, 'utf8');
  const m = t.match(/<title>([^<]*)<\/title>/);
  if (m) titleToPage[(rel.split('/')[0]) + '|' + m[1].trim()] = rel;
}

const docs = all.filter(p => { const rel = path.relative(ROOT, p).replaceAll(String.fromCharCode(92), '/'); return p.endsWith('.md') && rel.includes('/docs/') && TOPIC[rel.split('/')[0]] !== undefined; });
const byZone = {};
for (const p of docs) {
  const rel = path.relative(ROOT, p).replace(/\\/g, '/');
  byZone[rel.split('/')[0]] = byZone[rel.split('/')[0]] || [];
  byZone[rel.split('/')[0]].push(rel);
}

const map = {};
let made = 0;

for (const mdPath of docs) {
  const rel = path.relative(ROOT, mdPath).replace(/\\/g, '/');
  const zone = rel.split('/')[0];
  const stem = path.basename(mdPath, '.md');
  const outRel = rel.replace(/\.md$/, '.html');
  const md = fs.readFileSync(mdPath, 'utf8');

  const h1 = (md.match(/^#\s+(.+)$/m) || [])[1] || stem;
  const title = h1.replace(/\s+/g, ' ').trim();
  const desc = clip(plain(md.replace(/^#\s+.+$/m, '')));
  const mdFixed = md.replace(/]\(images\//g, '](docs-img/');
  const html = parse(mdFixed);

  const topic = TOPIC[zone] || ['index', '专题'];
  const simRel = titleToPage[(zone + '|' + stem)] || '';
  const simHref = simRel ? '../' + simRel.split('/').pop().replace(/\.html$/, '') : '';
  const simTitle = simRel ? stem : '';

  // 同分区其它文档（最多 4 条，循环取后几条，保证稳定）
  const peers = (byZone[zone] || []).filter(x => x !== rel);
  let start = peers.indexOf(rel);
  if (start < 0) start = peers.findIndex(x => x.includes(stem));
  const related = [];
  for (let k = 1; k <= Math.min(4, peers.length); k++) {
    const r = peers[(Math.max(0, start) + k) % peers.length];
    const nm = path.basename(r, '.md');
    related.push({ href: './' + encodeURIComponent(nm), title: nm });
  }

  const relatedHtml = [
    simRel ? `<li><a href="${simHref}">${esc(simTitle)}（交互式仿真）</a></li>` : '',
    ...related.map(r => `<li><a href="${r.href}">${esc(r.title)}</a></li>`),
  ].filter(Boolean).join('\n      ');

  const page = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>${esc(title)}</title>
<meta name="description" content="${esc(desc)}">
<style>${CSS}</style>
</head>
<body>
<header class="topbar">
  <nav class="crumb"><a href="../../">自动控制仿真系统</a> › <a href="../../topics/${topic[0]}">${esc(topic[1])}</a> › <span>${esc(title)}</span></nav>
  ${simRel ? `<a class="to-sim" href="${simHref}">▶ 打开对应仿真</a>` : ''}
</header>
<main class="wrap">
  <article class="doc">
${html}
  </article>
  <aside class="related">
    <h2>相关仿真与文档</h2>
    <ul>
      ${relatedHtml}
    </ul>
  </aside>
</main>
<footer>自动控制仿真系统 · 海事电气与自动化仿真教学平台 · 本文档对应交互式仿真：${esc(title)}</footer>
</body>
</html>
`;
  fs.writeFileSync(path.join(ROOT, outRel), page, 'utf8');
  map[zone + '|' + stem] = html;
  if (!(stem in map)) map[stem] = html;
  made++;
}

fs.writeFileSync(OUT_MAP, JSON.stringify(map), 'utf8');
console.log('docs html generated:', made, '→', OUT_MAP);
