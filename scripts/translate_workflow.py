#!/usr/bin/env python3
"""
Antigravity run_workflow translation script for À la recherche du temps perdu.

Architecture ("Loose Creative Front, Quiet Safety Backstop"):
  1. Persistent multi-turn Translator per session (4-6 chunks, 520-860 FR words/chunk):
     - Minimal 4-principle manifesto + 2 tuning exemplars
     - Only matched proper-noun locks for the current chunk (5-20 short FR->ZH pairs)
     - Real French+Chinese lookbehind on Turn 0, natural conversation memory on Turns 1..N,
       plus 1-paragraph French lookahead on every turn
     - Strictly blind to QriDoki Chinese (zero anchoring bias)
  2. Quiet Tri-Source Semantic Checker (French + Ours + QriDoki):
     - Strictly forbidden from touching style; flags & minimally fixes only concrete semantic bugs
  3. Lightweight Scene Read-Aloud Polish:
     - Literary editor reads the finished session aloud in Chinese (with French beside it)
       and smooths only genuine cadence/seam/voice slips
  4. Crash-proof disk persistence after EVERY chunk and EVERY session.

Args (JSON dict passed via run_workflow):
  unit_id: str                # e.g. "v01_u01" (or use unit_ids: list[str] for multi-chapter parallel)
  unit_ids: list[str]         # optional list of unit_ids to run in parallel
  session_indices: list[int]  # optional 0-based session indices to run within unit_id (e.g. [0])
  max_chunks: int             # optional cap on chunks within a session (useful for quick calibration)
  skip_check: bool            # default False
  skip_polish: bool           # default False
  model: str                  # default "inherit"
"""
import json
import re
from pathlib import Path

ROOT = Path(WORKSPACES[0]) if WORKSPACES else Path(r"d:\Projects\proust")
PROMPTS = json.loads((ROOT / "config" / "prompts.json").read_text(encoding="utf-8"))
GLOSSARY = json.loads((ROOT / "config" / "glossary.json").read_text(encoding="utf-8"))
SOFT_ITEMS = (
    json.loads((ROOT / "config" / "soft_items.json").read_text(encoding="utf-8"))
    if (ROOT / "config" / "soft_items.json").exists()
    else {}
)
ERRATA = (
    json.loads((ROOT / "config" / "errata.json").read_text(encoding="utf-8")).get("verified_in_corpus", [])
    if (ROOT / "config" / "errata.json").exists()
    else []
)
OVERRIDES = json.loads((ROOT / "config" / "overrides.json").read_text(encoding="utf-8"))["lock"]
MANIFEST = json.loads((ROOT / "corpus" / "manifest.json").read_text(encoding="utf-8"))

CHUNKS_OUT = ROOT / "translations" / "chunks"
SESSIONS_OUT = ROOT / "translations" / "sessions"
CHUNKS_OUT.mkdir(parents=True, exist_ok=True)
SESSIONS_OUT.mkdir(parents=True, exist_ok=True)

# Precompile regexes for fast glossary & soft-item hit-matching
_GLOSSARY_ITEMS = []
for _k, _v in GLOSSARY.items():
    _flags = 0 if any(c.isupper() for c in _k) else re.IGNORECASE
    _pat = re.compile(r"(?<![A-Za-zÀ-ÖØ-öø-ÿ])" + re.escape(_k) + r"(?![A-Za-zÀ-ÖØ-öø-ÿ])", _flags)
    _GLOSSARY_ITEMS.append((_k, _v, _pat))

_SOFT_ITEMS_COMPILED = []
for _k, _v in SOFT_ITEMS.items():
    _pat = re.compile(r"(?<![A-Za-zÀ-ÖØ-öø-ÿ])" + re.escape(_k) + r"(?![A-Za-zÀ-ÖØ-öø-ÿ])", re.IGNORECASE)
    _SOFT_ITEMS_COMPILED.append((_k, _v, _pat))


def match_soft_items(fr_text: str, hard_keys: set[str], limit: int = 10) -> list[tuple[str, str]]:
    """Return a few non-binding Belle Époque object/motif references present in fr_text."""
    hits: list[tuple[str, str]] = []
    for k, v, pat in _SOFT_ITEMS_COMPILED:
        if k in hard_keys:
            continue
        if pat.search(fr_text):
            if any(k.lower() in hk.lower() for hk, _ in hits):
                continue
            hits.append((k, v))
            if len(hits) >= limit:
                break
    return hits


