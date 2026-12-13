#!/usr/bin/env python3
r"""
Export translated Proust volumes from single-source-of-truth JSON chunks
into Swiss-grid compact two-column XeLaTeX (ctexbook) sources (inspired by
D:\Projects\super-math\shared\latex\supermath-core.tex) and compile PDFs.

Dual-mode support inside generated .tex:
  \\proustcompact=1 (default): A4 8pt compact two-column Swiss-grid edition
  \\proustcompact=0:           A4 single-column wide-margin reading edition

Usage:
  python scripts/export_latex.py --vol 1 --compile
  python scripts/export_latex.py --all --compile
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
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
OUT_DIR = PROJECT_ROOT / "publish" / "latex"
SITE_PDF_DIR = PROJECT_ROOT / "publish" / "site" / "docs" / "public" / "pdfs"

VOL_META: dict[int, dict[str, str]] = {
    1: {"zh_num": "第一卷", "zh_title": "在斯万家那边", "fr_title": "Du côté de chez Swann"},
    2: {"zh_num": "第二卷", "zh_title": "在花季少女倩影下", "fr_title": "À l’ombre des jeunes filles en fleurs"},
    3: {"zh_num": "第三卷", "zh_title": "盖尔芒特那边", "fr_title": "Le Côté de Guermantes"},
    4: {"zh_num": "第四卷", "zh_title": "所多玛和蛾摩拉", "fr_title": "Sodome et Gomorrhe"},
    5: {"zh_num": "第五卷", "zh_title": "女囚", "fr_title": "La Prisonnière"},
    6: {"zh_num": "第六卷", "zh_title": "失踪的阿尔贝蒂娜", "fr_title": "Albertine disparue"},
    7: {"zh_num": "第七卷", "zh_title": "重现的时光", "fr_title": "Le Temps retrouvé"},
}

STYLE_STY = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{proust_style}[2026/12/12 Swiss-grid Compact Two-Column Literary Book Style for Proust]

% --- 双模开关：\proustcompact=1（默认）为 A4 8pt 紧凑双栏；=0 为单栏精读版 ---
\ifdefined\proustcompact\else
  \def\proustcompact{1}
\fi

\ifnum\proustcompact=1
  \RequirePackage[fontsize=8pt]{scrextend}
  \RequirePackage[
    a4paper,
    top=1.35cm,
    bottom=1.30cm,
    left=0.80cm,
    right=0.80cm,
    headheight=14pt,
    headsep=2.8mm,
    footskip=16pt,
    columnsep=5.5mm
  ]{geometry}
  \setlength{\columnseprule}{0pt}
\else
  \RequirePackage[
    a4paper,
    top=2.2cm,
    bottom=2.2cm,
    left=2.3cm,
    right=2.3cm,
    headheight=15pt,
    footskip=20pt
  ]{geometry}
\fi

% --- 现代中英文字体配置（与《超级数学》同系：Noto Serif/Sans CJK SC + 霞鹜文楷 + Libertinus） ---
\RequirePackage{fontspec}
\setmainfont{Libertinus Serif}[Ligatures=TeX]
\setsansfont{Libertinus Sans}
\setmonofont{Libertinus Mono}[Scale=0.90]

\setCJKmainfont{Noto Serif CJK SC}[
  BoldFont = Noto Serif CJK SC Bold,
  ItalicFont = LXGW WenKai,
  BoldItalicFont = Noto Serif CJK SC Bold
]
\setCJKsansfont{Noto Sans CJK SC}[
  BoldFont = Noto Sans CJK SC Bold
]
\setCJKfamilyfont{zhsong}{Noto Serif CJK SC}[BoldFont = Noto Serif CJK SC Bold]
\setCJKfamilyfont{zhhei}{Noto Sans CJK SC}[BoldFont = Noto Sans CJK SC Bold]
\setCJKfamilyfont{zhkai}{LXGW WenKai}[BoldFont = LXGW WenKai Medium]
\providecommand{\songti}{\CJKfamily{zhsong}}
\providecommand{\heiti}{\CJKfamily{zhhei}}
\providecommand{\kaishu}{\CJKfamily{zhkai}}

% --- 克制沉稳的瑞士文学配色 ---
\RequirePackage[dvipsnames, svgnames]{xcolor}
\definecolor{InkMain}{RGB}{24, 24, 24}
\definecolor{PrimaryInk}{RGB}{28, 44, 68}
\definecolor{AccentWarm}{RGB}{118, 76, 46}
\definecolor{RuleGray}{RGB}{204, 206, 212}
\definecolor{MutedText}{RGB}{96, 102, 112}

\RequirePackage{needspace}
\RequirePackage{fancyhdr}
\RequirePackage{microtype}
\RequirePackage{hyperref}
\RequirePackage{bookmark}

\hypersetup{
  unicode=true,
  colorlinks=true,
  linkcolor=PrimaryInk,
  urlcolor=PrimaryInk,
  pdfborder={0 0 0},
  bookmarksnumbered=false,
  bookmarksopen=true,
  bookmarksopenlevel=2
}

% --- 段落与行距（紧凑双栏兼顾长句呼吸感） ---
\color{InkMain}
\ifnum\proustcompact=1
  \linespread{1.14}
  \setlength{\parskip}{1.4pt plus 0.7pt minus 0.3pt}
  \setlength{\parindent}{2\ccwd}
  \setlength{\emergencystretch}{2.5em}
\else
  \linespread{1.32}
  \setlength{\parskip}{2.5pt plus 1.0pt minus 0.4pt}
  \setlength{\parindent}{2\ccwd}
  \setlength{\emergencystretch}{2.0em}
\fi
\clubpenalty=2500
\widowpenalty=2500

% --- 章节标题（双栏通栏章头，紧致无废白） ---
\ctexset{
  contentsname = {目\quad 录},
  chapter = {
    name = {},
    number = {},
    format = \centering\Large\bfseries\color{PrimaryInk},
    beforeskip = 4pt,
    afterskip = 9pt,
    aftertitle = {\par\vspace{3pt}{\color{RuleGray}\rule{32mm}{0.45pt}}\par},
    pagestyle = plain,
  },
  section = {
    number = {},
    format = \centering\normalsize\bfseries\color{AccentWarm},
    beforeskip = 9pt plus 2pt minus 1pt,
    afterskip = 4pt plus 1pt,
  },
  subsection = {
    number = {},
    format = \centering\small\bfseries\color{PrimaryInk!90},
    beforeskip = 6pt plus 2pt,
    afterskip = 2.5pt,
  },
}

% --- 双面书眉与页脚（与《超级数学》一致的极简细线） ---
\newcommand{\proustvolheader}{}
\newcommand{\proustpartheader}{}

\fancypagestyle{fancy}{%
  \fancyhf{}%
  \ifnum\proustcompact=1
    \fancyhead[LE]{\footnotesize\color{MutedText}\proustvolheader}%
    \fancyhead[RO]{\footnotesize\color{MutedText}\proustpartheader}%
  \else
    \fancyhead[L]{\small\color{MutedText}\proustvolheader}%
    \fancyhead[R]{\small\color{MutedText}\proustpartheader}%
  \fi
  \fancyfoot[C]{\footnotesize\color{MutedText}—\;\thepage\;—}%
  \renewcommand{\headrulewidth}{0.4pt}%
  \renewcommand{\headrule}{\vskip -1pt{\color{RuleGray}\hrule height \headrulewidth width \headwidth}\vskip-\headrulewidth}%
  \renewcommand{\footrulewidth}{0pt}%
}
\pagestyle{fancy}

\fancypagestyle{plain}{%
  \fancyhf{}%
  \fancyfoot[C]{\footnotesize\color{MutedText}—\;\thepage\;—}%
  \renewcommand{\headrulewidth}{0pt}%
}

% --- 紧凑文学场景分隔符 ---
\newcommand{\scenebreak}{%
  \par\needspace{3\baselineskip}%
  \vspace{4.5pt}%
  {\centering\color{MutedText}\footnotesize *\quad *\quad *\par}%
  \vspace{4.5pt}%
  \noindent\ignorespaces
}

% --- 诗行引文环境（霞鹜文楷 + 轻左侧缩进） ---
\newenvironment{proustverse}{%
  \par\vspace{3.5pt}%
  \begingroup
  \kaishu\itshape
  \setlength{\leftskip}{1.8\ccwd}%
  \setlength{\rightskip}{0.6\ccwd}%
  \setlength{\parindent}{0pt}%
  \linespread{1.12}\selectfont
}{%
  \par\endgroup
  \vspace{3.5pt}%
}

% --- 卷内小标题 / 章前提要 ---
\newcommand{\proustsubtitle}[1]{%
  \par\vspace{3pt}%
  \begingroup
  \footnotesize\kaishu\color{MutedText}%
  \setlength{\leftskip}{0.8\ccwd}%
  \setlength{\rightskip}{0.6\ccwd}%
  \setlength{\parindent}{0pt}%
  \linespread{1.14}\selectfont
  #1\par
  \endgroup
  \vspace{4.5pt}%
}

% --- 极简扉页（无封面，标题 + 目录 + 极简底注合一页，次页直入正文） ---
\newcommand{\proustfrontpage}[3]{%
  % #1=第一卷, #2=在斯万家那边, #3=Du côté de chez Swann
  \onecolumn
  \thispagestyle{empty}%
  \begingroup
  \centering
  \vspace*{14mm}
  {\normalsize\color{MutedText}马塞尔·普鲁斯特\quad 著\par}
  \vspace{3.5mm}
  {\fontsize{26}{32}\selectfont\bfseries\color{InkMain}追忆似水年华\par}
  \vspace{2mm}
  {\normalsize\itshape\color{MutedText}À la recherche du temps perdu\par}
  \vspace{7mm}
  {\color{RuleGray}\rule{42mm}{0.45pt}\par}
  \vspace{7mm}
  {\large\bfseries\color{AccentWarm}#1\par}
  \vspace{2.5mm}
  {\fontsize{20}{25}\selectfont\bfseries\color{PrimaryInk}#2\par}
  \vspace{1.5mm}
  {\normalsize\itshape\color{MutedText}#3\par}
  \endgroup
  \vspace{12mm}
  \begin{center}
  \begin{minipage}{0.68\textwidth}
    {\centering\small\bfseries\color{PrimaryInk}目\quad 录\par}
    \vspace{4mm}
    \setlength{\parindent}{0pt}%
    \small
    \@starttoc{toc}%
  \end{minipage}
  \end{center}
  \vfill
  \begingroup
  \centering
  {\color{RuleGray}\rule{0.68\textwidth}{0.35pt}\par}
  \vspace{3pt}
  \footnotesize\color{MutedText}\linespread{1.35}\selectfont
  法文底本：BeQ（Gallimard 1946–47）参校七星文库勘误 \quad · \quad 致谢：\textit{QriDoki}\par
  CC BY-NC-SA 4.0\par
  \endgroup
  \clearpage
  \ifnum\proustcompact=1\twocolumn\fi
  \pagenumbering{arabic}%
  \setcounter{page}{1}%
}
"""

