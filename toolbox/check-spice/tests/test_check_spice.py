"""T-037/T-043/T-045 tests of toolbox\\check-spice\\check_spice.py (fact report, no decision): small SYNTHETIC models written to a temp
dir, plus the real project model LM317_TRANS.LIB and (if the path exists) the read-only v3 TPS54302 model. Vendor models are never
copied or changed; every report goes to a temp dir. Run: python -m pytest toolbox\\check-spice\\tests -q"""
import contextlib
import hashlib
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check_spice as cs  # noqa: E402

ROOT = HERE.parents[2]
REAL_LM317 = ROOT / "docs" / "sim" / "models" / "LM317_TRANS.LIB"
REAL_PINMAP = ROOT / "docs" / "PINMAP.md"
V3_TPS = pathlib.Path(r"C:\pipelines\buck_tps54302_v3\02_simulasyon\sim\models\TPS54302_TRANS.LIB")

COLS = ("| Part | Doc (D<nn>) | Page | Pkg pin no | Datasheet pin name | Model file | .SUBCKT node position | SPICE node name | Label | Note |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n")
# words the report and the summary must never contain (T-045: facts only)
FORBIDDEN = ("geçersiz", "gereksiz", "önemsiz", "yer tutucu", "gerekli değil", "sorun yok", "onay gerekmez")

AMP = """* Part: AMP1
* Date: 01JAN2020
* Datasheet:ABC123B-REVISED 2020
.SUBCKT AMP1 IN OUT SENSE NC VIA RD UNK MM PARAMS: GAIN=2
R1 IN mid 1k
R2 mid OUT 1k
E1 x 0 VALUE { V(SENSE)*GAIN
+ + V(rd) }
Rx x 0 1k
X1 VIA 0 inner
X2 RD 0 sens
X3 UNK 0 missing
X4 MM 0 0 inner
.PARAM k=1 m=2
.IC V(mid)=0
.ENDS AMP1
.SUBCKT inner A B
R1 A B 1
.ENDS inner
.SUBCKT sens A B
E1 o 0 A B 1
R1 o 0 1k
.ENDS sens
"""
SIMPLE = """* Part: SIM1
* Datasheet: ABC123B
.SUBCKT SIM1 A B C
R1 A B 1k
R2 B C 1k
.ENDS SIM1
"""
UNUSED = "* Part: SIM1\n* Datasheet: ABC123B\n.SUBCKT SIM1 A B C\nR1 A B 1k\nR2 B 0 1k\n.ENDS SIM1\n"


