#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A deliberately plain baseline: what a reader does without the skill.

This is the "condition A" half of reference/ab-protocol.md. It is not a straw
man built to lose - it does the four things a competent reader does when asked
to turn a corpus into a graph by hand:

  1. underline the capitalised noun phrases as entities,
  2. join whatever appears together in a sentence,
  3. call the same spelling the same thing,
  4. answer the questions from what it just underlined.

What it does not do is the part the skill exists for: keep a verbatim quote per
node and edge, refuse a relation the sentence does not state, keep two same-name
physical samples apart, or say "the corpus does not report this". Those four
gaps are measurable, and reference/ab-result.md reports them.

Run it against the same input the skill gets:

    python3 tests/naive_baseline.py --input examples/minicorpus --out _baseline
    python3 tests/smoke_test.py --compare _baseline examples/minicorpus/demo-run
"""
import argparse
import json
import os
import re
import sys

CAP = re.compile(r"\b([A-Z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,3})\b")
STOP = {"The", "This", "These", "Here", "We", "Our", "However", "Across", "All",
        "Both", "Every", "Each", "A", "An", "In", "On", "At", "By", "For", "With"}


def paragraphs(root):
    out = []
    for name in ("primary-material.json", "secondary-material.json"):
        p = os.path.join(root, name)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        pid = d.get("paper_id") or name
        for q in d.get("paragraphs") or []:
            out.append((pid, q.get("paragraph_id"), q.get("text") or ""))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    paras = paragraphs(args.input)
    if not paras:
        raise SystemExit("no material found under %s" % args.input)

    # 1. entities: capitalised phrases, keyed by lowercase spelling only
    ents = {}
    mentions = []
    for pid, para, text in paras:
        for m in CAP.finditer(text):
            surface = m.group(1).strip(" .,;:")
            if not surface or surface.split()[0] in STOP:
                continue
            key = surface.lower()
            ents.setdefault(key, {"id": key, "canonical": surface, "type": "Entity",
                                  "papers": [], "n_mentions": 0})
            if pid not in ents[key]["papers"]:
                ents[key]["papers"].append(pid)
            ents[key]["n_mentions"] += 1
            mentions.append((pid, para, key, m.start()))

    # 2. relations: anything in the same sentence is related
    edges = {}
    for pid, para, text in paras:
        for sent in re.split(r"(?<=[.!?])\s+", text):
            here = []
            for m in CAP.finditer(sent):
                surface = m.group(1).strip(" .,;:")
                if not surface or surface.split()[0] in STOP:
                    continue
                here.append(surface.lower())
            here = list(dict.fromkeys(here))
            for i in range(len(here)):
                for j in range(i + 1, len(here)):
                    k = (here[i], here[j])
                    edges.setdefault(k, {"subject": here[i], "predicate": "related_to",
                                         "object": here[j], "papers": []})
                    if pid not in edges[k]["papers"]:
                        edges[k]["papers"].append(pid)

    relations = [{"subject": k[0], "predicate": v["predicate"], "object": k[1],
                  "evidence": [], "evidence_type": "direct", "papers": v["papers"]}
                 for k, v in edges.items()]

    # 4. answers: list the nodes the question mentions, no evidence trail
    queries = []
    for q in ("Which entities appear in both papers?",
              "What conductivity values are reported?",
              "Which methods are used?",
              "Are there contradictions?"):
        hit = [e["canonical"] for e in ents.values() if len(e["papers"]) > 1][:5]
        queries.append({"query_id": "Q-" + q[:12], "query": q, "status": "answered",
                        "answer": ", ".join(hit) if hit else "see graph",
                        "subgraph": {"nodes": hit, "edges": []}, "evidence": []})

    result = {
        "case_id": os.path.basename(os.path.abspath(args.input)),
        "status": "success",
        "entities": list(ents.values()),
        "relations": relations,
        "queries": queries,
        "alias_resolution": {"merges": [], "non_merges": []},
        "uncertainty": {"not_reported": [], "undetermined": [], "conflicts": []},
        "validation": {"stats": {"n_errors": None}},
        "baseline": {"kind": "naive_capitalised_cooccurrence",
                     "note": "no verbatim quote, no relation check, no instance split"},
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"entities": len(ents), "relations": len(relations),
                      "merged_across_papers": sum(1 for e in ents.values()
                                                  if len(e["papers"]) > 1)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