LATEX_SPECIALS = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "%": r"\%",
    "&": r"\&",
    "#": r"\#",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def escape_latex(text: str) -> str:
    return "".join(LATEX_SPECIALS.get(ch, ch) for ch in text)


def format_inline_latex(text: str, strip_outer_italics: bool = False) -> str:
    t = text.strip()
    if strip_outer_italics and len(t) >= 2 and t.startswith("*") and t.endswith("*") and t.count("*") == 2:
        t = t[1:-1]
    parts: list[str] = []
    pos = 0
    for m in re.finditer(r"\*([^*\n]+)\*", t):
        if m.start() > pos:
            parts.append(escape_latex(t[pos : m.start()]))
        inner = escape_latex(m.group(1))
        parts.append(r"\emph{" + inner + "}")
        pos = m.end()
    if pos < len(t):
        parts.append(escape_latex(t[pos:]))
    return "".join(parts)


def load_unit_paragraphs(u_meta: dict[str, Any], allow_partial: bool = False) -> tuple[list[dict[str, Any]], int, int]:
    unit = json.loads((PROJECT_ROOT / u_meta["file"]).read_text(encoding="utf-8"))
    total_chunks = len(unit["chunks"])
    done_chunks = 0
    paras: list[dict[str, Any]] = []

    for ch in unit["chunks"]:
        cp = CHUNKS_DIR / f"{ch['chunk_id']}.json"
        if not cp.exists():
            if not allow_partial:
                return [], done_chunks, total_chunks
            continue
        cdata = json.loads(cp.read_text(encoding="utf-8"))
        zh_list = cdata.get("polished") or cdata.get("final") or cdata.get("draft")
        if not zh_list or len(zh_list) != len(ch["paragraphs"]):
            raise SystemExit(f"Paragraph count mismatch in {ch['chunk_id']}")
        done_chunks += 1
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
    return paras, done_chunks, total_chunks


