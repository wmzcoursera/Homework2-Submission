# src/download_transcripts.py

# --- add project root so "from utils ..." resolves when running by path ---
import sys, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import json
import subprocess
from pathlib import Path
from typing import List, Dict

import sys, os
# add project root to sys.path so "from utils ..." resolves even when running by path
sys.path.append(os.path.dirname(os.path.abspath(__file__)) + os.sep + "..")




import typer
from utils import load_config, ensure_dir, write_jsonl  # existing helpers

app = typer.Typer(help="Download YouTube auto-captions and save a JSONL of transcripts.")

# ---------------------------
# Helpers
# ---------------------------

def _clean_url(u: str) -> str:
    """Trim quotes/whitespace and strip the &pp param which can confuse yt-dlp on Windows."""
    u = u.strip().strip('"').strip("'").lstrip("\ufeff")
    if not u:
        return ""
    if u.startswith("#"):
        return ""
    # Some pasted URLs include &pp=... which is unnecessary for downloads
    if "&pp=" in u:
        u = u.split("&pp=", 1)[0]
    return u

def read_url_list(path: Path) -> List[str]:
    urls: List[str] = []
    if not path.exists():
        return urls
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        u = _clean_url(line)
        if u:
            urls.append(u)
    return urls

def vtt_to_text(vtt_path: Path) -> str:
    """Convert a .vtt file to plain text using webvtt-py."""
    import webvtt
    lines: List[str] = []
    for caption in webvtt.read(str(vtt_path)):
        # Replace hard newlines in caption blocks with spaces for a single flowing text
        txt = caption.text.replace("\n", " ").strip()
        if txt:
            lines.append(txt)
    return " ".join(lines).strip()

def download_auto_subs(url: str, outdir: Path) -> Path | None:
    """
    Use yt-dlp to fetch English auto-captions only.
    Returns the path of the .vtt file if created, else None.
    """
    # yt-dlp will name the file like: "<title> [<id>].en.vtt"
    # We force writing only auto-generated English subtitles if available.
    # NOTE: We DO NOT use shell=True; we pass args as a list for safety on Windows.
    cmd = [
        "yt-dlp",
        "--skip-download",
        "--write-auto-sub",
        "--sub-lang", "en",
        "--output", str(outdir / "%(title)s [%(id)s].%(ext)s"),
        url,
    ]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        return None

    # Find the newest .en.vtt in outdir (the one yt-dlp most likely just wrote)
    vtts = sorted(outdir.glob("*.en.vtt"), key=lambda p: p.stat().st_mtime, reverse=True)
    return vtts[0] if vtts else None

# ---------------------------
# Main
# ---------------------------

# Make this a plain function with a STRING default to avoid Typer's OptionInfo
def main(config: str = "configs/config.yaml"):
    cfg = load_config(config)

    paths = cfg.get("paths", {})
    processed_dir = Path(paths.get("processed_dir", "data/processed"))
    interim_audio_dir = Path(paths.get("audio_dir", "data/interim/audio"))
    ensure_dir(processed_dir)
    ensure_dir(interim_audio_dir)

    yt_cfg = cfg.get("yt", {})
    url_list_file = Path(yt_cfg.get("url_list_file", "configs/youtube_list.txt"))

    limits = cfg.get("limits", {})
    max_n = int(limits.get("transcripts_max", 10))

    out_jsonl = Path(cfg.get("output", {}).get("transcripts_json", "data/processed/talks_transcripts.jsonl"))

    urls = read_url_list(url_list_file)
    if not urls:
        print(f"[warn] No URLs found in {url_list_file}")
        write_jsonl(out_jsonl, [])  # create an empty file to keep pipeline consistent
        print(f"[ok] Wrote transcripts for 0 talks -> {out_jsonl}")
        return

    kept: List[Dict] = []
    attempted = 0
    for u in urls:
        if attempted >= max_n:
            break
        attempted += 1

        print(f"[yt] downloading auto-sub: {u}")
        vtt_path = download_auto_subs(u, interim_audio_dir)
        if not vtt_path or not vtt_path.exists():
            print(f"[skip] no .vtt produced for: {u}")
            continue

        try:
            text = vtt_to_text(vtt_path)
        except Exception as e:
            print(f"[err] failed to parse VTT ({vtt_path.name}): {e}")
            continue

        if not text:
            print(f"[skip] empty transcript for: {u}")
            continue

        # Build a compact record; feel free to add more fields later
        kept.append({
            "url": u,
            "vtt_file": str(vtt_path),
            "text": text,
        })

    write_jsonl(out_jsonl, kept)
    print(f"[ok] Wrote transcripts for {len(kept)} talks (attempted={attempted}, limit={max_n}) -> {out_jsonl}")


# If you ever want Typer CLI flags, you can switch to app() here.
# For now we call the plain function to ensure 'config' is a string, not OptionInfo.
if __name__ == "__main__":
    main()