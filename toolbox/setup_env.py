"""setup_env.py - one command to create the project virtual environment and install the toolbox requirements.

Run from the project root with a Python 3.10+ (the project uses 3.12):
  py -3.12 toolbox\\setup_env.py                       create .venv if missing, install toolbox\\requirements.txt, verify, write the lock file
  py -3.12 toolbox\\setup_env.py --no-lock             do not (re)write toolbox\\requirements.lock.txt
  py -3.12 toolbox\\setup_env.py --check-only          create nothing, only verify an existing .venv

Idempotent: an existing .venv is reused (never deleted or recreated by this script); pip installs only what is missing.
The lock file is written only when it does not exist yet (or with --lock). The credentials file is never touched or read.
If a .gitignore already exists in the project root and does not list .venv, the line `.venv/` is appended; no .gitignore is created.

Output: one line per step and a final `ENV OK` / `ENV FAIL: <reason>` line. pip output is shown only (last lines) when pip fails.
Exit codes: 0 ok | 1 environment/pip failure | 2 usage (wrong folder, old Python)
"""

SKILL_VERSION = "3.0.0"
import argparse
import os
import pathlib
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = pathlib.Path.cwd()
VENV = ROOT / ".venv"
REQ = ROOT / "toolbox" / "requirements.txt"
LOCK = ROOT / "toolbox" / "requirements.lock.txt"
# import names the toolbox scripts need (see toolbox\requirements.txt)
DEFAULT_MODULES = ["requests", "truststore", "dotenv", "jsonschema", "colorama", "pytest", "numpy", "matplotlib", "reportlab", "pymupdf", "shapely"]


def venv_python():
    win = VENV / "Scripts" / "python.exe"
    return win if win.exists() else VENV / "bin" / "python"


def run(cmd, quiet=True):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 and quiet:
        tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-15:])
        print(tail)
    return p


def fail(msg, code=1):
    print(f"ENV FAIL: {msg}")
    sys.exit(code)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--requirements", default=str(REQ), help="requirements file (default toolbox\\requirements.txt)")
    ap.add_argument("--check", default=None, help="comma list of import names to verify (default: the toolbox set when the default requirements file is used)")
    ap.add_argument("--no-lock", action="store_true")
    ap.add_argument("--lock", action="store_true", help="rewrite the lock file even if it exists")
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args()

    if sys.version_info < (3, 10):
        fail(f"Python {sys.version.split()[0]} is too old (3.10+ needed, 3.12 expected)", 2)
    req = pathlib.Path(a.requirements)
    if not req.exists():
        fail(f"{req} not found: run from the project root (the folder that contains toolbox\\)", 2)

    if not venv_python().exists():
        if a.check_only:
            fail(".venv does not exist")
        print(f"venv: creating {VENV} with Python {sys.version.split()[0]}")
        p = run([sys.executable, "-m", "venv", VENV])
        if p.returncode != 0 or not venv_python().exists():
            fail("venv could not be created")
    else:
        print(f"venv: reusing {VENV}")
    py = venv_python()
    ver = run([py, "-c", "import sys;print(sys.version.split()[0])"]).stdout.strip()
    print(f"venv python: {py} {ver}")

    if not a.check_only:
        print(f"pip: installing {req.name} (quiet; shown only on failure)")
        p = run([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", req])
        if p.returncode != 0:
            fail("pip install failed (see lines above); requirements are not changed by this script")

    mods = [m for m in (a.check.split(",") if a.check else (DEFAULT_MODULES if req == REQ else [])) if m]
    missing = []
    for m in mods:
        if run([py, "-c", f"import {m}"], quiet=False).returncode != 0:
            missing.append(m)
    if mods:
        print("modules: " + (f"MISSING {', '.join(missing)}" if missing else f"all {len(mods)} import OK"))
    if missing:
        fail("modules missing: " + ", ".join(missing))

    if not a.check_only and not a.no_lock and (a.lock or not LOCK.exists()) and req == REQ:
        p = run([py, "-m", "pip", "freeze", "--disable-pip-version-check"])
        if p.returncode == 0:
            LOCK.write_text(p.stdout, encoding="utf-8")
            print(f"lock: wrote {LOCK.relative_to(ROOT)} ({len(p.stdout.splitlines())} packages)")

    gi = ROOT / ".gitignore"
    if gi.exists() and not a.check_only:
        text = gi.read_text(encoding="utf-8", errors="replace")
        if ".venv" not in text:
            gi.write_text(text + ("" if text.endswith("\n") or not text else "\n") + ".venv/\n", encoding="utf-8")
            print("gitignore: added .venv/")
    print("ENV OK")


if __name__ == "__main__":
    main()
