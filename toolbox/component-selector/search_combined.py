"""search_combined.py - one search layer over DigiKey and Nexar (Octopart).

Same interface as search_digikey.search_component / search_nexar.search_component:
    search_component(ref, spec) -> list of candidate dicts (the shared candidate schema)

Both providers are asked the same question; candidates are merged by normalised MPN.
A provider that fails (missing credentials, HTTP error, empty answer) is skipped and reported in LAST_STATUS;
the other provider's answer is still used. Nothing is fabricated: no provider answer = empty list.

Merge rules (documented, deterministic):
  - base candidate = the DigiKey one when both have the part (DigiKey gives the cleaner parametric fields);
    a numeric / text field that is None in the base is filled from the other provider.
  - stock = the larger of the two (Nexar sums all sellers, DigiKey is its own stock); the per-source values are kept in `sources`.
  - a DigiKey API stock of 0 is a reading to verify, not a fact (known API issue): the candidate gets `stock_note`, and when
    Octopart shows stock on its DigiKey offer the disagreement is listed in `_conflicts`.
  - two records with the same MPN from the same provider are different parts (different manufacturers) and stay separate;
    across providers a record joins the entry whose manufacturer name starts with the same word.
  - unit_price_usd = the DigiKey one when present, else the Nexar one; both are in `sources`.
  - datasheet = the first URL that looks like a PDF (DigiKey first); the other one is kept as `datasheet_alt`.
  - a numeric field that differs by more than 2 % between providers, or two different lifecycle texts, is listed in `_conflicts`
    (the base value is kept; the engineer decides from the datasheet).
Added keys: found_in (list), sources (dict per provider), _conflicts (list of text).
"""

SKILL_VERSION = "3.0.0"
import logging
import os
import re
import sys

log = logging.getLogger("component_selector")

ENV_LOADED = []   # .env files that were found and read (paths only, never contents)
ENV_NOTE = ""     # why nothing was read (python-dotenv missing is handled by the built-in reader below)


