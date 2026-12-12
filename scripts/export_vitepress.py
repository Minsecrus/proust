#!/usr/bin/env python3
"""
Export translated Proust volumes from single-source-of-truth JSON chunks
into a complete VitePress literary reading site under publish/site/.

Fixes CommonMark CJK punctuation emphasis bugs by converting *...* to <em>...</em>,
renders verse blocks and scene breaks cleanly, and generates live 7-volume progress.

Usage:
  python scripts/export_vitepress.py
  python scripts/export_vitepress.py --include-partial
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "corpus" / "manifest.json"
TITLES_PATH = PROJECT_ROOT / "config" / "titles.json"
CHUNKS_DIR = PROJECT_ROOT / "translations" / "chunks"
SITE_DIR = PROJECT_ROOT / "publish" / "site"
DOCS_DIR = SITE_DIR / "docs"

VOL_META: dict[int, dict[str, str]] = {
    1: {"zh_num": "第一卷", "zh_title": "在斯万家那边", "fr_title": "Du côté de chez Swann"},
    2: {"zh_num": "第二卷", "zh_title": "在花季少女倩影下", "fr_title": "À l’ombre des jeunes filles en fleurs"},
    3: {"zh_num": "第三卷", "zh_title": "盖尔芒特那边", "fr_title": "Le Côté de Guermantes"},
    4: {"zh_num": "第四卷", "zh_title": "所多玛和蛾摩拉", "fr_title": "Sodome et Gomorrhe"},
    5: {"zh_num": "第五卷", "zh_title": "女囚", "fr_title": "La Prisonnière"},
    6: {"zh_num": "第六卷", "zh_title": "失踪的阿尔贝蒂娜", "fr_title": "Albertine disparue"},
    7: {"zh_num": "第七卷", "zh_title": "重现的时光", "fr_title": "Le Temps retrouvé"},
}

PACKAGE_JSON = {
    "name": "proust-zh-site",
    "version": "1.0.0",
    "private": True,
    "type": "module",
    "scripts": {
        "dev": "vitepress dev docs",
        "build": "vitepress build docs",
        "preview": "vitepress preview docs",
    },
    "devDependencies": {
        "vitepress": "^1.6.3",
    },
}

THEME_INDEX_TS = """import DefaultTheme from 'vitepress/theme'
import './custom.css'

export default DefaultTheme
"""

CUSTOM_CSS = """/* Literary book-reading typography for À la recherche du temps perdu */
:root {
  --vp-font-family-base: "Noto Serif CJK SC", "Noto Serif SC", "Source Han Serif SC", "Songti SC", "STSong", Georgia, serif;
  --vp-c-bg: #fbf9f4;
  --vp-c-bg-alt: #f4efe6;
  --vp-c-bg-soft: #f2ede3;
  --vp-c-text-1: #23201c;
  --vp-c-text-2: #5b544b;
  --vp-c-brand-1: #7b4b2a;
  --vp-c-brand-2: #925c37;
  --vp-c-brand-3: #633b20;
  --vp-c-divider: #e4dccf;
}

.dark {
  --vp-c-bg: #191816;
  --vp-c-bg-alt: #211f1c;
  --vp-c-bg-soft: #262320;
  --vp-c-text-1: #e5dfd5;
  --vp-c-text-2: #a89f92;
  --vp-c-brand-1: #d4a373;
  --vp-c-brand-2: #e0b589;
  --vp-c-brand-3: #bc8a58;
  --vp-c-divider: #332f2a;
}

/* Narrow, comfortable literary reading column */
.VPDoc .content-container {
  max-width: 740px !important;
}

.novel-header {
  text-align: center;
  margin: 0.6rem 0 2.4rem;
  padding-bottom: 1.4rem;
  border-bottom: 1px solid var(--vp-c-divider);
}

.novel-header .novel-vol {
  font-size: 0.9rem;
  letter-spacing: 0.14em;
  color: var(--vp-c-text-2);
  margin-bottom: 0.4rem;
}

