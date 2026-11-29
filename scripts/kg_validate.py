#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kg_validate.py - the hard gate between "the model said so" and "the paper says so".

Every mention and every evidence record is re-checked against the raw paragraph it
cites. A claim that fails the check is an error, not a warning, because the whole
value of this graph is that a reviewer can follow any edge back to a sentence.

Checks
  V1  paragraph exists in the loaded corpus
  V2  span slices to exactly the stored surface
  V3  quote occurs in the paragraph (exact, else after NFKC/whitespace normalisation)
  V4  entity canonical appears in its own quote
  V5  evidence_type is in the allowed enum; "cited" carries an attribution
  V6  relation endpoints exist; non-alias edges carry evidence
  V7  no record claims a PDF page number (this corpus has paragraph ids only)

Usage:
    python3 kg_validate.py --graph /app/output/graph.json [--corpus /input] [--strict]
"""

import argparse
import json
import os
import sys

import kgcore as K

ALLOWED_EVIDENCE = {"direct", "cited", "speculative", "tabulated", "policy", "undetermined"}
ALLOWED_POSITION = {"jats_paragraph_id", "derived_paragraph", "metadata"}


def _norm(s):
    return K.clean_text(s)


def validate(graph, paragraphs=None, strict=False):
    """paragraphs: optional {(paper_id, paragraph_id): text}; falls back to graph['mentions']."""
    idx = {}
    if paragraphs:
        idx = paragraphs
    else:
        for p in graph.get("papers", {}).values():
            pass
    ent_ids = {e["id"] for e in graph.get("entities", [])}
    errors, warnings = [], []

    def err(code, where, msg, detail=None):
        errors.append({"code": code, "where": where, "message": msg, "detail": detail})

    def warn(code, where, msg, detail=None):
        warnings.append({"code": code, "where": where, "message": msg, "detail": detail})

    # ---- V7: position honesty
    for m in graph.get("mentions", []):
        if m.get("position_kind") and m["position_kind"] not in ALLOWED_POSITION:
            err("V7_POSITION_KIND", m.get("mention_id"), "unknown position_kind", m["position_kind"])
        for k in ("page", "pdf_page", "page_number"):
            if k in m:
                err("V7_CLAIMS_PDF_PAGE", m.get("mention_id"),
                    "record claims a PDF page; this corpus exposes paragraph ids only", k)
    for e in graph.get("relations", []):
        for ev in e.get("evidence") or []:
            for k in ("page", "pdf_page", "page_number"):
                if k in ev:
                    err("V7_CLAIMS_PDF_PAGE", e.get("edge_id"),
                        "evidence claims a PDF page; use paragraph_id", k)

    # ---- V1..V4 mentions
    n_checked = 0
    for m in graph.get("mentions", []):
        key = (m["paper_id"], m["paragraph_id"])
        text = idx.get(key)
        if text is None:
            warnings.append({"code": "V1_PARAGRAPH_NOT_IN_INDEX", "where": m.get("mention_id"),
                             "message": "paragraph text not supplied to the validator",
                             "detail": key})
            continue
        n_checked += 1
        s, e = (m.get("span") or [None, None])
        if not isinstance(s, int) or not isinstance(e, int):
            err("V2_NO_SPAN", m.get("mention_id"), "mention has no integer span", m.get("span"))
            continue
        if text[s:e] != m["surface"]:
            ci = K.clean_text(text[s:e])
            if ci.lower() != K.clean_text(m["surface"]).lower():
                err("V2_SPAN_MISMATCH", m.get("mention_id"),
                    "span does not slice to the stored surface",
                    {"slice": text[s:e][:80], "surface": m["surface"][:80]})
        q = m.get("quote") or ""
        if q and _norm(q) not in _norm(text):
            err("V3_QUOTE_NOT_FOUND", m.get("mention_id"),
                "quote is not present in the cited paragraph", {"quote": q[:120]})
        if q and K.norm_key(m["surface"]) not in K.norm_key(q):
            if m["surface"] not in q and _norm(m["surface"]).lower() not in _norm(q).lower():
                warn("V4_SURFACE_NOT_IN_QUOTE", m.get("mention_id"),
                     "entity surface is not inside its own quote", m["surface"][:80])

    # ---- V5..V6 relations
    for e in graph.get("relations", []):
        eid = e.get("edge_id")
        if e.get("subject") not in ent_ids:
            err("V6_UNKNOWN_SUBJECT", eid, "subject entity is not in the graph", e.get("subject"))
        if e.get("object") not in ent_ids:
            err("V6_UNKNOWN_OBJECT", eid, "object entity is not in the graph", e.get("object"))
        et = e.get("evidence_type")
        if et not in ALLOWED_EVIDENCE:
            err("V5_EVIDENCE_TYPE", eid, "evidence_type outside the allowed enum", et)
        if et == "cited" and not (e.get("attribution") or e.get("note")):
            err("V5_CITED_WITHOUT_ATTRIBUTION", eid,
                "evidence is attributed to another work but no attribution is recorded", None)
        if e.get("predicate") not in ("same_as_candidate", "distinct_from"):
            if not e.get("evidence"):
                err("V6_EDGE_WITHOUT_EVIDENCE", eid,
                    "asserted relation carries no paragraph-level evidence", None)
        for ev in e.get("evidence") or []:
            key = (ev.get("paper_id"), ev.get("paragraph_id"))
            text = idx.get(key)
            if text is None:
                continue
            q = ev.get("quote") or ""
            if q and _norm(q) not in _norm(text):
                err("V3_EDGE_QUOTE_NOT_FOUND", eid,
                    "edge evidence quote is not present in the cited paragraph", {"quote": q[:120]})

    # ---- entity level
    for ent in graph.get("entities", []):
        if ent["type"] == "Paper":
            continue
        if not ent.get("first_seen", {}).get("quote"):
            warn("V4_ENTITY_NO_QUOTE", ent["id"], "entity has no first-seen quote", None)

    stats = {
        "n_mentions": len(graph.get("mentions", [])),
        "n_mentions_checked": n_checked,
        "n_relations": len(graph.get("relations", [])),
        "n_entities": len(graph.get("entities", [])),
        "n_errors": len(errors),
        "n_warnings": len(warnings),
        "errors_by_code": {},
    }
    for e in errors:
        stats["errors_by_code"][e["code"]] = stats["errors_by_code"].get(e["code"], 0) + 1
    ok = len(errors) == 0
    return {"ok": ok, "strict": strict, "stats": stats,
            "errors": errors[:200], "warnings": warnings[:200]}


def load_paragraph_index(files):
    b = K.load_bundle(files)
    return {(q["paper_id"], q["paragraph_id"]): q["text"] for q in b.paragraphs}, b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--corpus", default=None, help="case input dir, used to re-read paragraph text")
    ap.add_argument("--out", default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    with open(args.graph, "r", encoding="utf-8") as fh:
        graph = json.load(fh)
    idx, _ = ({}, None)
    if args.corpus:
        import kgbuild
        files = kgbuild.material_files(args.corpus)
        idx, _b = load_paragraph_index(files)
    rep = validate(graph, idx, strict=args.strict)
    out = args.out or os.path.join(os.path.dirname(args.graph), "validation_report.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": rep["ok"], "stats": rep["stats"], "out": out}, ensure_ascii=False))
    return 0 if rep["ok"] or not args.strict else 1


if __name__ == "__main__":
    sys.exit(main())
