# src/ocr_arxiv.py
import argparse
import json
from pathlib import Path
from datetime import datetime
from typing import List, Optional

import fitz  # PyMuPDF
from pdf2image import convert_from_path
from PIL import Image, ImageOps
import pytesseract  # <-- unchanged; behavior updated via new defaults below
from tqdm import tqdm

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
SUPPORTED_DOC_EXTS = {".pdf"} | SUPPORTED_IMAGE_EXTS


def list_inputs(in_dir: Path) -> List[Path]:
    return sorted([p for p in in_dir.iterdir()
                   if p.is_file() and p.suffix.lower() in SUPPORTED_DOC_EXTS])


def _preprocess_image(img: Image.Image, mode: str) -> Image.Image:
    if mode == "none":
        return img
    img = ImageOps.grayscale(img)
    if mode == "threshold":
        # Lower threshold can help keep CJK strokes; tweak if needed (160–200)
        return img.point(lambda x: 255 if x > 180 else 0, mode="1")
    return img  # grayscale


def extract_pdf_text_pymupdf(pdf_path: Path) -> str:
    """Extract selectable text (works well for Chinese digital PDFs)."""
    doc = fitz.open(pdf_path)
    chunks = []
    for page in doc:
        chunks.append(page.get_text("text"))
    return ("\n".join(chunks)).strip()


def ocr_pdf_with_tesseract(
    pdf_path: Path,
    poppler_path: Optional[str],
    dpi: int,
    lang: str,
    psm: str,
    oem: str,
    preprocess: str,
) -> str:
    pages = convert_from_path(str(pdf_path), dpi=dpi, poppler_path=poppler_path)
    text_chunks = []
    config = f"--oem {oem} --psm {psm}".strip()
    for i, img in enumerate(pages, 1):
        img = _preprocess_image(img, preprocess)
        text_chunks.append(
            f"\n===== PAGE {i} (ocr) =====\n"
            + pytesseract.image_to_string(img, lang=lang, config=config)
        )
    return "".join(text_chunks).strip()


def handle_pdf(
    pdf_path: Path,
    out_txt: Path,
    tesseract_cmd: Optional[str],
    poppler_path: Optional[str],
    dpi: int,
    lang: str,
    psm: str,
    oem: str,
    preprocess: str,
    prefer_extract: bool,
) -> dict:
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    # 1) Try fast selectable-text extraction (great for Chinese digital PDFs)
    extracted = ""
    if prefer_extract:
        try:
            extracted = extract_pdf_text_pymupdf(pdf_path)
        except Exception:
            extracted = ""

    # 2) If nothing meaningful, fall back to OCR
    if not extracted or len(extracted.strip()) < 10:
        extracted = ocr_pdf_with_tesseract(
            pdf_path=pdf_path,
            poppler_path=poppler_path,
            dpi=dpi,
            lang=lang,
            psm=psm,
            oem=oem,
            preprocess=preprocess,
        )

    out_txt.parent.mkdir(parents=True, exist_ok=True)
    out_txt.write_text(extracted, encoding="utf-8")
    return {
        "type": "pdf",
        "file": pdf_path.name,
        "pages": None,
        "chars": len(extracted),
        "output": str(out_txt),
        "timestamp": datetime.utcnow().isoformat(),
        "text": extracted,  # <-- include full text so we can also write JSONL
    }


def handle_image(
    img_path: Path,
    out_txt: Path,
    tesseract_cmd: Optional[str],
    lang: str,
    psm: str,
    oem: str,
    preprocess: str,
) -> dict:
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    img = Image.open(img_path)
    img = _preprocess_image(img, preprocess)
    config = f"--oem {oem} --psm {psm}".strip()
    text = pytesseract.image_to_string(img, lang=lang, config=config).strip()

    out_txt.parent.mkdir(parents=True, exist_ok=True)
    out_txt.write_text(text, encoding="utf-8")
    return {
        "type": "image",
        "file": img_path.name,
        "pages": 1,
        "chars": len(text),
        "output": str(out_txt),
        "timestamp": datetime.utcnow().isoformat(),
        "text": text,  # <-- include full text so we can also write JSONL
    }


