"""
search_jlcsearch.py
Component Selector — JLCPCB / LCSC Search Layer via tscircuit jlcsearch API
v1.0

Fetches real JLCPCB/LCSC component data from https://jlcsearch.tscircuit.com
(no API key required) and normalises candidates to the shared schema used by
search_combined.py, derating_rules.py, and ranker.py.

Optional official JLCPCB Open Platform verification:
    If JLCPCB_APP_ID, JLCPCB_ACCESS_KEY, and JLCPCB_SECRET_KEY are set and
    verify_c_number_official() is called, queries
    https://open.jlcpcb.com/overseas/openapi/component/getComponentDetailByCode.
"""

SKILL_VERSION = "3.0.0"

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import string
import time
import requests

log = logging.getLogger("component_selector")

JLCSEARCH_BASE_URL = os.environ.get("JLCSEARCH_BASE_URL", "https://jlcsearch.tscircuit.com").rstrip("/")
JLCPCB_OPEN_BASE_URL = "https://open.jlcpcb.com"
_TIMEOUT_S = 15


def _get_json(path: str, params: dict | None = None) -> dict:
    """GET a jlcsearch JSON endpoint and return the parsed dict."""
    url = f"{JLCSEARCH_BASE_URL}{path}"
    resp = requests.get(url, params=params or {}, timeout=_TIMEOUT_S)
    resp.raise_for_status()
    return resp.json() or {}


def _parse_attrs(raw) -> dict:
    """Parse jlcsearch 'attributes' field (JSON string or dict) safely."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _num_from_text(val) -> float | None:
    """Extract leading float from strings like '20V', '1.1V@1A', '45mΩ@4.5V', '100mW'."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    m = re.search(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", str(val).replace(",", ""))
    return float(m.group(0)) if m else None


def _unit_scale(text: str, base_map: dict[str, float]) -> float | None:
    """Parse a value with SI unit suffix using base_map (e.g. {'mv': 1e-3, 'v': 1.0, 'kv': 1e3})."""
    if text is None:
        return None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    s = str(text).strip()
    m = re.search(r"([-+]?\d+(?:\.\d+)?)\s*([a-zA-ZµΩ]+)?", s.replace(",", ""))
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "").lower().replace("µ", "u")
    for k, mult in base_map.items():
        if unit.startswith(k):
            return num * mult
    return num


def _extract_manufacturer(item: dict, attrs: dict) -> str:
    mfr_attr = attrs.get("manufacturer")
    if isinstance(mfr_attr, dict) and mfr_attr.get("name"):
        return str(mfr_attr["name"]).strip()
    for k in ("Brand", "Manufacturer", "manufacturer"):
        if isinstance(attrs.get(k), str) and attrs[k].strip():
            return attrs[k].strip()
    return str(item.get("manufacturer") or "").strip()


def _extract_datasheet(item: dict, attrs: dict, lcsc_code: str | None) -> str | None:
    ds = attrs.get("datasheet")
    if isinstance(ds, dict) and ds.get("pdf"):
        return str(ds["pdf"])
    if isinstance(ds, str) and ds.strip():
        return ds.strip()
    if attrs.get("url"):
        return str(attrs["url"])
    if lcsc_code:
        return f"https://jlcpcb.com/partdetail/{lcsc_code}"
    return None


