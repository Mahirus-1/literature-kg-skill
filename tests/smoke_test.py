#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
smoke_test.py - one command that proves the package works and stays honest.

What it checks
  1. the demo case runs end to end and exits 0
  2. the evidence validator reports zero errors
  3. at least three queries are answerable, and every no_evidence answer carries a reason
  4. instance-level names are NOT merged across papers, and the reason is recorded
  5. a second run produces the same entity id set (determinism)
  6. incremental update preserves every pre-existing entity id

Usage
    python3 tests/smoke_test.py
    python3 tests/smoke_test.py --compare out_base out_skill   # A/B metrics
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run_case(inp, out):
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "run_case.py"),
           "--input", inp, "--out", out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p


def entity_ids(path):
    with open(os.path.join(path, "graph.json"), "r", encoding="utf-8") as fh:
        g = json.load(fh)
    return set(e["id"] for e in g["entities"])


def check_demo():
    demo = os.path.join(ROOT, "examples", "minicorpus")
    tmp = tempfile.mkdtemp(prefix="kg_smoke_")
    out_a = os.path.join(tmp, "a")
    out_b = os.path.join(tmp, "b")
    failures, checks = [], []

    p = run_case(demo, out_a)
    checks.append(("run exits 0", p.returncode == 0, p.stderr[-300:] if p.returncode else ""))
    if p.returncode != 0:
        return checks, failures

    with open(os.path.join(out_a, "result.json"), "r", encoding="utf-8") as fh:
        res = json.load(fh)

    v = res.get("validation", {}).get("stats", {})
    checks.append(("validation has no errors", v.get("n_errors") == 0, str(v)))
    checks.append(("both papers loaded", res["graph"]["stats"]["n_papers"] == 2,
                   str(res["graph"]["stats"]["n_papers"])))

    answered = [q for q in res["queries"] if q["status"] == "answered"]
    checks.append(("at least 3 queries answered", len(answered) >= 3,
                   "%d answered" % len(answered)))
    no_ev = [q for q in res["queries"] if q["status"] == "no_evidence"]
    checks.append(("every no_evidence answer explains itself",
                   all(q.get("unanswerable") or q.get("answer") for q in no_ev), ""))

    non_merges = res["alias_resolution"]["non_merges"]
    mats = [n for n in non_merges if n["type"] == "Material"]
    checks.append(("material sample kept separate across papers", len(mats) >= 1,
                   "%d material non-merges" % len(mats)))
    checks.append(("non-merge carries a reason", all(n.get("reason") for n in non_merges), ""))

    for r in res["relations"]:
        if r["predicate"] in ("same_as_candidate", "distinct_from"):
            continue
        if not r.get("evidence"):
            failures.append("edge %s has no evidence" % r["edge_id"])
    checks.append(("every asserted edge has evidence", not failures, ""))

    upd = res.get("incremental_update") or {}
    stab = (upd.get("id_stability") or {})
    checks.append(("incremental update preserves ids", stab.get("preserved_ratio") == 1.0,
                   str(stab.get("preserved_ratio"))))

    p2 = run_case(demo, out_b)
    same = (p2.returncode == 0 and entity_ids(out_a) == entity_ids(out_b))
    checks.append(("two runs produce identical entity ids", same, ""))

    with open(os.path.join(out_a, "result.json"), "r", encoding="utf-8") as fh:
        blob = json.dumps(json.load(fh), ensure_ascii=False)
    checks.append(("no PDF page is claimed", '"pdf_page"' not in blob and '"page_number"' not in blob,
                   ""))

    shutil.rmtree(tmp, ignore_errors=True)
    return checks, failures


def compare(dir_a, dir_b):
    """Automatable half of reference/ab-protocol.md."""
    def load(d):
        with open(os.path.join(d, "result.json"), "r", encoding="utf-8") as fh:
            return json.load(fh)

    def metrics(r):
        edges = [x for x in r["relations"] if x["predicate"] not in
                 ("same_as_candidate", "distinct_from")]
        with_ev = [x for x in edges if x.get("evidence")]
        ents = r["entities"]
        trace = [e for e in ents if (e.get("first_seen") or {}).get("quote")]
        cited = [x for x in edges if x["evidence_type"] == "cited"]
        answered = [q for q in r["queries"] if q["status"] == "answered"]
        return {
            "asserted_edges": len(edges),
            "edges_with_evidence": len(with_ev),
            "traceable_edge_rate": round(len(with_ev) / float(len(edges) or 1), 3),
            "entities": len(ents),
            "traceable_node_rate": round(len(trace) / float(len(ents) or 1), 3),
            "cited_edges": len(cited),
            "queries": len(r["queries"]),
            "queries_answered": len(answered),
            "answer_rate": round(len(answered) / float(len(r["queries"]) or 1), 3),
            "validation_errors": (r.get("validation", {}).get("stats", {}) or {}).get("n_errors",
                                                                                     None),
            "non_merges": len(r.get("alias_resolution", {}).get("non_merges", [])),
        }

    a, b = metrics(load(dir_a)), metrics(load(dir_b))
    rows = []
    for k in a:
        if isinstance(a[k], (int, float)) and isinstance(b[k], (int, float)):
            rows.append((k, a[k], b[k], (b[k] - a[k]) if isinstance(a[k], float) else
                         (b[k] - a[k])))
    print("%-24s %12s %12s %10s" % ("metric", os.path.basename(dir_a), os.path.basename(dir_b),
                                    "delta"))
    for k, x, y, d in rows:
        print("%-24s %12s %12s %10s" % (k, x, y, d))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", nargs=2, metavar=("BASE", "SKILL"))
    args = ap.parse_args()
    if args.compare:
        return compare(args.compare[0], args.compare[1])

    checks, failures = check_demo()
    ok = True
    for name, passed, extra in checks:
        flag = "PASS" if passed else "FAIL"
        if not passed:
            ok = False
        print("[%s] %-46s %s" % (flag, name, extra if not passed else ""))
    for f in failures[:10]:
        print("[FAIL] %s" % f)
    print()
    print("SMOKE TEST %s (%d checks)" % ("PASSED" if ok and not failures else "FAILED",
                                         len(checks)))
    return 0 if ok and not failures else 1


if __name__ == "__main__":
    sys.exit(main())
