"""check_spice.py - SPICE model + datasheet pin map FACT report (T-037, T-043, T-045). READ-ONLY on the model: never rewritten.

  python toolbox\\check-spice\\check_spice.py <model.lib> --pinmap docs\\PINMAP.md [--part LM317] [--subckt NAME]
                                             [--out <model>.check.md] [--registry doc_registry.json]
                                             [--tb <testbench>.cir ...]
  python toolbox\\check-spice\\check_spice.py <model.lib> --lines 35-60          (print at most 60 model lines, no report)

Writes the report NEXT TO the model (default `<model stem>.check.md`) and prints a short summary (<= 25 lines).
The tool checks and states facts with file:line; it does not decide, approve or block. Exit codes: 0 report written | 2 input error
(model/pin map unreadable, ambiguous subckt/part, bad --out). It never returns 1.
Report sections: (a) identity + revision comparison, (b) the model's header comment block verbatim (max 40 text lines; separator-only lines are not counted), (c) port table
with class, body lines and datasheet pin, (d) pin map vs the real .SUBCKT line, (e) parameters, (f) machine-readable json
(identity, ports, mapping statuses; read by toolbox\\common\\figkit\\circuits.py), (g) pin groups.
With --tb (repeatable) section (g4) states, per testbench file, the net each ground-group port (grp=gnd / gnd-r) of every instance of
the model sits on (T-066); netlist text only, no verdict.
Port classes (section c):
  BAĞLI           the node is a current-carrying terminal of an element (R C L V I D M J E/G/F/H/S/W/B outputs, X pins that
                  are CONNECTED inside the called subcircuit)
  YALNIZ-OKUNUR   only in V(node) expressions / .IC/.NODESET V() / sense inputs of E G S sources / inner sense-only pins
  KULLANILMIYOR   not found in the body at all (or only on an X line whose inner pin is unused)
  ÇÖZÜLEMEDİ      the port is on a line this tool cannot parse (unsupported element, undefined inner subcircuit, node count
                  mismatch, recursion limit): never guessed. Precedence BAĞLI > ÇÖZÜLEMEDİ > YALNIZ-OKUNUR > KULLANILMIYOR.
Comments: a line starting with `*`, `;` to end of line, ` $ ` to end of line. Continuation lines start with `+`.
Pin map statuses (section d): EŞLEŞTİ FARKLI ADI-FARKLI MODELDE-FAZLA-UÇ TABLODA-FAZLA-SATIR.
"""

SKILL_VERSION = "3.0.0"
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys

TOOL = "check_spice 2.0 (T-037, T-043, T-045)"
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "toolbox" / "common" / "figkit"))
import pin_map as pm  # noqa: E402   parse_pin_map / COLS / LABELS: one table parser for the whole project

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

MAX_DEPTH = 8
MAX_LINES = 60
MAX_HEADER = 40
BLOCK_BEGIN, BLOCK_END = "<!-- CHECK_SPICE_JSON_BEGIN -->", "<!-- CHECK_SPICE_JSON_END -->"
UNUSED_FACT = ("Gövdede geçmiyor; bu portun model içinde hiçbir elemana bağlantısı yok, bu düğüme bağlanan her şey için DC yolunu "
               "testbench sağlar. Gerçek devredeki gereklilik bu araçta değerlendirilmez.")


class InputError(Exception):
    pass


# ------------------------------------------------------------------ reading the model

def read_model(path):
    """-> (bytes, physical lines). Decoded as UTF-8 when the bytes are valid UTF-8, else cp1252 (vendor models of the 2000s)."""
    b = pathlib.Path(path).read_bytes()
    try:
        text = b.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = b.decode("cp1252", errors="replace")
    return b, re.split(r"\r\n|\r|\n", text)


def strip_inline(s):
    s = re.sub(r"\s*;.*$", "", s)
    return re.sub(r"(^|\s)\$(\s.*|)$", "", s)


def logical_lines(raw):
    """-> [(first_line_no, [physical line nos], text)] comments dropped, `+` lines joined to the previous one."""
    out = []
    for n, l in enumerate(raw, 1):
        if l.startswith("*"):
            continue
        if l.startswith("+") and out:
            out[-1][1].append(n)
            out[-1][2] += " " + strip_inline(l[1:]).strip()
            continue
        t = strip_inline(l).strip()
        if t:
            out.append([n, [n], t])
    return [(a, b, c) for a, b, c in out]


def split_header_params(tokens):
    ports, i = [], 0
    while i < len(tokens) and not tokens[i].lower().startswith("params:") and "=" not in tokens[i]:
        ports.append(tokens[i])
        i += 1
    rest = " ".join(tokens[i:])
    rest = re.sub(r"^params:\s*", "", rest, flags=re.I)
    return ports, param_pairs(rest)


