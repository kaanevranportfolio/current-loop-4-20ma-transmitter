"""datasheet-intake: download (or adopt) vendor PDFs into docs\\ref, name them D<nn>_<part>.pdf, and register them.

Run from the project root:
  python toolbox\\datasheet-intake\\intake.py --item TPS54302=https://www.ti.com/lit/ds/symlink/tps54302.pdf [--item MPN=URL ...]
  python toolbox\\datasheet-intake\\intake.py --item LM5164=C:\\Users\\x\\Downloads\\lm5164.pdf      (a local PDF is copied/adopted)
  python toolbox\\datasheet-intake\\intake.py --item MPN=URL --dry-run                           (download to memory, report, write nothing)
  python toolbox\\datasheet-intake\\intake.py --item LM317=C:\\x\\lm217.pdf --family LM217,LM317   (one PDF that covers several devices)
  python toolbox\\datasheet-intake\\intake.py --subdir academic --item PSpice-RefGuide=<URL or PDF in docs\\ref\\academic>

--subdir NAME (T-038): reference documents that are not part datasheets (tutorials, syntax guides). Works in docs\\ref\\NAME with its own
INDEX.md. No D<nn> numbering and no renaming: a local PDF already inside the folder is registered where it is (never moved, renamed or
deleted), a download keeps the file name of its URL. The --item name is only the registry `part` label; the part-name check is skipped,
so the entry gets an empty `require` and no `revision`: fill both by hand after reading the document (UNVERIFIED until then).

--family A,B,C (T-027): the devices the document covers; the registry entry gets `parts` = [A, B, C] and pdf_tables.py /
pdf_search.py then refuse to read it without --part <device>. The --item MPN must be one of them. Without --family the entry
covers the --item MPN alone (`parts` = [MPN]). With several --item, --family applies to each of them: give one --item then.

--dest prep\\<MPN> (T-007, candidate flow): saves the PDF as prep\\<MPN>\\<MPN>.pdf and appends a line (file | URL | date | SHA-256) to
prep\\<MPN>\\SHA256.txt. No D<nn> number, no docs\\ref\\INDEX.md or doc_registry.json entry. Must be a folder under prep\\; not with
--subdir or --family. An existing different file is never overwritten; the same bytes are skipped.
  python toolbox\\datasheet-intake\\intake.py --dest prep\\OPA333 --item OPA333=https://www.ti.com/lit/ds/symlink/opa333.pdf [--dry-run]

promote prep\\<MPN>\\<file>.pdf [--part MPN] [--family A,B] [--dry-run] (T-007): for the chosen part. Copies the PDF to docs\\ref\\D<nn>_<MPN>.pdf
(the next free number), verifies the copy, writes the INDEX.md row and the DRAFT registry entry (UNVERIFIED), and leaves the source
renamed as <file>.pdf.promoted-D<nn> (nothing deleted; a line is appended to SHA256.txt). Refused if the same bytes are already in
docs\\ref or the target / renamed source name exists.
  python toolbox\\datasheet-intake\\intake.py promote prep\\OPA333\\OPA333.pdf [--dry-run]

Per item the script: downloads (never into the chat), checks the %PDF header, skips a file whose SHA-256 is already in docs\\ref,
takes the next free D<nn>_ prefix, saves docs\\ref\\D<nn>_<part>.pdf, reads the identity lines of page 1-2 (a few lines only),
appends a row to docs\\ref\\INDEX.md and a DRAFT entry to toolbox\\datasheet-lookup\\doc_registry.json.
It reads no values. The entry stays UNVERIFIED until the engineer-approved variant check is done.

Exit codes: 0 ok (all items) | 2 usage/environment | 3 at least one item rejected (not a PDF, download failed, part not in the document)
Prints, per item, at most ~8 lines.
"""

