#!/usr/bin/env python3
r"""
Single-source-of-truth renderer for the 4 literary appendices of
À la recherche du temps perdu (Chinese translation):
  1. 主要人物志与称谓演变表 (config/appendices/characters.json)
  2. 人物关系图谱 (config/appendices/graphs.json -> adaptive inline SVG + native TikZ)
  3. 全书分类实体名称索引 (config/appendices/entities.json)
  4. 全书叙事结构与时间线索总览 (config/appendices/timeline.json)

Pure Python 3 standard library only (runs cleanly in GitHub Actions without extra deps).
Used by both scripts/export_vitepress.py and scripts/export_omnibus.py.
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APPENDIX_CFG_DIR = PROJECT_ROOT / "config" / "appendices"

VOL_ZH_MAP = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七"}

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


def format_vols_zh(vols: list[int]) -> str:
    """Format volume list [1,2,3,5,6,7] compactly as '一–三、五–七' or '全七卷'."""
    vs = sorted(set(v for v in vols if 1 <= v <= 7))
    if not vs:
        return "—"
    if vs == [1, 2, 3, 4, 5, 6, 7]:
        return "全七卷"
    runs: list[tuple[int, int]] = []
    start = prev = vs[0]
    for v in vs[1:]:
        if v == prev + 1:
            prev = v
        else:
            runs.append((start, prev))
            start = prev = v
    runs.append((start, prev))
    parts = []
    for a, b in runs:
        if a == b:
            parts.append(VOL_ZH_MAP[a])
        elif b == a + 1:
            parts.append(f"{VOL_ZH_MAP[a]}、{VOL_ZH_MAP[b]}")
        else:
            parts.append(f"{VOL_ZH_MAP[a]}–{VOL_ZH_MAP[b]}")
    return "卷" + "、".join(parts)


def load_appendix_configs() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ("characters", "graphs", "entities", "timeline"):
        p = APPENDIX_CFG_DIR / f"{key}.json"
        if p.exists():
            out[key] = json.loads(p.read_text(encoding="utf-8"))
    return out


# ---------------------------------------------------------------------------
# Geometry helpers & collision validation for graphs.json
# ---------------------------------------------------------------------------

def _anchor_point(node: dict[str, Any], target_x: float, target_y: float) -> tuple[float, float]:
    """Compute intersection of ray from node center toward (target_x, target_y) with node box."""
    cx, cy = float(node["x"]), float(node["y"])
    hw, hh = float(node["w"]) / 2.0, float(node["h"]) / 2.0
    dx, dy = target_x - cx, target_y - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return cx, cy
    tx = (hw / abs(dx)) if abs(dx) > 1e-6 else float("inf")
    ty = (hh / abs(dy)) if abs(dy) > 1e-6 else float("inf")
    t = min(tx, ty)
    return cx + dx * t, cy + dy * t


def _edge_polyline(edge: dict[str, Any], node_map: dict[str, dict[str, Any]]) -> list[tuple[float, float]]:
    if edge.get("waypoints"):
        pts = [(float(p[0]), float(p[1])) for p in edge["waypoints"]]
        if edge["from"] != edge["to"]:
            n1 = node_map[edge["from"]]
            n2 = node_map[edge["to"]]
            # If first waypoint isn't already on n1's border, anchor from n1
            if _point_inside_box(pts[0][0], pts[0][1], n1, tol=-1.0):
                pts[0] = _anchor_point(n1, pts[1][0], pts[1][1])
            elif not _point_on_box_border(pts[0][0], pts[0][1], n1, tol=2.0):
                pts = [_anchor_point(n1, pts[0][0], pts[0][1])] + pts
            if _point_inside_box(pts[-1][0], pts[-1][1], n2, tol=-1.0):
                pts[-1] = _anchor_point(n2, pts[-2][0], pts[-2][1])
            elif not _point_on_box_border(pts[-1][0], pts[-1][1], n2, tol=2.0):
                pts = pts + [_anchor_point(n2, pts[-1][0], pts[-1][1])]
        return pts
    n1 = node_map[edge["from"]]
    n2 = node_map[edge["to"]]
    p1 = _anchor_point(n1, float(n2["x"]), float(n2["y"]))
    p2 = _anchor_point(n2, float(n1["x"]), float(n1["y"]))
    return [p1, p2]


def _point_inside_box(x: float, y: float, n: dict[str, Any], tol: float = 0.0) -> bool:
    return (
        abs(x - float(n["x"])) < float(n["w"]) / 2.0 + tol
        and abs(y - float(n["y"])) < float(n["h"]) / 2.0 + tol
    )


def _point_on_box_border(x: float, y: float, n: dict[str, Any], tol: float = 2.5) -> bool:
    dx = abs(x - float(n["x"]))
    dy = abs(y - float(n["y"]))
    hw, hh = float(n["w"]) / 2.0, float(n["h"]) / 2.0
    on_v = abs(dx - hw) <= tol and dy <= hh + tol
    on_h = abs(dy - hh) <= tol and dx <= hw + tol
    return on_v or on_h


def _est_text_width_px(text: str, font_px: float) -> float:
    w = 0.0
    for ch in text:
        if ord(ch) > 127:
            w += font_px * 1.02
        else:
            w += font_px * 0.56
    return w


def validate_graphs(graphs_cfg: dict[str, Any]) -> list[str]:
    """Check node-node overlaps, out-of-bounds, text overflow, and label-node collisions."""
    warnings: list[str] = []
    for diag in graphs_cfg.get("diagrams", []):
        did = diag["id"]
        W, H = float(diag["width"]), float(diag["height"])
        nodes = diag["nodes"]
        for i, a in enumerate(nodes):
            ax0, ay0 = a["x"] - a["w"] / 2, a["y"] - a["h"] / 2
            ax1, ay1 = a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
            if ax0 < 4 or ay0 < 4 or ax1 > W - 4 or ay1 > H - 4:
                warnings.append(f"[{did}] Node '{a['id']}' near/out of canvas bounds")
            # Check text fit inside box
            tw = _est_text_width_px(a["title"], 12.0)
            sw = _est_text_width_px(a.get("sub", ""), 9.6)
            if tw > a["w"] - 10:
                warnings.append(f"[{did}] Node '{a['id']}' title width {tw:.0f}px > box {a['w']-10:.0f}px")
            if sw > a["w"] - 8:
                warnings.append(f"[{did}] Node '{a['id']}' sub width {sw:.0f}px > box {a['w']-8:.0f}px")
            for b in nodes[i + 1 :]:
                bx0, by0 = b["x"] - b["w"] / 2, b["y"] - b["h"] / 2
                bx1, by1 = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
                if ax0 < bx1 + 4 and ax1 + 4 > bx0 and ay0 < by1 + 4 and ay1 + 4 > by0:
                    warnings.append(f"[{did}] Nodes '{a['id']}' and '{b['id']}' overlap/too close")

        # Check edge label vs node collisions
        label_boxes: list[tuple[str, float, float, float, float]] = []
        for idx, e in enumerate(diag.get("edges", [])):
            lbl = e.get("label", "")
            lxy = e.get("label_xy")
            if not lbl or not lxy:
                continue
            lw = _est_text_width_px(lbl, 10.2) + 8
            lh = 15.0
            lx0, ly0 = lxy[0] - lw / 2, lxy[1] - lh / 2
            lx1, ly1 = lxy[0] + lw / 2, lxy[1] + lh / 2
            for n in nodes:
                nx0, ny0 = n["x"] - n["w"] / 2, n["y"] - n["h"] / 2
                nx1, ny1 = n["x"] + n["w"] / 2, n["y"] + n["h"] / 2
                if lx0 < nx1 - 1 and lx1 > nx0 + 1 and ly0 < ny1 - 1 and ly1 > ny0 + 1:
                    warnings.append(
                        f"[{did}] Edge label '{lbl}' at ({lxy[0]},{lxy[1]}) overlaps node '{n['id']}'"
                    )
            for prev_lbl, px0, py0, px1, py1 in label_boxes:
                if lx0 < px1 and lx1 > px0 and ly0 < py1 and ly1 > py0:
                    warnings.append(f"[{did}] Edge labels '{lbl}' and '{prev_lbl}' overlap")
            label_boxes.append((lbl, lx0, ly0, lx1, ly1))
    return warnings


# ---------------------------------------------------------------------------
# Adaptive Inline SVG Renderer (for VitePress)
# ---------------------------------------------------------------------------

def render_diagram_svg(diag: dict[str, Any]) -> str:
    W = diag["width"]
    H = diag["height"]
    node_map = {n["id"]: n for n in diag["nodes"]}
    lines: list[str] = [
        f'<svg class="proust-graph" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(diag["title"])}" xmlns="http://www.w3.org/2000/svg">',
    ]

    # Zones
    for z in diag.get("zones", []):
        tone = z.get("tone", "neutral")
        lines.append(
            f'  <rect class="pg-zone pg-zone-{tone}" x="{z["x"]}" y="{z["y"]}" '
            f'width="{z["w"]}" height="{z["h"]}" rx="6" />'
        )
        lines.append(
            f'  <text class="pg-zone-title" x="{z["x"] + 12}" y="{z["y"] + 20}">'
            f'{html.escape(z["title"])}</text>'
        )

    # Edges (lines first, labels on top)
    label_elems: list[str] = []
    for e in diag.get("edges", []):
        pts = _edge_polyline(e, node_map)
        style = e.get("style", "social")
        pt_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        if style == "marriage":
            # Crisp double-line visual via outer stroke + inner paper stroke
            lines.append(f'  <polyline class="pg-edge pg-edge-marriage-outer" points="{pt_str}" />')
            lines.append(f'  <polyline class="pg-edge pg-edge-marriage-inner" points="{pt_str}" />')
        else:
            lines.append(f'  <polyline class="pg-edge pg-edge-{style}" points="{pt_str}" />')

        lbl = e.get("label", "")
        lxy = e.get("label_xy")
        if lbl and lxy:
            lx, ly = float(lxy[0]), float(lxy[1])
            lw = _est_text_width_px(lbl, 10.2) + 10
            lh = 16.0
            label_elems.append(
                f'  <rect class="pg-edge-label-bg" x="{lx - lw/2:.1f}" y="{ly - lh/2:.1f}" '
                f'width="{lw:.1f}" height="{lh:.1f}" rx="3" />'
            )
            label_elems.append(
                f'  <text class="pg-edge-label pg-edge-label-{style}" x="{lx:.1f}" y="{ly + 3.6:.1f}" '
                f'text-anchor="middle">{html.escape(lbl)}</text>'
            )

    lines.extend(label_elems)

    # Nodes
    for n in diag["nodes"]:
        x0 = n["x"] - n["w"] / 2.0
        y0 = n["y"] - n["h"] / 2.0
        kind = n.get("kind", "minor")
        lines.append(
            f'  <rect class="pg-node pg-node-{kind}" x="{x0:.1f}" y="{y0:.1f}" '
            f'width="{n["w"]}" height="{n["h"]}" rx="5" />'
        )
        sub = n.get("sub", "")
        if sub:
            lines.append(
                f'  <text class="pg-node-title" x="{n["x"]}" y="{n["y"] - 4:.1f}" '
                f'text-anchor="middle">{html.escape(n["title"])}</text>'
            )
            lines.append(
                f'  <text class="pg-node-sub" x="{n["x"]}" y="{n["y"] + 13:.1f}" '
                f'text-anchor="middle">{html.escape(sub)}</text>'
            )
        else:
            lines.append(
                f'  <text class="pg-node-title" x="{n["x"]}" y="{n["y"] + 4:.1f}" '
                f'text-anchor="middle">{html.escape(n["title"])}</text>'
            )

    lines.append("</svg>")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Native TikZ Renderer (for XeLaTeX Omnibus PDF)
# ---------------------------------------------------------------------------

def render_diagram_tikz(diag: dict[str, Any], target_width_cm: float = 18.8) -> str:
    W = float(diag["width"])
    H = float(diag["height"])
    s = target_width_cm / W  # cm per canvas unit (~0.01958 cm/px)
    node_map = {n["id"]: n for n in diag["nodes"]}

    def tx(x: float) -> str:
        return f"{x * s:.3f}"

    def ty(y: float) -> str:
        return f"{(H - y) * s:.3f}"

    lines: list[str] = [
        r"\begin{tikzpicture}[x=1cm, y=1cm, >=stealth]",
    ]

    # Zones
    zone_fill = {"warm": "AccentWarm!5", "cool": "PrimaryInk!4", "neutral": "black!2.5"}
    zone_border = {"warm": "AccentWarm!30", "cool": "PrimaryInk!26", "neutral": "RuleGray"}
    for z in diag.get("zones", []):
        tone = z.get("tone", "neutral")
        x0, y0 = tx(z["x"]), ty(z["y"] + z["h"])
        x1, y1 = tx(z["x"] + z["w"]), ty(z["y"])
        lines.append(
            rf"  \draw[fill={zone_fill.get(tone, 'black!2')}, draw={zone_border.get(tone, 'RuleGray')}, "
            rf"line width=0.45pt, rounded corners=3pt] ({x0},{y0}) rectangle ({x1},{y1});"
        )
        lx, ly = tx(z["x"] + 10), ty(z["y"] + 16)
        lines.append(
            rf"  \node[anchor=west, inner sep=0pt, font=\fontsize{{6.8}}{{8}}\selectfont\bfseries\color{{MutedText}}] "
            rf"at ({lx},{ly}) {{{escape_latex(z['title'])}}};"
        )

    # Edges
    edge_spec = {
        "blood": "draw=PrimaryInk, line width=0.85pt",
        "marriage": "draw=AccentWarm, double=white, double distance=0.9pt, line width=0.65pt",
        "love": "draw=AccentWarm!90, densely dashed, line width=0.75pt",
        "social": "draw=MutedText!85, densely dotted, line width=0.75pt",
        "art": "draw=GraphArt, densely dashdotted, line width=0.85pt",
    }
    label_color = {
        "blood": "PrimaryInk",
        "marriage": "AccentWarm",
        "love": "AccentWarm",
        "social": "MutedText",
        "art": "GraphArt",
    }

    tikz_labels: list[str] = []
    for e in diag.get("edges", []):
        pts = _edge_polyline(e, node_map)
        style = e.get("style", "social")
        coords = " -- ".join(f"({tx(x)},{ty(y)})" for x, y in pts)
        lines.append(rf"  \draw[{edge_spec.get(style, edge_spec['social'])}, rounded corners=2pt] {coords};")

        lbl = e.get("label", "")
        lxy = e.get("label_xy")
        if lbl and lxy:
            lx, ly = tx(lxy[0]), ty(lxy[1])
            lc = label_color.get(style, "MutedText")
            tikz_labels.append(
                rf"  \node[fill=white, fill opacity=0.92, text opacity=1, inner sep=1.1pt, rounded corners=1.2pt, "
                rf"font=\fontsize{{6.0}}{{7}}\selectfont\color{{{lc}}}] at ({lx},{ly}) {{{escape_latex(lbl)}}};"
            )

    lines.extend(tikz_labels)

    # Nodes
    node_styles = {
        "focal": ("PrimaryInk!9", "PrimaryInk", "1.1pt"),
        "accent": ("AccentWarm!12", "AccentWarm", "1.0pt"),
        "guermantes": ("PrimaryInk!4", "PrimaryInk!70", "0.65pt"),
        "swann": ("AccentWarm!6", "AccentWarm!75", "0.65pt"),
        "core": ("white", "PrimaryInk!80", "0.75pt"),
        "art": ("GraphArt!7", "GraphArt!80", "0.65pt"),
        "minor": ("white", "RuleGray!95!black", "0.55pt"),
    }
    for n in diag["nodes"]:
        fill_c, draw_c, lw = node_styles.get(n.get("kind", "minor"), node_styles["minor"])
        cx, cy = tx(n["x"]), ty(n["y"])
        nw = f"{n['w'] * s:.3f}cm"
        nh = f"{n['h'] * s:.3f}cm"
        title_tex = escape_latex(n["title"])
        sub = n.get("sub", "")
        if sub:
            body = (
                rf"\textbf{{{title_tex}}}\\[-0.5pt]"
                rf"{{\fontsize{{5.6}}{{6.8}}\selectfont\color{{MutedText}}{escape_latex(sub)}}}"
            )
        else:
            body = rf"\textbf{{{title_tex}}}"
        lines.append(
            rf"  \node[rectangle, rounded corners=2.4pt, fill={fill_c}, draw={draw_c}, line width={lw}, "
            rf"minimum width={nw}, minimum height={nh}, inner sep=1.5pt, align=center, "
            rf"font=\fontsize{{7.0}}{{8.2}}\selectfont\color{{InkMain}}] at ({cx},{cy}) {{{body}}};"
        )

    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# VitePress Markdown Generators
# ---------------------------------------------------------------------------

APPENDIX_CSS = """
/* Appendices & literary relationship diagrams */
.appendix-wide .content-container {
  max-width: 980px !important;
}