def param_pairs(s):
    return [(m.group(1), m.group(2)) for m in re.finditer(r"([A-Za-z_]\w*)\s*=\s*(\{[^}]*\}|[^\s]+)", s)]


def parse_subckts(lls):
    """-> (subckts list in file order, outside = logical lines not in any subckt). Nested definitions: innermost owns the body."""
    subs, stack, outside = [], [], []
    for n, nums, t in lls:
        tok = t.split()
        d = tok[0].lower()
        if d == ".subckt" and len(tok) >= 2:
            ports, params = split_header_params(tok[2:])
            s = dict(name=tok[1], ports=ports, params=params, line=n, header_lines=nums, end=None, body=[])
            subs.append(s)
            stack.append(s)
        elif d == ".ends":
            if stack:
                stack.pop()["end"] = n
        elif stack:
            stack[-1]["body"].append((n, nums, t))
        else:
            outside.append((n, nums, t))
    return subs, outside


def find_sub(subs, name):
    return next((s for s in subs if s["name"].casefold() == name.casefold()), None)


# ------------------------------------------------------------------ header comment block (section b)

def header_block(raw):
    """-> [(line no, text)]: the comment lines at the top of the file (`*` or `;` lines; blank lines between them are kept), up to
    the first line that is neither a comment nor blank. Trailing blank lines are dropped. Text is the physical line, unchanged."""
    out = []
    for n, l in enumerate(raw, 1):
        s = l.strip()
        if s == "" or s.startswith(("*", ";")):
            out.append((n, l))
        else:
            break
    while out and out[-1][1].strip() == "":
        out.pop()
    return out


def shown_header(block):
    """-> (lines to print, count cut). The cap MAX_HEADER counts lines with text; separator-only lines (`*****`, `*`, `*$`, blank) are
    printed but not counted, so a long banner cannot push a note such as the TPS54302 "Ground pins ... inverting topologies" out."""
    shown, content = [], 0
    for k, (n, l) in enumerate(block):
        if not re.fullmatch(r"\s*[*;$=\-]*\s*", l):
            content += 1
            if content > MAX_HEADER:
                rest = block[k:]
                while rest and re.fullmatch(r"\s*[*;$=\-]*\s*", rest[-1][1]):
                    rest = rest[:-1]
                return shown, len(rest)
        shown.append((n, l))
    return shown, 0


def datasheet_line(block):
    for n, l in block:
        m = re.match(r"^\s*[*;]+\s*Datasheet\s*:\s*(.*?)\s*$", l, re.I)
        if m:
            return ("Datasheet", m.group(1), n)
    return None


# ------------------------------------------------------------------ port usage (section c)

V_REF = re.compile(r"\bV\s*\(\s*([^()]*?)\s*\)", re.I)


def element_nodes(t):
    """-> (kind, conn_nodes, sense_nodes, xinfo, unsupported_reason). xinfo = (subckt name, nodes) for X lines."""
    tok = t.split()
    c = tok[0][0].upper()
    if c in "RCLVID":
        return c, tok[1:3], [], None, None
    if c in "FH":
        return c, tok[1:3], [], None, None
    if c in "EG":
        if len(tok) > 3 and (tok[3].upper().startswith(("VALUE", "TABLE", "LAPLACE", "FREQ"))):
            return c, tok[1:3], [], None, None
        if len(tok) > 3 and tok[3].upper().startswith("POLY"):
            return c, [], [], None, "POLY source: control node count not parsed"
        return c, tok[1:3], tok[3:5], None, None
    if c == "S":
        return c, tok[1:3], tok[3:5], None, None
    if c == "W":
        return c, tok[1:3], [], None, None
    if c == "B":
        return c, tok[1:3], [], None, None
    if c == "M":
        return c, tok[1:5], [], None, None
    if c == "J":
        return c, tok[1:4], [], None, None
    if c == "X":
        cut = next((i for i in range(1, len(tok)) if tok[i].lower().startswith("params:") or "=" in tok[i]), len(tok))
        if cut < 2:
            return c, [], [], None, "X line without subcircuit name"
        return c, [], [], (tok[cut - 1], tok[1:cut - 1]), None
    return c, [], [], None, f"element type '{c}' not parsed"


class Use:
    def __init__(self):
        self.conn, self.read, self.unres = [], [], []