def format_heading_title(raw: str) -> str:
    # Clean PDF bookmark via \texorpdfstring so hyperref never emits Unicode token warnings
    m = re.match(r"^(第[一二三四五六七八九十]+[部章])\s+(.+)$", raw.strip())
    if m:
        p1, p2 = escape_latex(m.group(1)), escape_latex(m.group(2))
        return rf"{p1}\texorpdfstring{{\quad}}{{ }}{p2}"
    return escape_latex(raw.strip())


def export_volume(vol_num: int, allow_partial: bool = False, compact: bool = True) -> Path | None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    titles_map = json.loads(TITLES_PATH.read_text(encoding="utf-8")).get("units", {})
    vol_units = [u for u in manifest["units"] if u["vol_num"] == vol_num]
    if not vol_units:
        raise SystemExit(f"No units found for volume {vol_num}")

    unit_payloads: list[tuple[dict[str, Any], list[str], list[dict[str, Any]]]] = []
    for u in vol_units:
        uid = u["unit_id"]
        paras, done, total = load_unit_paragraphs(u, allow_partial=allow_partial)
        if not paras:
            if not allow_partial:
                print(f"[latex] Skipping vol{vol_num:02d}: unit {uid} incomplete ({done}/{total} chunks)")
                return None
            continue
        path_titles = titles_map.get(uid, u["path_titles"])
        unit_payloads.append((u, path_titles, paras))

    if not unit_payloads:
        return None

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "proust_style.sty").write_text(STYLE_STY.lstrip(), encoding="utf-8")

    meta = VOL_META[vol_num]
    today_str = date.today().isoformat()
    vol_header = f"{meta['zh_num']} · {meta['zh_title']}"
    total_chars = sum(len(p["text"]) for _, _, ps in unit_payloads for p in ps)
    total_paras = sum(len(ps) for _, _, ps in unit_payloads)
    stats_str = f"约 {total_chars / 10000:.1f} 万字"

    col_opt = "twocolumn," if compact else ""
    compact_val = "1" if compact else "0"

    lines: list[str] = [
        rf"\def\proustcompact{{{compact_val}}}",
        rf"\documentclass[UTF8,fontset=none,{col_opt}openany,punct=kaiming]{{ctexbook}}",
        r"\usepackage{proust_style}",
        "",
        rf"\hypersetup{{pdftitle={{追忆似水年华 · {meta['zh_num']} {meta['zh_title']}}},pdfauthor={{马塞尔·普鲁斯特}}}}",
        rf"\renewcommand{{\proustvolheader}}{{{escape_latex(vol_header)}}}",
        "",
        r"\begin{document}",
        rf"\proustfrontpage{{{escape_latex(meta['zh_num'])}}}{{{escape_latex(meta['zh_title'])}}}{{{escape_latex(meta['fr_title'])}}}",
        "",
    ]

    last_l1: str | None = None
    last_l2: str | None = None

    for u, path_titles, paras in unit_payloads:
        sub_titles = path_titles[1:]
        l1 = sub_titles[0] if len(sub_titles) >= 1 else None
        l2 = sub_titles[1] if len(sub_titles) >= 2 else None
        l3 = sub_titles[2] if len(sub_titles) >= 3 else None

        if l1 and l1 != last_l1:
            lines.append(rf"\renewcommand{{\proustpartheader}}{{{escape_latex(l1)}}}")
            lines.append(rf"\chapter{{{format_heading_title(l1)}}}")
            lines.append("")
            last_l1 = l1
            last_l2 = None

        if l2 and l2 != last_l2:
            lines.append(rf"\section{{{format_heading_title(l2)}}}")
            lines.append("")
            last_l2 = l2

        if l3:
            lines.append(rf"\subsection{{{format_heading_title(l3)}}}")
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
                    verse_lines.append(format_inline_latex(paras[i]["text"], strip_outer_italics=True))
                    i += 1
                lines.append(r"\begin{proustverse}")
                lines.append(" \\\\\n".join(verse_lines))
                lines.append(r"\end{proustverse}")
                lines.append("")
                continue

            if p["kind"] == "subtitle":
                sub_txt = re.sub(r"^#+\s*", "", p["text"]).strip()
                lines.append(rf"\proustsubtitle{{{format_inline_latex(sub_txt)}}}")
                lines.append("")
                i += 1
                continue

            lines.append(format_inline_latex(p["text"]))
            lines.append("")
            i += 1

    lines.append(r"\end{document}")
    tex_path = OUT_DIR / f"vol{vol_num:02d}.tex"
    tex_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[latex] Exported {tex_path} ({len(unit_payloads)} units, {total_paras} paras, {total_chars:,} chars)")
    return tex_path