.novel-header h1 {
  font-size: 1.85rem !important;
  line-height: 1.35 !important;
  font-weight: 600;
  letter-spacing: 0.06em;
  margin: 0 !important;
  border: none !important;
}

.novel-header .novel-sub {
  font-size: 1.05rem;
  color: var(--vp-c-brand-1);
  margin-top: 0.45rem;
  letter-spacing: 0.1em;
}

.novel-header .novel-meta {
  font-size: 0.82rem;
  color: var(--vp-c-text-2);
  margin-top: 0.7rem;
}

.novel-body p {
  font-size: 1.08rem;
  line-height: 1.98;
  text-indent: 2em;
  text-align: justify;
  margin: 0 0 0.85em;
  letter-spacing: 0.015em;
}

.novel-body em {
  font-family: "LXGW WenKai", "STKaiti", "KaiTi", "Kaiti SC", "Libertinus Serif", Georgia, serif;
  font-style: italic;
}

.novel-body .proust-verse {
  margin: 1.35rem 0 1.45rem 2.2rem;
  padding-left: 1rem;
  border-left: 2px solid var(--vp-c-divider);
  font-family: "LXGW WenKai", "STKaiti", "KaiTi", "Kaiti SC", serif;
  font-size: 1.03rem;
  line-height: 1.85;
  color: var(--vp-c-text-1);
}

.novel-body .proust-verse p {
  text-indent: 0;
  margin: 0.12rem 0;
}

.novel-body .proust-subtitle {
  text-align: center;
  text-indent: 0;
  font-weight: 600;
  font-size: 1.1rem;
  color: var(--vp-c-brand-1);
  margin: 1.8rem 0 1rem;
  letter-spacing: 0.08em;
}