def body_usage(subs, sub, depth=0, stack=()):
    """-> {PORT_FOLDED: Use} for the ports of `sub`; recurses into X lines (inner pin class decides)."""
    use = {p.casefold(): Use() for p in sub["ports"]}
    if depth > MAX_DEPTH or sub["name"].casefold() in stack:
        why = "recursion limit" if depth > MAX_DEPTH else "recursive subcircuit"
        for u in use.values():
            u.unres.append((sub["line"], why))
        return use
    stack = stack + (sub["name"].casefold(),)
    for n, nums, t in sub["body"]:
        for ln in nums:                                                # V(node[,node]) in expressions and directives; PHYSICAL line
            for m in V_REF.finditer(strip_inline(sub["raw"][ln - 1])):
                for name in m.group(1).split(","):
                    if name.strip().casefold() in use:
                        use[name.strip().casefold()].read.append(ln)
        if t.startswith("."):
            continue
        kind, conn, sense, xinfo, bad = element_nodes(t)
        toks = {x.strip("{}").casefold() for x in t.split()[1:]}
        if bad:
            for p in use:
                if p in toks:
                    use[p].unres.append((n, bad))
            continue
        for node in conn:
            if node.casefold() in use:
                use[node.casefold()].conn.append(n)
        for node in sense:
            if node.casefold() in use:
                use[node.casefold()].read.append(n)
        if xinfo:
            name, nodes = xinfo
            inner = find_sub(subs, name)
            hit = [x for x in nodes if x.casefold() in use]
            if inner is None:
                for x in hit:
                    use[x.casefold()].unres.append((n, f"subcircuit '{name}' not defined in this file"))
            elif len(nodes) != len(inner["ports"]):
                for x in hit:
                    use[x.casefold()].unres.append(
                        (n, f"X line has {len(nodes)} nodes, .SUBCKT {inner['name']} (line {inner['line']}) has {len(inner['ports'])} ports"))
            else:
                iu = body_usage(subs, inner, depth + 1, stack)
                for node, ip in zip(nodes, inner["ports"]):
                    if node.casefold() not in use:
                        continue
                    r, tgt = iu[ip.casefold()], use[node.casefold()]
                    if r.conn:
                        tgt.conn.append(n)
                    elif r.unres:
                        tgt.unres.append((n, f"inner {inner['name']}.{ip}: " + r.unres[0][1]))
                    elif r.read:
                        tgt.read.append(n)
    return use


def classify(u):
    if u.conn:
        return "BAĞLI"
    if u.unres:
        return "ÇÖZÜLEMEDİ"
    if u.read:
        return "YALNIZ-OKUNUR"
    return "KULLANILMIYOR"


def port_table(subs, sub):
    use = body_usage(subs, sub)
    rows = []
    for pos, p in enumerate(sub["ports"], 1):
        u = use[p.casefold()]
        lines = sorted(set(u.conn) | set(u.read) | {a for a, _ in u.unres})
        note = "; ".join(sorted({f"line {a}: {w}" for a, w in u.unres}))
        rows.append(dict(name=p, position=pos, cls=classify(u), lines=lines, note=note,
                         conn=sorted(set(u.conn)), read=sorted(set(u.read))))
    return rows


# ------------------------------------------------------------------ revision, params

def doc_ids(s):
    return set(re.findall(r"\b[A-Z]{2,6}\d{3,}[A-Z]?\b", s))


def compare_revision(model_ds, reg_revisions, source):
    """-> (state, text). state: AYNI | FARKLI | bilinmiyor. Compares document numbers only (e.g. SLVS044V vs SLVS044Z)."""
    if not model_ds:
        return "bilinmiyor", "model başlığında `Datasheet:` satırı not found"
    mid = doc_ids(model_ds[1])
    if not mid:
        return "bilinmiyor", f"model başlığı (satır {model_ds[2]}) belge numarası içermiyor: `{model_ds[1]}`"
    if not reg_revisions:
        return "bilinmiyor", f"kayıtlı belge revizyonu not found ({source})"
    rid = set().union(*(doc_ids(r) for r in reg_revisions))
    if not rid:
        return "bilinmiyor", f"kayıtlı revizyonda belge numarası not found ({source}): `{reg_revisions[0]}`"
    if mid & rid:
        return "AYNI", f"model `{', '.join(sorted(mid))}` = kayıt `{', '.join(sorted(rid))}` ({source})"
    return "FARKLI", f"model `{', '.join(sorted(mid))}` (satır {model_ds[2]}) ≠ kayıt `{', '.join(sorted(rid))}` ({source})"