def match_errata(unit_id: str, fr_text: str) -> list[str]:
    """Return 1-line philological errata notes ONLY when this chunk hits a verified 1946-47 corruption."""
    notes: list[str] = []
    for item in ERRATA:
        uid_spec = item.get("unit_id", "")
        if unit_id not in uid_spec:
            continue
        sub = item.get("match_substring") or item.get("beq_1946_text", "")[:40]
        if sub and sub in fr_text:
            notes.append(
                f"- 底本 `{sub}` → 校勘定作 `{item['critical_reading']}`：{item['translation_note']}"
            )
    return notes


def match_glossary(fr_text: str, limit: int = 24) -> list[tuple[str, str]]:
    """Return concise, non-redundant proper-noun locks actually present in fr_text."""
    hits: list[tuple[str, str]] = []
    # Overrides first (highest priority)
    seen_keys: set[str] = set()
    for k, v in OVERRIDES.items():
        flags = 0 if any(c.isupper() for c in k) else re.IGNORECASE
        pat = re.compile(r"(?<![A-Za-zÀ-ÖØ-öø-ÿ])" + re.escape(k) + r"(?![A-Za-zÀ-ÖØ-öø-ÿ])", flags)
        if pat.search(fr_text):
            hits.append((k, v))
            seen_keys.add(k)
    for k, v, pat in _GLOSSARY_ITEMS:
        if k in seen_keys:
            continue
        if pat.search(fr_text):
            # Skip redundant shorter substring if a longer term already covers both FR & ZH cleanly
            if any(k in hk and v in hv for hk, hv in hits):
                continue
            hits.append((k, v))
            seen_keys.add(k)
            if len(hits) >= limit:
                break
    return hits


def format_glossary(hits: list[tuple[str, str]]) -> str:
    if not hits:
        return "（本段无新增专名）"
    return "\n".join(f"- {fr} → {zh}" for fr, zh in hits)


def load_unit(unit_id: str) -> dict:
    meta = next((u for u in MANIFEST["units"] if u["unit_id"] == unit_id), None)
    if not meta:
        raise ValueError(f"Unknown unit_id: {unit_id}")
    return json.loads((ROOT / meta["file"]).read_text(encoding="utf-8"))


def get_prev_lookbehind(unit: dict, first_chunk_index: int) -> tuple[list[str], list[str]]:
    """Load the last 2 finalized paragraphs (French + our Chinese) preceding first_chunk_index."""
    if first_chunk_index <= 0:
        return [], []
    prev_chunk = unit["chunks"][first_chunk_index - 1]
    prev_path = CHUNKS_OUT / f"{prev_chunk['chunk_id']}.json"
    if not prev_path.exists():
        # Still provide French lookbehind even if Chinese isn't translated yet
        fr_tail = [p["text"] for p in prev_chunk["paragraphs"][-2:]]
        return fr_tail, []
    prev_data = json.loads(prev_path.read_text(encoding="utf-8"))
    zh_paras = prev_data.get("polished") or prev_data.get("final") or prev_data.get("draft") or []
    n = min(2, len(prev_chunk["paragraphs"]), len(zh_paras))
    fr_tail = [p["text"] for p in prev_chunk["paragraphs"][-n:]]
    zh_tail = zh_paras[-n:]
    return fr_tail, zh_tail


def get_next_lookahead(unit: dict, chunk_index: int) -> str:
    """Return the first French paragraph of the next chunk (read-only lookahead)."""
    if chunk_index + 1 >= len(unit["chunks"]):
        return ""
    nxt = unit["chunks"][chunk_index + 1]
    if not nxt["paragraphs"]:
        return ""
    return nxt["paragraphs"][0]["text"]


TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {
        "paragraphs": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Translated Chinese paragraphs, strictly 1-to-1 matching the numbered French target paragraphs.",
        }
    },
    "required": ["paragraphs"],
}

CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean", "description": "true if no concrete semantic/factual error exists."},
        "issues": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Concise description of each real semantic bug found (empty if ok=true).",
        },
        "revisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer", "description": "0-based paragraph index in this chunk"},
                    "revised": {"type": "string", "description": "Minimally fixed Chinese paragraph preserving our prose style"},
                },
                "required": ["index", "revised"],
            },
        },
    },
    "required": ["ok", "issues", "revisions"],
}

POLISH_SCHEMA = {
    "type": "object",
    "properties": {
        "paragraphs": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Final polished Chinese paragraphs for the whole session, exact same count and order.",
        },
        "notes": {
            "type": "string",
            "description": "Brief 1-2 sentence summary of what was smoothed (or '无需改动').",
        },
    },
    "required": ["paragraphs", "notes"],
}


def build_numbered_fr(paras: list[dict]) -> str:
    parts = []
    for i, p in enumerate(paras):
        tag = ""
        if p.get("kind") == "verse":
            tag = " [韵文/诗行]"
        elif p.get("split_total", 1) > 1:
            tag = f" [长段拆分 {p['split_index'] + 1}/{p['split_total']}，请自然衔接]"
        parts.append(f"[{i + 1}]{tag}\n{p['text']}")
    return "\n\n".join(parts)


