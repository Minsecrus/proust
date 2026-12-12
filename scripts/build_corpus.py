#!/usr/bin/env python3
"""
Build the canonical 7-volume French corpus (from BeQ / Gallimard 1946-47),
aligned QriDoki plain-text reference (for post-translation silent semantic diffing),
chunk/session schedule, and clean proper-noun lock glossary.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QRIDOKI_REF = Path(
    r"C:\Users\29728\.gemini\antigravity\brain\452eca4f-4e48-4775-bf9e-35efd42a1109\scratch\qridoki_ref"
)

# Chunking & session sizing parameters
TARGET_MIN_WORDS = 520
TARGET_MAX_WORDS = 860
MONSTER_PARA_WORDS = 1100
MONSTER_SPLIT_TARGET = 650
SESSION_MIN_CHUNKS = 4
SESSION_MAX_CHUNKS = 6


def normalize_french(text: str) -> str:
    """Clean BeQ markdown quirks while preserving italics and French text faithfully."""
    text = text.replace("\r\n", "\n").replace("\u00a0", " ")
    # Superscripts like M^me^, I^er^, XVII^e^ -> Mme, Ier, XVIIe
    text = re.sub(r"\^([^^\s]+)\^", r"\1", text)
    # BeQ Vol 4 italic-superscript glitches: M*me*, M*lle*, M*gr*, 1*er*, XVII*e* -> Mme, Mlle...
    text = re.sub(r"\b(M|Dr|Mgr|N|1|2|[IVX]+)\*(me|mes|lle|lles|gr|er|re|e|es)\*", r"\1\2", text)
    # Strip stray BeQ editorial footnote markers like \[1\], [1], (1) attached to words
    text = re.sub(r"\\?\[[0-9]{1,2}\\?\]", "", text)
    text = re.sub(r"(?<=[A-Za-zÀ-ÖØ-öø-ÿ\*])\([0-9]{1,2}\)", "", text)
    # Escaped ellipsis and punctuation from pandoc/epub-to-md
    text = text.replace(r"\...", "...").replace(r"\*", "*").replace(r"\-", "-")
    # Collapse repeated spaces (not newlines)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def is_scene_break_raw(para: str) -> bool:
    s = re.sub(r"[\s\\]+", "", para)
    return s in {"***", "* * *", "＊*＊", "＊＊＊"} or bool(re.fullmatch(r"\*{3,}", s))


def is_heading_block(para: str) -> bool:
    lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
    return bool(lines) and all(ln.startswith("#") for ln in lines)


def strip_qridoki_annotations(text: str) -> str:
    """Strip ⊂...⊃≼...≽ inline annotations to get clean reference Chinese prose."""
    text = re.sub(r"≼[^≽]*≽", "", text, flags=re.DOTALL)
    text = text.replace("⊂", "").replace("⊃", "")
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def count_words(text: str) -> int:
    return len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿŒœÆæ0-9]+(?:'[A-Za-zÀ-ÖØ-öø-ÿŒœÆæ]+)?", text))


def parse_raw_file(raw_path: Path) -> list[dict[str, Any]]:
    """Parse a raw-md chapter into body blocks (preserving headings inside body and scene breaks)."""
    raw_txt = raw_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", raw_txt) if b.strip()]
    # Drop leading top-level chapter headings (# / ##) at file start; keep inline ### subtitles
    idx = 0
    while idx < len(blocks) and is_heading_block(blocks[idx]):
        lines = [ln.strip() for ln in blocks[idx].splitlines() if ln.strip()]
        if all(ln.startswith("# ") or ln.startswith("## ") for ln in lines):
            idx += 1
        else:
            break
    body: list[dict[str, Any]] = []
    for b in blocks[idx:]:
        if is_scene_break_raw(b):
            body.append({"kind": "scene_break", "text": "***"})
        elif is_heading_block(b):
            body.append({"kind": "subtitle", "text": normalize_french(b)})
        else:
            norm = normalize_french(b)
            # Detect pure-italic short verse lines (e.g. Racine's Esther)
            is_verse = (
                norm.startswith("*")
                and norm.endswith("*")
                and norm.count("*") == 2
                and count_words(norm) <= 22
            ) or bool(re.fullmatch(r"\.{5,}", norm))
            body.append(
                {
                    "kind": "verse" if is_verse else "para",
                    "text": norm,
                    "words": count_words(norm),
                }
            )
    return body


def parse_qridoki_file(pol_path: Path) -> list[dict[str, Any]]:
    """Parse a QriDoki polished file into body blocks matching parse_raw_file."""
    txt = pol_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", txt) if b.strip()]
    idx = 0
    while idx < len(blocks) and is_heading_block(blocks[idx]):
        idx += 1
    body: list[dict[str, Any]] = []
    for b in blocks[idx:]:
        if "🥒🥒🥒🥒🥒" in b:
            body.append({"kind": "scene_break", "text": "***"})
        elif is_heading_block(b):
            body.append({"kind": "subtitle", "text": strip_qridoki_annotations(b)})
        else:
            clean = strip_qridoki_annotations(b)
            body.append({"kind": "para", "text": clean})
    return body


def split_by_section_breaks(
    blocks: list[dict[str, Any]], split_kinds: tuple[str, ...] = ("scene_break",)
) -> list[list[dict[str, Any]]]:
    sections: list[list[dict[str, Any]]] = [[]]
    for blk in blocks:
        if blk["kind"] in split_kinds:
            sections.append([])
        else:
            sections[-1].append(blk)
    return sections


def split_raw_for_arrange(
    raw_blocks: list[dict[str, Any]], file_name: str, section_spec: int | list[int]
) -> list[dict[str, Any]]:
    """Mirror arrange.json's section splitting on the French raw blocks."""
    if file_name == "polished-vol9-3.md":
        # Section boundary is the subtitle "### Les intermittences du coeur"
        sections = split_by_section_breaks(raw_blocks, ("subtitle",))
    else:
        sections = split_by_section_breaks(raw_blocks, ("scene_break",))

    if isinstance(section_spec, int):
        return sections[section_spec]
    a, b = section_spec
    merged: list[dict[str, Any]] = []
    for i in range(a, b + 1):
        if i > a:
            merged.append({"kind": "scene_break", "text": "***"})
        merged.extend(sections[i])
    return merged