SKILL_VERSION = "3.0.0"
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import sys
import urllib.parse
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = pathlib.Path.cwd()
REF = ROOT / "docs" / "ref"
INDEX = REF / "INDEX.md"
REGISTRY = pathlib.Path(__file__).resolve().parent.parent / "datasheet-lookup" / "doc_registry.json"
INDEX_HEADER = "| Belge | Parça | Revizyon | Not |\n|---|---|---|---|\n"
MAX_BYTES = 60 * 1024 * 1024
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
REV_RE = re.compile(r"(revis|\brev\.?\s*[A-Z0-9]|\bdated?\b|©|copyright|\b(SLVS|SNVS|SLUS|SBVS|DS\d{4,}|MAX\d{3,}|AN\d{3,})\w*)|\b(19|20)\d\d\b", re.I)
REV_RANK = [  # lower rank = better revision line; copyright / bare years come last
    re.compile(r"revised|\brev(ision)?\b\.?\s*[A-Z0-9]", re.I),
    re.compile(r"\b(SLV[A-Z]\w+|SNV[A-Z]\w+|SLU[A-Z]\w+|SBV[A-Z]\w+|SBA[A-Z]\w+|DS\d{4,}\w*|AN\d{3,}\w*)\b"),
    re.compile(r"\bdated?\b|\b(19|20)\d\d\b", re.I),
]


def _rev_rank(line):
    if re.search(r"copyright|©", line, re.I):
        return 3
    for i, rx in enumerate(REV_RANK):
        if rx.search(line):
            return i
    return 9



def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def safe(name):
    return re.sub(r"[^A-Za-z0-9._+-]+", "-", name).strip("-")[:40] or "part"


def existing_hashes(subdir=False):
    """sha256 -> name of the registered documents D<nn>_*.pdf (a loose DS_/RM_ file in docs\ref is not a registered one).
    --subdir: every PDF of the folder counts (its names are not numbered)."""
    out = {}
    for p in REF.glob("*.pdf" if subdir else "D*_*.pdf"):
        if subdir or re.match(r"D\d+_", p.name):
            out[hashlib.sha256(p.read_bytes()).hexdigest()] = p.name
    return out


def next_nn():
    used = [int(m.group(1)) for p in REF.glob("D*_*") if (m := re.match(r"D(\d+)_", p.name))]
    return max(used, default=0) + 1