async def run_session(
    unit: dict,
    session: dict,
    model_tier: str,
    skip_check: bool,
    skip_polish: bool,
    max_chunks: int | None,
) -> dict:
    sid = session["session_id"]
    chunk_map = {c["chunk_id"]: c for c in unit["chunks"]}
    cids = session["chunk_ids"][:max_chunks] if max_chunks else session["chunk_ids"]
    unit_title = " / ".join(unit["path_titles"])

    session_file = SESSIONS_OUT / f"{sid}.json"
    if session_file.exists() and not max_chunks:
        log(f"[skip] {sid} already completed on disk.")
        return {"session_id": sid, "status": "cached"}

    # Check which chunks still need initial translation
    pending_cids = [cid for cid in cids if not (CHUNKS_OUT / f"{cid}.json").exists()]
    translator = None
    seen_glossary: set[str] = set()

    if pending_cids:
        translator = agent(
            PROMPTS["translator_system"],
            role=f"译·{sid}",
            model=model_tier,
        )

    session_hits_all: dict[str, str] = {}
    session_chunks_data: list[dict] = []

    for pos, cid in enumerate(cids):
        chunk = chunk_map[cid]
        cpath = CHUNKS_OUT / f"{cid}.json"
        fr_full = "\n\n".join(p["text"] for p in chunk["paragraphs"])
        hits = match_glossary(fr_full)
        for k, v in hits:
            session_hits_all[k] = v

        if cpath.exists():
            cdata = json.loads(cpath.read_text(encoding="utf-8"))
            log(f"  [resume] {cid} loaded from disk.")
        else:
            # Build clean, minimal turn prompt
            new_hits = [(k, v) for k, v in hits if k not in seen_glossary]
            for k, _ in hits:
                seen_glossary.add(k)

            sections = [f"【章节】{unit_title}（块 {cid}，共 {len(chunk['paragraphs'])} 段）"]
            if pos == 0:
                lb_fr, lb_zh = get_prev_lookbehind(unit, chunk["index"])
                if lb_fr:
                    lb_lines = []
                    for idx_lb, f_txt in enumerate(lb_fr):
                        z_txt = lb_zh[idx_lb] if idx_lb < len(lb_zh) else "（前段尚未译）"
                        lb_lines.append(f"法文：{f_txt}\n中文：{z_txt}")
                    sections.append("【上文衔接（只读不译，用于延续气口与人称）】\n" + "\n---\n".join(lb_lines))
            sections.append("【本段专名表（必须统一）】\n" + format_glossary(new_hits if pos > 0 else hits))
            soft_hits = match_soft_items(fr_full, seen_glossary)
            if soft_hits:
                sections.append(
                    "【器物与意象参考（仅供参考，不强制，切勿脱离语境机械套用）】\n" + format_glossary(soft_hits)
                )
            errata_notes = match_errata(unit["unit_id"], fr_full)
            if errata_notes:
                sections.append("【底本校勘提示（修正 1946–47 误印）】\n" + "\n".join(errata_notes))
            sections.append("【待译法文原文】\n" + build_numbered_fr(chunk["paragraphs"]))

            lookahead = get_next_lookahead(unit, chunk["index"])
            if lookahead:
                sections.append("【下文前瞻（只读不译，用于消解指代与反讽）】\n" + lookahead)

            sections.append(
                f"请译出【待译法文原文】中的全部 {len(chunk['paragraphs'])} 段，调用 finish 返回 paragraphs（长度必须严格为 {len(chunk['paragraphs'])}）。"
            )
            prompt = "\n\n".join(sections)

            res = await translator(prompt, TRANSLATE_SCHEMA)
            draft_paras = [p.strip() for p in res["paragraphs"]]
            if len(draft_paras) != len(chunk["paragraphs"]):
                # One clean repair turn in the same conversation
                fix_res = await translator(
                    f"刚才返回的 paragraphs 长度为 {len(draft_paras)}，但【待译法文原文】共有 {len(chunk['paragraphs'])} 段。"
                    f"请严格按编号 [1]..[{len(chunk['paragraphs'])}] 一一对齐重新返回。",
                    TRANSLATE_SCHEMA,
                )
                draft_paras = [p.strip() for p in fix_res["paragraphs"]]
                if len(draft_paras) != len(chunk["paragraphs"]):
                    raise ValueError(
                        f"{cid}: paragraph count mismatch ({len(draft_paras)} != {len(chunk['paragraphs'])})"
                    )

            cdata = {
                "chunk_id": cid,
                "unit_id": unit["unit_id"],
                "session_id": sid,
                "pids": [p["pid"] for p in chunk["paragraphs"]],
                "glossary_hits": hits,
                "draft": draft_paras,
                "final": list(draft_paras),
                "checked": False,
                "check_issues": [],
            }
            cpath.write_text(json.dumps(cdata, ensure_ascii=False, indent=2), encoding="utf-8")
            log(f"  [draft] {cid} ({chunk['words']}w -> {sum(len(x) for x in draft_paras)} chars)")

        session_chunks_data.append(cdata)

    if translator is not None:
        del translator

    # Step 2: Quiet Tri-Source Semantic Diff in parallel across unchecked chunks of this session
    async def check_one(cid: str):
        chunk = chunk_map[cid]
        cpath = CHUNKS_OUT / f"{cid}.json"
        cdata = json.loads(cpath.read_text(encoding="utf-8"))
        if cdata.get("checked"):
            return cdata
        fr_full = "\n\n".join(p["text"] for p in chunk["paragraphs"])
        hits = match_glossary(fr_full)
        errata_notes = match_errata(unit["unit_id"], fr_full)
        cmp_blocks = []
        for i, p in enumerate(chunk["paragraphs"]):
            qref = p.get("qridoki_ref", "").strip() or "（无对齐参考）"
            cmp_blocks.append(
                f"### 段落 {i} ({p['pid']})\n"
                f"- 法文原著：{p['text']}\n"
                f"- 新译稿：{cdata['final'][i]}\n"
                f"- QriDoki参考：{qref}"
            )
        errata_sec = (
            f"【底本校勘提示（已据七星/手稿校勘修正 1946–47 误印，请以此为准切勿回退）】\n"
            + "\n".join(errata_notes)
            + "\n\n"
            if errata_notes
            else ""
        )
        check_prompt = (
            f"{PROMPTS['semantic_checker_system']}\n\n"
            f"【本段专名表】\n{format_glossary(hits)}\n\n"
            f"{errata_sec}"
            + "\n\n".join(cmp_blocks)
        )
        chk = await agent(check_prompt, CHECK_SCHEMA, role=f"核·{cid}", model=model_tier)
        final_paras = list(cdata["final"])
        if not chk["ok"] and chk.get("revisions"):
            for rev in chk["revisions"]:
                idx_r = rev["index"]
                if 0 <= idx_r < len(final_paras) and rev["revised"].strip():
                    final_paras[idx_r] = rev["revised"].strip()
        cdata["final"] = final_paras
        cdata["checked"] = True
        cdata["check_ok"] = bool(chk["ok"])
        cdata["check_issues"] = chk.get("issues", [])
        cpath.write_text(json.dumps(cdata, ensure_ascii=False, indent=2), encoding="utf-8")
        if chk["ok"]:
            log(f"  [check] {cid}: PASS")
        else:
            log(f"  [check] {cid}: FIXED {len(chk.get('revisions', []))} para(s) — {chk.get('issues', [])}")
        return cdata

    if not skip_check:
        unchecked_cids = [
            cid for cid in cids if not json.loads((CHUNKS_OUT / f"{cid}.json").read_text(encoding="utf-8")).get("checked")
        ]
        if unchecked_cids:
            await parallel(unchecked_cids, check_one)
        session_chunks_data = [
            json.loads((CHUNKS_OUT / f"{cid}.json").read_text(encoding="utf-8")) for cid in cids
        ]

    # Step 3: Lightweight Scene Read-Aloud Polish across the whole session
    if not skip_polish and session_chunks_data:
        all_fr = []
        all_zh = []
        chunk_spans = []
        for cid, cdata in zip(cids, session_chunks_data):
            ch = chunk_map[cid]
            start_i = len(all_zh)
            for p, z in zip(ch["paragraphs"], cdata["final"]):
                all_fr.append(p["text"])
                all_zh.append(z)
            chunk_spans.append((cid, start_i, len(all_zh)))

        numbered_pairs = []
        for i, (f_txt, z_txt) in enumerate(zip(all_fr, all_zh)):
            numbered_pairs.append(f"[{i + 1}]\n中文：{z_txt}\n法文：{f_txt}")

        polish_prompt = (
            f"{PROMPTS['scene_polish_system']}\n\n"
            f"【场次】{unit_title} · {sid}（共 {len(all_zh)} 段）\n\n"
            f"【本场专名表】\n{format_glossary(sorted(session_hits_all.items()))}\n\n"
            + "\n\n".join(numbered_pairs)
            + f"\n\n请返回恰好 {len(all_zh)} 段定稿 paragraphs 及简短 notes。"
        )
        pol = await agent(polish_prompt, POLISH_SCHEMA, role=f"润·{sid}", model=model_tier)
        pol_paras = [p.strip() for p in pol["paragraphs"]]
        if len(pol_paras) == len(all_zh):
            for cid, s_i, e_i in chunk_spans:
                cpath = CHUNKS_OUT / f"{cid}.json"
                cdata = json.loads(cpath.read_text(encoding="utf-8"))
                cdata["polished"] = pol_paras[s_i:e_i]
                cpath.write_text(json.dumps(cdata, ensure_ascii=False, indent=2), encoding="utf-8")
            log(f"  [polish] {sid}: {pol.get('notes', 'done')}")
        else:
            log(f"  [polish-warn] {sid}: para count mismatch ({len(pol_paras)} != {len(all_zh)}), kept checked finals.")

    summary = {
        "session_id": sid,
        "unit_id": unit["unit_id"],
        "chunk_ids": cids,
        "partial": bool(max_chunks),
        "status": "done",
    }
    if not max_chunks:
        session_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