def split_qridoki_for_arrange(
    pol_blocks: list[dict[str, Any]], section_spec: int | list[int]
) -> list[dict[str, Any]]:
    sections = split_by_section_breaks(pol_blocks, ("scene_break",))
    # Strip leading heading if arrange placed one right after cucumber
    cleaned_sections = []
    for sec in sections:
        i = 0
        while i < len(sec) and sec[i]["kind"] == "subtitle" and sec[i]["text"].startswith("##"):
            i += 1
        cleaned_sections.append(sec[i:])
    if isinstance(section_spec, int):
        return cleaned_sections[section_spec]
    a, b = section_spec
    merged: list[dict[str, Any]] = []
    for i in range(a, b + 1):
        if i > a:
            merged.append({"kind": "scene_break", "text": "***"})
        merged.extend(cleaned_sections[i])
    return merged


def split_monster_paragraph(text: str, target_words: int = MONSTER_SPLIT_TARGET) -> list[str]:
    """Split an unusually long (>1100w) French paragraph at safe sentence boundaries."""
    # Split after sentence-ending punctuation followed by space and uppercase or French quote
    sents = re.split(r'(?<=[.!?»])\s+(?=[A-ZÀ-ÖØ-Þ«—–-]|")', text)
    if len(sents) <= 1:
        # Fallback: split on semicolons
        sents = re.split(r"(?<=;)\s+", text)
    parts: list[str] = []
    cur: list[str] = []
    cur_w = 0
    for s in sents:
        sw = count_words(s)
        if cur and cur_w + sw > target_words + 150:
            parts.append(" ".join(cur).strip())
            cur = [s]
            cur_w = sw
        else:
            cur.append(s)
            cur_w += sw
    if cur:
        if len(parts) > 0 and cur_w < 180:
            parts[-1] = parts[-1] + " " + " ".join(cur).strip()
        else:
            parts.append(" ".join(cur).strip())
    return parts


def align_reference_paragraphs(
    fr_paras: list[dict[str, Any]], zh_blocks: list[dict[str, Any]]
) -> list[str]:
    """Align cleaned QriDoki Chinese paragraphs to French body paragraphs (best-effort 1-to-1)."""
    zh_paras = [b["text"] for b in zh_blocks if b["kind"] != "scene_break"]
    if len(zh_paras) == len(fr_paras):
        return zh_paras
    # Fallback: proportional mapping by cumulative length
    fr_lens = [max(1, len(p["text"])) for p in fr_paras]
    fr_total = sum(fr_lens)
    zh_lens = [max(1, len(z)) for z in zh_paras]
    zh_total = max(1, sum(zh_lens))
    zh_cum = []
    acc = 0.0
    for l in zh_lens:
        acc += l / zh_total
        zh_cum.append(acc)
    aligned: list[str] = []
    fr_acc = 0.0
    z_idx = 0
    for i, fl in enumerate(fr_lens):
        fr_acc += fl / fr_total
        bucket: list[str] = []
        while z_idx < len(zh_paras) and (
            i == len(fr_lens) - 1 or zh_cum[z_idx] <= fr_acc + 0.002
        ):
            bucket.append(zh_paras[z_idx])
            z_idx += 1
        aligned.append("\n".join(bucket))
    return aligned