.appendix-note {
  font-size: 0.92rem;
  line-height: 1.75;
  color: var(--vp-c-text-2);
  border-left: 2px solid var(--vp-c-brand-1);
  padding: 0.45rem 0.95rem;
  margin: 1rem 0 1.6rem;
  background: var(--vp-c-bg-soft);
  border-radius: 0 4px 4px 0;
}

.appendix-toc {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem 0.9rem;
  padding: 0.75rem 1rem;
  margin: 1rem 0 1.8rem;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--vp-c-divider);
  border-radius: 6px;
  font-size: 0.92rem;
}

.appendix-toc a {
  text-decoration: none;
  font-weight: 500;
}

.char-card {
  padding: 0.75rem 0;
  border-bottom: 1px solid var(--vp-c-divider);
}

.char-card:last-child {
  border-bottom: none;
}

.char-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.45rem 0.7rem;
  margin-bottom: 0.28rem;
}

.char-zh {
  font-size: 1.05rem;
  font-weight: 600;
  color: var(--vp-c-text-1);
}

.char-fr {
  font-size: 0.9rem;
  font-style: italic;
  color: var(--vp-c-text-2);
}

.char-vols {
  font-size: 0.78rem;
  color: var(--vp-c-brand-1);
  padding: 0.05rem 0.42rem;
  border: 1px solid var(--vp-c-divider);
  border-radius: 3px;
  background: var(--vp-c-bg-soft);
}