def compile_tex(tex_path: Path, sync_site_pdf: bool = True) -> Path:
    for ext in (".aux", ".toc", ".out"):
        stale = tex_path.with_suffix(ext)
        if stale.exists():
            stale.unlink()
    cmd = ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name]
    for run in (1, 2):
        print(f"[latex] Compiling {tex_path.name} (pass {run}/2)...")
        res = subprocess.run(cmd, cwd=tex_path.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            tail = "\n".join(res.stdout.splitlines()[-40:])
            raise SystemExit(f"xelatex failed on pass {run} (exit {res.returncode}):\n{tail}")
    pdf_path = tex_path.with_suffix(".pdf")
    size_mb = pdf_path.stat().st_size / (1024 * 1024)
    print(f"[latex] Built PDF: {pdf_path} ({size_mb:.2f} MB)")
    if sync_site_pdf:
        SITE_PDF_DIR.mkdir(parents=True, exist_ok=True)
        dst = SITE_PDF_DIR / pdf_path.name
        shutil.copy2(pdf_path, dst)
        print(f"[latex] Synced PDF to VitePress public dir: {dst}")
    return pdf_path


def main():
    parser = argparse.ArgumentParser(description="Export & compile Swiss-grid XeLaTeX books for Proust translation")
    parser.add_argument("--vol", type=int, nargs="*", help="Volume number(s), e.g. --vol 1")
    parser.add_argument("--all", action="store_true", help="Export all completed volumes")
    parser.add_argument("--partial", action="store_true", help="Allow exporting incomplete volumes")
    parser.add_argument("--single-col", action="store_true", help="Use single-column reading mode instead of compact two-column")
    parser.add_argument("--compile", action="store_true", help="Compile generated .tex files with xelatex")
    args = parser.parse_args()

    vols = args.vol if args.vol else (list(range(1, 8)) if args.all else [1])
    built: list[Path] = []
    for v in vols:
        tex = export_volume(v, allow_partial=args.partial, compact=not args.single_col)
        if tex and args.compile:
            built.append(compile_tex(tex))
    if args.compile:
        print(f"[latex] Done: compiled {len(built)} PDF(s).")


if __name__ == "__main__":
    main()
