#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point the bundle declares.

The implementation lives in ``scripts/run_case.py``; this shim adds the two
things a manifest-declared entry point needs to survive being called from
anywhere:

1. ``os.chdir`` into the bundle root, so the relative paths in the arguments
   (``examples/minicorpus``, ``results``) resolve the same way they do when the
   package is exercised by hand. Without it a runner that starts in some other
   directory fails on the first relative path and never produces output.
2. Defaults that match the evaluator contract — read ``/input``, write
   ``/app/output`` — with a fall back to the packaged demo corpus when those
   mounts are absent, so a plain `python3 src/reproduce.py` also works.

    python3 src/reproduce.py                                  # /input -> /app/output
    python3 src/reproduce.py --input examples/minicorpus --out results
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "scripts", "run_case.py")


def _has(argv, flag):
    return flag in argv or any(a.startswith(flag + "=") for a in argv)


def _defaults(argv):
    if not _has(argv, "--input"):
        argv += ["--input", "/input" if os.path.isdir("/input") else "examples/minicorpus"]
    if not _has(argv, "--out"):
        writable = os.path.isdir("/app") and os.access("/app", os.W_OK)
        argv += ["--out", "/app/output" if writable else "results"]
    return argv


if __name__ == "__main__":
    if not os.path.isfile(SCRIPT):
        sys.stderr.write("scripts/run_case.py not found next to src/\n")
        raise SystemExit(2)
    # every relative path in the manifest is relative to the bundle root
    os.chdir(ROOT)
    sys.argv = [SCRIPT] + _defaults(sys.argv[1:])
    sys.path.insert(0, os.path.dirname(SCRIPT))
    runpy.run_path(SCRIPT, run_name="__main__")