def fetch(url):
    if url.startswith("//"):
        url = "https:" + url
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/pdf,*/*"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(MAX_BYTES + 1)
        ctype = r.headers.get("Content-Type", "")
        final = r.geturl()
    if len(data) > MAX_BYTES:
        raise ValueError("file larger than 60 MB")
    if not data.lstrip()[:5].startswith(b"%PDF"):
        raise ValueError(f"not a PDF (Content-Type {ctype or '?'}, starts {data[:12]!r}); the URL is a web page or a redirect, give a direct PDF link")
    return data, final


def part_variants(mpn):
    """Full MPN first, then shorter prefixes (package/tape suffix removed) down to 5 characters."""
    m = re.sub(r"\s+", "", mpn).upper()
    seen, out = set(), [m]
    for n in range(len(m) - 1, 4, -1):
        v = m[:n]
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def identity(pdf_path, mpn):
    import pymupdf
    doc = pymupdf.open(str(pdf_path))
    pages = [doc[i].get_text() for i in range(min(3, len(doc)))]
    lines1 = [l.strip() for l in pages[0].splitlines() if l.strip()]
    variants = part_variants(mpn)
    key = lambda l: re.sub(r"\s+", "", l.upper())  # noqa: E731
    with_part = [l for l in lines1 if any(v in key(l) for v in variants) and len(l) <= 110]
    first = list(dict.fromkeys(with_part))[:3] or lines1[:5]   # lines that name the part first; else the first lines
    head2 = "\n".join(pages[:2])
    cands = []
    for l in head2.splitlines():
        l = l.strip()
        if 4 <= len(l) <= 70 and REV_RE.search(l) and l not in cands:
            cands.append(l)
    rev_lines = sorted(cands, key=_rev_rank)[:3]
    norm = re.sub(r"\s+", "", "\n".join(pages).upper())
    matched = next((v for v in variants if v in norm), None)
    full = variants[0] in norm
    return dict(pages=len(doc), first=first, rev_lines=rev_lines, matched=matched, full=full)


def append_index(row):
    REF.mkdir(parents=True, exist_ok=True)
    if not INDEX.exists() or not INDEX.read_text(encoding="utf-8").strip():
        INDEX.write_text(INDEX_HEADER, encoding="utf-8")
    txt = INDEX.read_text(encoding="utf-8")
    if not txt.endswith("\n"):
        txt += "\n"
    INDEX.write_text(txt + row + "\n", encoding="utf-8")


def _registered(name):
    reg = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {}
    return name in reg


def register(name, mpn, rev, require, parts=None):
    reg = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {}
    entry = {"part": mpn, "parts": list(parts or [mpn]), "require": [require] if require else [], "forbid": [], "status": "UNVERIFIED"}
    if rev:
        entry["revision"] = [rev]
    reg[name] = entry
    REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def process(mpn, src, dry, family=None, subdir=False):
    hashes = existing_hashes(subdir) if REF.exists() else {}
    src_is_url = bool(re.match(r"(https?:)?//", src))
    try:
        if src_is_url:
            data, final = fetch(src)
            origin = urllib.parse.urlparse(final).netloc
        else:
            p = pathlib.Path(src)
            data = p.read_bytes()
            if not data.lstrip()[:5].startswith(b"%PDF"):
                raise ValueError("local file is not a PDF")
            origin = "yerel dosya"
    except Exception as e:  # noqa: BLE001
        print(f"REJECT {mpn}: {e}")
        return False
    sha = hashlib.sha256(data).hexdigest()
    inplace = subdir and not src_is_url and pathlib.Path(src).resolve().parent == REF.resolve()
    if subdir:
        name = pathlib.Path(urllib.parse.urlparse(final).path).name if src_is_url else pathlib.Path(src).name
        if not name.lower().endswith(".pdf"):
            print(f"REJECT {mpn}: cannot take a .pdf file name from '{name or src}'")
            return False
        if inplace:   # registered where it is: only a name that is already in the registry is a duplicate
            hashes = {h: n for h, n in hashes.items() if n != name or _registered(name)}
        elif (REF / name).exists():
            print(f"REJECT {mpn}: {name} already exists in {REF} (a different file is never overwritten)")
            return False
    if sha in hashes:
        print(f"SKIP   {mpn}: already in the library as {hashes[sha]} (sha256 {sha[:12]})")
        return True
    if not subdir:
        name = f"D{next_nn():02d}_{safe(mpn)}.pdf"
    dest = REF / name
    REF.mkdir(parents=True, exist_ok=True)
    if not inplace:
        dest.write_bytes(data)
    try:
        ident = identity(dest, mpn)
    except Exception as e:  # noqa: BLE001
        if not inplace:
            dest.unlink()
        print(f"REJECT {mpn}: PDF cannot be opened ({e})")
        return False
    if subdir:
        ident["matched"], ident["full"] = "", False
    if ident["matched"] is None:
        dest.unlink()
        print(f"REJECT {mpn}: part name not found on pages 1-3 of the downloaded document (wrong file?). First lines: {' / '.join(ident['first'][:3])}")
        return False
    rev = ident["rev_lines"][0] if ident["rev_lines"] else ""
    status = "referans belge, parça eşleşmesi aranmadı" if subdir else "tam MPN belgede" if ident["full"] else f"yalnız '{ident['matched']}' belgede (paket/varyant mühendis kontrolü)"
    print(f"OK     {mpn} -> {name}  ({ident['pages']} sayfa, sha256 {sha[:12]}, {origin})")
    print(f"       kimlik: {' / '.join(ident['first'][:4])}")
    print(f"       revizyon: {' | '.join(ident['rev_lines']) or 'bulunamadı'}")
    print(f"       eşleşme: {status}; kayıt: UNVERIFIED, mühendis varyant onayı bekliyor")
    if family:
        print(f"       aile: {', '.join(family)} (cihaz seçimi için --part gerekir)")
    if dry:
        if not inplace:
            dest.unlink()
        return True
    note = f"sha256 {sha[:12]}; {origin}; {datetime.date.today().isoformat()}; DOĞRULANMADI ({status})"
    append_index(f"| {name} | {mpn} | {rev or '-'} | {note} |")
    register(name, mpn, "" if subdir else rev, ident["matched"], family)
    if not subdir and not src_is_url and pathlib.Path(src).resolve().parent == REF.resolve():
        pathlib.Path(src).unlink()  # adopted from docs\\ref itself: the renamed copy replaces the loose file
    return True


def _identity_of_bytes(data, mpn):
    """identity() needs a file: write the bytes to a temp file, read, delete (nothing lands in the project)."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "probe.pdf"
        p.write_bytes(data)
        return identity(p, mpn)


def _append_sha_line(folder, line):
    f = folder / "SHA256.txt"
    txt = f.read_text(encoding="utf-8") if f.exists() else ""
    if txt and not txt.endswith("\n"):
        txt += "\n"
    f.write_text(txt + line + "\n", encoding="utf-8")


def dest_folder(arg):
    """--dest must be a folder under <root>\\prep (a candidate folder, e.g. prep\\OPA333); never docs\\ref."""
    p = (ROOT / arg).resolve()
    base = (ROOT / "prep").resolve()
    if p == base or base not in p.parents:
        die(f"intake.py: --dest must be a folder under prep\\ (e.g. prep\\OPA333), got: {arg}")
    return p


def process_dest(mpn, src, dry, folder):
    """Candidate flow (T-007): the PDF goes to prep\\<MPN>\\<MPN>.pdf, with a SHA256.txt line. No D<nn> number, no docs\\ref
    INDEX.md or doc_registry.json entry; promote does that later for the chosen part."""
    src_is_url = bool(re.match(r"(https?:)?//", src))
    try:
        if src_is_url:
            data, final = fetch(src)
            origin = urllib.parse.urlparse(final).netloc
        else:
            data = pathlib.Path(src).read_bytes()
            if not data.lstrip()[:5].startswith(b"%PDF"):
                raise ValueError("local file is not a PDF")
            origin, final = "yerel dosya", str(pathlib.Path(src).resolve())
        ident = _identity_of_bytes(data, mpn)
    except Exception as e:  # noqa: BLE001
        print(f"REJECT {mpn}: {e}")
        return False
    if ident["matched"] is None:
        print(f"REJECT {mpn}: part name not found on pages 1-3 of the document (wrong file?). First lines: {' / '.join(ident['first'][:3])}")
        return False
    sha = hashlib.sha256(data).hexdigest()
    name = f"{safe(mpn)}.pdf"
    dest = folder / name
    rel = dest.relative_to(ROOT.resolve()) if ROOT.resolve() in dest.parents else dest
    if dest.exists():
        if hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
            print(f"SKIP   {mpn}: {rel} already holds this file (sha256 {sha[:12]})")
            return True
        print(f"REJECT {mpn}: {rel} already exists with different content (a different file is never overwritten)")
        return False
    status = "tam MPN belgede" if ident["full"] else f"yalnız '{ident['matched']}' belgede (paket/varyant mühendis kontrolü)"
    print(f"OK     {mpn} -> {rel}  ({ident['pages']} sayfa, sha256 {sha[:12]}, {origin})")
    print(f"       kimlik: {' / '.join(ident['first'][:4])}")
    print(f"       revizyon: {' | '.join(ident['rev_lines']) or 'bulunamadı'}")
    print(f"       eşleşme: {status}; docs\\ref ve doc_registry'ye YAZILMADI (aday)")
    if dry:
        return True
    folder.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    _append_sha_line(folder, f"{name} | {final} | {datetime.date.today().isoformat()} | {sha}")
    return True


def promote(argv):
    """promote prep\\<MPN>\\<file>.pdf: copy into docs\\ref as D<nn>_<MPN>.pdf, register it, leave the source renamed."""
    ap = argparse.ArgumentParser(prog="intake.py promote", description=promote.__doc__)
    ap.add_argument("path", help="candidate PDF under prep\\<MPN>\\")
    ap.add_argument("--part", help="MPN for the registry (default: the name of the prep\\<MPN> folder)")
    ap.add_argument("--family", help="devices the document covers, comma separated")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not (ROOT / "docs").exists():
        die("intake.py: run from the project root (no docs\\ folder in the current directory)")
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        die("intake.py: pymupdf is missing (uv pip install pymupdf)")
    src = (ROOT / a.path).resolve()
    base = (ROOT / "prep").resolve()
    if base not in src.parents or not src.is_file() or src.suffix.lower() != ".pdf":
        die(f"intake.py promote: expected an existing .pdf under prep\\<MPN>\\, got: {a.path}")
    mpn = (a.part or src.parent.name).strip()
    family = [x.strip() for x in a.family.split(",") if x.strip()] if a.family else None
    if family and mpn.upper() not in [x.upper() for x in family]:
        die(f"intake.py: --part {mpn} is not in --family {', '.join(family)}")
    data = src.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    hashes = existing_hashes() if REF.exists() else {}
    if sha in hashes:
        print(f"REJECT {mpn}: already in the library as {hashes[sha]} (sha256 {sha[:12]}); nothing promoted")
        sys.exit(3)
    try:
        ident = identity(src, mpn)
    except Exception as e:  # noqa: BLE001
        print(f"REJECT {mpn}: PDF cannot be opened ({e})")
        sys.exit(3)
    if ident["matched"] is None:
        print(f"REJECT {mpn}: part name not found on pages 1-3 (wrong file?). First lines: {' / '.join(ident['first'][:3])}")
        sys.exit(3)
    name = f"D{next_nn():02d}_{safe(mpn)}.pdf"
    dest = REF / name
    if dest.exists():
        print(f"REJECT {mpn}: {name} already exists in {REF} (a different file is never overwritten)")
        sys.exit(3)
    rev = ident["rev_lines"][0] if ident["rev_lines"] else ""
    status = "tam MPN belgede" if ident["full"] else f"yalnız '{ident['matched']}' belgede (paket/varyant mühendis kontrolü)"
    left = src.with_name(src.name + f".promoted-{name[:3]}")
    if left.exists():
        print(f"REJECT {mpn}: {left.name} already exists (the source cannot be renamed without overwriting)")
        sys.exit(3)
    print(f"OK     {mpn}: {a.path} -> docs\\ref\\{name}  ({ident['pages']} sayfa, sha256 {sha[:12]})")
    print(f"       revizyon: {' | '.join(ident['rev_lines']) or 'bulunamadı'}")
    print(f"       eşleşme: {status}; kayıt: UNVERIFIED; kaynak {left.name} olarak kalır")
    if a.dry_run:
        return
    REF.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    if hashlib.sha256(dest.read_bytes()).hexdigest() != sha:
        dest.unlink()
        die("intake.py promote: copy verification failed; nothing registered", 3)
    note = f"sha256 {sha[:12]}; terfi prep\\{src.parent.name}\\{src.name}; {datetime.date.today().isoformat()}; DOĞRULANMADI ({status})"
    append_index(f"| {name} | {mpn} | {rev or '-'} | {note} |")
    register(name, mpn, rev, ident["matched"], family)
    src.rename(left)
    _append_sha_line(src.parent, f"{left.name} | terfi docs\\ref\\{name} | {datetime.date.today().isoformat()} | {sha}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "promote":
        return promote(sys.argv[2:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--item", action="append", required=True, help="MPN=URL or MPN=local.pdf (repeatable)")
    ap.add_argument("--dest", help="candidate folder under prep\\ (e.g. prep\\OPA333): PDF goes there with a SHA256.txt line; no D<nn>, no INDEX.md/registry entry")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--subdir", help="reference documents (not datasheets): work in docs\\ref\\<subdir>, keep file names, no D<nn> numbering")
    ap.add_argument("--family", help="devices one PDF covers, comma separated (e.g. LM217,LM317); --item MPN must be one of them")
    a = ap.parse_args()
    family = [x.strip() for x in a.family.split(",") if x.strip()] if a.family else None
    if family and len(set(x.upper() for x in family)) != len(family):
        die(f"intake.py: --family lists a device twice: {a.family}")
    if not (ROOT / "docs").exists():
        die("intake.py: run from the project root (no docs\\ folder in the current directory)")
    if a.dest:
        if a.subdir or family:
            die("intake.py: --dest cannot be combined with --subdir or --family (a candidate is not registered)")
        folder = dest_folder(a.dest)
    if a.subdir:
        if family or not re.fullmatch(r"[A-Za-z0-9_-]+", a.subdir):
            die("intake.py: --subdir takes a plain folder name and cannot be combined with --family")
        global REF, INDEX
        REF = ROOT / "docs" / "ref" / a.subdir
        INDEX = REF / "INDEX.md"
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        die("intake.py: pymupdf is missing (uv pip install pymupdf); datasheet-lookup needs it too")
    ok = True
    for it in a.item:
        if "=" not in it:
            die(f"intake.py: --item must be MPN=URL or MPN=path, got: {it}")
        mpn, src = it.split("=", 1)
        if family and mpn.strip().upper() not in [x.upper() for x in family]:
            die(f"intake.py: --item {mpn.strip()} is not in --family {', '.join(family)}")
        if a.dest:
            ok &= process_dest(mpn.strip(), src.strip(), a.dry_run, folder)
        else:
            ok &= process(mpn.strip(), src.strip(), a.dry_run, family, bool(a.subdir))
    sys.exit(0 if ok else 3)


if __name__ == "__main__":
    main()
