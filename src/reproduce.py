#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility entry point.

The implementation lives in ``scripts/run_case.py``. This shim exists because
the platform's bundle scanner expects an entry point under ``src/`` by
convention; it forwards every argument and the exit code unchanged, so both
paths behave identically:

    python3 src/reproduce.py --input /input --out /app/output
    python3 scripts/run_case.py --input /input --out /app/output
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "scripts", "run_case.py")

if __name__ == "__main__":
    if not os.path.isfile(SCRIPT):
        sys.stderr.write("scripts/run_case.py not found next to src/\n")
        raise SystemExit(2)
    sys.argv = [SCRIPT] + sys.argv[1:]
    # run_case.py imports its sibling modules by bare name (kgcore, kgbuild ...),
    # so scripts/ has to be on the path the way it is when that file is run directly.
    sys.path.insert(0, os.path.dirname(SCRIPT))
    runpy.run_path(SCRIPT, run_name="__main__")