def main():
    ap = argparse.ArgumentParser(description="OCR PDFs & images with Chinese support.")
    ap.add_argument("--pdf_dir", "--in_dir", dest="in_dir", default="pdfs",
                    help="Folder containing PDFs and/or images")

    # --- Centralized outputs in data/processed ---
    ap.add_argument(
        "--out_dir",
        default="data/processed/ocr_txt",
        help="Folder for per-file .txt outputs (default: data/processed/ocr_txt)"
    )
    ap.add_argument(
        "--report",
        default="data/processed/ocr_quality.json",
        help="OCR quality report JSON (default: data/processed/ocr_quality.json)"
    )
    ap.add_argument(
        "--jsonl_out",
        default="data/processed/ocr_texts.jsonl",
        help="Consolidated JSONL (one line per input with full text) in data/processed"
    )
    # ------------------------------------------------

    ap.add_argument("--tesseract_cmd", default=None,
                    help=r'Explicit path to tesseract.exe (e.g. "C:\Program Files\Tesseract-OCR\tesseract.exe")')
    ap.add_argument("--poppler_path", default=None,
                    help=r'Folder containing pdfinfo.exe & pdftoppm.exe (for pdf2image)')
    ap.add_argument("--dpi", type=int, default=400, help="PDF rasterization DPI (higher helps Chinese strokes)")
    ap.add_argument("--lang", default="eng+chi_sim",
                    help='Tesseract languages, e.g. "chi_sim", "chi_tra", or "eng+chi_sim"')
    ap.add_argument("--psm", default="6", help="Page segmentation mode (6=block, 7=line, 11=sparse)")
    ap.add_argument("--oem", default="1", help="OCR Engine Mode (1=LSTM only; often best for Chinese)")
    ap.add_argument("--preprocess", choices=["none","grayscale","threshold"],
                    default="grayscale", help="Image preprocessing")
    ap.add_argument("--prefer_extract", action="store_true",
                    help="Try PyMuPDF text extraction first (recommended for digital PDFs)")
    args = ap.parse_args()

    in_dir = Path(args.in_dir)
    out_dir = Path(args.out_dir)
    report_path = Path(args.report)
    jsonl_out = Path(args.jsonl_out)

    print(f"📂 Input folder: {in_dir.resolve()}")
    print(f"📁 Output text folder: {out_dir.resolve()}")
    print(f"🧾 Report will be saved to: {report_path.resolve()}")
    print(f"🧾 Consolidated JSONL: {jsonl_out.resolve()}")
    if args.tesseract_cmd:
        print(f"🔧 Using tesseract at: {args.tesseract_cmd}")
    if args.poppler_path:
        print(f"🔧 Using poppler at: {args.poppler_path}")
    print(f"🌐 Tesseract lang: {args.lang} | OEM: {args.oem} | PSM: {args.psm} | Preprocess: {args.preprocess}")

    if not in_dir.exists():
        print("❌ ERROR: Input directory does not exist.")
        return

    inputs = list_inputs(in_dir)
    if not inputs:
        print("❗ No PDFs or images found. Supported: PDF, JPG/PNG/JPEG/TIF/BMP")
        return

    # ensure processed dir(s)
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_out.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    quality, errors = [], 0
    # write JSONL incrementally to avoid big memory if many files
    with jsonl_out.open("w", encoding="utf-8") as jf:
        for path in tqdm(inputs, desc="OCR", unit="file"):
            try:
                out_txt = out_dir / (path.stem + ".txt")
                if path.suffix.lower() == ".pdf":
                    rec = handle_pdf(
                        pdf_path=path,
                        out_txt=out_txt,
                        tesseract_cmd=args.tesseract_cmd,
                        poppler_path=args.poppler_path,
                        dpi=args.dpi,
                        lang=args.lang,
                        psm=args.psm,
                        oem=args.oem,
                        preprocess=args.preprocess,
                        prefer_extract=args.prefer_extract,
                    )
                else:
                    rec = handle_image(
                        img_path=path,
                        out_txt=out_txt,
                        tesseract_cmd=args.tesseract_cmd,
                        lang=args.lang,
                        psm=args.psm,
                        oem=args.oem,
                        preprocess=args.preprocess,
                    )
                # Write a compact JSON line including full text
                jf.write(json.dumps({
                    "file": rec["file"],
                    "type": rec["type"],
                    "chars": rec["chars"],
                    "output_txt": rec["output"],
                    "timestamp": rec["timestamp"],
                    "text": rec["text"],
                }, ensure_ascii=False) + "\n")
                # For the quality summary (no full text here)
                q = rec.copy()
                q.pop("text", None)
                quality.append(q)
            except Exception as e:
                errors += 1
                print(f"⚠️  Failed: {path.name} -> {e}")

    report_path.write_text(json.dumps({
        "total": len(inputs),
        "processed": len(quality),
        "failed": errors,
        "items": quality
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n✅ Done. Processed {len(quality)}/{len(inputs)} files, failed: {errors}.")
    print(f"🧾 Report: {report_path}")
    print(f"🧾 JSONL:  {jsonl_out}")
    print(f"📁 Text outputs: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