def _normalise_item(item: dict, comp_type: str = "generic") -> dict:
    """Convert a jlcsearch item dict into the shared candidate schema."""
    attrs = _parse_attrs(item.get("attributes"))
    lcsc_raw = item.get("lcsc") or item.get("number")
    lcsc_str = str(lcsc_raw).strip() if lcsc_raw is not None else ""
    if lcsc_str and not lcsc_str.upper().startswith("C"):
        lcsc_code = f"C{lcsc_str}"
    else:
        lcsc_code = lcsc_str.upper() if lcsc_str else None

    stock = item.get("stock")
    if stock is None:
        stock = item.get("quantity")
    stock_int = int(stock) if isinstance(stock, (int, float)) else 0

    price = item.get("price1")
    if price is None:
        price = item.get("price")
    if price is None and isinstance(item.get("prices"), list) and item["prices"]:
        price = item["prices"][0].get("price")
    unit_price = float(price) if isinstance(price, (int, float)) else None

    desc = item.get("description") or attrs.get("description") or ""
    in_stock = item.get("in_stock")
    lifecycle = "Active" if (in_stock or stock_int > 0) else None

    cand = {
        "mpn": str(item.get("mfr") or item.get("mpn") or "").strip(),
        "manufacturer": _extract_manufacturer(item, attrs),
        "description": str(desc).strip(),
        "lifecycle": lifecycle,
        "datasheet": _extract_datasheet(item, attrs, lcsc_code),
        "jlcpcb_pn": lcsc_code,
        "is_basic": bool(item.get("is_basic", False)),
        "is_preferred": bool(item.get("is_preferred", False)),
        "package": item.get("package") or attrs.get("package"),
        "unit_price_usd": unit_price,
        "stock": stock_int,
        "lead_time_weeks": None,
        "_raw_params": attrs,
    }

    # Type-specific parametric mapping (never fabricate; leave None if absent)
    v_scale = {"mv": 1e-3, "kv": 1e3, "v": 1.0}
    a_scale = {"ma": 1e-3, "ua": 1e-6, "a": 1.0}
    ohm_scale = {"mohm": 1.0, "mω": 1.0, "ohm": 1e3, "ω": 1e3}
    w_scale = {"mw": 1e-3, "w": 1.0}

    if comp_type in ("cap_ceramic", "cap_electrolytic"):
        cap_f = item.get("capacitance_farads")
        if isinstance(cap_f, (int, float)):
            cand["capacitance_uF"] = round(float(cap_f) * 1e6, 9)
        v_rat = item.get("voltage_rating") or _unit_scale(attrs.get("Voltage Rating") or attrs.get("Voltage Rated"), v_scale)
        if v_rat is not None:
            cand["v_rated_V"] = float(v_rat)
        diel = item.get("temperature_coefficient") or attrs.get("Temperature Coefficient")
        if diel:
            cand["dielectric"] = str(diel).strip().upper()
        esr = item.get("esr_ohms")
        if isinstance(esr, (int, float)):
            cand["esr_mOhm"] = float(esr) * 1e3
        irms = item.get("ripple_current_amps")
        if isinstance(irms, (int, float)):
            cand["irms_A"] = float(irms)

    elif comp_type == "resistor":
        res = item.get("resistance")
        if isinstance(res, (int, float)):
            cand["resistance_Ohm"] = float(res)
        tol = item.get("tolerance_fraction")
        if isinstance(tol, (int, float)):
            cand["tolerance_pct"] = round(float(tol) * 100.0, 4)
        # Note: jlcsearch resistors.power_watts is often stored in mW (e.g. 100 for 100mW)
        p_attr = attrs.get("Power(Watts)") or attrs.get("Power")
        p_w = _unit_scale(p_attr, w_scale) if p_attr else None
        if p_w is None and isinstance(item.get("power_watts"), (int, float)):
            raw_p = float(item["power_watts"])
            p_w = raw_p / 1000.0 if raw_p >= 10.0 else raw_p
        if p_w is not None:
            cand["p_rated_W"] = p_w
        v_max = item.get("max_overload_voltage") or _unit_scale(attrs.get("Voltage-Supply(Max)"), v_scale)
        if v_max is not None:
            cand["v_rated_V"] = float(v_max)
        tc = _num_from_text(attrs.get("Temperature Coefficient"))
        if tc is not None:
            cand["tempco_ppm"] = abs(tc)

    elif comp_type == "diode_schottky":
        vr = item.get("reverse_voltage") or _unit_scale(attrs.get("Reverse Voltage (Vr)") or attrs.get("Voltage - DC Reverse(Vr)"), v_scale)
        if vr is not None:
            cand["v_reverse_V"] = float(vr)
        vf = item.get("forward_voltage") or _unit_scale(attrs.get("Forward Voltage (Vf@If)") or attrs.get("Voltage - Forward(Vf@If)"), v_scale)
        if vf is not None:
            cand["vf_V"] = float(vf)
        i_avg = item.get("forward_current") or _unit_scale(attrs.get("Rectified Current") or attrs.get("Current - Rectified"), a_scale)
        if i_avg is not None:
            cand["i_avg_A"] = float(i_avg)

    elif comp_type == "mosfet":
        vds = item.get("drain_source_voltage") or _unit_scale(attrs.get("Drain to Source Voltage"), v_scale)
        if vds is not None:
            cand["v_ds_max_V"] = float(vds)
        id_a = item.get("continuous_drain_current") or _unit_scale(attrs.get("Current - Continuous Drain(Id)"), a_scale)
        if id_a is not None:
            cand["i_d_max_A"] = float(id_a)
        rds = _unit_scale(attrs.get("RDS(on)"), ohm_scale)
        if rds is not None:
            cand["rds_on_mOhm"] = rds

    return cand


