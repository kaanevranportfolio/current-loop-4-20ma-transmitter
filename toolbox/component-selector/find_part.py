"""find_part.py - quick single-part search over DigiKey and Nexar (Octopart), no spec file needed.

  python toolbox\\component-selector\\find_part.py "TPS54302DDCR"                  (exact MPN or keyword)
  python toolbox\\component-selector\\find_part.py "100uH inductor 5A shielded" --limit 8
  python toolbox\\component-selector\\find_part.py "GRM21BR61E106KA73L" --providers digikey --json

Prints a compact table (one line per part) and one status line per provider. Writes nothing. Reads the same credentials
as select_components.py; a provider whose credentials are missing or that fails is skipped and named in the status lines.
Exit codes: 0 at least one part found | 1 nothing found | 2 no provider could answer (credentials/network).
"""

SKILL_VERSION = "3.0.0"
import argparse
import json
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import search_combined as sc  # noqa: E402

_NEXAR_QUERY = """
query FindPart($q: String!, $limit: Int!) {
  supSearch(q: $q, limit: $limit, filters: {}) {
    results {
      part {
        mpn
        manufacturer { name }
        shortDescription
        specs { attribute { name shortname } displayValue }
        sellers { company { name } offers { inventoryLevel prices { quantity currency price } factoryLeadDays } }
        manufacturerUrl
      }
    }
  }
}
"""


def _digikey(query, limit):
    import digikey_v4
    from search_digikey import _normalise_product
    res = digikey_v4.keyword_search(query, limit=limit, offset=0) or {}
    return [_normalise_product(p, "generic") for p in (res.get("Products") or [])]


def _nexar(query, limit):
    import search_nexar as sn
    res = sn._run_query(_NEXAR_QUERY, {"q": query, "limit": limit})
    parts = [(r.get("part") or {}) for r in res.get("data", {}).get("supSearch", {}).get("results", [])]
    return [sn._normalise_part(p, "generic") for p in parts if p]


def _jlcpcb(query, limit):
    import search_jlcsearch as sj
    return sj.search_part(query, limit=limit)


def _wrap(fn, query, limit):
    def run(ref, spec):  # same signature as search_component
        return fn(query, limit)
    return run


def diagnose():
    """Environment check for 'skipped' providers. Prints names and yes/no only, never a value."""
    import importlib.util
    import os
    print(f"python: {sys.executable} {sys.version.split()[0]}")
    for mod in ("requests", "dotenv", "truststore", "pytest", "jsonschema", "colorama", "pymupdf", "numpy", "matplotlib", "reportlab"):
        print(f"module {mod}: {'yes' if importlib.util.find_spec(mod) else 'MISSING'}")
    for path in [os.path.join(d, ".env") for d in sc._env_dirs()]:
        print(f".env {path}: {'exists' if os.path.isfile(path) else 'not found'}")
    print("read by search_combined: " + (", ".join(sc.ENV_LOADED) or "nothing") + (f" ({sc.ENV_NOTE})" if sc.ENV_NOTE else ""))
    names = set()
    for path in sc.ENV_LOADED:
        try:
            for line in open(path, encoding="utf-8-sig"):
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    names.add(line.split("=", 1)[0].replace("export ", "").strip())
        except OSError:
            pass
    expected = ["DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET", "NEXAR_CLIENT_ID", "NEXAR_CLIENT_SECRET"]
    for n in expected:
        print(f"{n}: in .env file={'yes' if n in names else 'no'}, set in environment={'yes' if os.environ.get(n) else 'no'}")
    others = sorted(n for n in names if n not in expected)
    print("other names in .env (names only): " + (", ".join(others) or "none"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="?", default="")
    ap.add_argument("--diagnose", action="store_true", help="print the environment check (python, modules, .env paths, which credential names are set); no values, no search")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--providers", default=",".join(sc.PROVIDERS), help="digikey,nexar,jlcpcb (default: all)")
    ap.add_argument("--json", action="store_true", help="print the merged candidates as JSON")
    a = ap.parse_args()
    if a.diagnose:
        diagnose()
        return
    if not a.query:
        ap.error("query is required (or use --diagnose)")
    sc.set_providers([p.strip() for p in a.providers.split(",")])
    sc._PROVIDER_FUNCS.update({
        "digikey": _wrap(_digikey, a.query, a.limit),
        "nexar": _wrap(_nexar, a.query, a.limit),
        "jlcpcb": _wrap(_jlcpcb, a.query, a.limit),
    })
    # the wrappers bypass the credential pre-check of search_combined, so run it here
    per = {}
    for name in sc.PROVIDERS:
        reason = sc.skip_reason(name)
        if reason:
            sc.LAST_STATUS[name] = reason
            per[name] = []
            continue
        cands, status = sc._call(name, "q", {})
        sc.LAST_STATUS[name] = status
        per[name] = cands
    merged = sc.merge(per)[: a.limit]
    if a.json:
        for c in merged:
            c.pop("_raw_params", None)
            c.pop("_raw_specs", None)
        print(json.dumps(merged, indent=2, ensure_ascii=False))
    else:
        for c in merged:
            src = c["sources"]

            def one(n):
                s = src.get(n)
                if not s:
                    return f"{n[:2]}:-"
                p = f"${s['unit_price_usd']:.3f}" if s.get("unit_price_usd") else "$?"
                return f"{n[:2]}:{s.get('stock') or 0}@{p}"
            ds = c.get("datasheet") or "-"
            print(f"{c['mpn']} | {c.get('manufacturer')} | {' '.join(one(n) for n in sc.PROVIDERS)} | {c.get('lifecycle') or '?'} | {ds}")
            if c.get("_conflicts"):
                print("   CONFLICT: " + "; ".join(c["_conflicts"]))
            if c.get("stock_note"):
                print("   NOTE: " + c["stock_note"] + (f" {src['digikey'].get('product_url') or ''}" if src.get("digikey") else ""))
    for line in sc.status_lines():
        print("STATUS " + line)
    if all(not v for v in per.values()):
        sys.exit(2 if all(s.startswith(("failed", "skipped")) for s in sc.LAST_STATUS.values()) else 1)
    sys.exit(0 if merged else 1)


if __name__ == "__main__":
    main()
