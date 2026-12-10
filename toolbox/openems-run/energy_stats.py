"""energy_stats.py -- openEMS loglarindan enerji sonum ozeti (T-010 / T-017).

Kullanim:
  uv run --no-project python toolbox/openems-run/energy_stats.py [--fc 2.75e9] [LOG_VEYA_KLASOR ...]
Arguman verilmezse mevcut klasordeki logs/*.log taranir.
"""

SKILL_VERSION = "3.0.0"
import argparse
import glob
import math
import os
import re


def collect_logs(targets):
    """Expand log files, directories, and glob patterns into sorted unique paths."""
    if not targets:
        return sorted(glob.glob(os.path.join("logs", "*.log")))
    files = []
    for t in targets:
        if os.path.isdir(t):
            files.extend(sorted(glob.glob(os.path.join(t, "*.log"))))
        elif any(ch in t for ch in "*?["):
            files.extend(sorted(glob.glob(t)))
        elif os.path.isfile(t):
            files.append(t)
    return sorted(dict.fromkeys(os.path.normpath(f) for f in files))


def parse_fc(txt, default_fc):
    """Extract fc from SetGaussExcite log line if present, else return default_fc."""
    m = re.search(r"SetGaussExcite.*?fc=([\d.eE+-]+)", txt)
    if m:
        return float(m.group(1))
    return default_fc


def analyze_log(fn, default_fc):
    """Parse one openEMS log file and return energy decay summary dict or None."""
    txt = open(fn, encoding="utf-8", errors="replace").read()
    if "run_sim=false" in txt:
        return None
    m = re.search(r"^KOSU (\S+)", txt, re.M)
    tag = m.group(1) if m else os.path.splitext(os.path.basename(fn))[0]
    if m and "SetCustomExcite" in txt and not tag.endswith("_sg"):
        tag += "_sg"
    dt_m = re.search(r"FDTD timestep is:\s*([\d.eE+-]+)", txt)
    if not dt_m:
        return None
    dt = float(dt_m.group(1))
    fc = parse_fc(txt, default_fc)
    t_env = 9.0 / (math.pi * fc)
    n_env = int(t_env / dt)

    energies = [
        (int(a), float(b))
        for a, b in re.findall(r"Timestep:\s+(\d+).*?\(-\s*([\d.]+)dB\)", txt)
    ]
    if not energies:
        return None

    first = {}
    for thr in (20, 30, 40, 50):
        first[thr] = next((n for n, d in energies if d >= thr and n >= n_env * 0.5), None)

    post = [(n, d) for n, d in energies if n >= n_env]
    ups = [post[i][1] - post[i + 1][1] for i in range(len(post) - 1)]
    ups = [u for u in ups if u > 0.5]

    slope = None
    if len(post) >= 2 and post[-1][0] > post[0][0]:
        slope = (post[-1][1] - post[0][1]) / (post[-1][0] - post[0][0]) * 1000.0

    done = ("SONU" in txt) or ("===== SONUC" in txt)
    return {
        "file": os.path.basename(fn),
        "tag": tag,
        "dt": dt,
        "n_env": n_env,
        "t20": first[20],
        "t30": first[30],
        "t40": first[40],
        "t50": first[50],
        "slope": slope,
        "n_ups": len(ups),
        "max_up": max(ups) if ups else 0.0,
        "last_step": energies[-1][0],
        "last_db": energies[-1][1],
        "done": done,
    }


def main():
    ap = argparse.ArgumentParser(description="openEMS enerji sonum istatistikleri")
    ap.add_argument("targets", nargs="*", help="Log dosyalari, klasorler veya glob desenleri")
    ap.add_argument("--fc", type=float, default=2.75e9, help="Varsayilan fc [Hz] (logda yoksa)")
    args = ap.parse_args()

    logs = collect_logs(args.targets)
    if not logs:
        print("Log bulunamadi.")
        return

    rows = [r for fn in logs if (r := analyze_log(fn, args.fc)) is not None]
    print(
        "| log | kosu | dt [s] | zarf sonu [adim] | -20 dB | -30 dB | -40 dB | -50 dB | egim [dB/1k] | ripple (>0.5 dB sayi / maks) | son adim | son dB | bitti |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    fmt = lambda v: "-" if v is None else str(v)
    for r in rows:
        sl = "-" if r["slope"] is None else f"{r['slope']:.2f}"
        print(
            f"| {r['file']} | {r['tag']} | {r['dt']:.4g} | {r['n_env']} | "
            f"{fmt(r['t20'])} | {fmt(r['t30'])} | {fmt(r['t40'])} | {fmt(r['t50'])} | "
            f"{sl} | {r['n_ups']} / {r['max_up']:.2f} | {r['last_step']} | -{r['last_db']:.2f} | "
            f"{'evet' if r['done'] else 'HAYIR'} |"
        )


if __name__ == "__main__":
    main()