def revision_for(doc, ds, registry_path):
    rp = pathlib.Path(registry_path)
    if not rp.is_file():
        return "bilinmiyor", f"kayıt dosyası not found: {rp}"
    try:
        reg = json.loads(rp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return "bilinmiyor", f"kayıt dosyası okunamadı: {e}"
    keys = [k for k in reg if isinstance(k, str) and k.startswith(doc + "_") and isinstance(reg[k], dict)]
    if len(keys) != 1:
        return "bilinmiyor", f"kayıtta `{doc}_*` girdisi {len(keys)} adet ({rp.name})"
    return compare_revision(ds, reg[keys[0]].get("revision") or [], f"{rp.name}:{keys[0]}")


def param_table(sub):
    """`.SUBCKT` header `PARAMS:` (ARAYÜZ) and `.PARAM` lines of the body (İÇ): name, value, line."""
    rows = [dict(name=k, value=v, line=sub["line"], cls="ARAYÜZ") for k, v in sub["params"]]
    for n, _, t in sub["body"]:
        if t.split()[0].lower() == ".param":
            rows += [dict(name=k, value=v, line=n, cls="İÇ") for k, v in param_pairs(t)]
    return rows


# ------------------------------------------------------------------ pin map (section d)

def parse_table(text):
    """First table of the "Pin eşleme" section -> row dicts. Header = figkit COLS, optionally + `side` (circuits.py accepts both;
    pin_map.parse_pin_map accepts only the plain form, so it is not used here). Label must be in figkit LABELS."""
    lines, level, i = text.splitlines(), None, 0
    while i < len(lines):
        m = re.match(r"^(#+)\s*(.*)$", lines[i])
        i += 1
        if m and "pin eşleme" in m.group(2).lower():
            level = len(m.group(1))
            break
    if level is None:
        raise ValueError("no 'Pin eşleme' section")
    rows = []
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^(#+)\s", ln)
        if m and len(m.group(1)) <= level:
            break
        if ln.strip().startswith("|"):
            head = pm._cells(ln)
            if head not in (pm.COLS, pm.COLS + ["side"]):
                raise ValueError(f"Pin eşleme header must be exactly: {' | '.join(pm.COLS)} [| side] (got: {' | '.join(head)})")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                c = pm._cells(lines[i])
                if len(c) != len(head):
                    raise ValueError(f"Pin eşleme row has {len(c)} cells, expected {len(head)}: {lines[i]}")
                row = dict(zip(head, c))
                if row["Label"] not in pm.LABELS:
                    raise ValueError(f"Pin eşleme label must be one of {sorted(pm.LABELS)}: {lines[i]}")
                rows.append(row)
                i += 1
            return rows
        i += 1
    raise ValueError("'Pin eşleme' section has no table")


def basename(p):
    return re.split(r"[\\/]", p.strip())[-1].casefold()


def map_pins(rows, ports, model_name, part):
    """-> (selected rows, mapping list). Statuses: EŞLEŞTİ FARKLI ADI-FARKLI MODELDE-FAZLA-UÇ TABLODA-FAZLA-SATIR."""
    sel = [r for r in rows if r["Part"] == part and basename(r["Model file"]) == model_name.casefold()]
    names = [p.casefold() for p in ports]
    out, seen = [], {}
    for r in sel:
        pos_s, spice = r[".SUBCKT node position"], r["SPICE node name"]
        d = dict(datasheet_pin=f"{r['Pkg pin no']} {r['Datasheet pin name']}", spice_node=spice, position=pos_s, label=r["Label"],
                 doc=r["Doc (D<nn>)"], page=r["Page"])
        if not pos_s.isdigit() or not (1 <= int(pos_s) <= len(ports)):
            d["status"], d["detail"] = "TABLODA-FAZLA-SATIR", f"konum `{pos_s}` modelde yok (modelde {len(ports)} port)"
        else:
            pos = int(pos_s)
            seen[pos] = seen.get(pos, 0) + 1
            actual = ports[pos - 1]
            if spice.casefold() == actual.casefold():
                d["status"], d["detail"] = "EŞLEŞTİ", f"konum {pos} = `{actual}`" + ("" if spice == actual else " (yalnız büyük/küçük harf farkı)")
            elif spice.casefold() in names:
                d["status"], d["detail"] = "FARKLI", f"tablo `{spice}` konum {pos} diyor; modelde konum {pos} = `{actual}`, `{spice}` konum {names.index(spice.casefold()) + 1}"
            else:
                d["status"], d["detail"] = "ADI-FARKLI", f"tablodaki ad `{spice}` modelde yok; modelde konum {pos} = `{actual}`"
        out.append(d)
    for pos, k in seen.items():
        if k > 1:
            for d in out:
                if d["position"] == str(pos) and d["status"] == "EŞLEŞTİ":
                    d["status"], d["detail"] = "FARKLI", d["detail"] + f"; aynı konum tabloda {k} satırda"
    covered = {int(d["position"]) for d in out if d["position"].isdigit()}
    for pos, p in enumerate(ports, 1):
        if pos not in covered:
            out.append(dict(datasheet_pin="-", spice_node=p, position=str(pos), label="-", doc="-", page="-",
                            status="MODELDE-FAZLA-UÇ", detail=f"modelde konum {pos} `{p}` var, tabloda satırı yok"))
    return sel, out


# ------------------------------------------------------------------ analysis

def analyse(model_path, pinmap_path, part, subckt_name, registry_path):
    mp = pathlib.Path(model_path)
    if not mp.is_file():
        raise InputError(f"model not found: {mp}")
    b, raw = read_model(mp)
    sha = hashlib.sha256(b).hexdigest()
    lls = logical_lines(raw)
    subs, outside = parse_subckts(lls)
    for s in subs:
        s["raw"] = raw
    if not subs:
        raise InputError(f"no .SUBCKT in {mp.name} (not a SPICE subcircuit model?)")
    called = {x[3][0].casefold() for s in subs for _, _, t in s["body"] if not t.startswith(".")
              for x in [element_nodes(t)] if x[3]}
    if subckt_name:
        main = find_sub(subs, subckt_name)
        if not main:
            raise InputError(f"--subckt {subckt_name}: not defined in {mp.name} (defined: {', '.join(s['name'] for s in subs)})")
    else:
        top = [s for s in subs if s["name"].casefold() not in called]
        stem = [s for s in top if s["name"].casefold() == mp.stem.casefold()]
        pick = stem or (top if len(top) == 1 else [])
        if len(pick) != 1:
            raise InputError(f"cannot choose the model subcircuit of {mp.name} (top-level candidates: "
                             f"{', '.join(s['name'] for s in top)}); pass --subckt NAME")
        main = pick[0]
    ports = port_table(subs, main)
    dup = {}
    for s in subs:
        dup.setdefault(s["name"].casefold(), []).append((s["name"], s["line"]))
    dup = {k: v for k, v in dup.items() if len(v) > 1}

    pmp = pathlib.Path(pinmap_path)
    if not pmp.is_file():
        raise InputError(f"pin map not found: {pmp}")
    try:
        rows = parse_table(pmp.read_text(encoding="utf-8"))
    except ValueError as e:
        raise InputError(f"{pmp}: {e}")
    cands = sorted({r["Part"] for r in rows if basename(r["Model file"]) == mp.name.casefold()})
    if part is None:
        if len(cands) != 1:
            raise InputError(f"cannot choose --part for {mp.name}: table parts with this model file = {cands or 'none'}")
        part = cands[0]
    sel, mapping = map_pins(rows, [p["name"] for p in ports], mp.name, part)
    for p in ports:                                              # datasheet pin(s) of the table row(s) at this position
        pins = [m["datasheet_pin"] for m in mapping if m["position"] == str(p["position"]) and m["status"] != "MODELDE-FAZLA-UÇ"]
        p["datasheet_pin"] = "; ".join(pins) or "tabloda satır yok"
        here = [r for r in sel if r[".SUBCKT node position"] == str(p["position"])]
        try:
            marks = sorted({g for g in (pm.group_of(r["Note"]) for r in here) if g})
        except ValueError as e:
            raise InputError(f"{pmp}: {e}")
        p["group"] = "; ".join(marks)                            # T-052 (g): the Note mark `grp=`, "" = no mark
        p["ds_names"] = [r["Datasheet pin name"] for r in here]
        p["pin_notes"] = [r["Note"] for r in here]

    block = header_block(raw)
    ds = datasheet_line(block)
    docs = sorted({r["Doc (D<nn>)"] for r in sel})
    rev_state, rev_text = "bilinmiyor", "pin eşleme tablosunda belge (D<nn>) not found"
    if len(docs) == 1:
        rev_state, rev_text = revision_for(docs[0], ds, registry_path)
    elif len(docs) > 1:
        rev_text = f"tablo birden çok belgeye atıf yapıyor ({', '.join(docs)}); revizyon karşılaştırması yapılmadı"
    return dict(model=mp, raw=raw, size=len(b), sha=sha, main=main, subs=subs, ports=ports, dup=dup, part=part, sel=sel,
                mapping=mapping, block=block, rev=(rev_state, rev_text), params=param_table(main), pinmap=pmp)


def attention(a):
    """Short list of what needs a look: pin map differences, unresolved ports, revision difference, duplicate subcircuit, no rows."""
    out = []
    for m in a["mapping"]:
        if m["status"] != "EŞLEŞTİ":
            out.append(f"{m['status']} (konum {m['position']}, {m['datasheet_pin']})")
    out += [f"ÇÖZÜLEMEDİ ({p['name']})" for p in a["ports"] if p["cls"] == "ÇÖZÜLEMEDİ"]
    out += [f"grup işareti dummy, gövde {p['cls']} ({p['name']})" for p in group_conflicts(a)]
    if a["rev"][0] == "FARKLI":
        out.append("revizyon FARKLI")
    if a["dup"]:
        out.append("aynı .SUBCKT adı birden çok tanımlı")
    if not a["sel"]:
        out.append(f"pin eşleme tablosunda `{a['part']}` + `{a['model'].name}` için satır yok")
    return out


# ------------------------------------------------------------------ pin groups (section g, T-052)

GND_EXEMPT_WORDS = ("sense",)  # T-055: a port whose model port name or datasheet pin name contains one of these (case-insensitive) is left out of (g2); extend here


def gnd_exempt(p):
    return any(w in n.casefold() for n in [p["name"]] + p["ds_names"] for w in GND_EXEMPT_WORDS)


def gnd_named(a):
    """Ports whose model port name or datasheet pin name contains GND (name match only, no reading of the meaning); GND_EXEMPT_WORDS ports are skipped."""
    out = []
    for p in a["ports"]:
        if gnd_exempt(p):
            continue
        hit = [n for n in [p["name"]] + p["ds_names"] if "gnd" in n.casefold()]
        if hit:
            out.append((p, hit[0]))
    return out


def group_conflicts(a):
    """Ports marked `grp=dummy` whose body class is not KULLANILMIYOR (the mark and the body use disagree; stated, not judged)."""
    return [p for p in a["ports"] if p["group"] == "dummy" and p["cls"] != "KULLANILMIYOR"]


NOTE_TOKENS = re.compile(r"\b(?:grp|side|draw)=[\w:-]+")


def quote_of(p):
    """Text of the PINMAP Note cell(s) of the port without the grp=/side=/draw= marks; "alıntı yok" when nothing is left."""
    txt = " / ".join(t for t in (re.sub(r"\s{2,}", " ", NOTE_TOKENS.sub("", n)).strip(" ;,") for n in p["pin_notes"]) if t and t != "-")
    return txt or "alıntı yok"


def tb_ground_nets(a, tb_paths):
    """T-066 (g4): for each testbench file the instances of the model's subcircuit and the net on every port marked grp=gnd / gnd-r.
    -> [(file name, [(line, instance, [(port, net)])], error text or "")]. Netlist text only (no simulation, no verdict)."""
    gp = [p for p in a["ports"] if p["group"] in ("gnd", "gnd-r")]
    out = []
    for path in tb_paths:
        tp = pathlib.Path(path)
        if not tp.is_file():
            raise InputError(f"--tb not found: {tp}")
        _, raw = read_model(tp)
        inst = []
        for n, _, t in logical_lines(raw):
            if t.startswith("."):
                continue
            kind, _c, _s, x, _r = element_nodes(t)
            if kind == "X" and x and x[0].casefold() == a["main"]["name"].casefold():
                nodes = x[1]
                if len(nodes) != len(a["ports"]):
                    inst.append((n, t.split()[0], None))
                else:
                    inst.append((n, t.split()[0], [(p["name"], nodes[p["position"] - 1]) for p in gp]))
        out.append((tp.name, inst))
    return out


# ------------------------------------------------------------------ report

def fmt_lines(lines, cap=6):
    if not lines:
        return "-"
    s = ", ".join(str(x) for x in lines[:cap])
    return s + (f", …(+{len(lines) - cap})" if len(lines) > cap else "")


def esc(s):
    return str(s).replace("|", "\\|")


def render(a, argv, now):
    mp, L = a["model"], []
    L += [f"# check-spice raporu: {mp.name}", "", f"Araç: {TOOL}. Komut: `{' '.join(argv)}`. Üretim: {now}.", ""]
    n_lines = len(a["raw"]) - (1 if a["raw"] and a["raw"][-1] == "" else 0)
    L += ["## (a) Kimlik", "", f"- yol: `{mp}`", f"- boyut: {a['size']} bayt; satır: {n_lines}; .SUBCKT sayısı: {len(a['subs'])}",
          f"- SHA-256: `{a['sha']}`",
          f"- seçilen alt devre: `{a['main']['name']}` (satır {a['main']['line']}-{a['main']['end'] or 'not found'})",
          "- `.SUBCKT` satırı (aynen): `" + a["raw"][a["main"]["line"] - 1].strip() + "`",
          "- port sırası (1 tabanlı): " + ", ".join(f"{p['position']}={p['name']}" for p in a["ports"]),
          "- dosyadaki alt devreler: " + ", ".join(f"`{s['name']}` (satır {s['line']})" for s in a["subs"]),
          "- aynı ad iki kez tanımlı: " + ("yok" if not a["dup"] else "; ".join(f"`{v[0][0]}` satırlar {', '.join(str(x[1]) for x in v)}" for v in a["dup"].values())),
          f"- model başlığı ile `docs\\ref` kaydı, belge revizyonu: **{a['rev'][0]}**: {a['rev'][1]}", ""]
    blk = a["block"]
    L += ["## (b) Model başlığı yorumları (dosyanın başı, aynen)", ""]
    if not blk:
        L.append("Dosyanın başında yorum satırı not found.")
    else:
        shown, cut = shown_header(blk)
        L += ["```text"] + [f"{n}: {l}" for n, l in shown] + ["```"]
        if cut:
            L += ["", f"{cut} satır daha, kesildi."]
    L += ["", "## (c) Port tablosu", "",
          "| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |", "|---|---|---|---|---|---|"]
    for p in a["ports"]:
        L.append(f"| {p['position']} | {p['name']} | {p['cls']} | {fmt_lines(p['lines'])} | {esc(p['datasheet_pin'])} | {esc(p['note']) or '-'} |")
    unused = [p for p in a["ports"] if p["cls"] == "KULLANILMIYOR"]
    if unused:
        L.append("")
        L += [f"- {p['name']} (konum {p['position']}): {UNUSED_FACT}" for p in unused]
    L += ["", "## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)", "",
          f"Tablo: `{a['pinmap']}` (parça `{a['part']}`, model dosyası `{mp.name}`).", "",
          "| Datasheet pin | Belge/sayfa | Konum | SPICE düğümü (tablo) | Etiket | Durum | Ayrıntı |", "|---|---|---|---|---|---|---|"]
    for m in a["mapping"]:
        L.append(f"| {esc(m['datasheet_pin'])} | {m['doc']} p.{m['page']} | {m['position']} | {m['spice_node']} | {m['label']} | {m['status']} | {esc(m['detail'])} |")
    L += ["", "## (e) Parametreler", "", "| Ad | Değer | Satır | Sınıf |", "|---|---|---|---|"]
    if not a["params"]:
        L.append("| (yok) | - | - | `.SUBCKT` başlığında `PARAMS:` not found; gövdede `.PARAM` not found |")
    for r in a["params"]:
        L.append(f"| {r['name']} | {esc(r['value'])} | {r['line']} | {r['cls']} |")
    out = dict(tool=TOOL, model_path=str(mp), model_sha256=a["sha"], subckt=a["main"]["name"], part=a["part"],
               ports=[dict(name=p["name"], position=p["position"], cls=p["cls"], lines=p["lines"], datasheet_pin=p["datasheet_pin"],
                          group=p["group"])
                      for p in a["ports"]],
               mapping=[dict(datasheet_pin=m["datasheet_pin"], spice_node=m["spice_node"], position=m["position"], status=m["status"])
                        for m in a["mapping"]])
    L += ["", "## (f) Makine okunur bölüm", "", BLOCK_BEGIN, "```json", compact_json(out), "```", BLOCK_END, ""]
    L += ["## (g) Pin grupları (PINMAP Note hücresindeki `grp=` işareti)", "",
          "İşaret yoksa port normal pindir. Bu bölüm PINMAP işaretini ve port adlarını olgu olarak yazar; grubu araç belirlemez.", "",
          "### (g1) Grup işareti, port başına", "", "| Konum | Port | Grup işareti | Sınıf |", "|---|---|---|---|"]
    L += [f"| {p['position']} | {p['name']} | {p['group'] or '-'} | {p['cls']} |" for p in a["ports"]]
    names = gnd_named(a)
    L += ["", "### (g2) Adı GND içeren portlar (ad eşleşmesi: model port adı ya da PINMAP datasheet pin adı)", ""]
    if not names:
        L.append("Adı GND içeren port yok.")
    else:
        L += ["| Konum | Port | Datasheet pini (PINMAP) | Eşleşen ad | PINMAP Note (grp=, side=, draw= işaretleri çıkarıldı) | Grup işareti | Varsayılan |",
              "|---|---|---|---|---|---|---|"]
        L += [f"| {p['position']} | {p['name']} | {esc(p['datasheet_pin'])} | {hit} | {esc(quote_of(p))} | {p['group'] or '-'} | varsayılan: 0'a bağlı |"
              for p, hit in names]
    cf = group_conflicts(a)
    L += ["", "### (g3) İşaret ile gövde sınıfı", ""]
    if not cf:
        L.append("`grp=dummy` işaretli port için gövde sınıfı KULLANILMIYOR dışında olan yok.")
    L += [f"- {p['name']} (konum {p['position']}): işaret dummy; gövde sınıfı {p['cls']}, gövdede geçtiği satırlar {fmt_lines(p['lines'])}." for p in cf]
    if a.get("tb") is not None:
        L += ["", "### (g4) Testbench'te GND grubu portlarının düğümü (netlist metni)", "",
              "Kaynak: `--tb` ile verilen dosyaların `X` satırları (grp=gnd ve grp=gnd-r işaretli portlar). Bu satırlar netlist olgusudur; "
              "simülasyon çıktısı (akım/gerilim) bir pinin 0'a bağlı olduğunu tek başına kanıtlamaz, çünkü 0 tanım gereği referanstır. Hüküm yazılmaz.", ""]
        gp = [p for p in a["ports"] if p["group"] in ("gnd", "gnd-r")]
        if not gp:
            L.append("PINMAP'te `grp=gnd` / `grp=gnd-r` işaretli port yok.")
        seen = {}
        for fname, inst in a["tb"]:
            if not inst:
                L.append(f"- `{fname}`: `{a['main']['name']}` örneği (X satırı) yok.")
            for n, name, pairs in inst:
                if pairs is None:
                    L.append(f"- `{fname}` satır {n}: {name}: düğüm sayısı port sayısına ({len(a['ports'])}) eşit değil, okunmadı.")
                    continue
                for port, net in pairs:
                    L.append(f"- `{fname}` satır {n}: {name} {port} -> {net}")
                    seen.setdefault((name.casefold(), port), []).append((fname, net))
        for (name, port), v in seen.items():
            if len({n.casefold() for _, n in v}) > 1:
                L.append(f"- Farklı dosyalarda farklı düğüm: {name} {port}: " + "; ".join(f"`{f}` -> {n}" for f, n in v) + ".")
    L.append("")
    return "\n".join(L)


def compact_json(d):
    """Valid json, one line per top-level key and per list item (the report stays short; json.loads reads it unchanged)."""
    rows = []
    for k, v in d.items():
        if isinstance(v, list) and v:
            items = ",\n   ".join(json.dumps(x, ensure_ascii=False) for x in v)
            rows.append(f' {json.dumps(k)}: [\n   {items}\n ]')
        else:
            rows.append(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}")
    return "{\n" + ",\n".join(rows) + "\n}"


STATUSES = ("EŞLEŞTİ", "FARKLI", "ADI-FARKLI", "MODELDE-FAZLA-UÇ", "TABLODA-FAZLA-SATIR")


def summary(a, out_path):
    cnt = {s: sum(1 for m in a["mapping"] if m["status"] == s) for s in STATUSES}
    att = attention(a)
    return [f"check_spice: {a['model'].name}  sha256 {a['sha'][:12]}  alt devre {a['main']['name']}",
            "portlar: " + ", ".join(f"{p['position']}={p['name']}:{p['cls']}" for p in a["ports"]),
            "pin eşleşme: " + ", ".join(f"{cnt[s]} {s}" for s in STATUSES[:2] + tuple(s for s in STATUSES[2:] if cnt[s])),
            f"revizyon: {a['rev'][0]}",
            f"gruplar: {sum(1 for p in a['ports'] if p['group'])} işaretli, {len(gnd_named(a))} adı GND içeren, {len(group_conflicts(a))} işaret-gövde farkı",
            "dikkat çekenler: " + ("; ".join(att)[:400] if att else "yok"),
            f"rapor: {out_path}"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    ap = argparse.ArgumentParser(description="SPICE model + datasheet pin map fact report (read-only on the model)")
    ap.add_argument("model")
    ap.add_argument("--pinmap")
    ap.add_argument("--part")
    ap.add_argument("--subckt")
    ap.add_argument("--out")
    ap.add_argument("--registry", default=str(ROOT / "toolbox" / "datasheet-lookup" / "doc_registry.json"))
    ap.add_argument("--tb", action="append", default=[], help="testbench .cir; repeatable (LTspice and QSPICE netlists): report section (g4)")
    ap.add_argument("--lines", help="A-B: print those model lines (at most 60) and exit")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        mp = pathlib.Path(args.model)
        if args.lines:
            m = re.fullmatch(r"(\d+)-(\d+)", args.lines)
            if not m or not mp.is_file():
                raise InputError("--lines A-B needs two numbers and an existing model file")
            _, raw = read_model(mp)
            a, b = int(m.group(1)), min(int(m.group(2)), int(m.group(1)) + MAX_LINES - 1)
            for n in range(max(a, 1), min(b, len(raw)) + 1):
                print(f"{n}: {raw[n - 1]}")
            return 0
        if not args.pinmap:
            raise InputError("--pinmap <PINMAP.md> is required")
        out = pathlib.Path(args.out) if args.out else mp.with_suffix(".check.md")
        if out.suffix.lower() != ".md" or out.resolve() == mp.resolve():
            raise InputError(f"--out must be a .md file other than the model: {out}")
        a = analyse(mp, args.pinmap, args.part, args.subckt, args.registry)
        if args.tb:
            a["tb"] = tb_ground_nets(a, args.tb)
    except InputError as e:
        print(f"check_spice: {e}")
        return 2
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(a, ["check_spice.py"] + argv, now), encoding="utf-8", newline="\n")
    print("\n".join(summary(a, out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
