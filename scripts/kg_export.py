#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kg_export.py - readable artefacts a reviewer can open without the skill.

Outputs
    nodes.csv          one row per entity (id, type, canonical, papers, scope) [-–csv only]
    edges.csv          one row per relation with its first evidence pointer  [--csv only]
    evidence.json      every evidence record (edge or mention) in one array
    graph.md           Mermaid diagram + tables, readable in any browser
    evidence_report.md human index: every edge, its quote, its paragraph id

Usage:
    python3 kg_export.py --graph out/graph.json --out out
"""

import argparse
import csv
import json
import os
import sys

TYPE_STYLE = {
    "Paper": "((%s))", "Method": "[[%s]]", "Material": "([%s])", "Metric": "{{%s}}",
    "Task": ">%s]", "Dataset": "[(%s)]", "Conclusion": "(%s)", "Researcher": "{%s}",
    "ExternalWork": "[/%s/]",
}


def _label(s, n=32):
    s = (s or "").replace('"', "'").replace("\n", " ")
    return s if len(s) <= n else s[:n - 1] + "…"


def node_link(graph):
    ents = {e["id"]: e for e in graph["entities"]}
    nodes = []
    for e in graph["entities"]:
        nodes.append({
            "id": e["id"], "type": e["type"], "label": e["canonical"],
            "papers": e.get("papers", []), "merge_scope": e.get("merge_scope"),
            "instance_identity": e.get("instance_identity"),
            "n_mentions": e.get("n_mentions", 0),
            "first_seen": e.get("first_seen"),
        })
    edges = []
    for r in graph["relations"]:
        edges.append({
            "id": r["edge_id"], "source": r["subject"], "target": r["object"],
            "type": r["predicate"], "evidence_type": r["evidence_type"],
            "asserted_by_this_paper": r.get("asserted_by_this_paper"),
            "value": r.get("value"), "unit": r.get("unit"), "margin": r.get("margin"),
            "conditions": [c["text"] for c in r.get("conditions") or []],
            "confidence": r.get("confidence"),
            "undetermined": r.get("undetermined"),
            "evidence": r.get("evidence"),
        })
    return {
        "schema_version": graph.get("schema_version"),
        "built_at": graph.get("built_at"),
        "papers": graph.get("papers"),
        "nodes": nodes, "edges": edges,
        "observations": graph.get("observations", []),
        "alias": graph.get("alias"), "conflicts": graph.get("conflicts"),
        "divergences": graph.get("divergences"),
        "stats": graph.get("stats"),
    }


def write_csv(graph, out_dir):
    with open(os.path.join(out_dir, "nodes.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "type", "canonical", "papers", "merge_scope", "instance_identity",
                    "n_mentions", "first_paper", "first_paragraph", "first_quote"])
        for e in graph["entities"]:
            fs = e.get("first_seen") or {}
            w.writerow([e["id"], e["type"], e["canonical"], "|".join(e.get("papers", [])),
                        e.get("merge_scope"), e.get("instance_identity"), e.get("n_mentions"),
                        fs.get("paper_id"), fs.get("paragraph_id"),
                        (fs.get("quote") or "")[:300]])
    with open(os.path.join(out_dir, "edges.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["edge_id", "predicate", "subject", "object", "evidence_type",
                    "asserted_by_this_paper", "value", "unit", "conditions", "confidence",
                    "paper_id", "paragraph_id", "quote"])
        for r in graph["relations"]:
            ev = (r.get("evidence") or [{}])[0]
            w.writerow([r["edge_id"], r["predicate"], r["subject"], r["object"],
                        r["evidence_type"], r.get("asserted_by_this_paper"),
                        r.get("value"), r.get("unit"),
                        "; ".join(c["text"] for c in r.get("conditions") or []),
                        r.get("confidence"), ev.get("paper_id"), ev.get("paragraph_id"),
                        (ev.get("quote") or "")[:300]])


def write_evidence(graph, out_dir):
    """Every evidence record in one JSON document, relations first then mentions.

    It used to be one JSON object per line (evidence.jsonl). The platform's
    bundle intake whitelists extensions and .jsonl is not on the list, so the
    file failed the format precheck before the skill was ever executed. The
    records are unchanged; only the container is an array.
    """
    records = []
    for r in graph["relations"]:
        for ev in r.get("evidence") or []:
            records.append({
                "kind": "relation", "edge_id": r["edge_id"], "predicate": r["predicate"],
                "subject": r["subject"], "object": r["object"],
                "evidence_type": r["evidence_type"],
                "paper_id": ev["paper_id"], "paragraph_id": ev["paragraph_id"],
                "quote": ev["quote"], "position_kind": "jats_paragraph_id",
            })
    for m in graph.get("mentions", []):
        records.append({
            "kind": "mention", "mention_id": m["mention_id"], "entity_id": m["entity_id"],
            "type": m["type"], "surface": m["surface"], "span": m["span"],
            "paper_id": m["paper_id"], "paragraph_id": m["paragraph_id"],
            "quote": m["quote"], "position_kind": m.get("position_kind"),
        })
    payload = {"schema_version": "1.0", "n_records": len(records),
               "note": "one record per relation-evidence and per entity mention; "
                       "position is a JATS paragraph id, never a PDF page",
               "records": records}
    with open(os.path.join(out_dir, "evidence.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    return len(records)


def write_mermaid(graph, out_dir, max_nodes=40, max_edges=80):
    ents = {e["id"]: e for e in graph["entities"]}
    scored = sorted(graph["entities"], key=lambda e: -e.get("n_mentions", 0))
    keep = set(e["id"] for e in scored[:max_nodes])
    lines = ["# 文献知识图谱（可读版）", "",
             "> 节点与边均可回到 `paper_id` + `paragraph_id` + 原文短引；"
             "位置是 JATS 段落 ID，**不是 PDF 页码**。", "",
             "```mermaid", "graph LR"]
    for e in scored[:max_nodes]:
        style = TYPE_STYLE.get(e["type"], "[%s]")
        lines.append('  %s%s' % (e["id"].replace(":", "_").replace("-", "_").replace("@", "_"),
                                 " " + (style % _label(e["canonical"]))))
    drawn = 0
    for r in graph["relations"]:
        if drawn >= max_edges:
            break
        if r["subject"] not in keep or r["object"] not in keep:
            continue
        a = r["subject"].replace(":", "_").replace("-", "_").replace("@", "_")
        b = r["object"].replace(":", "_").replace("-", "_").replace("@", "_")
        lab = r["predicate"]
        if r.get("value"):
            lab += " %s%s" % (r["value"], r.get("unit") or "")
        if r.get("undetermined"):
            lab += "?"
        lines.append('  %s -->|%s| %s' % (a, lab, b))
        drawn += 1
    lines.append("```")
    lines.append("")
    lines.append("## 实体（按提及次数）")
    lines.append("")
    lines.append("| 实体 | 类型 | 论文 | 合并范围 | 提及 | 首个段落 |")
    lines.append("|---|---|---|---|---|---|")
    for e in scored[:max_nodes]:
        fs = e.get("first_seen") or {}
        lines.append("| %s | %s | %s | %s | %d | %s · %s |" % (
            _label(e["canonical"], 48), e["type"], ", ".join(e.get("papers", [])),
            e.get("merge_scope"), e.get("n_mentions", 0), fs.get("paper_id"),
            fs.get("paragraph_id")))
    lines.append("")
    lines.append("## 别名与非合并处置")
    lines.append("")
    a = graph.get("alias", {})
    lines.append("| 处置 | 对象 | 论文 | 理由 |")
    lines.append("|---|---|---|---|")
    for m in a.get("merges", [])[:20]:
        lines.append("| 合并 | %s | %s | %s |" % (_label(" / ".join(m["surfaces"]), 60),
                                                ", ".join(m.get("papers", [])),
                                                m.get("merge_scope")))
    for n in a.get("non_merges", [])[:20]:
        lines.append("| 保持分离 | %s | %s | %s |" % (_label(n["surface"], 40),
                                                   ", ".join(n.get("papers", [])),
                                                   "实例级对象，同名不等于同一样品"))
    for c in a.get("candidates", [])[:20]:
        lines.append("| 待定候选 | %s | — | 字符串相似但无原文定义支撑 |" % _label(" / ".join(c["surfaces"]), 60))
    with open(os.path.join(out_dir, "graph.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def write_evidence_report(graph, out_dir):
    ents = {e["id"]: e for e in graph["entities"]}
    lines = ["# 证据索引", "",
             "每条边都指向一段原文。段落 ID 来自材料本身（JATS `p` 元素的 id），"
             "本包没有 PDF 页码，也不把自建序号当作原 PDF 页。", ""]
    for r in graph["relations"]:
        lines.append("### %s" % r["edge_id"])
        lines.append("")
        lines.append("- `%s` --**%s**--> `%s`" % (
            ents.get(r["subject"], {}).get("canonical", r["subject"]), r["predicate"],
            ents.get(r["object"], {}).get("canonical", r["object"])))
        lines.append("- 证据类型：`%s`%s" % (r["evidence_type"],
                     "" if r.get("asserted_by_this_paper") else
                     "（转述/推测，不作为本文直接结论）"))
        if r.get("value"):
            lines.append("- 数值：%s %s" % (r["value"], r.get("unit") or ""))
        if r.get("conditions"):
            lines.append("- 条件：%s" % "; ".join(c["text"] for c in r["conditions"]))
        if r.get("note"):
            lines.append("- 说明：%s" % r["note"])
        lines.append("")
        for ev in (r.get("evidence") or [])[:3]:
            lines.append("> `%s` · `%s`  \n> 「%s」" % (ev["paper_id"], ev["paragraph_id"],
                                                    ev["quote"][:400]))
            lines.append("")
    with open(os.path.join(out_dir, "evidence_report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def export(graph_path, out_dir, include_csv=False):
    with open(graph_path, "r", encoding="utf-8") as fh:
        graph = json.load(fh)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "graph.json"), "w", encoding="utf-8") as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "graph_nodelink.json"), "w", encoding="utf-8") as fh:
        json.dump(node_link(graph), fh, ensure_ascii=False, indent=1)
    if include_csv:
        write_csv(graph, out_dir)
    else:
        # a previous run may have left tables behind; the default artefact set
        # is JSON/Markdown only
        for stale in ("nodes.csv", "edges.csv"):
            p = os.path.join(out_dir, stale)
            if os.path.exists(p):
                os.remove(p)
    n_ev = write_evidence(graph, out_dir)
    write_mermaid(graph, out_dir)
    write_evidence_report(graph, out_dir)
    out = {"graph.json": graph_path,
           "evidence.json": n_ev, "graph.md": os.path.join(out_dir, "graph.md")}
    if include_csv:
        out["nodes.csv"] = os.path.join(out_dir, "nodes.csv")
        out["edges.csv"] = os.path.join(out_dir, "edges.csv")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out", default=".")
    ap.add_argument("--plain", action="store_true", help="skip the graph.json copy (same dir)")
    args = ap.parse_args()
    res = export(args.graph, args.out)
    print(json.dumps({k: (v if not isinstance(v, str) else os.path.basename(v))
                      for k, v in res.items()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
