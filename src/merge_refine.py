# src/merge_refine.py
import json
from pathlib import Path
from typing import Iterable, Dict, Any, List

from datasketch import MinHash, MinHashLSH
from langdetect import detect, LangDetectException

# NOTE: no Typer OptionInfo here — just a plain default string
from utils import load_config, ensure_dir, write_jsonl


def _read_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _text(record: Dict[str, Any]) -> str:
    # Accept either arXiv cleaned records or YT transcripts
    # arXiv: {"title":..., "abstract":..., "url":..., ...}
    # YT:    {"url":..., "text":..., ...}
    if "text" in record and record.get("text"):
        return str(record["text"])
    parts = []
    if record.get("title"):
        parts.append(str(record["title"]))
    if record.get("abstract"):
        parts.append(str(record["abstract"]))
    return " ".join(parts).strip()


def _lang_ok(s: str, allow: set[str]) -> bool:
    if not allow:
        return True
    try:
        return detect(s) in allow
    except LangDetectException:
        return False


def _minhash(s: str, num_perm: int = 64) -> MinHash:
    mh = MinHash(num_perm=num_perm)
    for w in s.split():
        mh.update(w.encode("utf-8"))
    return mh


def main(config: str = "configs/config.yaml"):
    cfg = load_config(config)

    out_combined = Path(cfg["output"]["combined_json"])
    ensure_dir(out_combined.parent)

    allow = set(cfg.get("refine", {}).get("lang_allowlist", []))
    threshold = float(cfg.get("refine", {}).get("minhash_threshold", 0.85))

    arxiv_path = Path(cfg["output"]["arxiv_clean_json"])
    yt_path = Path(cfg["output"]["transcripts_json"])

    # Load all records
    records: List[Dict[str, Any]] = []
    total_files = 0
    for p in (arxiv_path, yt_path):
        if p.exists():
            total_files += 1
            records.extend(_read_jsonl(p))

    print(f"[merge] sources present: {total_files} "
          f"(arxiv={'ok' if arxiv_path.exists() else 'missing'}, "
          f"yt={'ok' if yt_path.exists() else 'missing'})")
    print(f"[merge] loaded {len(records)} raw records")

    if not records:
        write_jsonl(out_combined, [])
        print(f"[merge] nothing to do → wrote empty file: {out_combined}")
        return

    # Filter by language
    if allow:
        kept_lang = []
        for r in records:
            s = _text(r)
            if not s:
                continue
            if _lang_ok(s, allow):
                kept_lang.append(r)
        print(f"[filter] lang allowlist={sorted(allow)} → {len(kept_lang)} kept "
              f"({len(records) - len(kept_lang)} dropped)")
        records = kept_lang

    if not records:
        write_jsonl(out_combined, [])
        print(f"[merge] all dropped by filters → wrote empty file: {out_combined}")
        return

    # Deduplicate with MinHash LSH
    print(f"[dedupe] building LSH with threshold={threshold}")
    lsh = MinHashLSH(threshold=threshold, num_perm=64)
    deduped: List[Dict[str, Any]] = []
    mh_cache: List[MinHash] = []

    for idx, r in enumerate(records):
        s = _text(r)
        if not s:
            continue
        mh = _minhash(s, num_perm=64)
        # Query for near-duplicates
        hits = lsh.query(mh)
        if hits:
            # Already present — skip
            continue
        # New cluster head
        key = f"item_{len(deduped)}"
        lsh.insert(key, mh)
        mh_cache.append(mh)
        deduped.append(r)

    print(f"[dedupe] merged {len(records)} → deduped {len(deduped)}")

    write_jsonl(out_combined, deduped)
    print(f"[ok] wrote {len(deduped)} records -> {out_combined}")


if __name__ == "__main__":
    main()