.novel-body .scene-break {
  text-align: center;
  text-indent: 0;
  color: var(--vp-c-text-2);
  margin: 2rem 0;
  letter-spacing: 0.8em;
  font-size: 0.9rem;
  user-select: none;
}
"""


def format_inline_html(text: str, strip_outer_italics: bool = False) -> str:
    t = text.strip()
    if strip_outer_italics and len(t) >= 2 and t.startswith("*") and t.endswith("*") and t.count("*") == 2:
        t = t[1:-1]
    parts: list[str] = []
    pos = 0
    for m in re.finditer(r"\*([^*\n]+)\*", t):
        if m.start() > pos:
            parts.append(html.escape(t[pos : m.start()]))
        parts.append(f"<em>{html.escape(m.group(1))}</em>")
        pos = m.end()
    if pos < len(t):
        parts.append(html.escape(t[pos:]))
    return "".join(parts)


def load_unit_data(u_meta: dict[str, Any]) -> tuple[list[dict[str, Any]], int, int]:
    unit = json.loads((PROJECT_ROOT / u_meta["file"]).read_text(encoding="utf-8"))
    total = len(unit["chunks"])
    done = 0
    paras: list[dict[str, Any]] = []
    for ch in unit["chunks"]:
        cp = CHUNKS_DIR / f"{ch['chunk_id']}.json"
        if not cp.exists():
            continue
        cdata = json.loads(cp.read_text(encoding="utf-8"))
        zh_list = cdata.get("polished") or cdata.get("final") or cdata.get("draft")
        if not zh_list or len(zh_list) != len(ch["paragraphs"]):
            raise SystemExit(f"Paragraph count mismatch in {ch['chunk_id']}")
        done += 1
        for fp, zt in zip(ch["paragraphs"], zh_list):
            zt = zt.strip()
            if fp["split_index"] > 0 and paras and paras[-1]["orig_pid"] == fp["orig_pid"]:
                paras[-1]["text"] += zt
            else:
                paras.append(
                    {
                        "orig_pid": fp["orig_pid"],
                        "kind": fp["kind"],
                        "scene_break_before": fp["scene_break_before"],
                        "text": zt,
                    }
                )
    return paras, done, total


def render_unit_page(
    uid: str,
    vol_num: int,
    path_titles: list[str],
    paras: list[dict[str, Any]],
    done: int,
    total: int,
) -> str:
    vol_label = path_titles[0]
    main_title = " · ".join(path_titles[1:]) if len(path_titles) > 1 else vol_label
    heading_main = path_titles[1] if len(path_titles) > 1 else vol_label
    heading_sub = " · ".join(path_titles[2:]) if len(path_titles) > 2 else ""
    char_count = sum(len(p["text"]) for p in paras)
    status_note = f"全章完稿 · {char_count:,} 字" if done == total else f"连载更新中（{done}/{total} 块 · {char_count:,} 字）"

    out: list[str] = [
        "---",
        f"title: {json.dumps(main_title, ensure_ascii=False)}",
        "outline: false",
        "---",
        "",
        '<div class="novel-header">',
        f'  <div class="novel-vol">{html.escape(vol_label)}</div>',
        f"  <h1>{html.escape(heading_main)}</h1>",
    ]
    if heading_sub:
        out.append(f'  <div class="novel-sub">{html.escape(heading_sub)}</div>')
    out.extend(
        [
            f'  <div class="novel-meta">{html.escape(status_note)}</div>',
            "</div>",
            "",
            '<div class="novel-body">',
            "",
        ]
    )

    i = 0
    while i < len(paras):
        p = paras[i]
        if p["scene_break_before"]:
            out.append('<div class="scene-break" aria-hidden="true">✦✦✦</div>')
            out.append("")
        if p["kind"] == "verse":
            out.append('<div class="proust-verse">')
            while i < len(paras) and paras[i]["kind"] == "verse":
                if i > 0 and paras[i]["scene_break_before"] and paras[i - 1]["kind"] == "verse":
                    break
                out.append(f"  <p>{format_inline_html(paras[i]['text'], strip_outer_italics=True)}</p>")
                i += 1
            out.append("</div>")
            out.append("")
            continue
        if p["kind"] == "subtitle":
            out.append(f'<p class="proust-subtitle">{format_inline_html(p["text"])}</p>')
            out.append("")
            i += 1
            continue
        out.append(f"<p>{format_inline_html(p['text'])}</p>")
        out.append("")
        i += 1

    out.append("</div>")
    out.append("")
    return "\n".join(out)


def export_site(include_partial: bool = False) -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    titles_map = json.loads(TITLES_PATH.read_text(encoding="utf-8")).get("units", {})

    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / ".vitepress" / "theme").mkdir(parents=True, exist_ok=True)

    # Write package.json & theme files
    (SITE_DIR / "package.json").write_text(
        json.dumps(PACKAGE_JSON, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (DOCS_DIR / ".vitepress" / "theme" / "index.ts").write_text(THEME_INDEX_TS, encoding="utf-8")
    (DOCS_DIR / ".vitepress" / "theme" / "custom.css").write_text(CUSTOM_CSS, encoding="utf-8")

    # Collect per-volume units & write markdown pages
    sidebar: list[dict[str, Any]] = []
    vol_progress_rows: list[str] = []
    total_done_chunks = 0
    total_all_chunks = 0
    total_published_chars = 0
    published_units = 0
    first_link = "/about"

    for v in range(1, 8):
        v_units = [u for u in manifest["units"] if u["vol_num"] == v]
        meta = VOL_META[v]
        v_done = 0
        v_total = 0
        v_chars = 0
        v_items: list[dict[str, str]] = []
        v_dir = DOCS_DIR / f"vol{v:02d}"

        for u in v_units:
            uid = u["unit_id"]
            paras, done, total = load_unit_data(u)
            v_done += done
            v_total += total
            total_done_chunks += done
            total_all_chunks += total
            if done == 0:
                continue
            if done < total and not include_partial:
                continue

            path_titles = titles_map.get(uid, u["path_titles"])
            label = " · ".join(path_titles[1:]) if len(path_titles) > 1 else uid
            if done < total:
                label += f"（{done}/{total}）"

            v_dir.mkdir(parents=True, exist_ok=True)
            md_content = render_unit_page(uid, v, path_titles, paras, done, total)
            (v_dir / f"{uid}.md").write_text(md_content, encoding="utf-8")

            link = f"/vol{v:02d}/{uid}"
            if first_link == "/about":
                first_link = link
            v_items.append({"text": label, "link": link})
            ch_chars = sum(len(p["text"]) for p in paras)
            v_chars += ch_chars
            total_published_chars += ch_chars
            published_units += 1

        pct = 100.0 * v_done / max(1, v_total)
        if v_done == v_total:
            status_badge = f"已完稿（{v_chars:,} 字）"
        elif v_done > 0:
            status_badge = f"翻译中（{v_done}/{v_total} 块 · {pct:.0f}%）"
        else:
            status_badge = "待开译"

        vol_link = f"[{meta['zh_num']} · {meta['zh_title']}]({v_items[0]['link']})" if v_items else f"{meta['zh_num']} · {meta['zh_title']}"
        pdf_file = DOCS_DIR / "public" / "pdfs" / f"vol{v:02d}.pdf"
        pdf_col = f'<a href="./pdfs/vol{v:02d}.pdf" target="_blank" rel="noopener">下载 PDF</a>' if pdf_file.exists() else "—"
        vol_progress_rows.append(f"| {vol_link} | *{meta['fr_title']}* | {status_badge} | {pdf_col} |")

        if v_items:
            sidebar.append(
                {
                    "text": f"{meta['zh_num']} · {meta['zh_title']}",
                    "collapsed": v > 1,
                    "items": v_items,
                }
            )

    # Write VitePress config.mts
    nav = [
        {"text": "首页", "link": "/"},
        {"text": "第一卷 · 在斯万家那边", "link": first_link},
        {"text": "关于译本", "link": "/about"},
    ]
    config_ts = f"""import {{ defineConfig }} from 'vitepress'

