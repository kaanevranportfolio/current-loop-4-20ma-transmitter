"""Offline tests for search_combined (no network, no credentials)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import search_combined as sc  # noqa: E402


def dk(**kw):
    c = dict(mpn="GRM21BR61E106KA73L", manufacturer="Murata Electronics", description="10uF", lifecycle="Active",
             datasheet="https://x/dk.pdf", digikey_pn="490-1", product_url="https://dk", unit_price_usd=0.12, stock=5000,
             lead_time_weeks=None, _raw_params={}, capacitance_uF=10.0, v_rated_V=25.0, esr_mOhm=None)
    c.update(kw)
    return c


def nx(**kw):
    c = dict(mpn="grm21br61e106ka73l", manufacturer="Murata", description="CAP", lifecycle="Active",
             datasheet="https://murata.com/product-page", unit_price_usd=0.10, stock=90000, lead_time_weeks=8,
             _raw_specs={}, capacitance_uF=10.0, v_rated_V=25.0, esr_mOhm=3.0)
    c.update(kw)
    return c


def setup_function(_):
    sc._PROVIDER_FUNCS.clear()
    sc.LAST_STATUS.clear()
    sc.set_providers(["digikey", "nexar"])


def test_merge_same_part_fills_and_keeps_sources():
    m = sc.merge({"digikey": [dk()], "nexar": [nx()]})
    assert len(m) == 1
    c = m[0]
    assert c["found_in"] == ["digikey", "nexar"]
    assert c["esr_mOhm"] == 3.0                 # None in DigiKey, filled from Nexar
    assert c["lead_time_weeks"] == 8
    assert c["stock"] == 90000                   # larger of the two
    assert c["unit_price_usd"] == 0.12           # DigiKey price kept
    assert c["sources"]["nexar"]["stock"] == 90000 and c["sources"]["digikey"]["stock"] == 5000
    assert c["datasheet"] == "https://x/dk.pdf" and c["datasheet_alt"] == "https://murata.com/product-page"
    assert c["_conflicts"] == []


def test_pdf_url_preferred_even_from_nexar():
    m = sc.merge({"digikey": [dk(datasheet="https://dk/page")], "nexar": [nx(datasheet="https://m/ds.pdf")]})
    assert m[0]["datasheet"] == "https://m/ds.pdf" and m[0]["datasheet_alt"] == "https://dk/page"


def test_conflicts_recorded_value_kept():
    m = sc.merge({"digikey": [dk(v_rated_V=25.0)], "nexar": [nx(v_rated_V=35.0, lifecycle="NRND")]})
    c = m[0]
    assert c["v_rated_V"] == 25.0
    joined = " ".join(c["_conflicts"])
    assert "v_rated_V" in joined and "lifecycle" in joined


def test_part_only_in_one_provider_survives():
    m = sc.merge({"digikey": [dk()], "nexar": [nx(mpn="OTHER-PART-1")]})
    assert {c["mpn"] for c in m} == {"GRM21BR61E106KA73L", "OTHER-PART-1"}
    other = [c for c in m if c["mpn"] == "OTHER-PART-1"][0]
    assert other["found_in"] == ["nexar"]


def test_missing_mpn_dropped():
    assert sc.merge({"digikey": [dk(mpn="PARAMETER NOT AVAILABLE")], "nexar": []}) == []


def test_one_provider_exits_other_still_answers():
    def dead(ref, spec):
        raise SystemExit(1)
    sc._PROVIDER_FUNCS.update({"digikey": dead, "nexar": lambda r, s: [nx()]})
    out = sc.search_component("C1", {"type": "cap_ceramic"})
    assert len(out) == 1 and out[0]["found_in"] == ["nexar"]
    assert sc.LAST_STATUS["digikey"].startswith("failed") and sc.LAST_STATUS["nexar"].startswith("ok")


def test_exception_in_provider_is_contained():
    def boom(ref, spec):
        raise RuntimeError("HTTP 503")
    sc._PROVIDER_FUNCS.update({"digikey": boom, "nexar": lambda r, s: []})
    assert sc.search_component("C1", {}) == []
    assert "RuntimeError" in sc.LAST_STATUS["digikey"]


def test_missing_credentials_skip_without_calling(monkeypatch):
    for v in ("DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET", "NEXAR_CLIENT_ID", "NEXAR_CLIENT_SECRET"):
        monkeypatch.delenv(v, raising=False)
    cands, status = sc._call("nexar", "C1", {})
    assert cands == [] and status.startswith("skipped: NEXAR_CLIENT_ID")


def test_providers_single():
    sc.set_providers(["nexar"])
    sc._PROVIDER_FUNCS.update({"digikey": lambda r, s: 1 / 0, "nexar": lambda r, s: [nx()]})
    out = sc.search_component("C1", {})
    assert len(out) == 1 and "digikey" not in sc.LAST_STATUS


_VARS = ("DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET", "NEXAR_CLIENT_ID", "NEXAR_CLIENT_SECRET")


def _isolate(monkeypatch, tmp_path):
    """Tests never read the real credentials file: only tmp_path is searched, and no assertion prints a variable value."""
    saved = {v: os.environ.get(v) for v in _VARS}
    for v in _VARS:
        monkeypatch.delenv(v, raising=False)
    sc.ENV_LOADED.clear()
    return saved


def _restore(saved):
    for v, val in saved.items():
        if val is None:
            os.environ.pop(v, None)
        else:
            os.environ[v] = val
    sc.ENV_LOADED.clear()


def test_env_file_is_loaded_before_credential_check(tmp_path, monkeypatch):
    saved = _isolate(monkeypatch, tmp_path)
    try:
        (tmp_path / ".env").write_text("DIGIKEY_CLIENT_ID=a\nDIGIKEY_CLIENT_SECRET=b\nNEXAR_CLIENT_ID=c\nNEXAR_CLIENT_SECRET=d\n", encoding="utf-8")
        sc._load_env([str(tmp_path)])
        digikey_ok = sc._missing_env("digikey") == []
        nexar_ok = sc._missing_env("nexar") == []
        listed = str(tmp_path / ".env") in sc.ENV_LOADED
        assert digikey_ok and nexar_ok and listed
    finally:
        _restore(saved)


def test_env_file_does_not_override_existing_variable(tmp_path, monkeypatch):
    saved = _isolate(monkeypatch, tmp_path)
    try:
        monkeypatch.setenv("DIGIKEY_CLIENT_ID", "already")
        (tmp_path / ".env").write_text("DIGIKEY_CLIENT_ID=fromfile\n", encoding="utf-8")
        sc._load_env([str(tmp_path)])
        kept = os.environ.get("DIGIKEY_CLIENT_ID") == "already"
        assert kept
    finally:
        _restore(saved)


def test_env_reader_works_without_dotenv(tmp_path, monkeypatch):
    saved = _isolate(monkeypatch, tmp_path)
    try:
        (tmp_path / ".env").write_text("# c\nexport DIGIKEY_CLIENT_ID='q1'\n\nNEXAR_CLIENT_ID = \"q2\"\nbad line\n", encoding="utf-8")
        sc._load_env([str(tmp_path)])
        got = (os.environ.get("DIGIKEY_CLIENT_ID") == "q1", os.environ.get("NEXAR_CLIENT_ID") == "q2")
        assert got == (True, True)
    finally:
        _restore(saved)


def test_skip_reason_names_env_paths(monkeypatch, tmp_path):
    saved = _isolate(monkeypatch, tmp_path)
    try:
        sc.ENV_LOADED[:] = ["C:/x/.env"]
        r = sc.skip_reason("nexar")
        ok = "NEXAR_CLIENT_ID" in r and "read .env: C:/x/.env" in r
        assert ok
    finally:
        _restore(saved)


# --- DigiKey API zero stock (known API issue) and same-MPN parts from different manufacturers ---------------

def test_digikey_zero_with_octopart_digikey_offer_is_a_conflict():
    m = sc.merge({"digikey": [dk(stock=0, stock_note="x")], "nexar": [nx(stock=3000, stock_at_digikey=3000)]})
    c = m[0]
    assert c["stock"] == 3000
    assert any(t.startswith("stock: DigiKey API=0 vs DigiKey offer on Octopart=3000") for t in c["_conflicts"])
    assert c["stock_note"] == "x"
    assert c["sources"]["nexar"]["stock_at_digikey"] == 3000
    assert "stock_at_digikey" not in c


def test_digikey_zero_alone_keeps_note_and_no_conflict():
    m = sc.merge({"digikey": [dk(stock=0, stock_note="x")], "nexar": []})
    assert m[0]["stock"] == 0 and m[0]["stock_note"] == "x" and m[0]["_conflicts"] == []


def test_digikey_stock_present_has_no_note():
    m = sc.merge({"digikey": [dk()], "nexar": [nx(stock_at_digikey=0)]})
    assert "stock_note" not in m[0] and m[0]["_conflicts"] == []


def test_same_mpn_two_manufacturers_stay_separate():
    ti = dk(mpn="OPA333AIDBVR", manufacturer="Texas Instruments", stock=12000)
    umw = dk(mpn="OPA333AIDBVR", manufacturer="UMW", stock=0, stock_note="x", digikey_pn="4518-OPA333AIDBVRTR-ND")
    nx_ti = nx(mpn="OPA333AIDBVR", manufacturer="Texas Instruments", stock=50000)
    nx_umw = nx(mpn="OPA333AIDBVR", manufacturer="UMW(Youtai Semiconductor Co., Ltd.)", stock=3000, stock_at_digikey=3000)
    m = sc.merge({"digikey": [ti, umw], "nexar": [nx_umw, nx_ti]})
    assert [(c["manufacturer"], c["stock"], c["found_in"]) for c in m] == [
        ("Texas Instruments", 50000, ["digikey", "nexar"]), ("UMW", 3000, ["digikey", "nexar"])]
    assert "stock_note" not in m[0]
    assert m[1]["stock_note"] == "x" and len(m[1]["_conflicts"]) == 1


def test_single_part_with_differently_spelled_maker_merges_with_a_note():
    m = sc.merge({"digikey": [dk(manufacturer="KEMET")], "nexar": [nx(manufacturer="YAGEO")]})
    assert len(m) == 1 and m[0]["_conflicts"][0].startswith("manufacturer: digikey=KEMET vs nexar=YAGEO")


def test_jlcpcb_requires_no_env_and_merges_source_fields():
    assert sc.skip_reason("jlcpcb") is None
    jl = dict(
        mpn="GRM21BR61E106KA73L", manufacturer="Murata", description="10uF", lifecycle="Active",
        datasheet="https://jlcpcb.com/partdetail/C15849", jlcpcb_pn="C15849", is_basic=True,
        unit_price_usd=0.05, stock=120000, lead_time_weeks=None, _raw_params={},
    )
    m = sc.merge({"digikey": [dk()], "jlcpcb": [jl]})
    assert len(m) == 1
    assert m[0]["found_in"] == ["digikey", "jlcpcb"]
    assert m[0]["jlcpcb_pn"] == "C15849"
    assert m[0]["sources"]["jlcpcb"]["jlcpcb_pn"] == "C15849"
    assert m[0]["sources"]["jlcpcb"]["is_basic"] is True
    assert m[0]["stock"] == 120000
