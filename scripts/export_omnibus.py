#!/usr/bin/env python3
r"""
Package all 7 translated volumes of À la recherche du temps perdu into a single
unified Swiss-grid compact two-column XeLaTeX omnibus PDF (publish/latex/proust_complete.pdf),
and optionally sync it to publish/site/docs/public/pdfs/proust_complete.pdf.

Usage:
  # Full 7-volume omnibus (once all 7 volumes are complete):
  python scripts/export_omnibus.py --compile

  # Test / preview omnibus with currently completed volumes (without publishing partial as full):
  python scripts/export_omnibus.py --allow-incomplete --compile --no-sync
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Reuse exact typography, escaping, and unit-loading helpers from export_latex.py
sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_latex as el  # noqa: E402
import render_appendices as ra  # noqa: E402

OMNIBUS_EXT_STY = r"""
% --- 合订本分卷通栏标题横幅与无废白目录扩展 ---
\makeatletter
\newif\if@proustpendingvol
\newcommand{\@proustvolnum}{}
\newcommand{\@proustvolzh}{}
\newcommand{\@proustvolfr}{}

\newcommand{\proustvolbanner}[3]{%
  \gdef\@proustvolnum{#1}%
  \gdef\@proustvolzh{#2}%
  \gdef\@proustvolfr{#3}%
  \global\@proustpendingvoltrue
  \renewcommand{\proustvolheader}{#1 · #2}%
}

\newcommand{\proust@rendervolbanner}{%
  \begingroup
  \centering
  \vspace*{2pt}%
  {\color{PrimaryInk}\rule{\textwidth}{1.2pt}\par}%
  \vspace{6pt}%
  {\small\bfseries\color{AccentWarm}\@proustvolnum\par}%
  \vspace{2pt}%
  {\fontsize{18}{22}\selectfont\bfseries\color{PrimaryInk}\@proustvolzh\par}%
  \vspace{1.5pt}%
  {\small\itshape\color{MutedText}\@proustvolfr\par}%
  \vspace{6pt}%
  {\color{RuleGray}\rule{\textwidth}{0.45pt}\par}%
  \vspace{8pt}%
  \endgroup
}

\AtBeginDocument{%
  \let\proust@orig@chapter\@chapter
  \def\@chapter[#1]#2{%
    \if@proustpendingvol
      \clearpage
      \phantomsection
      \addcontentsline{toc}{part}{\@proustvolnum\texorpdfstring{\quad}{ }\@proustvolzh}%
    \fi
    \proust@orig@chapter[{#1}]{#2}%
  }%
  \let\proust@orig@makechapterhead\@makechapterhead
  \renewcommand{\@makechapterhead}[1]{%
    \if@proustpendingvol
      \global\@proustpendingvolfalse
      \proust@rendervolbanner
    \fi
    \proust@orig@makechapterhead{#1}%
  }%
}

% 合订本总扉页（极简无封面：总书名 + 双栏总目录，次页直入第一卷）
\newcommand{\proustomnibusfront}[1]{%
  % #1 = 副题（如“全七卷合订本”）
  \onecolumn
  \thispagestyle{empty}%
  \begingroup
  \centering
  \vspace*{10mm}
  {\normalsize\color{MutedText}马塞尔·普鲁斯特\quad 著\par}
  \vspace{3mm}
  {\fontsize{28}{34}\selectfont\bfseries\color{InkMain}追忆似水年华\par}
  \vspace{2mm}
  {\normalsize\itshape\color{MutedText}À la recherche du temps perdu\par}
  \vspace{3mm}
  {\normalsize\color{MutedText}Minsecrus\quad 译\par}
  \vspace{5mm}
  {\color{RuleGray}\rule{44mm}{0.45pt}\par}
  \vspace{4.5mm}
  {\normalsize\bfseries\color{AccentWarm}#1\par}
  \endgroup
  \vspace{7mm}
  {\centering\small\bfseries\color{PrimaryInk}总\quad 目\quad 录\par}
  \vspace{2.5mm}
  \begingroup
  \setlength{\parindent}{0pt}%
  \footnotesize
  \setcounter{tocdepth}{1}%
  \begin{multicols}{2}
    \@starttoc{toc}%
  \end{multicols}
  \endgroup
  \clearpage
  \ifnum\proustcompact=1\twocolumn\fi
  \pagenumbering{arabic}%
  \setcounter{page}{1}%
}
\makeatother
"""


def export_omnibus(
    allow_incomplete: bool = False,
    include_partial: bool = False,
    compact: bool = True,
    out_name: str = "proust_complete",
) -> Path:
    manifest = json.loads(el.MANIFEST_PATH.read_text(encoding="utf-8"))
    titles_map = json.loads(el.TITLES_PATH.read_text(encoding="utf-8")).get("units", {})

    included_vols: list[tuple[int, list[tuple[dict[str, Any], list[str], list[dict[str, Any]]]]]] = []
    missing_vols: list[int] = []

    for v in range(1, 8):
        v_units = [u for u in manifest["units"] if u["vol_num"] == v]
        payloads: list[tuple[dict[str, Any], list[str], list[dict[str, Any]]]] = []
        vol_ok = True
        for u in v_units:
            paras, done, total = el.load_unit_paragraphs(u, allow_partial=include_partial)
            if not paras:
                vol_ok = False
                if not include_partial:
                    break
                continue
            path_titles = titles_map.get(u["unit_id"], u["path_titles"])
            payloads.append((u, path_titles, paras))

        if (vol_ok and payloads) or (include_partial and payloads):
            included_vols.append((v, payloads))
        else:
            missing_vols.append(v)

    if missing_vols and not allow_incomplete:
        raise SystemExit(
            f"[omnibus] Volumes {missing_vols} are not yet complete. "
            f"Pass --allow-incomplete (or --include-partial) for a preview build."
        )
    if not included_vols:
        raise SystemExit("[omnibus] No completed volumes available to package.")

    el.OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Ensure base style is up to date, plus write omnibus extension package
    (el.OUT_DIR / "proust_style.sty").write_text(el.STYLE_STY.lstrip(), encoding="utf-8")
    (el.OUT_DIR / "proust_omnibus.sty").write_text(
        r"\NeedsTeXFormat{LaTeX2e}" + "\n"
        r"\ProvidesPackage{proust_omnibus}[2026/12/12 Seven-Volume Omnibus Extension]" + "\n"
        r"\RequirePackage{multicol}" + "\n"
        + OMNIBUS_EXT_STY.lstrip(),
        encoding="utf-8",
    )
    (el.OUT_DIR / "proust_appendix.sty").write_text(ra.APPENDIX_STY.lstrip(), encoding="utf-8")

    total_chars = sum(len(p["text"]) for _, units in included_vols for _, _, ps in units for p in ps)
    total_paras = sum(len(ps) for _, units in included_vols for _, _, ps in units)
    if len(included_vols) == 7 and not include_partial:
        subtitle = "全七卷合订本"
    else:
        v_nums = "、".join(f"第{v}卷" for v, _ in included_vols)
        subtitle = f"阶段合订本（{v_nums}）"

    col_opt = "twocolumn," if compact else ""
    compact_val = "1" if compact else "0"

    lines: list[str] = [
        rf"\def\proustcompact{{{compact_val}}}",
        rf"\documentclass[UTF8,fontset=none,{col_opt}openany,punct=kaiming]{{ctexbook}}",
        r"\usepackage{proust_style}",
        r"\usepackage{proust_omnibus}",
        r"\usepackage{proust_appendix}",
        "",
        r"\hypersetup{pdftitle={追忆似水年华（全七卷合订本）},pdfauthor={马塞尔·普鲁斯特 著，Minsecrus 译}}",
        "",
        r"\begin{document}",
        rf"\proustomnibusfront{{{el.escape_latex(subtitle)}}}",
        "",
    ]

    for v, unit_payloads in included_vols:
        meta = el.VOL_META[v]
        lines.append(
            rf"\proustvolbanner{{{el.escape_latex(meta['zh_num'])}}}{{{el.escape_latex(meta['zh_title'])}}}{{{el.escape_latex(meta['fr_title'])}}}"
        )
        lines.append("")

        last_l1: str | None = None
        last_l2: str | None = None

        for u, path_titles, paras in unit_payloads:
            sub_titles = path_titles[1:]
            l1 = sub_titles[0] if len(sub_titles) >= 1 else None
            l2 = sub_titles[1] if len(sub_titles) >= 2 else None
            l3 = sub_titles[2] if len(sub_titles) >= 3 else None

            if l1 and l1 != last_l1:
                lines.append(rf"\renewcommand{{\proustpartheader}}{{{el.escape_latex(l1)}}}")
                lines.append(rf"\chapter{{{el.format_heading_title(l1)}}}")
                lines.append("")
                last_l1 = l1
                last_l2 = None

            if l2 and l2 != last_l2:
                lines.append(rf"\section{{{el.format_heading_title(l2)}}}")
                lines.append("")
                last_l2 = l2

            if l3:
                lines.append(rf"\subsection{{{el.format_heading_title(l3)}}}")
                lines.append("")

            i = 0
            while i < len(paras):
                p = paras[i]
                if p["scene_break_before"]:
                    lines.append(r"\scenebreak")
                    lines.append("")

                if p["kind"] == "verse":
                    verse_lines: list[str] = []
                    while i < len(paras) and paras[i]["kind"] == "verse":
                        if verse_lines and paras[i]["scene_break_before"]:
                            break
                        verse_lines.append(el.format_inline_latex(paras[i]["text"], strip_outer_italics=True))
                        i += 1
                    lines.append(r"\begin{proustverse}")
                    lines.append(" \\\\\n".join(verse_lines))
                    lines.append(r"\end{proustverse}")
                    lines.append("")
                    continue

                if p["kind"] == "subtitle":
                    sub_txt = re.sub(r"^#+\s*", "", p["text"]).strip()
                    lines.append(rf"\proustsubtitle{{{el.format_inline_latex(sub_txt)}}}")
                    lines.append("")
                    i += 1
                    continue

                lines.append(el.format_inline_latex(p["text"]))
                lines.append("")
                i += 1

    # Append full 4-part literary appendices to omnibus edition
    lines.extend(ra.render_latex_appendices(compact=compact))

    lines.append(r"\end{document}")
    tex_path = el.OUT_DIR / f"{out_name}.tex"
    tex_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"[omnibus] Exported {tex_path} ({len(included_vols)}/7 vols, "
        f"{total_paras:,} paras, {total_chars:,} chars)"
    )
    return tex_path


def compile_omnibus(tex_path: Path, sync_site_pdf: bool = True) -> Path:
    for ext in (".aux", ".toc", ".out"):
        stale = tex_path.with_suffix(ext)
        if stale.exists():
            stale.unlink()
    cmd = ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name]
    for run in (1, 2):
        print(f"[omnibus] Compiling {tex_path.name} (pass {run}/2)...")
        res = subprocess.run(cmd, cwd=tex_path.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            tail = "\n".join(res.stdout.splitlines()[-40:])
            raise SystemExit(f"xelatex failed on pass {run} (exit {res.returncode}):\n{tail}")
    pdf_path = tex_path.with_suffix(".pdf")
    size_mb = pdf_path.stat().st_size / (1024 * 1024)
    print(f"[omnibus] Built PDF: {pdf_path} ({size_mb:.2f} MB)")
    if sync_site_pdf:
        el.SITE_PDF_DIR.mkdir(parents=True, exist_ok=True)
        dst = el.SITE_PDF_DIR / pdf_path.name
        shutil.copy2(pdf_path, dst)
        print(f"[omnibus] Synced PDF to VitePress public dir: {dst}")
    return pdf_path


def main():
    parser = argparse.ArgumentParser(description="Package all 7 Proust volumes into one unified XeLaTeX PDF")
    parser.add_argument("--allow-incomplete", action="store_true", help="Package currently completed volumes without requiring all 7")
    parser.add_argument("--include-partial", action="store_true", help="Also include partially translated volumes")
    parser.add_argument("--single-col", action="store_true", help="Use single-column layout instead of compact two-column")
    parser.add_argument("--compile", action="store_true", help="Compile generated .tex with xelatex (2 passes)")
    parser.add_argument("--no-sync", action="store_true", help="Do not copy compiled PDF into VitePress public/pdfs/")
    parser.add_argument("--out-name", default="proust_complete", help="Output filename stem (default: proust_complete)")
    args = parser.parse_args()

    tex = export_omnibus(
        allow_incomplete=args.allow_incomplete or args.include_partial,
        include_partial=args.include_partial,
        compact=not args.single_col,
        out_name=args.out_name,
    )
    if args.compile:
        compile_omnibus(tex, sync_site_pdf=not args.no_sync)


if __name__ == "__main__":
    main()