export default defineConfig({{
  base: process.env.VITEPRESS_BASE || '/proust/',
  lang: 'zh-CN',
  title: '追忆似水年华',
  description: '马塞尔·普鲁斯特《追忆似水年华》全七卷中文文学译本（CC BY-NC-SA 4.0）',
  cleanUrls: true,
  themeConfig: {{
    siteTitle: '追忆似水年华',
    nav: {json.dumps(nav, ensure_ascii=False, indent=4)},
    sidebar: {json.dumps(sidebar, ensure_ascii=False, indent=4)},
    socialLinks: [
      {{ icon: 'github', link: 'https://github.com/Minsecrus/proust' }}
    ],
    search: {{
      provider: 'local',
      options: {{
        translations: {{
          button: {{ buttonText: '检索全书', buttonAriaLabel: '检索全书' }},
          modal: {{
            noResultsText: '未找到匹配片段',
            resetButtonTitle: '清空检索词',
            footer: {{ selectText: '跳转', navigateText: '切换', closeText: '关闭' }}
          }}
        }}
      }}
    }},
    docFooter: {{
      prev: '上一节',
      next: '下一节'
    }},
    outline: {{
      label: '本页导航'
    }},
    returnToTopLabel: '回到顶部',
    sidebarMenuLabel: '全书目录',
    darkModeSwitchLabel: '外观主题',
    footer: {{
      message: '基于 BeQ 公版法文底本与七星校勘补丁译成 · CC BY-NC-SA 4.0 非商业开源',
      copyright: '更新于 {date.today().isoformat()}'
    }}
  }}
}})
"""
    (DOCS_DIR / ".vitepress" / "config.mts").write_text(config_ts, encoding="utf-8")

    # Write homepage docs/index.md
    overall_pct = 100.0 * total_done_chunks / max(1, total_all_chunks)
    omnibus_pdf = DOCS_DIR / "public" / "pdfs" / "proust_complete.pdf"
    omnibus_action = (
        "\n    - theme: alt\n      text: 下载全七卷合订本 PDF\n      link: /pdfs/proust_complete.pdf\n      target: _blank"
        if omnibus_pdf.exists()
        else ""
    )
    index_md = f"""---
layout: home

hero:
  name: 追忆似水年华
  text: À la recherche du temps perdu
  tagline: 马塞尔·普鲁斯特全七卷中文文学译本 —— 清朗、克制、信实，保留长句张力与人物声口
  actions:
    - theme: brand
      text: 开始阅读第一卷
      link: {first_link}{omnibus_action}
    - theme: alt
      text: 译本与校勘说明
      link: /about