.char-aliases {
  font-size: 0.85rem;
  color: var(--vp-c-text-2);
  margin-bottom: 0.22rem;
}

.char-bio {
  font-size: 0.96rem;
  line-height: 1.82;
  margin: 0;
  text-align: justify;
}

/* SVG Relationship Graphs (auto light/dark mode) */
.proust-graph-wrap {
  margin: 1.4rem 0 2.4rem;
  padding: 0.9rem;
  border: 1px solid var(--vp-c-divider);
  border-radius: 6px;
  background: var(--vp-c-bg);
  overflow-x: auto;
}

.proust-graph-caption {
  font-size: 0.88rem;
  line-height: 1.65;
  color: var(--vp-c-text-2);
  margin: 0.7rem 0.2rem 0.1rem;
}

.proust-graph-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem 1.4rem;
  align-items: center;
  padding: 0.6rem 0.95rem;
  margin: 0.8rem 0 1.4rem;
  border: 1px solid var(--vp-c-divider);
  border-radius: 6px;
  background: var(--vp-c-bg-soft);
  font-size: 0.86rem;
  color: var(--vp-c-text-2);
}

.proust-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.proust-graph {
  width: 100%;
  min-width: 720px;
  height: auto;
  display: block;
  font-family: var(--vp-font-family-base);
}

