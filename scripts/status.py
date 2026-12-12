#!/usr/bin/env python3
"""
Show real-time translation progress across all 7 volumes / 27 canonical units,
including exact next 5-session wave indices for seamless resume in any new conversation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "corpus" / "manifest.json").read_text(encoding="utf-8"))
TITLES = json.loads((ROOT / "config" / "titles.json").read_text(encoding="utf-8")).get("units", {})
CHUNKS_DIR = ROOT / "translations" / "chunks"
SESSIONS_DIR = ROOT / "translations" / "sessions"


def main():
    total_chunks = 0
    done_chunks = 0
    checked_chunks = 0
    polished_chunks = 0
    total_sessions = 0
    done_sessions = 0

    print(f"{'UNIT':7s} | {'CHUNKS':9s} | {'CHK/POL':9s} | {'SESSIONS':8s} | {'NEXT WAVE':14s} | TITLE")
    print("-" * 96)

    for u in MANIFEST["units"]:
        uid = u["unit_id"]
        unit = json.loads((ROOT / u["file"]).read_text(encoding="utf-8"))
        c_tot = len(unit["chunks"])
        s_tot = len(unit["sessions"])
        c_done = 0
        c_chk = 0
        c_pol = 0
        for ch in unit["chunks"]:
            cp = CHUNKS_DIR / f"{ch['chunk_id']}.json"
            if cp.exists():
                c_done += 1
                d = json.loads(cp.read_text(encoding="utf-8"))
                if d.get("checked"):
                    c_chk += 1
                if d.get("polished"):
                    c_pol += 1
        pending_s = []
        s_done = 0
        for idx, sess in enumerate(unit["sessions"]):
            if (SESSIONS_DIR / f"{sess['session_id']}.json").exists():
                s_done += 1
            else:
                pending_s.append(idx)

        total_chunks += c_tot
        done_chunks += c_done
        checked_chunks += c_chk
        polished_chunks += c_pol
        total_sessions += s_tot
        done_sessions += s_done

        next_wave = str(pending_s[:5]) if pending_s else "DONE"
        title = " / ".join(TITLES.get(uid, u["path_titles"]))
        # Only print active volumes (vol 1 + any unit with progress) concisely, or all 27 cleanly
        marker = "*" if c_done > 0 and pending_s else ("+" if not pending_s else " ")
        print(
            f"{marker}{uid:6s} | {c_done:3d}/{c_tot:<5d} | {c_chk:3d}/{c_pol:<5d} | "
            f"{s_done:2d}/{s_tot:<5d} | {next_wave:14s} | {title}"
        )

    print("-" * 96)
    pct = 100.0 * done_chunks / max(1, total_chunks)
    print(
        f"TOTAL   | {done_chunks}/{total_chunks} chunks ({pct:.2f}%), "
        f"checked={checked_chunks}, polished={polished_chunks}, "
        f"sessions={done_sessions}/{total_sessions}"
    )


if __name__ == "__main__":
    main()
