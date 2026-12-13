#!/usr/bin/env python3
"""
3-rule zero-false-positive deterministic sanity checker for translated chunks/units:
  1. Hard proper-noun lock consistency (from config/overrides.json)
  2. Severe length-ratio anomaly detection (catches accidentally dropped clauses/paragraphs)
  3. Formatting & artifact sanity (no stray QriDoki annotations, broken quotes, raw superscripts)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def count_zh_chars(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def check_paragraph(
    pid: str,
    fr_text: str,
    zh_text: str,
    fr_words: int,
    hard_locks: dict[str, str],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []

    # Rule 1: Hard proper-noun lock check (only curated high-confidence locks)
    for fr_term, zh_term in hard_locks.items():
        # Case-sensitive whole-word check for capitalized terms, case-insensitive for lowercase locks
        flags = 0 if any(c.isupper() for c in fr_term) else re.IGNORECASE
        pat = r"(?<![A-Za-zÀ-ÖØ-öø-ÿ])" + re.escape(fr_term) + r"(?![A-Za-zÀ-ÖØ-öø-ÿ])"
        if re.search(pat, fr_text, flags=flags):
            # Allow stripping common suffix like 夫人/河 when context already handles it, check core stem
            core = zh_term.rstrip("河") if fr_term == "Vivonne" else zh_term
            if core not in zh_text:
                issues.append(
                    {
                        "rule": "proper_noun_lock",
                        "pid": pid,
                        "detail": f"FR '{fr_term}' matched, expected ZH '{zh_term}' not found",
                    }
                )

    # Rule 2: Severe length-ratio drop or runaway bloat (only on substantial paragraphs >=60 words)
    zh_chars = count_zh_chars(zh_text)
    if fr_words >= 60:
        ratio = zh_chars / max(1, fr_words)
        if ratio < 1.15:
            issues.append(
                {
                    "rule": "length_drop",
                    "pid": pid,
                    "detail": f"Possible omission: {zh_chars} ZH chars / {fr_words} FR words (ratio={ratio:.2f} < 1.15)",
                }
            )
        elif ratio > 3.20:
            issues.append(
                {
                    "rule": "length_bloat",
                    "pid": pid,
                    "detail": f"Possible over-expansion: {zh_chars} ZH chars / {fr_words} FR words (ratio={ratio:.2f} > 3.20)",
                }
            )
    elif fr_words >= 5 and zh_chars == 0:
        issues.append({"rule": "empty_translation", "pid": pid, "detail": "Zero Chinese characters produced"})

    # Rule 3: Formatting / stray artifact check
    if any(ch in zh_text for ch in ("⊂", "⊃", "≼", "≽")):
        issues.append({"rule": "stray_markup", "pid": pid, "detail": "QriDoki annotation marker leaked"})
    if re.search(r"\^[A-Za-z]{1,4}\^", zh_text):
        issues.append({"rule": "stray_markup", "pid": pid, "detail": "Raw BeQ superscript marker leaked"})
    if re.search(r"^——[“「]", zh_text.strip()):
        issues.append({"rule": "mixed_dialogue_punct", "pid": pid, "detail": "Mixed —— and “ at dialogue start"})
    # Unbalanced Chinese double quotes (checked per-para only for non-split paras;
    # split monster paras like p0027.1 + p0027.2 are checked after rejoining in check_unit)
    if "." not in pid and zh_text.count("“") != zh_text.count("”"):
        issues.append(
            {
                "rule": "unbalanced_quotes",
                "pid": pid,
                "detail": f"Unbalanced quotes: “={zh_text.count('“')}, ”={zh_text.count('”')}",
            }
        )
    # Stray untranslated Latin/French phrase inside asterisks (e.g. *a priori*)
    stray_latin = re.findall(r"\*[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ\s'\-]{3,}\*", zh_text)
    if stray_latin:
        issues.append(
            {
                "rule": "stray_foreign",
                "pid": pid,
                "detail": f"Untranslated italicized foreign phrase: {stray_latin[:3]}",
            }
        )

    return issues


def check_unit(unit_id: str) -> list[dict[str, Any]]:
    manifest = json.loads((PROJECT_ROOT / "corpus" / "manifest.json").read_text(encoding="utf-8"))
    u_meta = next((u for u in manifest["units"] if u["unit_id"] == unit_id), None)
    if not u_meta:
        raise SystemExit(f"Unknown unit_id: {unit_id}")
    unit = json.loads((PROJECT_ROOT / u_meta["file"]).read_text(encoding="utf-8"))
    hard_locks = json.loads((PROJECT_ROOT / "config" / "overrides.json").read_text(encoding="utf-8"))["lock"]

    all_issues: list[dict[str, Any]] = []
    checked_chunks = 0
    split_buf: dict[str, list[str]] = {}
    for chunk in unit["chunks"]:
        cid = chunk["chunk_id"]
        # Prefer polished session output if present, else chunk final
        cpath = PROJECT_ROOT / "translations" / "chunks" / f"{cid}.json"
        if not cpath.exists():
            continue
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        zh_paras = cdata.get("polished") or cdata.get("final") or cdata.get("draft") or []
        if len(zh_paras) != len(chunk["paragraphs"]):
            all_issues.append(
                {
                    "rule": "para_count_mismatch",
                    "pid": cid,
                    "detail": f"Expected {len(chunk['paragraphs'])} paras, got {len(zh_paras)}",
                }
            )
            continue
        checked_chunks += 1
        for fp, zp in zip(chunk["paragraphs"], zh_paras):
            all_issues.extend(check_paragraph(fp["pid"], fp["text"], zp, fp["words"], hard_locks))
            if "." in fp["pid"]:
                base = fp["pid"].split(".")[0]
                split_buf.setdefault(base, []).append(zp)

    for base_pid, parts in split_buf.items():
        joined = "".join(parts)
        if joined.count("“") != joined.count("”"):
            all_issues.append(
                {
                    "rule": "unbalanced_quotes",
                    "pid": base_pid,
                    "detail": f"Unbalanced quotes across split para: “={joined.count('“')}, ”={joined.count('”')}",
                }
            )

    print(f"[sanity_check] {unit_id}: checked {checked_chunks}/{len(unit['chunks'])} chunks, {len(all_issues)} issue(s)")
    for iss in all_issues:
        print(f"  - [{iss['rule']}] {iss['pid']}: {iss['detail']}")
    return all_issues


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("unit_id", help="Unit ID to check, e.g. v01_u01")
    args = parser.parse_args()
    issues = check_unit(args.unit_id)
    sys.exit(0 if not issues else 1)


if __name__ == "__main__":
    main()