.pg-zone-warm { fill: rgba(123, 75, 42, 0.055); stroke: rgba(123, 75, 42, 0.28); stroke-width: 1; }
.pg-zone-cool { fill: rgba(28, 44, 68, 0.048); stroke: rgba(28, 44, 68, 0.26); stroke-width: 1; }
.pg-zone-neutral { fill: rgba(120, 114, 104, 0.045); stroke: var(--vp-c-divider); stroke-width: 1; }
.dark .pg-zone-warm { fill: rgba(212, 163, 115, 0.07); stroke: rgba(212, 163, 115, 0.32); }
.dark .pg-zone-cool { fill: rgba(125, 162, 206, 0.08); stroke: rgba(125, 162, 206, 0.30); }

.pg-zone-title { font-size: 11px; font-weight: 600; fill: var(--vp-c-text-2); letter-spacing: 0.04em; }

.pg-node { stroke-width: 1.2; }
.pg-node-focal { fill: #eef2f7; stroke: #1c2c44; stroke-width: 1.9; }
.pg-node-accent { fill: #f7efe7; stroke: #7b4b2a; stroke-width: 1.75; }
.pg-node-guermantes { fill: #f3f6fa; stroke: #3b5375; }
.pg-node-swann { fill: #faf3ec; stroke: #94623c; }
.pg-node-core { fill: var(--vp-c-bg); stroke: #2f4361; stroke-width: 1.35; }
.pg-node-art { fill: #f1f5f1; stroke: #4b6b58; }
.pg-node-minor { fill: var(--vp-c-bg); stroke: var(--vp-c-divider); }

.dark .pg-node-focal { fill: #243041; stroke: #9dbbe0; }
.dark .pg-node-accent { fill: #33271e; stroke: #d4a373; }
.dark .pg-node-guermantes { fill: #1f2630; stroke: #7b9bc2; }
.dark .pg-node-swann { fill: #2b231c; stroke: #c49364; }
.dark .pg-node-core { fill: #22201d; stroke: #9ab3d4; }
.dark .pg-node-art { fill: #1f2923; stroke: #84ad94; }
.dark .pg-node-minor { fill: #201e1b; stroke: #464038; }

.pg-node-title { font-size: 12px; font-weight: 600; fill: var(--vp-c-text-1); }
.pg-node-sub { font-size: 9.6px; fill: var(--vp-c-text-2); }

.pg-edge { fill: none; stroke-linejoin: round; stroke-linecap: round; }
.pg-edge-blood { stroke: #1c2c44; stroke-width: 1.6; }
.pg-edge-marriage-outer { stroke: #8a5430; stroke-width: 3.6; }
.pg-edge-marriage-inner { stroke: var(--vp-c-bg); stroke-width: 1.4; }
.pg-edge-love { stroke: #9c5b32; stroke-width: 1.5; stroke-dasharray: 5 3.5; }
.pg-edge-social { stroke: #767c85; stroke-width: 1.4; stroke-dasharray: 2.2 3; }
.pg-edge-art { stroke: #466954; stroke-width: 1.55; stroke-dasharray: 6 2.5 1.8 2.5; }

.dark .pg-edge-blood { stroke: #9ab6db; }
.dark .pg-edge-marriage-outer { stroke: #d4a373; }
.dark .pg-edge-love { stroke: #e0ad7d; }
.dark .pg-edge-social { stroke: #9b958b; }
.dark .pg-edge-art { stroke: #87b397; }

.pg-edge-label-bg { fill: var(--vp-c-bg); fill-opacity: 0.92; }
.pg-edge-label { font-size: 10px; font-weight: 500; }
.pg-edge-label-blood { fill: #1c2c44; }
.pg-edge-label-marriage { fill: #7b4b2a; }
.pg-edge-label-love { fill: #8c4f28; }
.pg-edge-label-social { fill: var(--vp-c-text-2); }
.pg-edge-label-art { fill: #3f614d; }

.dark .pg-edge-label-blood { fill: #aec6e6; }
.dark .pg-edge-label-marriage { fill: #e0b589; }
.dark .pg-edge-label-love { fill: #e3b283; }
.dark .pg-edge-label-art { fill: #94bfa4; }

/* Entity index compact tables */
.entity-table-wrap table {
  display: table;
  width: 100%;
  font-size: 0.91rem;
  line-height: 1.62;
}
.entity-table-wrap th {
  white-space: nowrap;
}
.entity-table-wrap td:nth-child(1) {
  font-weight: 600;
  white-space: nowrap;
}
.entity-table-wrap td:nth-child(2) {
  font-style: italic;
  color: var(--vp-c-text-2);
}
.entity-table-wrap td:nth-child(3) {
  white-space: nowrap;
  font-size: 0.84rem;
  color: var(--vp-c-brand-1);
}
"""


def _md_escape_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_vitepress_appendices(docs_dir: Path) -> list[dict[str, str]]:
    """Write 4 appendix markdown pages under docs_dir/appendix/ and return sidebar items."""
    cfgs = load_appendix_configs()
    app_dir = docs_dir / "appendix"
    app_dir.mkdir(parents=True, exist_ok=True)
    sidebar_items: list[dict[str, str]] = []

    # 1. Characters
    if "characters" in cfgs:
        ch = cfgs["characters"]
        out = [
            "---",
            f'title: {json.dumps("附录一 · " + ch["title"], ensure_ascii=False)}',
            "pageClass: appendix-wide",
            "---",
            "",
            f"# 附录一 · {ch['title']}",
            "",
            f'<div class="appendix-note">{html.escape(ch["spoiler_note"])}</div>',
            "",
            "## 称谓与爵位演变速查",
            "",
            "《追忆似水年华》中诸多核心人物的姓氏与爵位随婚姻、继承与命运浮沉屡次更迭，下表集中对照最易混淆的称谓变化：",
            "",
            "| 早期或常见称谓 | 后续称谓 / 爵位演变 | 法文对照 | 演变说明 |",
            "| :--- | :--- | :--- | :--- |",
        ]
        for row in ch["title_evolutions"]:
            out.append(
                f"| **{_md_escape_cell(row['early'])}** | {_md_escape_cell(row['later'])} "
                f"| *{_md_escape_cell(row['fr'])}* | {_md_escape_cell(row['note'])} |"
            )
        out.append("")
        out.append("## 主要虚构人物志")
        out.append("")
        for grp in ch["groups"]:
            out.append(f"### {grp['title']}")
            out.append("")
            for m in grp["members"]:
                v_str = format_vols_zh(m.get("vols", []))
                out.append('<div class="char-card">')
                out.append('  <div class="char-head">')
                out.append(f'    <span class="char-zh">{html.escape(m["zh"])}</span>')
                out.append(f'    <span class="char-fr">{html.escape(m["fr"])}</span>')
                out.append(f'    <span class="char-vols">{html.escape(v_str)}</span>')
                out.append("  </div>")
                if m.get("aliases"):
                    al = "、".join(m["aliases"])
                    out.append(f'  <div class="char-aliases">别名与称谓：{html.escape(al)}</div>')
                out.append(f'  <p class="char-bio">{html.escape(m["bio"])}</p>')
                out.append("</div>")
            out.append("")
        (app_dir / "characters.md").write_text("\n".join(out) + "\n", encoding="utf-8")
        sidebar_items.append({"text": "附录一 · 主要人物志与称谓演变", "link": "/appendix/characters"})

    # 2. Graphs
    if "graphs" in cfgs:
        gr = cfgs["graphs"]
        warns = validate_graphs(gr)
        for w in warns:
            print(f"[appendix:warn] {w}")

        legend_svgs = {
            "blood": '<svg width="28" height="10"><line x1="1" y1="5" x2="27" y2="5" class="pg-edge pg-edge-blood"/></svg>',
            "marriage": '<svg width="28" height="10"><line x1="1" y1="5" x2="27" y2="5" class="pg-edge pg-edge-marriage-outer"/><line x1="1" y1="5" x2="27" y2="5" class="pg-edge pg-edge-marriage-inner"/></svg>',
            "love": '<svg width="28" height="10"><line x1="1" y1="5" x2="27" y2="5" class="pg-edge pg-edge-love"/></svg>',
            "social": '<svg width="28" height="10"><line x1="1" y1="5" x2="27" y2="5" class="pg-edge pg-edge-social"/></svg>',
            "art": '<svg width="28" height="10"><line x1="1" y1="5" x2="27" y2="5" class="pg-edge pg-edge-art"/></svg>',
        }
        legend_html = "".join(
            f'<span class="proust-legend-item">{legend_svgs.get(it["style"], "")}<span>{html.escape(it["label"])}</span></span>'
            for it in gr.get("legend", [])
        )

        out = [
            "---",
            f'title: {json.dumps("附录二 · " + gr["title"], ensure_ascii=False)}',
            "pageClass: appendix-wide",
            "---",
            "",
            f"# 附录二 · {gr['title']}",
            "",
            f'<div class="appendix-note">{html.escape(gr["subtitle"])}。每幅图均聚焦独立专题，与人物志互为参照。</div>',
            "",
            f'<div class="proust-graph-legend">{legend_html}</div>',
            "",
        ]
        for diag in gr["diagrams"]:
            out.append(f"## {diag['title']}")
            out.append("")
            out.append('<div class="proust-graph-wrap">')
            out.append(render_diagram_svg(diag))
            out.append(f'  <p class="proust-graph-caption">{html.escape(diag["caption"])}</p>')
            out.append("</div>")
            out.append("")
        (app_dir / "graphs.md").write_text("\n".join(out) + "\n", encoding="utf-8")
        sidebar_items.append({"text": "附录二 · 人物关系图谱", "link": "/appendix/graphs"})

    # 3. Entities (full empirical index)
    if "entities" in cfgs:
        en = cfgs["entities"]
        total_entries = sum(len(cat["entries"]) for cat in en["categories"])
        toc_links = " · ".join(
            f'<a href="#{cat["id"]}">{html.escape(cat["title"])}（{len(cat["entries"])}）</a>'
            for cat in en["categories"]
        )
        out = [
            "---",
            f'title: {json.dumps("附录三 · " + en["title"], ensure_ascii=False)}',
            "pageClass: appendix-wide",
            "---",
            "",
            f"# 附录三 · {en['title']}",
            "",
            f'<div class="appendix-note">{html.escape(en["intro"])} 本索引共实证收录 <strong>{total_entries:,}</strong> 个规范实体词条，支持页面右上角“检索全书”即时定位。</div>',
            "",
            f'<div class="appendix-toc">{toc_links}</div>',
            "",
        ]
        for cat in en["categories"]:
            out.append(f'## {cat["title"]} {{#{cat["id"]}}}')
            out.append("")
            if cat.get("desc"):
                out.append(cat["desc"])
                out.append("")
            out.append('<div class="entity-table-wrap">')
            out.append("")
            out.append("| 中文译名 | 法文原名及常见变体 | 出场卷次 | 简注 |")
            out.append("| :--- | :--- | :--- | :--- |")
            for item in cat["entries"]:
                fr_disp = item["fr"]
                if item.get("variants"):
                    v_show = item["variants"][:3]
                    fr_disp = f"{fr_disp} ({', '.join(v_show)})"
                v_str = format_vols_zh(item.get("vols", []))
                note = item.get("note", "")
                out.append(
                    f"| {_md_escape_cell(item['zh'])} | {_md_escape_cell(fr_disp)} "
                    f"| {v_str} | {_md_escape_cell(note)} |"
                )
            out.append("")
            out.append("</div>")
            out.append("")
        (app_dir / "entities.md").write_text("\n".join(out) + "\n", encoding="utf-8")
        sidebar_items.append({"text": "附录三 · 全书实体名称索引", "link": "/appendix/entities"})

    # 4. Timeline
    if "timeline" in cfgs:
        tl = cfgs["timeline"]
        total_zh = sum(v["zh_chars"] for v in tl["volumes"])
        total_fr = sum(v["fr_words"] for v in tl["volumes"])
        out = [
            "---",
            f'title: {json.dumps("附录四 · " + tl["title"], ensure_ascii=False)}',
            "pageClass: appendix-wide",
            "---",
            "",
            f"# 附录四 · {tl['title']}",
            "",
            f'<div class="appendix-note">全书七卷二十七单元，法文底本共 {total_fr:,} 词，本中文译本全稿 {total_zh:,} 字。下表统摄各卷架构、时代历史坐标与九大“不由自主的记忆”启示节点。</div>',
            "",
            "## 一、七卷叙事结构与篇幅总览",
            "",
            "| 卷次与中法书名 | 初版年份 | 篇幅 | 叙事阶段与主要空间 | 核心脉络 |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for v in tl["volumes"]:
            title_cell = f"**{v['zh_num']} · {v['zh_title']}**<br>*{v['fr_title']}*"
            len_cell = f"约 {v['zh_chars'] / 10000:.1f} 万字<br>（{len(v['units'])} 单元）"
            stage_cell = f"{v['stage']}<br><small>空间：{v['spaces']}</small>"
            out.append(
                f"| {title_cell} | {_md_escape_cell(v['pub_year'])} | {len_cell} "
                f"| {stage_cell} | {_md_escape_cell(v['arc'])} |"
            )
        out.extend([
            "",
            "## 二、时代历史坐标对照",
            "",
            "| 时期 | 历史事件与社会风尚 | 集中卷次 | 在小说中的映射与作用 |",
            "| :--- | :--- | :--- | :--- |",
        ])
        for h in tl["historical_anchors"]:
            out.append(
                f"| **{_md_escape_cell(h['period'])}** | {_md_escape_cell(h['event'])} "
                f"| {_md_escape_cell(h['vols'])} | {_md_escape_cell(h['impact'])} |"
            )
        out.extend([
            "",
            "## 三、全书“不由自主的记忆”核心节点",
            "",
            "| 序 | 所在卷章 | 感官触发物 | 唤起的往日时空 | 美学与结构意义 |",
            "| :---: | :--- | :--- | :--- | :--- |",
        ])
        for m in tl["involuntary_memories"]:
            out.append(
                f"| {m['order']} | **{_md_escape_cell(m['vol'])}** | {_md_escape_cell(m['trigger'])} "
                f"| {_md_escape_cell(m['recalled'])} | {_md_escape_cell(m['significance'])} |"
            )
        out.append("")
        (app_dir / "timeline.md").write_text("\n".join(out) + "\n", encoding="utf-8")
        sidebar_items.append({"text": "附录四 · 叙事结构与时间线索", "link": "/appendix/timeline"})

    return sidebar_items


# ---------------------------------------------------------------------------
# XeLaTeX Appendix Generator (for proust_complete.pdf omnibus)
# ---------------------------------------------------------------------------

APPENDIX_STY = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{proust_appendix}[2026/12/13 Literary Appendices & TikZ Diagrams for Proust Omnibus]

\RequirePackage{tikz}
\RequirePackage{booktabs}
\RequirePackage{tabularx}
\RequirePackage{longtable}
\RequirePackage{array}
\RequirePackage{ltablex}
\keepXColumns

\definecolor{GraphArt}{RGB}{66, 102, 82}

% 附录导言提示框（瑞士极简左竖线）
\newcommand{\proustappnote}[1]{%
  \par\vspace{2pt}%
  \begingroup
  \footnotesize\color{MutedText}%
  \setlength{\leftskip}{0.9\ccwd}%
  \setlength{\parindent}{0pt}%
  \linespread{1.15}\selectfont
  \noindent\textcolor{AccentWarm}{\rule[-0.15ex]{1.6pt}{1.1em}}\hspace{0.55em}#1\par
  \endgroup
  \vspace{5pt}%
}

% 人物志词条（紧凑双栏词典体，悬挂缩进，防止长名溢行）
\newcommand{\proustcharentry}[4]{%
  % #1=zh, #2=fr, #3=vols, #4=bio (plus optional aliases)
  \par\needspace{3.5\baselineskip}%
  {\raggedright\noindent{\bfseries\color{PrimaryInk}#1}\;%
  {\scriptsize\itshape\color{MutedText}#2}\nobreak\hspace{0.4em}%
  {\fontsize{6.6}{8}\selectfont\color{AccentWarm}［#3］}\par}%
  \vspace{1.0pt}%
  {\setlength{\leftskip}{1.2\ccwd}\setlength{\parindent}{0pt}%
   \fontsize{7.5}{9.6}\selectfont\color{InkMain}#4\par}%
  \vspace{3.6pt}%
}

% 完整实体索引词条（高密度双栏辞典体，参考七星版 Index）
\newcommand{\proustidxentry}[4]{%
  % #1=zh, #2=fr, #3=vols, #4=note
  \par\noindent\hangindent=1.2\ccwd\hangafter=1%
  {\bfseries\color{PrimaryInk}#1}\;%
  {\fontsize{6.8}{8.4}\selectfont\itshape\color{MutedText}#2}%
  \if\relax\detokenize{#4}\relax\else{\fontsize{7.0}{8.6}\selectfont\color{InkMain}——#4}\fi
  \;{\fontsize{6.4}{8.0}\selectfont\color{AccentWarm}［#3］}\par
  \vspace{1.2pt}%
}
"""


def render_latex_appendices(compact: bool = True) -> list[str]:
    """Return LaTeX lines for all 4 appendices to append before \\end{document} in proust_complete.tex."""
    cfgs = load_appendix_configs()
    if not cfgs:
        return []

    lines: list[str] = [
        "",
        "% =======================================================================",
        "% 附 录（全七卷合订本卷末）",
        "% =======================================================================",
        r"\addtocontents{toc}{\protect\setcounter{tocdepth}{0}}",
        r"\proustvolbanner{附\texorpdfstring{\quad}{ }录}{全书附录}{Appendices}",
        r"\renewcommand{\proustvolheader}{全书附录}",
        "",
    ]

    # --- Appendix 1: Characters & Title Evolutions ---
    if "characters" in cfgs:
        ch = cfgs["characters"]
        lines.extend([
            r"\onecolumn",
            r"\renewcommand{\proustpartheader}{附录一 · 主要人物志与称谓演变表}",
            r"\chapter{附录一\texorpdfstring{\quad}{ }主要人物志与称谓演变表}",
            rf"\proustappnote{{{escape_latex(ch['spoiler_note'])}}}",
            "",
            r"\section{称谓与爵位演变速查}",
            "",
            r"\begingroup\fontsize{7.6}{10.0}\selectfont\setlength{\tabcolsep}{4.5pt}\renewcommand{\arraystretch}{1.18}",
            r"\begin{tabularx}{\textwidth}{>{\raggedright\arraybackslash\leavevmode\bfseries\color{PrimaryInk}}p{3.5cm} >{\raggedright\arraybackslash}p{3.6cm} >{\raggedright\arraybackslash\leavevmode\itshape\color{MutedText}}p{4.3cm} X}",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 早期或常见称谓 & \bfseries 后续称谓 / 爵位演变 & \leavevmode\normalfont\bfseries 法文对照 & \bfseries 演变说明 \\",
            r"\midrule",
            r"\endfirsthead",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 早期或常见称谓 & \bfseries 后续称谓 / 爵位演变 & \leavevmode\normalfont\bfseries 法文对照 & \bfseries 演变说明 \\",
            r"\midrule",
            r"\endhead",
            r"\bottomrule",
            r"\endfoot",
        ])
        for row in ch["title_evolutions"]:
            lines.append(
                f"{escape_latex(row['early'])} & {escape_latex(row['later'])} & "
                f"{escape_latex(row['fr'])} & {escape_latex(row['note'])} \\\\"
            )
        lines.extend([
            r"\end{tabularx}",
            r"\endgroup",
            "",
            r"\clearpage",
            r"\section{主要虚构人物志}",
            "",
        ])
        if compact:
            lines.append(r"\begin{multicols}{2}")
        for grp in ch["groups"]:
            lines.append(r"\needspace{7\baselineskip}")
            lines.append(rf"\subsection{{{escape_latex(grp['title'])}}}")
            lines.append("")
            for m in grp["members"]:
                v_str = format_vols_zh(m.get("vols", []))
                bio_full = m["bio"]
                if m.get("aliases"):
                    bio_full = f"【别名：{'、'.join(m['aliases'])}】{bio_full}"
                lines.append(
                    rf"\proustcharentry{{{escape_latex(m['zh'])}}}{{{escape_latex(m['fr'])}}}"
                    rf"{{{escape_latex(v_str)}}}{{{escape_latex(bio_full)}}}"
                )
            lines.append("")
        if compact:
            lines.append(r"\end{multicols}")
            lines.append("")

    # --- Appendix 2: Relationship Graphs (TikZ full-width single column) ---
    if "graphs" in cfgs:
        gr = cfgs["graphs"]
        lines.extend([
            r"\onecolumn",
            r"\renewcommand{\proustpartheader}{附录二 · 人物关系图谱}",
            r"\chapter{附录二\texorpdfstring{\quad}{ }人物关系图谱}",
            "",
            # Legend bar
            r"\begin{center}\fontsize{7.2}{9}\selectfont\color{MutedText}",
            r"\begin{tikzpicture}[baseline=-0.5ex]",
            r"  \draw[PrimaryInk, line width=0.9pt] (0,0) -- (0.65,0);",
            r"\end{tikzpicture}\;血缘/家族亲属\quad",
            r"\begin{tikzpicture}[baseline=-0.5ex]",
            r"  \draw[AccentWarm, double=white, double distance=0.9pt, line width=0.65pt] (0,0) -- (0.65,0);",
            r"\end{tikzpicture}\;婚姻/联姻\quad",
            r"\begin{tikzpicture}[baseline=-0.5ex]",
            r"  \draw[AccentWarm!90, densely dashed, line width=0.75pt] (0,0) -- (0.65,0);",
            r"\end{tikzpicture}\;爱情/情感牵绊\quad",
            r"\begin{tikzpicture}[baseline=-0.5ex]",
            r"  \draw[MutedText!85, densely dotted, line width=0.75pt] (0,0) -- (0.65,0);",
            r"\end{tikzpicture}\;挚友/社交关联\quad",
            r"\begin{tikzpicture}[baseline=-0.5ex]",
            r"  \draw[GraphArt, densely dashdotted, line width=0.85pt] (0,0) -- (0.65,0);",
            r"\end{tikzpicture}\;艺术/精神启示",
            r"\end{center}",
            r"\vspace{2pt}",
        ])
        for idx, diag in enumerate(gr["diagrams"]):
            if idx == 1:
                lines.append(r"\clearpage")
            elif idx > 1:
                lines.append(r"\vspace{6pt}")
            w_cm = 18.6 if idx == 0 else 17.4
            lines.append(rf"\section{{{escape_latex(diag['title'])}}}")
            lines.append(r"\begin{center}")
            lines.append(render_diagram_tikz(diag, target_width_cm=w_cm))
            lines.append(r"\end{center}")
            lines.append(
                rf"\par\vspace{{-2pt}}{{\centering\fontsize{{7.2}}{{9.4}}\selectfont\kaishu\color{{MutedText}}"
                rf"{escape_latex(diag['caption'])}\par}}\vspace{{4pt}}"
            )
            lines.append("")

    # --- Appendix 3: Complete Empirical Entity Index (Balanced two-column dictionary) ---
    if "entities" in cfgs:
        en = cfgs["entities"]
        total_entries = sum(len(cat["entries"]) for cat in en["categories"])
        lines.extend([
            r"\onecolumn",
            r"\renewcommand{\proustpartheader}{附录三 · 全书分类实体名称索引}",
            r"\chapter{附录三\texorpdfstring{\quad}{ }全书分类实体名称索引}",
            rf"\proustappnote{{{escape_latex(en['intro'])} 共实证收录 {total_entries:,} 条规范实体。}}",
            "",
        ])
        if compact:
            lines.append(r"\begin{multicols}{2}")
        for cat in en["categories"]:
            lines.append(r"\needspace{6\baselineskip}")
            lines.append(rf"\section{{{escape_latex(cat['title'])}（{len(cat['entries'])}）}}")
            if cat.get("desc"):
                lines.append(rf"\proustsubtitle{{{escape_latex(cat['desc'])}}}")
            lines.append("")
            for item in cat["entries"]:
                fr_disp = item["fr"]
                if item.get("variants"):
                    fr_disp = f"{fr_disp} ({', '.join(item['variants'][:2])})"
                v_str = format_vols_zh(item.get("vols", []))
                lines.append(
                    rf"\proustidxentry{{{escape_latex(item['zh'])}}}{{{escape_latex(fr_disp)}}}"
                    rf"{{{escape_latex(v_str)}}}{{{escape_latex(item.get('note', ''))}}}"
                )
            lines.append("")
        if compact:
            lines.append(r"\end{multicols}")
            lines.append("")

    # --- Appendix 4: Timeline & Narrative Structure (One-column clean tables) ---
    if "timeline" in cfgs:
        tl = cfgs["timeline"]
        total_zh = sum(v["zh_chars"] for v in tl["volumes"])
        total_fr = sum(v["fr_words"] for v in tl["volumes"])
        lines.extend([
            r"\onecolumn",
            r"\renewcommand{\proustpartheader}{附录四 · 全书叙事结构与时间线索总览}",
            r"\chapter{附录四\texorpdfstring{\quad}{ }全书叙事结构与时间线索总览}",
            rf"\proustappnote{{全书七卷二十七单元，法文底本共 {total_fr:,} 词，中文译本全稿 {total_zh:,} 字。}}",
            "",
            r"\section{一、七卷叙事结构与篇幅总览}",
            "",
            r"\begingroup\fontsize{7.4}{9.8}\selectfont\setlength{\tabcolsep}{4pt}\renewcommand{\arraystretch}{1.18}",
            r"\begin{tabularx}{\textwidth}{>{\raggedright\arraybackslash\leavevmode\bfseries\color{PrimaryInk}}p{3.5cm} >{\raggedright\arraybackslash}p{2.3cm} >{\raggedright\arraybackslash}p{1.8cm} >{\raggedright\arraybackslash}p{4.2cm} X}",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 卷次与书名 & \bfseries 初版 & \bfseries 篇幅 & \bfseries 阶段与主要空间 & \bfseries 核心脉络 \\",
            r"\midrule",
            r"\endfirsthead",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 卷次与书名 & \bfseries 初版 & \bfseries 篇幅 & \bfseries 阶段与主要空间 & \bfseries 核心脉络 \\",
            r"\midrule",
            r"\endhead",
            r"\bottomrule",
            r"\endfoot",
        ])
        for v in tl["volumes"]:
            t_col = (
                f"{escape_latex(v['zh_num'])}·{escape_latex(v['zh_title'])}"
                rf"\newline{{\normalfont\fontsize{{6.4}}{{8}}\selectfont\itshape\color{{MutedText}}{escape_latex(v['fr_title'])}}}"
            )
            pub_tex = escape_latex(v["pub_year"]).replace("（", r"\newline（")
            len_col = rf"约 {v['zh_chars'] / 10000:.1f} 万字\newline（{len(v['units'])} 单元）"
            st_col = rf"{escape_latex(v['stage'])}\newline{{\color{{MutedText}}空间：{escape_latex(v['spaces'])}}}"
            lines.append(
                f"{t_col} & {pub_tex} & {len_col} & {st_col} & {escape_latex(v['arc'])} \\\\"
            )
        lines.extend([
            r"\end{tabularx}",
            r"\endgroup",
            "",
            r"\section{二、时代历史坐标对照}",
            "",
            r"\begingroup\fontsize{7.5}{9.8}\selectfont\setlength{\tabcolsep}{4.5pt}\renewcommand{\arraystretch}{1.18}",
            r"\begin{tabularx}{\textwidth}{>{\raggedright\arraybackslash\leavevmode\bfseries\color{AccentWarm}}p{2.2cm} >{\raggedright\arraybackslash}p{4.2cm} >{\raggedright\arraybackslash}p{2.7cm} X}",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 时期 & \bfseries 历史事件与风尚 & \bfseries 集中卷次 & \bfseries 在小说中的映射与作用 \\",
            r"\midrule",
            r"\endfirsthead",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 时期 & \bfseries 历史事件与风尚 & \bfseries 集中卷次 & \bfseries 在小说中的映射与作用 \\",
            r"\midrule",
            r"\endhead",
            r"\bottomrule",
            r"\endfoot",
        ])
        for h in tl["historical_anchors"]:
            lines.append(
                f"{escape_latex(h['period'])} & {escape_latex(h['event'])} & "
                f"{escape_latex(h['vols'])} & {escape_latex(h['impact'])} \\\\"
            )
        lines.extend([
            r"\end{tabularx}",
            r"\endgroup",
            "",
            r"\section{三、全书“不由自主的记忆”核心节点}",
            "",
            r"\begingroup\fontsize{7.4}{9.8}\selectfont\setlength{\tabcolsep}{4pt}\renewcommand{\arraystretch}{1.18}",
            r"\begin{tabularx}{\textwidth}{>{\centering\arraybackslash\leavevmode\bfseries\color{AccentWarm}}p{0.6cm} >{\raggedright\arraybackslash}p{3.6cm} >{\raggedright\arraybackslash}p{3.6cm} >{\raggedright\arraybackslash}p{4.0cm} X}",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 序 & \bfseries 所在卷章 & \bfseries 感官触发物 & \bfseries 唤起的往日时空 & \bfseries 美学与结构意义 \\",
            r"\midrule",
            r"\endfirsthead",
            r"\toprule",
            r"\leavevmode\normalfont\bfseries 序 & \bfseries 所在卷章 & \bfseries 感官触发物 & \bfseries 唤起的往日时空 & \bfseries 美学与结构意义 \\",
            r"\midrule",
            r"\endhead",
            r"\bottomrule",
            r"\endfoot",
        ])
        for m in tl["involuntary_memories"]:
            lines.append(
                f"{m['order']} & {escape_latex(m['vol'])} & {escape_latex(m['trigger'])} & "
                f"{escape_latex(m['recalled'])} & {escape_latex(m['significance'])} \\\\"
            )
        lines.extend([
            r"\end{tabularx}",
            r"\endgroup",
            "",
        ])

    return lines


if __name__ == "__main__":
    cfgs = load_appendix_configs()
    print("Loaded appendix configs:", list(cfgs.keys()))
    if "graphs" in cfgs:
        warns = validate_graphs(cfgs["graphs"])
        print(f"Graph validation warnings: {len(warns)}")
        for w in warns:
            print("  -", w)