async def run_unit(unit_id: str, session_indices: list[int] | None, max_chunks: int | None, model_tier: str, skip_check: bool, skip_polish: bool):
    unit = load_unit(unit_id)
    sessions = unit["sessions"]
    if session_indices is not None:
        selected = [sessions[i] for i in session_indices if 0 <= i < len(sessions)]
    else:
        selected = sessions
    results = []
    for sess in selected:
        phase(f"{unit_id} / {sess['session_id']}")
        r = await run_session(unit, sess, model_tier, skip_check, skip_polish, max_chunks)
        results.append(r)
    return {"unit_id": unit_id, "sessions": results}


# --- Entrypoint ---
model_tier = args.get("model", "inherit")
skip_check = bool(args.get("skip_check", False))
skip_polish = bool(args.get("skip_polish", False))
max_chunks = args.get("max_chunks", None)
session_indices = args.get("session_indices", None)

if args.get("unit_ids"):
    unit_ids = args["unit_ids"]
    phase(f"Parallel Units: {', '.join(unit_ids)}")
    out = await parallel(
        unit_ids,
        lambda uid: run_unit(uid, session_indices, max_chunks, model_tier, skip_check, skip_polish),
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
else:
    uid = args.get("unit_id", "v01_u01")
    out = await run_unit(uid, session_indices, max_chunks, model_tier, skip_check, skip_polish)
    print(json.dumps(out, ensure_ascii=False, indent=2))
