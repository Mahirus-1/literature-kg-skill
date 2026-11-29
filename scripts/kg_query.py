#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kg_query.py - run real queries against the graph and return answer + subgraph + evidence.

The point of a query engine here is not to look clever. It is to prove three things:
  * an answer can be traced to specific paragraphs and quoted spans;
  * an unanswerable question returns "no evidence" instead of a plausible guess;
  * numbers from different papers/conditions are reported side by side, never fused.

Usage:
    python3 kg_query.py --graph out/graph.json --preset all --out out/queries
    python3 kg_query.py --graph out/graph.json --q "type:Metric entity:AUC"
"""

import argparse
import json
import os
import re
import sys

PRESETS = {
    "inventory": "每篇论文分别抽到了哪些实体与关系，证据覆盖到什么程度",
    "metric_values": "同一指标在不同论文/条件下报告了哪些数值，哪些不可合并",
    "alias_audit": "跨篇同名对象的合并依据，哪些必须保持分离",
    "contradictions": "是否存在有证据的对立结论，哪些只是并存而非矛盾",
}


def _tokens(s):
    return [t for t in re.split(r"[\s,;/]+", s.lower()) if t]


def load(graph_path):
    with open(graph_path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _ent_index(g):
    return {e["id"]: e for e in g["entities"]}


def match_entities(g, text=None, etype=None, paper=None):
    """Deterministic matcher: exact surface > substring > token overlap."""
    out = []
    toks = _tokens(text or "")
    for e in g["entities"]:
        if etype and e["type"] != etype:
            continue
        if paper and paper not in e.get("papers", []):
            continue
        best = 0.0
        if text:
            for s in [e["canonical"]] + e.get("surface_forms", []):
                ns = s.lower()
                if ns == text.lower():
                    best = max(best, 1.0)
                elif text.lower() in ns or ns in text.lower():
                    best = max(best, 0.85)
                else:
                    st = set(_tokens(ns))
                    if st and toks:
                        best = max(best, 0.6 * len(st & set(toks)) / float(len(st | set(toks))))
        else:
            best = 1.0
        if best >= 0.3:
            out.append((best, e))
    out.sort(key=lambda x: (-x[0], x[1]["id"]))
    return out


def subgraph(g, seed_ids, hops=1):
    ids = set(seed_ids)
    edges = []
    for _ in range(max(1, hops)):
        new = set()
        for r in g["relations"]:
            if r["subject"] in ids or r["object"] in ids:
                edges.append(r)
                new.add(r["subject"])
                new.add(r["object"])
        ids |= new
    uniq = {}
    for r in edges:
        uniq[r["edge_id"]] = r
    return {"nodes": sorted(ids), "edges": list(uniq.values())}


def _evidence_of(g, edges, mentions=None):
    ents = _ent_index(g)
    out = []
    for r in edges:
        for ev in r.get("evidence") or []:
            out.append({
                "edge_id": r["edge_id"], "predicate": r["predicate"],
                "subject": ents.get(r["subject"], {}).get("canonical", r["subject"]),
                "object": ents.get(r["object"], {}).get("canonical", r["object"]),
                "paper_id": ev["paper_id"], "paragraph_id": ev["paragraph_id"],
                "quote": ev["quote"],
            })
    if mentions:
        for m in mentions:
            out.append({"edge_id": None, "predicate": "mention", "subject": m["surface"],
                        "object": None, "paper_id": m["paper_id"],
                        "paragraph_id": m["paragraph_id"], "quote": m["quote"]})
    seen, ded = set(), []
    for x in out:
        k = (x["paper_id"], x["paragraph_id"], x["quote"][:120], x["subject"], x["predicate"])
        if k in seen:
            continue
        seen.add(k)
        ded.append(x)
    return ded[:40]


def _node_summary(g, ids):
    ents = _ent_index(g)
    rows = []
    for i in ids:
        e = ents.get(i)
        if not e:
            continue
        rows.append({"id": i, "type": e["type"], "canonical": e["canonical"],
                     "papers": e.get("papers"), "merge_scope": e.get("merge_scope"),
                     "n_mentions": e.get("n_mentions")})
    rows.sort(key=lambda r: (r["type"], r["canonical"].lower()))
    return rows


# ---------------------------------------------------------------- presets

def q_inventory(g):
    papers = g["papers"]
    per = {}
    for pid, p in papers.items():
        ents = [e for e in g["entities"] if pid in e.get("papers", []) and e["type"] != "Paper"]
        rels = [r for r in g["relations"]
                if any(ev["paper_id"] == pid for ev in (r.get("evidence") or []))]
        with_ev = sum(1 for e in ents if e.get("first_seen", {}).get("quote"))
        per[pid] = {
            "doi": p.get("doi"), "title": p.get("title"), "n_paragraphs": p.get("n_paragraphs"),
            "n_entities": len(ents),
            "by_type": {t: sum(1 for e in ents if e["type"] == t)
                        for t in sorted(set(e["type"] for e in ents))},
            "n_relations": len(rels),
            "entities_with_quote": with_ev,
            "coverage": round(with_ev / float(len(ents)), 3) if ents else 0.0,
        }
    lines = []
    for pid, v in sorted(per.items()):
        lines.append("%s (%s): %d 段, %d 实体 (%s), %d 条关系, 证据覆盖 %.0f%%" % (
            pid, v.get("doi") or "no-doi", v["n_paragraphs"], v["n_entities"],
            ", ".join("%s=%d" % (k, n) for k, n in v["by_type"].items()) or "无",
            v["n_relations"], 100 * v["coverage"]))
    seeds = [e["id"] for e in g["entities"] if e["type"] == "Paper"]
    return {
        "status": "answered",
        "answer": "按篇统计：" + "；".join(lines),
        "detail": per,
        "subgraph": subgraph(g, seeds, hops=1),
    }


def q_metric_values(g):
    ents = _ent_index(g)
    by = {}
    for ob in g.get("observations", []):
        by.setdefault(ob["metric_entity"], []).append(ob)
    rows, unanswerable = [], []
    for me, obs in sorted(by.items()):
        papers = sorted(set(o["paper_id"] for o in obs))
        rows.append({
            "metric": ents.get(me, {}).get("canonical", me),
            "metric_entity": me,
            "papers": papers,
            "n_values": len(obs),
            "values": [{"paper": o["paper_id"], "paragraph_id": o["paragraph_id"],
                        "value": o["value"], "unit": o["unit"],
                        "conditions": [c["text"] for c in o["conditions"]],
                        "quote": o["quote"][:200]} for o in obs],
            "comparable_across_papers": False,
            "reason_if_not": ("不同论文/条件报告的数值不可直接合并为一个结论；"
                              "仅当指标定义、样本与条件都被证明一致时才可比较") if len(papers) > 1 else None,
        })
    div = g.get("divergences", [])
    if not rows:
        unanswerable.append({"question": "各指标报告了哪些数值",
                             "reason": "图谱中没有带数值的指标观测（observations 为空）"})
    seeds = [r["metric_entity"] for r in rows]
    return {
        "status": "answered" if rows else "no_evidence",
        "answer": ("共 %d 个指标有数值观测；其中 %d 个指标在跨篇出现数值差异，已保留为并行记录，未做平均或合并。"
                   % (len(rows), len(div))) if rows else "没有可回答的数值观测。",
        "detail": {"metrics": rows, "divergences": div},
        "unanswerable": unanswerable,
        "subgraph": subgraph(g, seeds, hops=1),
    }


def q_alias_audit(g):
    a = g.get("alias", {})
    ents = _ent_index(g)
    merges = []
    for m in a.get("merges", []):
        merges.append({
            "entity_id": m["entity_id"], "type": m["type"], "canonical": m["canonical"],
            "surfaces": m["surfaces"], "papers": m["papers"], "kind": m["kind"],
            "merge_scope": m["merge_scope"], "instance_identity": m["instance_identity"],
            "reason": m["reason"],
            "evidence": [{"paper_id": e["papers"][0] if e.get("papers") else None,
                          "paragraph_id": e.get("first_seen", {}).get("paragraph_id"),
                          "quote": e.get("first_seen", {}).get("quote")}
                         for e in [ents.get(m["entity_id"], {})]],
        })
    non = a.get("non_merges", [])
    cand = a.get("candidates", [])
    answer = ("合并 %d 组别名（其中跨篇 %d 组，均标注 merge_scope=definition_only）；"
              "明确拒绝合并 %d 组同名对象；%d 组仅列为待定候选，未合并。"
              % (len(merges), sum(1 for m in merges if len(m["papers"]) > 1),
                 len(non), len(cand)))
    return {
        "status": "answered",
        "answer": answer,
        "detail": {"merges": merges, "non_merges": non, "candidates": cand},
        "subgraph": subgraph(g, [m["entity_id"] for m in merges] + [i for n in non
                                                                 for i in n.get("entity_ids", [])],
                             hops=0),
    }


def q_contradictions(g):
    ents = _ent_index(g)
    contra = [r for r in g["relations"] if r["predicate"] == "contradicts"]
    rows = []
    for r in contra:
        rows.append({
            "edge_id": r["edge_id"],
            "subject": ents.get(r["subject"], {}).get("canonical"),
            "object": ents.get(r["object"], {}).get("canonical"),
            "polarity": r.get("polarity"),
            "papers": sorted(set(ev["paper_id"] for ev in r.get("evidence") or [])),
            "evidence": r.get("evidence"),
            "resolution": "unresolved",
        })
    coex = g.get("conflicts", [])
    if rows:
        answer = "发现 %d 条有原文证据的对立结论，均保留为未解决冲突，没有强行合并。" % len(rows)
        status = "answered"
    else:
        answer = ("在已抽取的关系中没有出现带证据的 contradicts 边。"
                  "这表示“本图谱未发现”，不等于“两篇论文结论一致”——"
                  "对立结论可能以条件差异、样本差异或未抽取的段落形式存在。")
        status = "no_evidence"
    return {
        "status": status,
        "answer": answer,
        "detail": {"contradictions": rows,
                   "same_name_different_instance": [c for c in coex
                                                    if c["kind"] == "same_name_different_instance"]},
        "unanswerable": [{"question": "两篇论文是否在某一结论上相互矛盾",
                          "reason": "需要人工确认；图谱只报告有显式对比线索且能定位到原文的段落"}]
        if not rows else [],
        "subgraph": subgraph(g, [r["subject"] for r in contra] + [r["object"] for r in contra],
                             hops=1),
    }


PRESET_FN = {
    "inventory": q_inventory,
    "metric_values": q_metric_values,
    "alias_audit": q_alias_audit,
    "contradictions": q_contradictions,
}


def q_free(g, text):
    pairs = re.findall(r"(\w+):(\S+)", text)
    filters = dict(pairs)
    rest = re.sub(r"\w+:\S+", " ", text).strip()
    matches = match_entities(g, text=rest or None, etype=filters.get("type"),
                             paper=filters.get("paper"))
    if filters.get("predicate"):
        keep = set()
        for r in g["relations"]:
            if r["predicate"] == filters["predicate"]:
                keep.add(r["subject"])
                keep.add(r["object"])
        matches = [(s, e) for s, e in matches if e["id"] in keep]
    if not matches:
        near = []
        for e in g["entities"]:
            for s in [e["canonical"]] + e.get("surface_forms", []):
                if rest and rest.lower() in s.lower():
                    near.append(e["canonical"])
        return {
            "status": "no_evidence",
            "answer": "图谱中没有与 %r 匹配的实体。" % text,
            "near_misses": sorted(set(near))[:5],
            "suggestion": "改用 type:/paper:/predicate: 过滤，或先运行 --preset inventory 查看已抽取对象",
            "subgraph": {"nodes": [], "edges": []},
        }
    nodes = [e["id"] for _, e in matches[:12]]
    sg = subgraph(g, nodes, hops=1)
    return {
        "status": "answered",
        "answer": "匹配到 %d 个实体；返回 %d 个节点、%d 条关系的子图。" % (
            len(matches), len(sg["nodes"]), len(sg["edges"])),
        "matched": [{"id": e["id"], "type": e["type"], "canonical": e["canonical"],
                     "score": round(s, 2)} for s, e in matches[:12]],
        "nodes": _node_summary(g, sg["nodes"]),
        "edges": [{"subject": r["subject"], "predicate": r["predicate"], "object": r["object"],
                   "evidence_type": r["evidence_type"], "value": r.get("value"),
                   "confidence": r["confidence"]} for r in sg["edges"]],
        "evidence": _evidence_of(g, sg["edges"]),
        "subgraph": sg,
    }


def run(graph_path, preset=None, query=None, out_dir=None):
    g = load(graph_path)
    results = []
    if preset in ("all", None) and query is None:
        for name in ("inventory", "metric_values", "alias_audit", "contradictions"):
            r = PRESET_FN[name](g)
            r.update({"query_id": "Q-%s" % name, "preset": name, "query": PRESETS[name],
                      "executed_against": os.path.basename(graph_path)})
            r.setdefault("evidence", _evidence_of(g, r["subgraph"]["edges"]))
            r.setdefault("nodes", _node_summary(g, r["subgraph"]["nodes"]))
            results.append(r)
    elif query:
        r = q_free(g, query)
        r.update({"query_id": "Q-free-1", "preset": None, "query": query,
                  "executed_against": os.path.basename(graph_path)})
        r.setdefault("evidence", _evidence_of(g, r["subgraph"]["edges"]))
        results.append(r)
    else:
        r = PRESET_FN[preset](g)
        r.update({"query_id": "Q-%s" % preset, "preset": preset, "query": PRESETS[preset],
                  "executed_against": os.path.basename(graph_path)})
        r.setdefault("evidence", _evidence_of(g, r["subgraph"]["edges"]))
        results.append(r)

    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        for r in results:
            p = os.path.join(out_dir, r["query_id"] + ".json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(r, fh, ensure_ascii=False, indent=1)
        with open(os.path.join(out_dir, "queries.md"), "w", encoding="utf-8") as fh:
            fh.write("# 实际执行的查询\n\n")
            for r in results:
                fh.write("## %s  %s\n\n" % (r["query_id"], r.get("query") or ""))
                fh.write("- 状态：`%s`\n" % r["status"])
                fh.write("- 回答：%s\n" % r["answer"])
                if r.get("detail", {}).get("metrics"):
                    fh.write("\n| 指标 | 论文 | 数值 | 条件 | 段落 |\n|---|---|---|---|---|\n")
                    for m in r["detail"]["metrics"]:
                        for v in m["values"]:
                            fh.write("| %s | %s | %s %s | %s | %s |\n" % (
                                m["metric"], v["paper"], v["value"], v["unit"] or "",
                                "; ".join(v["conditions"]) or "未报告", v["paragraph_id"]))
                ev = r.get("evidence") or []
                if ev:
                    fh.write("\n证据（前 5 条）：\n\n")
                    for x in ev[:5]:
                        fh.write("> %s · %s · 「%s」\n\n" % (x["paper_id"], x["paragraph_id"],
                                                           x["quote"][:220]))
                fh.write("\n")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--preset", default="all",
                    choices=["all", "inventory", "metric_values", "alias_audit", "contradictions"])
    ap.add_argument("--q", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    res = run(args.graph, preset=None if args.q else args.preset, query=args.q, out_dir=args.out)
    print(json.dumps([{"query_id": r["query_id"], "status": r["status"],
                       "n_evidence": len(r.get("evidence") or [])} for r in res], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
