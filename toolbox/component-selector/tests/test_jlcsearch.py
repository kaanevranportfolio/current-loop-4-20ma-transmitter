"""Offline unit tests for search_jlcsearch.py (no network)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import search_jlcsearch as sj  # noqa: E402


CAP_ITEM = {
    "lcsc": 696888,
    "mfr": "TCC0402COG120J500AT",
    "description": "12pF 50V C0G ±5% 0402 MLCC",
    "stock": 1086517,
    "price1": 0.002,
    "in_stock": True,
    "capacitance_farads": 1.2e-11,
    "tolerance_fraction": 0.05,
    "voltage_rating": 50,
    "package": "0402",
    "temperature_coefficient": "C0G",
    "esr_ohms": None,
    "ripple_current_amps": None,
    "is_basic": False,
    "is_preferred": False,
    "attributes": '{"Capacitance":"12pF","Temperature Coefficient":"C0G","Voltage Rating":"50V"}',
}

RES_ITEM = {
    "lcsc": 2907013,
    "mfr": "FRC0603F2203TS",
    "description": "220kOhm ±1% 100mW 0603",
    "stock": 1460177,
    "price1": 0.0026,
    "in_stock": True,
    "resistance": 220000,
    "tolerance_fraction": 0.01,
    "power_watts": 100,
    "package": "0603",
    "max_overload_voltage": 75,
    "is_basic": False,
    "attributes": '{"Power(Watts)":"100mW","Temperature Coefficient":"±100ppm/℃"}',
}

MOSFET_ITEM = {
    "lcsc": 22463594,
    "mfr": "SI2302S",
    "description": "",
    "stock": 277290,
    "price1": 0.0111,
    "in_stock": True,
    "package": "SOT-23",
    "is_basic": False,
    "attributes": (
        '{"Current - Continuous Drain(Id)":"2.3A","Drain to Source Voltage":"20V",'
        '"RDS(on)":"45mΩ@4.5V","manufacturer":{"name":"GOODWORK"},'
        '"datasheet":{"pdf":"https://wmsc.lcsc.com/test.pdf"}}'
    ),
}


def test_normalise_cap():
    c = sj._normalise_item(CAP_ITEM, "cap_ceramic")
    assert c["mpn"] == "TCC0402COG120J500AT"
    assert c["jlcpcb_pn"] == "C696888"
    assert c["v_rated_V"] == 50.0
    assert c["dielectric"] == "C0G"
    assert abs(c["capacitance_uF"] - 1.2e-5) < 1e-12
    assert c["stock"] == 1086517
    assert c["unit_price_usd"] == 0.002
    assert c["lifecycle"] == "Active"


def test_normalise_resistor_power_mw():
    c = sj._normalise_item(RES_ITEM, "resistor")
    assert c["resistance_Ohm"] == 220000.0
    assert c["tolerance_pct"] == 1.0
    assert c["p_rated_W"] == 0.1
    assert c["v_rated_V"] == 75.0
    assert c["tempco_ppm"] == 100.0


def test_normalise_mosfet_attrs():
    c = sj._normalise_item(MOSFET_ITEM, "mosfet")
    assert c["manufacturer"] == "GOODWORK"
    assert c["datasheet"] == "https://wmsc.lcsc.com/test.pdf"
    assert c["v_ds_max_V"] == 20.0
    assert c["i_d_max_A"] == 2.3
    assert c["rds_on_mOhm"] == 45.0


def test_search_part_fallback(monkeypatch):
    calls = []

    def fake_get(path, params=None):
        calls.append((path, params))
        if path == "/api/search":
            return {"components": []}
        return {"components": [CAP_ITEM]}

    monkeypatch.setattr(sj, "_get_json", fake_get)
    out = sj.search_part("C696888", limit=4)
    assert len(out) == 1
    assert out[0]["jlcpcb_pn"] == "C696888"
    assert calls[0][0] == "/api/search"
    assert calls[1][0] == "/components/list.json"


def test_search_component_cap(monkeypatch):
    monkeypatch.setattr(sj, "_get_json", lambda path, params=None: {"capacitors": [CAP_ITEM]})
    out = sj.search_component("C1", {"type": "cap_ceramic", "capacitance_uF": 0.1, "dielectric": "C0G"})
    assert len(out) == 1
    assert out[0]["v_rated_V"] == 50.0
