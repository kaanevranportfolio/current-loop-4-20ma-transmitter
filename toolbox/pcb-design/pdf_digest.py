#!/usr/bin/env python3
"""Hafif PDF ozumseme araci (PyMuPDF tabanli, token-ekonomik).

Alt komutlar:
  intake-ref  App Note / HW Design Guide PDF'lerini docs/ref/ altina alir.
  map         TOC, bolum basliklari ve Figure/Table altyazilarini listeler (<=80 satir).
  search      Anahtar kelime arar, <=60 satir ve sayfa etiketiyle basar.
  read        Tek sayfanin belirtilen satir araligini okur (<=60 satir).
  crop        < %95 alan siniri ve 100-200 DPI ile PNG kirpar.
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import hashlib
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path
from typing import Iterable

import pymupdf

DEFAULT_MAP_KEYWORDS = (
    "layout",
    "routing",
    "ground",
    "gnd",
    "thermal",
    "decoupling",
    "bypass",
    "esd",
    "stackup",
    "land pattern",
    "footprint",
    "impedance",
    "differential",
    "usb",
    "via",
    "pour",
    "plane",
    "antenna",
    "keepout",
    "keep-out",
    "pcb",
    "emi",
    "emc",
)

D_PREFIX_RE = re.compile(r"^D(\d+)_", re.IGNORECASE)
CAPTION_RE = re.compile(r"^\s*(Figure|Fig\.|Table|Tablo|Şekil)\s+\d+", re.IGNORECASE)
HEADING_RE = re.compile(r"^\s*(\d+(?:\.\d+){0,3})\s+[A-ZÇĞİÖŞÜ][^\n]{2,80}$")
PAGE_NUM_RE = re.compile(r"^(?:page\s*)?(\d{1,4})(?:\s*of\s*\d+)?$", re.IGNORECASE)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_pdf_bytes(head: bytes) -> bool:
    return head.startswith(b"%PDF-")


def _detect_printed_page(page: pymupdf.Page) -> str:
    lines = [ln.strip() for ln in page.get_text("text").splitlines() if ln.strip()]
    if not lines:
        return "not determinable"
    candidates = lines[:3] + lines[-3:]
    for ln in candidates:
        m = PAGE_NUM_RE.match(ln)
        if m:
            return m.group(1)
    return "not determinable"


def _page_label(doc: pymupdf.Document, page_num_1based: int) -> str:
    if 1 <= page_num_1based <= len(doc):
        printed = _detect_printed_page(doc[page_num_1based - 1])
    else:
        printed = "not determinable"
    return f"PDF p.{page_num_1based} (printed p.{printed})"


def _sanitize_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw.strip())
    return cleaned.strip("._-") or "REF"


def _next_d_number(out_dir: Path) -> int:
    max_n = 0
    if out_dir.exists():
        for p in out_dir.iterdir():
            m = D_PREFIX_RE.match(p.name)
            if m:
                max_n = max(max_n, int(m.group(1)))
    return max_n + 1


def _extract_case_sensitive_title(doc: pymupdf.Document) -> str:
    """Sayfa 1-5 icinden birebir harf duyarli baslik/kimlik satiri cikarir."""
    limit = min(5, len(doc))
    for i in range(limit):
        lines = [ln.strip() for ln in doc[i].get_text("text").splitlines() if ln.strip()]
        for ln in lines:
            if len(ln) >= 6 and not ln.lower().startswith(("http://", "https://", "copyright")):
                return ln[:120]
    return ""


def _existing_sha256s(out_dir: Path) -> dict[str, Path]:
    hashes: dict[str, Path] = {}
    if not out_dir.exists():
        return hashes
    for p in sorted(out_dir.glob("*.pdf")):
        hashes[_sha256_file(p)] = p
    return hashes


def cmd_intake_ref(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    src = args.source
    tmp_path: Path | None = None

    if src.lower().startswith(("http://", "https://")):
        tmp_path = out_dir / "_tmp_download.pdf"
        if not args.dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(src, headers={"User-Agent": "pcb-design-pdf-digest/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp, tmp_path.open("wb") as f:
                shutil.copyfileobj(resp, f)
        src_path = tmp_path
    else:
        src_path = Path(src)
        if not src_path.is_file():
            print(f"REJECT: source not found: {src}", file=sys.stderr)
            return 3

    try:
        if args.dry_run and tmp_path is not None:
            print(f"DRY-RUN: would download and register {src} -> {out_dir}")
            return 0

        with src_path.open("rb") as f:
            head = f.read(8)
        if not _is_pdf_bytes(head):
            print(f"REJECT: not a PDF (%PDF- header missing): {src}", file=sys.stderr)
            return 3

        digest = _sha256_file(src_path)
        existing = _existing_sha256s(out_dir)
        if digest in existing:
            print(f"SKIP: duplicate SHA-256 matches {existing[digest].name}")
            return 0

        doc_id = _sanitize_id(args.id or src_path.stem)
        d_num = _next_d_number(out_dir)
        d_code = f"D{d_num:02d}"
        dest_name = f"{d_code}_{doc_id}.pdf"
        dest_path = out_dir / dest_name

        with pymupdf.open(src_path) as doc:
            page_count = len(doc)
            title_exact = _extract_case_sensitive_title(doc)

        if args.dry_run:
            print(f"DRY-RUN: {dest_name} ({page_count} pages, sha256={digest[:12]}, require={title_exact!r})")
            return 0

        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dest_path)

        index_path = out_dir / "INDEX.md"
        if not index_path.exists():
            index_path.write_text(
                "| Doc | ID | Durum | Dosya | SHA-256 | Not |\n"
                "|-----|----|-------|-------|---------|-----|\n",
                encoding="utf-8",
            )
        with index_path.open("a", encoding="utf-8") as f:
            f.write(f"| {d_code} | {doc_id} | DOĞRULANMADI | {dest_name} | {digest[:12]} | {title_exact} |\n")

        reg_path = Path(args.registry) if args.registry else Path("toolbox/datasheet-lookup/doc_registry.json")
        if reg_path.exists():
            try:
                reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                reg_data = {}
            if isinstance(reg_data, dict):
                docs_map = reg_data.setdefault("documents", reg_data)
                if isinstance(docs_map, dict):
                    docs_map[d_code] = {
                        "file": str(dest_path),
                        "id": doc_id,
                        "status": "UNVERIFIED",
                        "sha256": digest,
                        "require": [title_exact] if title_exact else [],
                        "forbid": [],
                    }
                    reg_path.write_text(json.dumps(reg_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        print(f"OK: {d_code} -> {dest_path} ({page_count} pages, sha256={digest[:12]})")
        if title_exact:
            print(f"REQUIRE: {title_exact}")
        return 0
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _matches_keywords(text: str, keywords: Iterable[str]) -> bool:
    low = text.lower()
    return any(kw in low for kw in keywords)


def cmd_map(args: argparse.Namespace) -> int:
    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    keywords = [k.strip().lower() for k in args.filter.split(",") if k.strip()] if args.filter else list(DEFAULT_MAP_KEYWORDS)
    max_lines = min(max(1, args.max_lines), 80)
    lines_out: list[str] = []

    with pymupdf.open(pdf_path) as doc:
        toc = doc.get_toc()
        if toc:
            lines_out.append("=== TOC (filtered) ===")
            for level, title, page_num in toc:
                if not keywords or _matches_keywords(title, keywords):
                    indent = "  " * max(0, level - 1)
                    lines_out.append(f"{indent}- {title} [{_page_label(doc, page_num)}]")
                    if len(lines_out) >= max_lines:
                        break

        if len(lines_out) < max_lines:
            lines_out.append("=== Headings & Captions ===")
            for idx in range(len(doc)):
                if len(lines_out) >= max_lines:
                    break
                page = doc[idx]
                label = f"PDF p.{idx + 1} (printed p.{_detect_printed_page(page)})"
                for raw_ln in page.get_text("text").splitlines():
                    ln = raw_ln.strip()
                    if not ln:
                        continue
                    is_cap = bool(CAPTION_RE.match(ln))
                    is_hd = bool(HEADING_RE.match(ln))
                    if (is_cap or is_hd) and (not keywords or _matches_keywords(ln, keywords)):
                        tag = "CAP" if is_cap else "SEC"
                        lines_out.append(f"[{tag}] {ln[:110]} [{label}]")
                        if len(lines_out) >= max_lines:
                            break

    for ln in lines_out[:max_lines]:
        print(ln)
    print(f"REPORT: lines_read={len(lines_out[:max_lines])} tables_used=0 images_used=0")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    query = args.query.strip().lower()
    if not query:
        print("ERROR: empty query", file=sys.stderr)
        return 2

    max_lines = min(max(1, args.max_lines), 60)
    ctx = max(0, args.context)
    out_lines: list[str] = []
    cut_count = 0

    with pymupdf.open(pdf_path) as doc:
        for idx in range(len(doc)):
            page = doc[idx]
            page_lines = page.get_text("text").splitlines()
            matched_indices: set[int] = set()
            for li, ln in enumerate(page_lines):
                if query in ln.lower():
                    for c in range(max(0, li - ctx), min(len(page_lines), li + ctx + 1)):
                        matched_indices.add(c)
            if not matched_indices:
                continue

            header = f"=== PDF p.{idx + 1} (printed p.{_detect_printed_page(page)}) ==="
            if len(out_lines) < max_lines:
                out_lines.append(header)
            else:
                cut_count += 1

            for li in sorted(matched_indices):
                formatted = f"{li + 1}: {page_lines[li]}"
                if len(out_lines) < max_lines:
                    out_lines.append(formatted)
                else:
                    cut_count += 1

    for ln in out_lines:
        print(ln)
    if cut_count > 0:
        print(f"... {cut_count} more lines cut")
    print(f"REPORT: lines_read={len(out_lines)} tables_used=0 images_used=0")
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    with pymupdf.open(pdf_path) as doc:
        if args.page < 1 or args.page > len(doc):
            print(f"ERROR: page {args.page} out of range (1..{len(doc)})", file=sys.stderr)
            return 2
        page = doc[args.page - 1]
        page_lines = page.get_text("text").splitlines()
        start = max(1, args.from_line)
        end = min(len(page_lines), args.to_line, start + 59)
        header = f"=== PDF p.{args.page} (printed p.{_detect_printed_page(page)}) ==="
        print(header)
        printed_count = 0
        for li in range(start, end + 1):
            print(f"{li}: {page_lines[li - 1]}")
            printed_count += 1
        if args.to_line > end and end < len(page_lines):
            print(f"... {min(args.to_line, len(page_lines)) - end} more lines cut (max 60 lines)")

    print(f"REPORT: lines_read={printed_count} tables_used=0 images_used=0")
    return 0


def cmd_crop(args: argparse.Namespace) -> int:
    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    if not (100 <= args.dpi <= 200):
        print(f"ERROR: --dpi must be in 100..200 (got {args.dpi})", file=sys.stderr)
        return 2

    x0, y0, x1, y1 = args.x0, args.y0, args.x1, args.y1
    if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
        print("ERROR: crop coordinates must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1", file=sys.stderr)
        return 2

    area_ratio = (x1 - x0) * (y1 - y0)
    if area_ratio >= 0.95:
        print(
            f"ERROR: crop area {area_ratio:.1%} >= 95% of page is forbidden (no full-page images)",
            file=sys.stderr,
        )
        return 2

    d_code = args.doc
    if not d_code:
        m = D_PREFIX_RE.match(pdf_path.name)
        d_code = f"D{int(m.group(1)):02d}" if m else "D00"

    topic = _sanitize_id(args.topic)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{d_code}_p{args.page}_{topic}.png"

    with pymupdf.open(pdf_path) as doc:
        if args.page < 1 or args.page > len(doc):
            print(f"ERROR: page {args.page} out of range (1..{len(doc)})", file=sys.stderr)
            return 2
        page = doc[args.page - 1]
        rect = page.rect
        clip = pymupdf.Rect(
            rect.x0 + x0 * rect.width,
            rect.y0 + y0 * rect.height,
            rect.x0 + x1 * rect.width,
            rect.y0 + y1 * rect.height,
        )
        pix = page.get_pixmap(dpi=args.dpi, clip=clip)
        pix.save(str(out_file))

    print(f"SAVED: {out_file} ({pix.width}x{pix.height} px, area={area_ratio:.1%}, dpi={args.dpi})")
    print("REPORT: lines_read=0 tables_used=0 images_used=1")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Hafif PDF ozumseme araci (PyMuPDF).")
    p.add_argument("--version", action="version", version=f"%(prog)s {SKILL_VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_in = sub.add_parser("intake-ref", help="App Note / HW Design Guide PDF'ini docs/ref/ altina alir.")
    p_in.add_argument("source", help="Yerel PDF yolu veya HTTP(S) URL")
    p_in.add_argument("--id", help="Belge kimligi (varsayilan: dosya adi)")
    p_in.add_argument("--out", default="docs/ref", help="Hedef klasor (varsayilan: docs/ref)")
    p_in.add_argument("--registry", default="", help="Opsiyonel doc_registry.json yolu")
    p_in.add_argument("--dry-run", action="store_true", help="Dosya yazmadan kontrol et")
    p_in.set_defaults(func=cmd_intake_ref)

    p_map = sub.add_parser("map", help="TOC, basliklar ve Figure/Table altyazilarini listeler (<=80 satir).")
    p_map.add_argument("pdf", help="PDF dosya yolu")
    p_map.add_argument("--filter", default="", help="Virgul ile ayrilmis anahtar kelimeler")
    p_map.add_argument("--max-lines", type=int, default=80, help="En fazla satir (<=80)")
    p_map.set_defaults(func=cmd_map)

    p_srch = sub.add_parser("search", help="Anahtar kelime arar (<=60 satir).")
    p_srch.add_argument("pdf", help="PDF dosya yolu")
    p_srch.add_argument("query", help="Aranacak metin")
    p_srch.add_argument("--context", type=int, default=2, help="Cevre satir sayisi")
    p_srch.add_argument("--max-lines", type=int, default=60, help="En fazla satir (<=60)")
    p_srch.set_defaults(func=cmd_search)

    p_rd = sub.add_parser("read", help="Tek sayfanin satir araligini okur (<=60 satir).")
    p_rd.add_argument("pdf", help="PDF dosya yolu")
    p_rd.add_argument("--page", type=int, required=True, help="1-tabanli PDF sayfa numarasi")
    p_rd.add_argument("--from", dest="from_line", type=int, default=1, help="Baslangic satiri")
    p_rd.add_argument("--to", dest="to_line", type=int, default=60, help="Bitis satiri")
    p_rd.set_defaults(func=cmd_read)

    p_cr = sub.add_parser("crop", help="< %%95 alan siniri ile PNG kirpar.")
    p_cr.add_argument("pdf", help="PDF dosya yolu")
    p_cr.add_argument("page", type=int, help="1-tabanli PDF sayfa numarasi")
    p_cr.add_argument("x0", type=float, help="Sol oran (0..1)")
    p_cr.add_argument("y0", type=float, help="Ust oran (0..1)")
    p_cr.add_argument("x1", type=float, help="Sag oran (0..1)")
    p_cr.add_argument("y1", type=float, help="Alt oran (0..1)")
    p_cr.add_argument("--dpi", type=int, default=150, help="Cozunurluk (100..200)")
    p_cr.add_argument("--topic", default="crop", help="Crop konu etiketi")
    p_cr.add_argument("--doc", default="", help="Belge D-kodu (orn. D01)")
    p_cr.add_argument("--out", default="docs/ref/_crops", help="Cikti klasoru")
    p_cr.set_defaults(func=cmd_crop)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
