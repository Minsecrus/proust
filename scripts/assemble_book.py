#!/usr/bin/env python3
"""
Assemble translated chunks/sessions into clean Markdown chapters and volumes.
Seamlessly rejoins any monster paragraphs split during chunking.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def assemble_unit(unit_id: str, allow_partial: bool = True) -> Path:
    manifest = json.loads((PROJECT_ROOT / "corpus" / "manifest.json").read_text(encoding="utf-8"))
    u_meta = next((u for u in manifest["units"] if u["unit_id"] == unit_id), None)
    if not u_meta:
        raise SystemExit(f"Unknown unit_id: {unit_id}")
    unit = json.loads((PROJECT_ROOT / u_meta["file"]).read_text(encoding="utf-8"))

    # Collect per-paragraph final text, preferring polished > final > draft
    assembled_paras: list[dict[str, Any]] = []
    done_chunks = 0

    for chunk in unit["chunks"]:
        cid = chunk["chunk_id"]
        cpath = PROJECT_ROOT / "translations" / "chunks" / f"{cid}.json"
        if not cpath.exists():
            if not allow_partial:
                raise SystemExit(f"Missing translated chunk: {cid}")
            continue
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        zh_list = cdata.get("polished") or cdata.get("final") or cdata.get("draft")
        if not zh_list or len(zh_list) != len(chunk["paragraphs"]):
            raise SystemExit(f"Paragraph count mismatch in {cid}")
        done_chunks += 1
        for fp, zt in zip(chunk["paragraphs"], zh_list):
            zt = zt.strip()
            if fp["split_index"] > 0 and assembled_paras and assembled_paras[-1]["orig_pid"] == fp["orig_pid"]:
                # Seamlessly rejoin split monster paragraph
                assembled_paras[-1]["text"] += zt
            else:
                assembled_paras.append(
                    {
                        "orig_pid": fp["orig_pid"],
                        "kind": fp["kind"],
                        "scene_break_before": fp["scene_break_before"],
                        "text": zt,
                    }
                )

    titles_path = PROJECT_ROOT / "config" / "titles.json"
    title_overrides = (
        json.loads(titles_path.read_text(encoding="utf-8")).get("units", {})
        if titles_path.exists()
        else {}
    )
    path_titles = title_overrides.get(unit_id, unit["path_titles"])

    lines: list[str] = []
    for idx, title in enumerate(path_titles):
        prefix = "#" * (idx + 1)
        lines.append(f"{prefix} {title}")
    lines.append("")

    for p in assembled_paras:
        if p["scene_break_before"]:
            lines.append("***")
            lines.append("")
        lines.append(p["text"])
        lines.append("")

    out_dir = PROJECT_ROOT / "translations" / "book"
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if done_chunks == len(unit["chunks"]) else f"_partial_{done_chunks}of{len(unit['chunks'])}"
    out_path = out_dir / f"{unit_id}{suffix}.md"
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    zh_chars = sum(len(p["text"]) for p in assembled_paras)
    print(
        f"[assemble] {unit_id}: {done_chunks}/{len(unit['chunks'])} chunks -> "
        f"{out_path} ({len(assembled_paras)} paras, {zh_chars:,} chars)"
    )
    return out_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("unit_id")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    assemble_unit(args.unit_id, allow_partial=not args.strict)


if __name__ == "__main__":
    main()