features:
  - title: 公版底本 × 学术校勘
    details: 以 BeQ 整理的 Gallimard 1946–47 法文全本为底，并内置 58 条对照七星文库与手稿的逐段校勘补丁，重点护航后三卷遗作。
  - title: 三道工序文学品控
    details: 场景连续多轮初译、后置静默三源语义复核、整场出声朗读润色，兼顾法语长句呼吸与地道汉语语感。
  - title: 同源双排版开源
    details: 由结构化 JSON 译文一键导出印刷级 XeLaTeX PDF 与 VitePress 在线阅读站，遵循 CC BY-NC-SA 4.0 非商业共享。
---

## 全七卷译本目录与实时进度

当前全书总推进：**{total_done_chunks} / {total_all_chunks} 块（{overall_pct:.1f}%）**；本站点已发布完稿章节 **{published_units} 节**（共 **{total_published_chars:,} 字**）。

| 卷次 | 法文原名 | 状态 | 双栏 PDF |
| :--- | :--- | :--- | :--- |
{chr(10).join(vol_progress_rows)}
"""
    (DOCS_DIR / "index.md").write_text(index_md, encoding="utf-8")

    # Write docs/about.md
    about_md = """---
title: 关于译本
---

# 关于本译本

本项目致力于完成马塞尔·普鲁斯特（Marcel Proust）全七卷长篇巨著《追忆似水年华》（*À la recherche du temps perdu*）的高水准中文文学译本，全书按法文经典七卷、二十七单元体例组织。

## 翻译原则

- **清朗、克制、信实**：尊重普鲁斯特绵长回环的句式张力与潜台词节奏，拒绝生硬翻译腔、现代网络用语与堆砌四字抒情套话。
- **人物声口与体貌严谨**：严格区分未完成过去时（习惯重复）与简单过去时（单次事件），精准把握 19 世纪法语旧义、亲属称谓及各阶层人物对话语域。
- **三道工序把关**：每场戏在统一上文语境中连续初译，随后经静默三源语义复核精准拦截漏译、指代错位与典故误解，最终整场出声朗读润色、剔除译文带出的冗余叠词。

## 底本与校勘说明

1. **公版法文底本**：采用 La Bibliothèque électronique du Québec（BeQ）整理的 Gallimard 1946–1947 公版全本，经重组规范为标准七卷二十七单元。
2. **手稿与七星版校勘补丁**：针对 1919–1927 年初版及后三卷遗作（《女囚》《失踪的阿尔贝蒂娜》《重现的时光》）中的著名排印错字与手稿辨字误读，建立 58 条逐段精准校勘提示（如 `tableau silencieux → licencieux`、`vieux troupier → pompier`、`Mlle Verdurin → Mlle Vinteuil`、`déchaînement → déclenchement de la vie spirituelle`、`à cent pics → piques` 等），同时明示人物刻意口误与遗稿原生细节以防误改。

## 开源致谢与许可

- 本项目的初始专名整理与后置语义对照思路借鉴了开源项目 [QriDoki/in-search-of-lost-time-translation-project](https://github.com/QriDoki/in-search-of-lost-time-translation-project)，谨致谢意。
- 全部译文及排版源码遵循 **CC BY-NC-SA 4.0（署名—非商业性使用—相同方式共享 4.0 国际）** 协议开源发布，仅供非商业文学阅读与研究交流。
"""
    (DOCS_DIR / "about.md").write_text(about_md, encoding="utf-8")

    print(
        f"[vitepress] Exported {published_units} unit(s) ({total_published_chars:,} chars) -> {SITE_DIR}"
    )


def main():
    parser = argparse.ArgumentParser(description="Export Proust translation to VitePress reading site")
    parser.add_argument("--include-partial", action="store_true", help="Also publish in-progress partial units")
    args = parser.parse_args()
    export_site(include_partial=args.include_partial)


if __name__ == "__main__":
    main()