def search_part(query: str, limit: int = 8) -> list[dict]:
    """Quick single-part or keyword search for find_part.py."""
    q = str(query or "").strip()
    if not q:
        return []
    data = _get_json("/api/search", {"q": q, "limit": limit, "full": "true"})
    items = data.get("components") or []
    if not items:
        data2 = _get_json("/components/list.json", {"search": q, "full": "true"})
        items = data2.get("components") or []
    return [_normalise_item(it, "generic") for it in items[:limit]]


def _fetch_category(endpoint: str, key: str, params: dict, comp_type: str, limit: int = 15) -> list[dict]:
    data = _get_json(endpoint, params)
    items = data.get(key) or []
    return [_normalise_item(it, comp_type) for it in items[:limit]]


def search_component(ref: str, spec: dict, limit: int = 15) -> list[dict]:
    """Spec-driven component search matching search_digikey.search_component(ref, spec)."""
    ctype = (spec or {}).get("type", "generic")
    if ctype == "ic_fixed":
        return []

    cands: list[dict] = []
    if ctype == "cap_ceramic":
        cap_uf = spec.get("capacitance_uF")
        if cap_uf is None and spec.get("capacitance_pF") is not None:
            cap_uf = float(spec["capacitance_pF"]) * 1e-6
        params = {}
        if cap_uf is not None:
            params["capacitance_farads"] = f"{float(cap_uf) * 1e-6:.6g}"
        if spec.get("dielectric"):
            params["temperature_coefficient"] = spec["dielectric"]
        cands = _fetch_category("/capacitors/list.json", "capacitors", params, ctype, limit)
    elif ctype == "cap_electrolytic":
        params = {"is_polarized": "true"}
        if spec.get("capacitance_uF") is not None:
            params["capacitance_farads"] = f"{float(spec['capacitance_uF']) * 1e-6:.6g}"
        cands = _fetch_category("/capacitors/list.json", "capacitors", params, ctype, limit)
    elif ctype == "resistor":
        params = {}
        if spec.get("resistance_Ohm") is not None:
            params["resistance"] = str(spec["resistance_Ohm"])
        cands = _fetch_category("/resistors/list.json", "resistors", params, ctype, limit)
    elif ctype == "diode_schottky":
        cands = _fetch_category("/diodes/list.json", "diodes", {"is_schottky": "true"}, ctype, limit)
    elif ctype == "mosfet":
        cands = _fetch_category("/mosfets/list.json", "mosfets", {}, ctype, limit)
    elif ctype == "inductor":
        uH = spec.get("inductance_uH", "")
        data = _get_json("/api/search", {"q": f"inductor {uH}uH".strip(), "limit": limit, "full": "true"})
        cands = [_normalise_item(it, ctype) for it in (data.get("components") or [])[:limit]]

    if not cands:
        q = str(spec.get("part") or spec.get("notes") or ctype).strip()
        if q:
            data = _get_json("/api/search", {"q": q, "limit": limit, "full": "true"})
            cands = [_normalise_item(it, ctype) for it in (data.get("components") or [])[:limit]]

    log.info(f"  {ref}: jlcsearch returned {len(cands)} candidates")
    return cands


def verify_c_number_official(component_codes: list[str]) -> list[dict]:
    """Optional verification against official open.jlcpcb.com/overseas/openapi/component/getComponentDetailByCode.
    Requires JLCPCB_APP_ID, JLCPCB_ACCESS_KEY, JLCPCB_SECRET_KEY in env and active Parts permission."""
    app_id = os.environ.get("JLCPCB_APP_ID")
    ak = os.environ.get("JLCPCB_ACCESS_KEY")
    sk = os.environ.get("JLCPCB_SECRET_KEY")
    if not (app_id and ak and sk):
        raise RuntimeError("JLCPCB_APP_ID, JLCPCB_ACCESS_KEY, JLCPCB_SECRET_KEY must be set")

    path = "/overseas/openapi/component/getComponentDetailByCode"
    body = json.dumps({"componentCodes": list(component_codes)}, separators=(",", ":"))
    ts = str(int(time.time()))
    nonce = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
    string_to_sign = f"POST\n{path}\n{ts}\n{nonce}\n{body}\n"
    sig = base64.b64encode(
        hmac.new(sk.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")
    auth = f'JOP appid="{app_id}",accesskey="{ak}",nonce="{nonce}",timestamp="{ts}",signature="{sig}"'
    resp = requests.post(
        f"{JLCPCB_OPEN_BASE_URL}{path}",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": auth},
        timeout=_TIMEOUT_S,
    )
    resp.raise_for_status()
    payload = resp.json() or {}
    if payload.get("success") is False:
        raise RuntimeError(f"JLCPCB API error {payload.get('code')}: {payload.get('message')}")
    return payload.get("data") or []