def flatten_arrange_units(arrange: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten the 7-volume arrange tree into ordered translatable leaf/body units."""
    units: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], vol_num: int, vol_title: str, path_titles: list[str]):
        cur_path = path_titles + [node["title"]]
        if node.get("parts"):
            units.append(
                {
                    "vol_num": vol_num,
                    "vol_title": vol_title,
                    "path_titles": cur_path,
                    "title": node["title"],
                    "parts": node["parts"],
                }
            )
        for child in node.get("children", []):
            walk(child, vol_num, vol_title, cur_path)

    for idx, vol_node in enumerate(arrange["book"]["children"], start=1):
        walk(vol_node, idx, vol_node["title"], [])
    return units


def build_clean_glossaries(
    qridoki_ref: Path, overrides_path: Path
) -> tuple[dict[str, str], dict[str, str]]:
    """
    Build two clean, non-overlapping tables from QriDoki's 5079-entry glossary:
      1. hard_locks (proper nouns, titles, works, fixed kinship) — mandatory consistency
      2. soft_items (low-ambiguity Belle Époque objects, motifs, cultural terms) — optional reference
    """
    raw_g = json.loads(
        (qridoki_ref / "translated-md" / "vol15" / "glossary.json").read_text(encoding="utf-8")
    )
    ov = json.loads(overrides_path.read_text(encoding="utf-8"))
    drop_set = set(ov.get("drop_keys", []))
    soft_drop = {w.lower() for w in ov.get("soft_drop_words", [])}
    cascade_zh: dict[str, str] = ov.get("cascade_zh", {})
    manual_locks: dict[str, str] = ov.get("lock", {})

    def apply_cascade(zh_val: str) -> str:
        for old_stem, new_stem in cascade_zh.items():
            zh_val = zh_val.replace(old_stem, new_stem)
        return zh_val

    locks: dict[str, str] = {}
    softs: dict[str, str] = {}

    for key, val in raw_g.items():
        if not isinstance(val, dict) or not val.get("zh"):
            continue
        k = normalize_french(key).strip()
        zh = str(val["zh"]).strip()
        if not k or not zh or k in drop_set:
            continue
        # Skip meta-disambiguation keys with parentheses that never literally appear in French text
        if "(" in k or ")" in k or "（" in k or "/" in k:
            continue
        if len(k) < 3:
            continue
        zh_clean = re.sub(r"（[^）]{15,}）", "", zh).strip()
        zh_clean = zh_clean.strip("「」")
        zh_clean = apply_cascade(zh_clean)

        if any(ch.isupper() for ch in k):
            locks[k] = zh_clean
        else:
            # Lowercase cultural/object/motif reference item
            if k.lower() in soft_drop or k in manual_locks:
                continue
            # Require either multi-word expression or >=6-char domain term to avoid noisy common words
            if (" " in k or "-" in k or "'" in k) or len(k) >= 6:
                softs[k] = zh_clean

    # Apply curated manual locks last (highest priority) and remove from softs
    for k, zh in manual_locks.items():
        nk = normalize_french(k)
        locks[nk] = zh
        softs.pop(nk, None)

    for d in drop_set:
        if d not in manual_locks:
            locks.pop(d, None)

    locks_sorted = dict(sorted(locks.items(), key=lambda kv: (-len(kv[0]), kv[0])))
    softs_sorted = dict(sorted(softs.items(), key=lambda kv: (-len(kv[0]), kv[0])))
    return locks_sorted, softs_sorted


def chunk_paragraphs(unit_id: str, paras: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Group paragraphs into 520-860w chunks, keeping verse runs intact and splitting >1100w monsters."""
    expanded: list[dict[str, Any]] = []
    for p in paras:
        if p["kind"] == "para" and p["words"] > MONSTER_PARA_WORDS:
            sub_texts = split_monster_paragraph(p["text"], MONSTER_SPLIT_TARGET)
            for s_idx, st in enumerate(sub_texts):
                expanded.append(
                    {
                        "pid": f"{p['pid']}.{s_idx + 1}",
                        "orig_pid": p["pid"],
                        "split_index": s_idx,
                        "split_total": len(sub_texts),
                        "kind": "para",
                        "text": st,
                        "words": count_words(st),
                        "scene_break_before": p["scene_break_before"] if s_idx == 0 else False,
                        "qridoki_ref": p["qridoki_ref"] if s_idx == 0 else "",
                    }
                )
        else:
            expanded.append(
                {
                    "pid": p["pid"],
                    "orig_pid": p["pid"],
                    "split_index": 0,
                    "split_total": 1,
                    "kind": p["kind"],
                    "text": p["text"],
                    "words": p["words"],
                    "scene_break_before": p["scene_break_before"],
                    "qridoki_ref": p["qridoki_ref"],
                }
            )

    chunks: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    cur_w = 0

    def flush():
        nonlocal cur, cur_w
        if not cur:
            return
        cid = f"{unit_id}_k{len(chunks) + 1:03d}"
        chunks.append(
            {
                "chunk_id": cid,
                "unit_id": unit_id,
                "index": len(chunks),
                "words": cur_w,
                "scene_break_before": bool(cur[0]["scene_break_before"]),
                "paragraphs": cur,
            }
        )
        cur = []
        cur_w = 0

    for i, item in enumerate(expanded):
        w = item["words"]
        # Flush before a scene break if current chunk already has decent size
        if cur and item["scene_break_before"] and cur_w >= 260:
            flush()
        # Keep verse runs together whenever possible
        in_verse_run = cur and cur[-1]["kind"] == "verse" and item["kind"] == "verse"
        if cur and not in_verse_run and (cur_w + w > TARGET_MAX_WORDS and cur_w >= TARGET_MIN_WORDS - 140):
            flush()
        cur.append(item)
        cur_w += w
        # If single item already exceeded max, flush right away unless next is continuation of verse
        next_is_verse = (i + 1 < len(expanded)) and expanded[i + 1]["kind"] == "verse"
        if cur_w >= TARGET_MAX_WORDS and not (item["kind"] == "verse" and next_is_verse):
            flush()
    flush()

    # Merge tiny trailing tail chunk (<180w) into previous chunk if safe
    if len(chunks) >= 2 and chunks[-1]["words"] < 180 and not chunks[-1]["scene_break_before"]:
        prev = chunks[-2]
        tail = chunks.pop()
        prev["paragraphs"].extend(tail["paragraphs"])
        prev["words"] += tail["words"]

    # Group chunks into persistent translation sessions (4-6 chunks each)
    sessions: list[dict[str, Any]] = []
    s_cur: list[str] = []
    s_words = 0
    for c in chunks:
        if s_cur and (
            len(s_cur) >= SESSION_MAX_CHUNKS
            or (c["scene_break_before"] and len(s_cur) >= 3)
            or (s_words >= 3600 and len(s_cur) >= SESSION_MIN_CHUNKS)
        ):
            sid = f"{unit_id}_s{len(sessions) + 1:02d}"
            sessions.append({"session_id": sid, "unit_id": unit_id, "chunk_ids": s_cur, "words": s_words})
            s_cur = []
            s_words = 0
        s_cur.append(c["chunk_id"])
        s_words += c["words"]
    if s_cur:
        sid = f"{unit_id}_s{len(sessions) + 1:02d}"
        sessions.append({"session_id": sid, "unit_id": unit_id, "chunk_ids": s_cur, "words": s_words})

    return chunks, sessions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--qridoki-ref", type=Path, default=DEFAULT_QRIDOKI_REF)
    parser.add_argument("--glossary-only", action="store_true", help="Only rebuild glossary & soft_items")
    parser.add_argument("--vols", type=int, nargs="*", help="Optional volume numbers to rewrite (e.g. --vols 2 3 4 5 6 7)")
    args = parser.parse_args()
    qref: Path = args.qridoki_ref
    target_vols = set(args.vols) if args.vols else None

    # 1. Build lean proper-noun lock glossary + optional soft cultural reference table
    glossary, soft_items = build_clean_glossaries(qref, PROJECT_ROOT / "config" / "overrides.json")
    (PROJECT_ROOT / "config" / "glossary.json").write_text(
        json.dumps(glossary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (PROJECT_ROOT / "config" / "soft_items.json").write_text(
        json.dumps(soft_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Built lean proper-noun glossary: {len(glossary)} entries | soft cultural items: {len(soft_items)} entries")
    if args.glossary_only:
        return

    arrange = json.loads((qref / "publish" / "arrange.json").read_text(encoding="utf-8"))
    units_spec = flatten_arrange_units(arrange)

    corpus_dir = PROJECT_ROOT / "corpus"
    corpus_dir.mkdir(parents=True, exist_ok=True)

    # 2. Build canonical 7-volume units, chunks, and sessions
    manifest_units: list[dict[str, Any]] = []
    vol_unit_counter: dict[int, int] = {}
    total_words = 0
    total_chunks = 0
    total_sessions = 0
    exact_align_count = 0

    for spec in units_spec:
        vnum = spec["vol_num"]
        vol_unit_counter[vnum] = vol_unit_counter.get(vnum, 0) + 1
        uid = f"v{vnum:02d}_u{vol_unit_counter[vnum]:02d}"

        fr_blocks_all: list[dict[str, Any]] = []
        zh_blocks_all: list[dict[str, Any]] = []

        for part in spec["parts"]:
            if isinstance(part, str):
                fname = part
                sec_spec = None
            else:
                fname = part["file"]
                sec_spec = part["section"]

            m = re.match(r"polished-vol(\d+)-(\d+)\.md", fname)
            assert m, f"Unexpected filename: {fname}"
            rv, rc = int(m.group(1)), int(m.group(2))
            raw_path = qref / "raw-md" / f"vol{rv}" / "chapters" / f"{rc:03d}.md"
            pol_path = qref / "polish" / "dev" / "chapters" / fname

            rb = parse_raw_file(raw_path)
            pb = parse_qridoki_file(pol_path)
            if sec_spec is not None:
                rb = split_raw_for_arrange(rb, fname, sec_spec)
                pb = split_qridoki_for_arrange(pb, sec_spec)

            fr_blocks_all.extend(rb)
            zh_blocks_all.extend(pb)

        # Collapse scene_break markers into scene_break_before flag on body paragraphs
        fr_paras: list[dict[str, Any]] = []
        pending_break = False
        p_idx = 0
        for blk in fr_blocks_all:
            if blk["kind"] == "scene_break":
                pending_break = True
                continue
            p_idx += 1
            fr_paras.append(
                {
                    "pid": f"{uid}_p{p_idx:04d}",
                    "kind": blk["kind"],
                    "text": blk["text"],
                    "words": blk.get("words", count_words(blk["text"])),
                    "scene_break_before": pending_break,
                }
            )
            pending_break = False

        zh_body_count = sum(1 for b in zh_blocks_all if b["kind"] != "scene_break")
        if zh_body_count == len(fr_paras):
            exact_align_count += 1
        aligned_zh = align_reference_paragraphs(fr_paras, zh_blocks_all)
        for p, z in zip(fr_paras, aligned_zh):
            p["qridoki_ref"] = z

        chunks, sessions = chunk_paragraphs(uid, fr_paras)
        u_words = sum(p["words"] for p in fr_paras)
        total_words += u_words
        total_chunks += len(chunks)
        total_sessions += len(sessions)

        vol_dir = corpus_dir / f"vol{vnum:02d}"
        vol_dir.mkdir(parents=True, exist_ok=True)
        unit_payload = {
            "unit_id": uid,
            "vol_num": vnum,
            "vol_title": spec["vol_title"],
            "path_titles": spec["path_titles"],
            "title": spec["title"],
            "words": u_words,
            "paragraph_count": len(fr_paras),
            "qridoki_exact_align": zh_body_count == len(fr_paras),
            "chunks": chunks,
            "sessions": sessions,
        }
        if target_vols is None or vnum in target_vols:
            (vol_dir / f"{uid}.json").write_text(
                json.dumps(unit_payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        manifest_units.append(
            {
                "unit_id": uid,
                "vol_num": vnum,
                "vol_title": spec["vol_title"],
                "path_titles": spec["path_titles"],
                "words": u_words,
                "paragraphs": len(fr_paras),
                "chunks": len(chunks),
                "sessions": len(sessions),
                "exact_align": zh_body_count == len(fr_paras),
                "file": f"corpus/vol{vnum:02d}/{uid}.json",
            }
        )

    manifest = {
        "total_volumes": 7,
        "total_units": len(manifest_units),
        "total_words": total_words,
        "total_chunks": total_chunks,
        "total_sessions": total_sessions,
        "exact_align_units": exact_align_count,
        "units": manifest_units,
    }
    (corpus_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Built canonical 7-volume corpus: {len(manifest_units)} units, "
        f"{total_words:,} words, {total_chunks} chunks, {total_sessions} sessions "
        f"({exact_align_count}/{len(manifest_units)} exact 1:1 QriDoki para alignment)"
    )
    for u in manifest_units:
        label = " / ".join(u["path_titles"])
        print(
            f"  {u['unit_id']} | {u['words']:7,d}w | {u['paragraphs']:4d}p | "
            f"{u['chunks']:3d} chunks | {u['sessions']:2d} sessions | align={'OK' if u['exact_align'] else 'APPROX'} | {label}"
        )


if __name__ == "__main__":
    main()