def _read_env_file(path):
    """Minimal .env reader (KEY=VALUE, '#' comments, optional 'export ', optional quotes). Sets only variables that are not set yet."""
    with open(path, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            if k and k not in os.environ:
                os.environ[k] = v


def _env_dirs():
    return [os.path.dirname(os.path.abspath(__file__)), os.getcwd()]


def _load_env(dirs=None):
    """Read credentials from a .env next to this script, then from the current folder. Never overrides a variable that is already set.
    Done here because the credential check below runs before search_digikey / search_nexar are imported (they load .env themselves).
    Works without python-dotenv (built-in reader)."""
    for path in [os.path.join(d, ".env") for d in (dirs if dirs is not None else _env_dirs())]:
        if os.path.isfile(path) and path not in ENV_LOADED:
            try:
                _read_env_file(path)
                ENV_LOADED.append(path)
            except Exception as e:  # noqa: BLE001
                global ENV_NOTE
                ENV_NOTE = f"could not read {path}: {type(e).__name__}"


_load_env()


def skip_reason(name):
    """None when the provider's credentials are available, else the text for its STATUS line (variable names and .env paths only)."""
    missing = _missing_env(name)
    if not missing:
        return None
    where = f"; read .env: {', '.join(ENV_LOADED)}" if ENV_LOADED else "; no .env file found next to the scripts or in the current folder"
    if ENV_NOTE:
        where += f"; {ENV_NOTE}"
    return f"skipped: {', '.join(missing)} not set{where}"

PROVIDERS = [p for p in os.environ.get("SELECTOR_PROVIDERS", "digikey,nexar,jlcpcb").replace(" ", "").split(",") if p]
LAST_STATUS = {}          # provider -> "ok N candidates" | "failed: reason" | "skipped: reason"; read by the report
_REQUIRED_ENV = {"digikey": ("DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET"), "nexar": ("NEXAR_CLIENT_ID", "NEXAR_CLIENT_SECRET"), "jlcpcb": ()}
_PROVIDER_FUNCS = {}      # name -> search_component callable; tests inject fakes here
_NUMERIC_TOL = 0.02
_META = {"mpn", "manufacturer", "description", "lifecycle", "datasheet", "digikey_pn", "product_url", "jlcpcb_pn",
         "is_basic", "is_preferred", "unit_price_usd", "stock", "lead_time_weeks", "_raw_params", "_raw_specs",
         "found_in", "sources", "_conflicts", "datasheet_alt", "stock_note", "stock_at_digikey"}


def set_providers(names):
    global PROVIDERS
    PROVIDERS = [n for n in names if n]


def _norm(mpn):
    return re.sub(r"[^A-Z0-9]", "", str(mpn or "").upper())


def _is_pdf_url(u):
    return bool(u) and ".pdf" in str(u).lower()


def _func(name):
    if name in _PROVIDER_FUNCS:
        return _PROVIDER_FUNCS[name]
    if name == "digikey":
        from search_digikey import search_component
    elif name == "nexar":
        from search_nexar import search_component
    elif name == "jlcpcb":
        from search_jlcsearch import search_component
    else:
        raise ValueError(f"unknown provider '{name}'")
    return search_component


def _missing_env(name):
    return [v for v in _REQUIRED_ENV.get(name, ()) if not os.environ.get(v)]


def _call(name, ref, spec):
    """Run one provider; never raises, never exits. Returns (candidates, status text)."""
    if name not in _PROVIDER_FUNCS:
        reason = skip_reason(name)
        if reason:
            return [], reason
    try:
        out = _func(name)(ref, spec) or []
    except SystemExit:
        return [], "failed: provider exited (see log above)"
    except Exception as e:  # noqa: BLE001
        return [], f"failed: {type(e).__name__}: {str(e)[:120]}"
    return out, f"ok {len(out)} candidates"


def _source_entry(c, name):
    e = {"stock": c.get("stock"), "unit_price_usd": c.get("unit_price_usd"), "datasheet": c.get("datasheet")}
    if name == "digikey":
        e["digikey_pn"] = c.get("digikey_pn")
        e["product_url"] = c.get("product_url")
    if name == "nexar" and c.get("stock_at_digikey") is not None:
        e["stock_at_digikey"] = c["stock_at_digikey"]
    if name == "jlcpcb":
        e["jlcpcb_pn"] = c.get("jlcpcb_pn")
        e["is_basic"] = c.get("is_basic")
    return e


def _maker(name):
    """First word of a manufacturer name, letters and digits only ('Murata Electronics' and 'Murata' both give MURATA)."""
    words = re.findall(r"[A-Z0-9]+", str(name or "").upper())
    return words[0] if words else ""


def _same_maker(a, b):
    a, b = _maker(a), _maker(b)
    return bool(a) and bool(b) and (a.startswith(b) or b.startswith(a))


def _find_entry(entries, name, c):
    """The merged entry this candidate belongs to, or None. Two records from the SAME provider are never merged:
    one MPN can be listed by several manufacturers (an original and a second source) and those are different parts."""
    free = [m for m in entries if name not in m["found_in"]]
    for m in free:
        if _same_maker(m.get("manufacturer"), c.get("manufacturer")):
            return m
    if len(entries) == 1 and free:      # one part under this MPN, makers spelled differently: merge and say so
        m0_maker, c_maker = free[0].get("manufacturer"), c.get("manufacturer")
        if m0_maker and c_maker:
            free[0]["_conflicts"].append(
                f"manufacturer: {free[0]['found_in'][0]}={m0_maker} vs {name}={c_maker}")
        elif not m0_maker and c_maker:
            free[0]["manufacturer"] = c_maker
        return free[0]
    return None


def _stock_check(m):
    """DigiKey API zero against the DigiKey offer on Octopart: a disagreement is a conflict for the engineer."""
    dk, nx = m["sources"].get("digikey"), m["sources"].get("nexar")
    if dk and not dk.get("stock"):
        m["stock_note"] = m.get("stock_note") or "DigiKey API reported no stock; verify on the product page."
        if nx and nx.get("stock_at_digikey"):
            m["_conflicts"].append(f"stock: DigiKey API=0 vs DigiKey offer on Octopart={nx['stock_at_digikey']} "
                                   "(known DigiKey API issue; verify on the product page)")
    else:
        m.pop("stock_note", None)


def merge(per_provider):
    """per_provider: ordered dict name -> candidate list. Returns the merged list (DigiKey-first order, then Nexar-only)."""
    merged, index = [], {}
    for name, cands in per_provider.items():
        for c in cands:
            key = _norm(c.get("mpn"))
            if not key or key == _norm("PARAMETER NOT AVAILABLE"):
                continue
            m = _find_entry(index.get(key, []), name, c)
            if m is None:
                m = dict(c)
                m.pop("stock_at_digikey", None)
                m["found_in"] = [name]
                m["sources"] = {name: _source_entry(c, name)}
                m["_conflicts"] = []
                index.setdefault(key, []).append(m)
                merged.append(m)
                continue
            m["found_in"].append(name)
            m["sources"][name] = _source_entry(c, name)
            for k, v in c.items():
                if k in _META:
                    continue
                if m.get(k) is None and v is not None:
                    m[k] = v
                elif isinstance(v, (int, float)) and isinstance(m.get(k), (int, float)) and m[k] and abs(v - m[k]) / abs(m[k]) > _NUMERIC_TOL:
                    m["_conflicts"].append(f"{k}: {m['found_in'][0]}={m[k]} vs {name}={v}")
            for k in ("lifecycle", "lead_time_weeks", "digikey_pn", "product_url", "jlcpcb_pn"):
                if m.get(k) in (None, "") and c.get(k) not in (None, ""):
                    m[k] = c[k]
            if m.get("lifecycle") and c.get("lifecycle") and str(m["lifecycle"]).lower() != str(c["lifecycle"]).lower():
                m["_conflicts"].append(f"lifecycle: {m['found_in'][0]}={m['lifecycle']} vs {name}={c['lifecycle']}")
            m["stock"] = max(m.get("stock") or 0, c.get("stock") or 0)
            if m.get("unit_price_usd") is None:
                m["unit_price_usd"] = c.get("unit_price_usd")
            mine, other = m.get("datasheet"), c.get("datasheet")
            if other and other != mine:
                if _is_pdf_url(other) and not _is_pdf_url(mine):
                    m["datasheet"], m["datasheet_alt"] = other, mine
                else:
                    m["datasheet_alt"] = other
    # a Nexar-only part keeps stock/price/datasheet of Nexar; nothing else to fix
    for m in merged:
        _stock_check(m)
    return merged


def search_component(ref, spec):
    """Drop-in replacement for search_digikey.search_component."""
    per, local = {}, {}
    for name in PROVIDERS:
        cands, status = _call(name, ref, spec)
        LAST_STATUS[name] = local[name] = status
        log.info(f"  {ref}: provider {name}: {status}")
        per[name] = cands
    if not any(per.values()):
        if all(st.startswith(("failed", "skipped")) for st in local.values()):
            log.error(f"  {ref}: no provider could answer: " + "; ".join(f"{n} {st}" for n, st in local.items()))
        return []
    out = merge(per)
    both = sum(1 for c in out if len(c["found_in"]) > 1)
    log.info(f"  {ref}: {len(out)} merged candidates ({both} in both providers)")
    return out


def status_lines():
    return [f"{n}: {s}" for n, s in LAST_STATUS.items()]
