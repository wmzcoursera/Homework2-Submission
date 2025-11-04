from __future__ import annotations
# src/utils.py
from pathlib import Path
import json
import re
import unicodedata
import yaml

# ---------- config & fs ----------
def load_config(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)

def write_jsonl(path, rows):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False))
            f.write("\n")

# ---------- text cleaning ----------
_WS_RE = re.compile(r"\s+", re.UNICODE)

# very light PII scrubber: emails, phone-like numbers, URLs, IPv4/IPv6, credit-card like sequences
_EMAIL_RE   = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
_PHONE_RE   = re.compile(r"""(?x)
    (?:(?<=\D)|^)                # start or non-digit before
    (?:\+?\d{1,3}[\s.-]?)?       # country code
    (?:\(?\d{3}\)?[\s.-]?)       # area code
    \d{3}[\s.-]?\d{4}            # local number
    (?=\D|$)                     # non-digit or end
""")
_URL_RE     = re.compile(r"\bhttps?://\S+|\bwww\.\S+", re.I)
_IPV4_RE    = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6_RE    = re.compile(r"\b(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}\b", re.I)
_CC_RE      = re.compile(r"\b(?:\d[ -]?){13,19}\b")  # generic long digit sequences

def strip_pii(text: str) -> str:
    """Redact obvious PII patterns with placeholders. Keeps it simple & fast."""
    if not text:
        return text
    t = text
    t = _EMAIL_RE.sub("[EMAIL]", t)
    t = _URL_RE.sub("[URL]", t)
    t = _PHONE_RE.sub("[PHONE]", t)
    t = _IPV4_RE.sub("[IP]", t)
    t = _IPv6_RE.sub("[IP]", t) if (_IPv6_RE := _IPV6_RE) else t  # small alias to keep linters happy
    t = _CC_RE.sub("[NUMBER]", t)
    return t

def normalize_text(text: str) -> str:
    """
    Basic normalization:
      - NFC unicode normalization
      - replace Windows newlines with '\n'
      - collapse excessive whitespace
      - strip leading/trailing space
    """
    if text is None:
        return ""
    t = unicodedata.normalize("NFC", str(text))
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = _WS_RE.sub(" ", t)
    return t.strip()

# src/utils.py

import os, json
from pathlib import Path
from typing import Dict, Any, Iterable

def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)

def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def load_config(path: str) -> Dict[str, Any] | None:
    # Prefer YAML if installed; otherwise accept JSON; return {} on error
    try:
        import yaml
        with open(path, "r", encoding="utf-8") as fs:
            data = yaml.safe_load(fs) or {}
    except Exception:
        try:
            with open(path, "r", encoding="utf-8") as fs:
                import json as _json
                data = _json.load(fs)
        except Exception:
            return {}
    return data

def resolve_out_path(cfg: Dict[str, Any], key_chain: str, default_rel: str) -> Path:
    """
    Expand a config value that may include placeholders like {processed_dir}.
    key_chain examples: "output.transcripts_json", "output.ocr_json"
    """
    # get dict values safely
    def _get(d: Dict[str, Any], ks: list[str], default=None):
        cur = d
        for k in ks:
            if not isinstance(cur, dict) or k not in cur:
                return default
            cur = cur[k]
        return cur

    processed_dir = _get(cfg, ["paths", "processed_dir"], "data/processed")
    raw = _get(cfg, key_chain.split("."), default_rel)

    # Substitute placeholders
    if isinstance(raw, str):
        raw = raw.format(processed_dir=processed_dir)

    p = Path(raw)
    ensure_dir(Path(processed_dir))
    ensure_dir(p.parent)
    return p