def pmap(rows, model="sim1.lib", part="SIM1", doc="D01", label="[V]"):
    """rows: [(position, spice name)]"""
    body = "".join(f"| {part} | {doc} | 3 | {i} | PIN{i} | docs\\sim\\models\\{model} | {pos} | {name} | {label} | n |\n"
                   for i, (pos, name) in enumerate(rows, 1))
    return "# T\n\n## Pin eşleme\n" + COLS + body + "\n## Ayrıntı\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        p = self.d / name
        p.write_bytes(text.encode("utf-8" if name.endswith(".md") else "cp1252"))
        return p

    def registry(self, rev="ABC123B - 2020", key="D01_SIM.pdf"):
        p = self.d / "reg.json"
        p.write_text(json.dumps({"_comment": "x", key: {"part": "SIM1", "revision": [rev]}}), encoding="utf-8")
        return p

    def run_cs(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cs.main([str(a) for a in argv])
        return code, buf.getvalue()

    def report(self, model, pinmap, reg=None, *extra):
        out = self.d / (pathlib.Path(model).stem + ".check.md")
        code, text = self.run_cs(model, "--pinmap", pinmap, "--out", out, "--registry", reg or (self.d / "none.json"), *extra)
        return code, text, (out.read_text(encoding="utf-8") if out.exists() else ""), out

    @staticmethod
    def machine(report):
        m = re.search(r"<!-- CHECK_SPICE_JSON_BEGIN -->\n```json\n(.*?)\n```\n<!-- CHECK_SPICE_JSON_END -->", report, re.S)
        return json.loads(m.group(1))


class PortUsage(Base):
    def test_every_port_class_incl_inner_subckts_and_unresolved(self):
        m = self.write("amp1.lib", AMP)
        pm_ = self.write("pm.md", pmap([(i, n) for i, n in enumerate("IN OUT SENSE NC VIA RD UNK MM".split(), 1)], "amp1.lib", "AMP1"))
        code, _, rep, _ = self.report(m, pm_, self.registry(key="D01_AMP.pdf"))
        cls = {p["name"]: p["cls"] for p in self.machine(rep)["ports"]}
        self.assertEqual(cls, {"IN": "BAĞLI", "OUT": "BAĞLI", "SENSE": "YALNIZ-OKUNUR", "NC": "KULLANILMIYOR", "VIA": "BAĞLI",
                               "RD": "YALNIZ-OKUNUR", "UNK": "ÇÖZÜLEMEDİ", "MM": "ÇÖZÜLEMEDİ"})
        # RD: `V(rd)` on a continuation line (case-insensitive) and `X2 RD 0 sens` whose inner pin only senses -> read-only
        self.assertEqual(code, 0)                                          # T-045: a report is written, nothing blocks

    def test_inner_read_only_pin_is_read_only_not_connected(self):
        t = "* Part: P\n.SUBCKT P A B\nX1 A 0 sens\nR1 B 0 1\n.ENDS P\n.SUBCKT sens X Y\nE1 o 0 X Y 1\nR2 o 0 1\n.ENDS sens\n"
        m = self.write("p.lib", t)
        rows = cs.port_table(*self._parse(m))
        self.assertEqual([(r["name"], r["cls"]) for r in rows], [("A", "YALNIZ-OKUNUR"), ("B", "BAĞLI")])

    def _parse(self, path):
        _, raw = cs.read_model(path)
        subs, _ = cs.parse_subckts(cs.logical_lines(raw))
        for s in subs:
            s["raw"] = raw
        return subs, subs[0]

    def test_v_reference_on_continuation_line_reports_physical_line(self):
        m = self.write("amp1.lib", AMP)
        rows = {r["name"]: r for r in cs.port_table(*self._parse(m))}
        self.assertEqual(rows["SENSE"]["read"], [7])           # `E1 ... { V(SENSE)*GAIN` is physical line 7
        self.assertIn(8, rows["RD"]["read"])                   # `+ + V(rd) }` is physical line 8 (the E1 line is 7)

    def test_unsupported_element_is_unresolved_not_guessed(self):
        t = "* Part: P\n.SUBCKT P A B\nK1 L1 L2 0.9\nT1 A 0 B 0 Z0=50\n.ENDS P\n"
        rows = {r["name"]: r for r in cs.port_table(*self._parse(self.write("p.lib", t)))}
        self.assertEqual((rows["A"]["cls"], rows["B"]["cls"]), ("ÇÖZÜLEMEDİ", "ÇÖZÜLEMEDİ"))
        self.assertIn("not parsed", rows["A"]["note"])

    def test_recursive_subckt_is_unresolved(self):
        t = "* Part: P\n.SUBCKT P A\nX1 A P\n.ENDS P\n"
        rows = cs.port_table(*self._parse(self.write("p.lib", t)))
        self.assertEqual(rows[0]["cls"], "ÇÖZÜLEMEDİ")


class Mapping(Base):
    def test_all_five_statuses_and_exit_0(self):
        m = self.write("sim1.lib", SIMPLE)
        # table: pos1 A ok, pos2 says `C` (a real port elsewhere) -> FARKLI, pos3 says `ZZ` -> ADI-FARKLI, pos9 -> TABLODA-FAZLA-SATIR
        p = self.write("pm.md", pmap([(1, "A"), (2, "C"), (3, "ZZ"), (9, "Q")]))
        code, out, rep, _ = self.report(m, p, self.registry())
        st = [x["status"] for x in self.machine(rep)["mapping"]]
        self.assertEqual(st, ["EŞLEŞTİ", "FARKLI", "ADI-FARKLI", "TABLODA-FAZLA-SATIR"])
        self.assertEqual(code, 0)                                          # never 1
        p = self.write("pm.md", pmap([(1, "A"), (2, "B")]))
        st = [(x["spice_node"], x["status"]) for x in self.machine(self.report(m, p, self.registry())[2])["mapping"]]
        self.assertEqual(st, [("A", "EŞLEŞTİ"), ("B", "EŞLEŞTİ"), ("C", "MODELDE-FAZLA-UÇ")])

    def test_clean_model_summary(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        code, out, rep, _ = self.report(m, p, self.registry())
        self.assertEqual(code, 0, out)
        self.assertIn("pin eşleşme: 3 EŞLEŞTİ, 0 FARKLI", out)
        self.assertIn("dikkat çekenler: yok", out)
        self.assertIn("revizyon: AYNI", out)

    def test_attention_line_lists_differences_only(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A"), (2, "C"), (3, "ZZ")]))
        code, out, _, _ = self.report(m, p, self.registry("ABC123C - 2021"))
        line = next(x for x in out.splitlines() if x.startswith("dikkat çekenler"))
        for word in ("FARKLI (konum 2, 2 PIN2)", "ADI-FARKLI (konum 3, 3 PIN3)", "revizyon FARKLI"):
            self.assertIn(word, line)
        self.assertEqual(code, 0)

    def test_labels_are_listed_not_judged(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A"), (2, "B"), (3, "C")], label="[R]"))
        code, out, rep, _ = self.report(m, p, self.registry())
        self.assertEqual(code, 0)
        self.assertIn("| [R] |", rep)
        self.assertNotIn("ONAY", rep.upper().replace("ONAYI", ""))        # no approval wording at all

    def test_plain_and_side_column_headers_both_read(self):
        m = self.write("sim1.lib", SIMPLE)
        side = pmap([(1, "A"), (2, "B"), (3, "C")]).replace("| Note |\n|---|", "| Note | side |\n|---|---|")
        side = re.sub(r"\| n \|\n", "| n | left |\n", side)
        p = self.write("pm.md", side)
        code, out, _, _ = self.report(m, p, self.registry())
        self.assertEqual(code, 0)
        self.assertIn("3 EŞLEŞTİ", out)

    def test_no_rows_for_this_model_is_stated(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A")], model="other.lib"))
        code, out = self.run_cs(m, "--pinmap", p, "--out", self.d / "r.md")
        self.assertEqual(code, 2)                                      # part cannot be chosen: nothing refers to sim1.lib
        self.assertIn("--part", out)
        code, out, rep, _ = self.report(m, p, self.registry(), "--part", "SIM1")
        self.assertEqual(code, 0)
        self.assertIn("için satır yok", out)
        self.assertEqual([m_["status"] for m_ in self.machine(rep)["mapping"]], ["MODELDE-FAZLA-UÇ"] * 3)


class Revision(Base):
    def test_difference_same_and_unknown(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        code, out, rep, _ = self.report(m, p, self.registry("ABC123C - 2021"))
        self.assertEqual(code, 0)
        self.assertIn("revizyon: FARKLI", out)
        self.assertIn("**FARKLI**: model `ABC123B` (satır 2) ≠ kayıt `ABC123C`", rep)
        code, out, rep, _ = self.report(m, p, self.registry("ABC123B - 2020"))
        self.assertIn("revizyon: AYNI", out)
        self.assertIn("**AYNI**", rep)
        code, out, rep, _ = self.report(m, p)                              # no registry file at all
        self.assertEqual(code, 0)
        self.assertIn("revizyon: bilinmiyor", out)
        self.assertIn("kayıt dosyası not found", rep)

    def test_model_without_datasheet_line_is_unknown(self):
        m = self.write("sim1.lib", SIMPLE.replace("* Datasheet: ABC123B\n", ""))
        p = self.write("pm.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        rep = self.report(m, p, self.registry())[2]
        self.assertIn("**bilinmiyor**", rep)
        self.assertIn("`Datasheet:` satırı not found", rep)


class HeaderComments(Base):
    def block(self, text, name="h.lib"):
        m = self.write(name, text)
        p = self.write("pm.md", pmap([(1, "A")], name, "H"))
        return self.report(m, p, None, "--part", "H")[2]

    def test_header_comment_block_is_quoted_verbatim_with_line_numbers(self):
        t = "*$\n* Ground pins have been tied to 0V internally.\n; semicolon comment\n\n* after a blank line\n.SUBCKT H A\nR1 A 0 1\n.ENDS H\n* not header\n"
        rep = self.block(t)
        sec = rep.split("## (b)")[1].split("## (c)")[0]
        self.assertIn("```text\n1: *$\n2: * Ground pins have been tied to 0V internally.\n3: ; semicolon comment\n4: \n5: * after a blank line\n```", sec)
        self.assertNotIn("not header", sec)
        self.assertNotIn("6:", sec)

    def test_header_longer_than_40_lines_is_cut_with_a_count(self):
        t = "".join(f"* c{i}\n" for i in range(1, 46)) + ".SUBCKT H A\nR1 A 0 1\n.ENDS H\n"
        sec = self.block(t).split("## (b)")[1].split("## (c)")[0]
        self.assertIn("40: * c40", sec)
        self.assertNotIn("41: * c41", sec)
        self.assertIn("5 satır daha, kesildi.", sec)

    def test_separator_only_lines_do_not_count_towards_the_40(self):
        """A banner of separator lines must not push a note out (TPS54302: the note sits at header lines 49-50 of 52)."""
        t = "".join("*****\n*\n* text %d\n" % i for i in range(1, 41)) + "*****\n* last note\n.SUBCKT H A\nR1 A 0 1\n.ENDS H\n"
        sec = self.block(t).split("## (b)")[1].split("## (c)")[0]
        self.assertIn("* text 40", sec)
        self.assertNotIn("last note", sec)                                 # text line 41 is cut
        self.assertIn("1 satır daha, kesildi.", sec)
        t2 = "".join("*****\n*\n* text %d\n" % i for i in range(1, 40)) + "*****\n* last note\n.SUBCKT H A\nR1 A 0 1\n.ENDS H\n"
        self.assertIn("* last note", self.block(t2))

    def test_no_header_is_stated(self):
        sec = self.block(".SUBCKT H A\nR1 A 0 1\n.ENDS H\n").split("## (b)")[1].split("## (c)")[0]
        self.assertIn("yorum satırı not found", sec)

    def test_cp1252_and_utf8_headers_are_read_as_written(self):
        sec = self.block("* Date \x96 2014\n.SUBCKT H A\nR1 A 0 1\n.ENDS H\n".replace("\x96", "–")).split("## (b)")[1]
        self.assertIn("1: * Date – 2014", sec)                             # cp1252 0x96 -> en dash
        m = self.d / "u.lib"
        m.write_bytes("* Date – 2014 ş\n.SUBCKT U A\nR1 A 0 1\n.ENDS U\n".encode("utf-8"))
        p = self.write("pm2.md", pmap([(1, "A")], "u.lib", "U"))
        out = self.d / "u.check.md"
        self.run_cs(m, "--pinmap", p, "--out", out, "--part", "U")
        self.assertIn("1: * Date – 2014 ş", out.read_text(encoding="utf-8"))


class UnusedPortFact(Base):
    """T-043/T-045: a port that never appears in the body is stated as a fact sentence; nothing blocks, nothing asks for approval."""

    def run_it(self, model_text, rows, **kw):
        m = self.write("sim1.lib", model_text)
        p = self.write("pm.md", pmap(rows, **kw))
        return self.report(m, p, self.registry())

    def test_unused_port_gets_the_fact_sentence_and_exit_0(self):
        code, out, rep, _ = self.run_it(UNUSED, [(1, "A"), (2, "B"), (3, "C")])
        self.assertEqual(code, 0, out)
        sec = rep.split("## (c)")[1].split("## (d)")[0]
        self.assertIn("| 3 | C | KULLANILMIYOR | - | 3 PIN3 | - |", sec)
        self.assertIn("- C (konum 3): Gövdede geçmiyor; bu portun model içinde hiçbir elemana bağlantısı yok, bu düğüme bağlanan her şey için "
                      "DC yolunu testbench sağlar. Gerçek devredeki gereklilik bu araçta değerlendirilmez.", sec)
        self.assertIn("C:KULLANILMIYOR", out)
        self.assertIn("dikkat çekenler: yok", out)                         # an unused port is not an attention item

    def test_used_ports_get_no_fact_sentence(self):
        rep = self.run_it(SIMPLE, [(1, "A"), (2, "B"), (3, "C")])[2]
        self.assertNotIn("Gövdede geçmiyor", rep)

    def test_unused_port_missing_from_table_says_so(self):
        code, out, rep, _ = self.run_it(UNUSED, [(1, "A"), (2, "B")])
        data = self.machine(rep)
        self.assertEqual(code, 0)
        self.assertEqual(data["ports"][2]["datasheet_pin"], "tabloda satır yok")
        self.assertIn("MODELDE-FAZLA-UÇ (konum 3", out)

    def test_two_datasheet_pins_on_one_port_are_listed_separately_and_not_guessed(self):
        code, _, rep, _ = self.run_it(UNUSED, [(1, "A"), (2, "B"), (3, "C"), (3, "C")])  # e.g. GND and GND* both mapped to model port 3
        data = self.machine(rep)
        gnd = [m for m in data["mapping"] if m["position"] == "3"]
        self.assertEqual([m["datasheet_pin"] for m in gnd], ["3 PIN3", "4 PIN4"])
        self.assertEqual([m["status"] for m in gnd], ["FARKLI", "FARKLI"])
        self.assertIn("aynı konum tabloda 2 satırda", rep)
        self.assertEqual(data["ports"][2]["datasheet_pin"], "3 PIN3; 4 PIN4")


class ReportShape(Base):
    def setUp(self):
        super().setUp()
        self.m = self.write("amp1.lib", AMP)
        self.p = self.write("pm.md", pmap([(i, n) for i, n in enumerate("IN OUT SENSE NC VIA RD UNK MM".split(), 1)], "amp1.lib", "AMP1"))

    def test_sections_are_exactly_a_to_g(self):
        rep = self.report(self.m, self.p, self.registry(key="D01_AMP.pdf"))[2]
        heads = re.findall(r"^## (.*)$", rep, re.M)
        self.assertEqual([h[:3] for h in heads], ["(a)", "(b)", "(c)", "(d)", "(e)", "(f)", "(g)"])
        for gone in ("KARAR", "Mühendis onayı", "ANAHTAR", "BEKLİYOR", "Kurallar", "Uyumluluk", "Gösteremedikleri", "BİLGİ"):
            self.assertNotIn(gone, rep)

    def test_no_comment_words_in_report_and_summary(self):
        for model, text in (("amp1.lib", AMP), ("sim1.lib", UNUSED)):
            m = self.write(model, text)
            p = self.p if model == "amp1.lib" else self.write("pm2.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
            code, out, rep, _ = self.report(m, p, self.registry(key="D01_AMP.pdf"))
            for w in FORBIDDEN:
                self.assertNotIn(w, rep.lower())
                self.assertNotIn(w, out.lower())

    def test_json_fields_are_identity_ports_and_mapping_only(self):
        data = self.machine(self.report(self.m, self.p, self.registry(key="D01_AMP.pdf"))[2])
        self.assertEqual(list(data), ["tool", "model_path", "model_sha256", "subckt", "part", "ports", "mapping"])
        self.assertEqual(list(data["ports"][0]), ["name", "position", "cls", "lines", "datasheet_pin", "group"])
        self.assertEqual(list(data["mapping"][0]), ["datasheet_pin", "spice_node", "position", "status"])
        self.assertEqual(data["model_sha256"], hashlib.sha256(self.m.read_bytes()).hexdigest())

    def test_params_interface_and_internal_only(self):
        rep = self.report(self.m, self.p, self.registry(key="D01_AMP.pdf"))[2]
        sec = rep.split("## (e)")[1].split("## (f)")[0]
        self.assertIn("| GAIN | 2 | 4 | ARAYÜZ |", sec)
        self.assertIn("| k | 1 | 14 | İÇ |", sec)
        self.assertIn("| m | 2 | 14 | İÇ |", sec)
        self.assertNotIn(".IC", sec)                                       # no directives, no notes

    def test_summary_is_short(self):
        out = self.report(self.m, self.p, self.registry(key="D01_AMP.pdf"))[1]
        self.assertLessEqual(len(out.splitlines()), 25)

    def test_model_bytes_untouched_and_only_the_report_is_written(self):
        m = self.write("sim1.lib", SIMPLE)
        before = hashlib.sha256(m.read_bytes()).hexdigest()
        p = self.write("pm3.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        self.report(m, p, self.registry())
        self.assertEqual(hashlib.sha256(m.read_bytes()).hexdigest(), before)
        self.assertEqual(sorted(x.name for x in self.d.iterdir()), ["amp1.lib", "pm.md", "pm3.md", "reg.json", "sim1.check.md", "sim1.lib"])

    def test_default_report_is_next_to_the_model(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm3.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        self.run_cs(m, "--pinmap", p, "--registry", self.registry())
        self.assertTrue((self.d / "sim1.check.md").exists())

    def test_rerun_overwrites_and_old_approval_lines_do_not_survive(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm3.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        _, _, rep, out = self.report(m, p, self.registry())
        out.write_text(rep + "- ANAHTAR `PORT-READONLY:C` | Mühendis kararı: onaylandı 2026-10-29 kaan\n", encoding="utf-8")
        rep2 = self.report(m, p, self.registry())[2]
        self.assertNotIn("ANAHTAR", rep2)
        self.assertNotIn("onaylandı", rep2)


GRP = """* Part: GRP1
* Datasheet: ABC123B
.SUBCKT GRP1 VIN OUT AGND DGND GND_1 GNDSENSE DUM
R1 VIN OUT 1k
R2 AGND OUT 1k
R3 DGND 0 1k
E1 x 0 VALUE { V(GNDSENSE) }
Rx x 0 1k
R4 GND_1 0 1
.ENDS GRP1
"""
GRP_NOTES = {1: "supply", 2: "", 3: "grp=gnd-r analog return", 4: "grp=gnd-r", 5: "grp=gnd side=bottom",
             6: "sense input", 7: "grp=dummy draw=no"}


def gpmap(notes=None, names=("VIN", "OUT", "AGND", "DGND", "GND_1", "GNDSENSE", "DUM"), model="grp1.lib", part="GRP1"):
    notes = GRP_NOTES if notes is None else notes
    body = "".join(f"| {part} | D01 | 3 | {i} | {n} | docs\\sim\\models\\{model} | {i} | {n} | [R] | {notes.get(i, '')} |\n"
                   for i, n in enumerate(names, 1))
    return "# T\n\n## Pin eşleme\n" + COLS + body + "\n## Ayrıntı\n"


class PinGroups(Base):
    """T-052 section (g): the PINMAP `grp=` marks, the GND-named ports and mark/body facts; the tool states, it does not decide."""

    def go(self, text=GRP, notes=None):
        m = self.write("grp1.lib", text)
        p = self.write("pm.md", gpmap(notes))
        code, out, rep, _ = self.report(m, p, self.registry(key="D01_GRP.pdf"))
        return code, out, rep

    def section(self, rep, tag):
        return rep.split(f"### ({tag})")[1].split("###")[0].split("\n## ")[0]

    def test_marks_per_port_in_json_and_g1(self):
        code, out, rep = self.go()
        self.assertEqual(code, 0)
        grp = {p["name"]: p["group"] for p in self.machine(rep)["ports"]}
        self.assertEqual(grp, {"VIN": "", "OUT": "", "AGND": "gnd-r", "DGND": "gnd-r", "GND_1": "gnd", "GNDSENSE": "", "DUM": "dummy"})
        g1 = self.section(rep, "g1")
        self.assertIn("| 3 | AGND | gnd-r | BAĞLI |", g1)
        self.assertIn("| 1 | VIN | - | BAĞLI |", g1)
        self.assertIn("| 7 | DUM | dummy | KULLANILMIYOR |", g1)

    def test_gnd_named_ports_listed_by_name_with_default_and_quote(self):
        _, _, rep = self.go()
        g2 = self.section(rep, "g2")
        for name in ("AGND", "DGND", "GND_1"):
            self.assertRegex(g2, rf"\| {name} \|")
        self.assertNotIn("| VIN |", g2)
        self.assertNotIn("| DUM |", g2)
        self.assertNotIn("GNDSENSE", g2)                                     # T-055: sense ports are not in the list at all
        self.assertNotIn("sense", g2.lower())
        self.assertEqual(g2.count("varsayılan: 0'a bağlı"), 3)
        self.assertIn("analog return", g2)                                  # the Note text stays
        self.assertNotIn("grp=", g2.split("---|" + chr(10), 1)[1])    # the marks are taken out of the quote
        self.assertRegex(g2, r"\| DGND \|.*\| alıntı yok \|")             # nothing left after the marks: stated
        self.assertRegex(g2, r"\| GND_1 \|.*\| alıntı yok \|")

    def test_sense_ports_ignored_in_g2_and_count(self):
        names = ("VIN", "OUT", "AGND", "DGND", "GND_1", "GND_SENSE", "DUM")
        text = GRP.replace("GNDSENSE", "GND_SENSE")
        m = self.write("grp1.lib", text)
        p = self.write("pm.md", gpmap(names=names))
        code, out, rep, _ = self.report(m, p, self.registry(key="D01_GRP.pdf"))
        self.assertEqual(code, 0)
        g2 = self.section(rep, "g2")
        self.assertNotIn("SENSE", g2.upper())
        for name in ("AGND", "DGND", "GND_1"):
            self.assertRegex(g2, rf"\| {name} \|")
        self.assertIn("gruplar: 4 işaretli, 3 adı GND içeren", out)
        self.assertNotIn("hariç", (g2 + out).lower())
        # the sense port is still a port: (g1) and the json keep it
        self.assertIn("| 6 | GND_SENSE | - |", self.section(rep, "g1"))
        # the stock GNDSENSE model port is exempt as well
        _, out2, rep2 = self.go()
        self.assertIn("3 adı GND içeren", out2)
        self.assertNotIn("GNDSENSE", self.section(rep2, "g2"))
        # the datasheet pin name alone exempts too (model port name has no "sense")
        m3 = self.write("sim1.lib", SIMPLE)
        p3 = self.write("pm3.md", pmap([(1, "A"), (2, "B"), (3, "C")]).replace("PIN3", "GND_SENSE"))
        _, out3, rep3, _ = self.report(m3, p3, self.registry())
        self.assertIn("Adı GND içeren port yok.", rep3)
        self.assertIn("0 adı GND içeren", out3)

    def test_datasheet_pin_name_also_matches(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A"), (2, "B"), (3, "C")]).replace("PIN3", "GND"))
        _, _, rep, _ = self.report(m, p, self.registry())
        g2 = self.section(rep, "g2")
        self.assertRegex(g2, r"\| 3 \| C \| 3 GND \| GND \|")                    # model port C, matched by the datasheet pin name

    def test_no_marks_no_gnd_names(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A"), (2, "B"), (3, "C")]))
        _, _, rep, _ = self.report(m, p, self.registry())
        self.assertTrue(all(q["group"] == "" for q in self.machine(rep)["ports"]))
        self.assertIn("Adı GND içeren port yok.", rep)
        self.assertIn("gövde sınıfı KULLANILMIYOR dışında olan yok", rep)

    def test_dummy_but_body_uses_it_is_stated(self):
        notes = {**GRP_NOTES, 2: "grp=dummy"}                          # OUT is connected in the body
        code, out, rep = self.go(notes=notes)
        self.assertEqual(code, 0)                                            # a fact, not a gate
        g3 = self.section(rep, "g3")
        self.assertIn("- OUT (konum 2): işaret dummy; gövde sınıfı BAĞLI", g3)
        self.assertNotIn("DUM (konum", g3)                                   # DUM is unused in the body: no difference
        self.assertIn("1 işaret-gövde farkı", out)
        self.assertIn("grup işareti dummy, gövde BAĞLI (OUT)", out)

    def test_dummy_on_unused_port_has_no_difference(self):
        _, out, rep = self.go()
        self.assertIn("0 işaret-gövde farkı", out)
        self.assertIn("gövde sınıfı KULLANILMIYOR dışında olan yok", rep)

    def test_iso_area_name_and_unknown_mark(self):
        _, _, rep = self.go(notes={**GRP_NOTES, 4: "grp=iso:sec"})
        self.assertEqual({p["name"]: p["group"] for p in self.machine(rep)["ports"]}["DGND"], "iso:sec")
        for bad in ("grp=ground", "grp=gnd:x", "grp=gnd grp=iso"):
            code, out, rep = self.go(notes={**GRP_NOTES, 4: bad})
            self.assertEqual(code, 2, bad)
            self.assertIn("grp", out)

    def test_g_has_no_comment_words_and_ids_unchanged(self):
        code, out, rep = self.go()
        for w in FORBIDDEN:
            self.assertNotIn(w, rep.lower())
            self.assertNotIn(w, out.lower())
        data = self.machine(rep)
        self.assertEqual(data["subckt"], "GRP1")
        self.assertEqual([q["position"] for q in data["ports"]], list(range(1, 8)))
        self.assertLessEqual(len(out.strip().splitlines()), 25)

    def test_real_lm317_out1_is_dummy_and_no_gnd_name(self):
        out = self.d / "lm.check.md"
        code, _ = self.run_cs(REAL_LM317, "--pinmap", REAL_PINMAP, "--out", out, "--registry", self.d / "none.json")
        self.assertEqual(code, 0)
        rep = out.read_text(encoding="utf-8")
        grp = {p["name"]: p["group"] for p in self.machine(rep)["ports"]}
        self.assertEqual(grp, {"IN": "", "ADJ": "", "OUT_0": "", "OUT_1": "dummy"})
        self.assertIn("Adı GND içeren port yok.", rep)
        self.assertIn("gövde sınıfı KULLANILMIYOR dışında olan yok", rep)


class InputErrors(Base):
    def test_exit_2_cases(self):
        m = self.write("sim1.lib", SIMPLE)
        p = self.write("pm.md", pmap([(1, "A")]))
        self.assertEqual(self.run_cs(self.d / "nope.lib", "--pinmap", p)[0], 2)
        self.assertEqual(self.run_cs(m, "--pinmap", self.d / "nope.md")[0], 2)
        self.assertEqual(self.run_cs(m)[0], 2)                                      # --pinmap missing
        bad = self.write("bad.md", "## Pin eşleme\n| Part | X |\n|---|---|\n| a | b |\n")
        code, out = self.run_cs(m, "--pinmap", bad)
        self.assertEqual(code, 2)
        self.assertIn("header must be exactly", out)
        self.assertEqual(self.run_cs(m, "--pinmap", p, "--out", m)[0], 2)           # never overwrite the model
        self.assertEqual(self.run_cs(m, "--pinmap", p, "--out", self.d / "x.lib")[0], 2)
        self.assertEqual(self.run_cs(self.write("empty.lib", "* nothing\n"), "--pinmap", p)[0], 2)

    def test_two_top_level_subckts_need_subckt_flag(self):
        t = "* x\n.SUBCKT One A\nR1 A 0 1\n.ENDS\n.SUBCKT Two A\nR1 A 0 1\n.ENDS\n"
        m = self.write("mod.lib", t)
        p = self.write("pm.md", pmap([(1, "A")], "mod.lib", "Two"))
        code, out = self.run_cs(m, "--pinmap", p, "--out", self.d / "r.md")
        self.assertEqual(code, 2)
        self.assertIn("--subckt", out)
        code, _, rep, _ = self.report(m, p, None, "--subckt", "Two")
        self.assertEqual(self.machine(rep)["subckt"], "Two")

    def test_lines_mode_prints_at_most_60_numbered_lines(self):
        m = self.write("long.lib", "\n".join(f"* line {i}" for i in range(1, 200)))
        code, out = self.run_cs(m, "--lines", "5-150")
        self.assertEqual((code, len(out.splitlines())), (0, 60))
        self.assertTrue(out.startswith("5: * line 5"))


class RealModels(Base):
    @unittest.skipUnless(REAL_LM317.exists() and REAL_PINMAP.exists(), "project LM317 model/pin map not present")
    def test_lm317_trans(self):
        before = hashlib.sha256(REAL_LM317.read_bytes()).hexdigest()
        code, out, rep, _ = self.report(REAL_LM317, REAL_PINMAP, ROOT / "toolbox" / "datasheet-lookup" / "doc_registry.json")
        self.assertEqual(hashlib.sha256(REAL_LM317.read_bytes()).hexdigest(), before)    # model bytes unchanged
        self.assertEqual(code, 0)
        data = self.machine(rep)
        self.assertEqual({p["name"]: p["cls"] for p in data["ports"]},
                         {"IN": "BAĞLI", "ADJ": "YALNIZ-OKUNUR", "OUT_0": "BAĞLI", "OUT_1": "KULLANILMIYOR"})
        self.assertEqual({p["name"]: p["lines"] for p in data["ports"]}["ADJ"], [57])
        self.assertEqual({p["name"]: p["datasheet_pin"] for p in data["ports"]}["OUT_1"], "4 (TAB) OUTPUT")
        self.assertEqual([m["status"] for m in data["mapping"]], ["EŞLEŞTİ"] * 4)
        self.assertIn("pin eşleşme: 4 EŞLEŞTİ, 0 FARKLI", out)
        for n in ("psrr", "uvlo", "ilim", "pole", "rinp", "zero", "rout", "ttrn", "vref", "uhys", "drop"):
            self.assertIn(f"| {n} | ", rep)
        self.assertEqual(len(re.findall(r"\| İÇ \|", rep)), 11)
        self.assertNotIn("ARAYÜZ |", rep.split("## (e)")[1].split("## (f)")[0])
        sec = rep.split("## (b)")[1].split("## (c)")[0]
        self.assertIn("15: ** Released by: WEBENCH Design Center, Texas Instruments Inc.", sec)
        self.assertIn("23: ", sec)
        self.assertIn("SLVS044V", rep)
        self.assertIn("OUT_1 (konum 4): Gövdede geçmiyor;", rep)
        for w in FORBIDDEN:
            self.assertNotIn(w, rep.lower())

    @unittest.skipUnless(V3_TPS.exists(), "v3 TPS54302 model path not present (read-only reference project)")
    def test_tps54302_v3_ports_header_and_interface_param(self):
        pm_ = self.write("pm.md", pmap([(i, n) for i, n in enumerate("BOOT EN GND PH VIN VSENSE".split(), 1)],
                                       "TPS54302_TRANS.LIB", "TPS54302"))
        before = hashlib.sha256(V3_TPS.read_bytes()).hexdigest()
        code, out, rep, _ = self.report(V3_TPS, pm_)
        self.assertEqual(hashlib.sha256(V3_TPS.read_bytes()).hexdigest(), before)
        cls = {p["name"]: p["cls"] for p in self.machine(rep)["ports"]}
        self.assertEqual(cls["GND"], "KULLANILMIYOR")
        self.assertTrue(all(v == "BAĞLI" for k, v in cls.items() if k != "GND"), cls)
        self.assertIn("| STEADY_STATE | 0 | 53 | ARAYÜZ |", rep)
        self.assertIn("6 EŞLEŞTİ", out)
        self.assertEqual(code, 0)
        self.assertIn("Ground pins have been tied to 0V internally", rep.split("## (b)")[1].split("## (c)")[0])   # header note survives


if __name__ == "__main__":
    unittest.main()
