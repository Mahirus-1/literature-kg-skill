#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_case.py - the single command an agent runs for one fixed case.

    python3 run_case.py --input /input --out /app/output

It performs, in order and without asking a model anything:

   1. discover and load every material file (JSON / JSONL / JATS XML / Markdown / PDF-text)
   2. build the graph from the first paper alone, and validate it
   3. add the remaining papers incrementally, and validate again
   4. run four real queries and store each result with its evidence
   5. export readable artefacts (json tables, mermaid, evidence report)
   6. write result.json against every field the case declares, plus honest uncertainty

Everything it could not do is written down instead of being guessed.
"""

import argparse
import json
import os
import sys
import traceback
from datetime import datetime, timezone

# The sibling modules are imported by bare name, which only works when this
# file's directory is on sys.path. It is when the script is run by path, and it
# is not when it is run through a wrapper, a symlink or `python -m`; putting it
# here removes that whole class of "it worked on my machine" failure.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import kgcore as K
import kgbuild as B
import kg_export
import kg_query
import kg_update
import kg_validate

VERSION = "1.0.0"

CONTRACT_MAP = {
    "case_id": "case_id",
    "status": "status",
    "graph": "graph",
    "entities": "entities",
    "relations": "relations",
    "observations": "observations",
    "queries": "queries",
    "evidence": "evidence_index",
    "evidence_index": "evidence_index",
    "alias": "alias_resolution",
    "alias_resolution": "alias_resolution",
    "incremental_update": "incremental_update",
    "uncertainty": "uncertainty",
    "change_records": "change_records",
    "changelog": "change_records",
    "self_check": "self_check",
    "sources": "sources",
    "summary": "summary",
    "report": "summary",
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _show_path(p):
    """Path as it should appear in a shipped result.

    A bundle must not record the machine it was built on, so a path inside the
    working directory is printed relative to it; anything outside stays absolute.
    """
    try:
        rel = os.path.relpath(p, os.getcwd())
    except ValueError:                      # different drive on Windows
        return os.path.abspath(p).replace("\\", "/")
    if rel.startswith(".."):
        return os.path.abspath(p).replace("\\", "/")
    return rel.replace("\\", "/")


def _read_case(root):
    for name in ("case.json", "task.json", "meta.json"):
        p = os.path.join(root, name)
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    return json.load(fh), p
            except Exception:
                pass
    return {}, None


def _read_task(root):
    for name in ("task.md", "TASK.md", "task.txt"):
        p = os.path.join(root, name)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()[:4000], p
    return "", None


def _case_id(case, root):
    for k in ("case_id", "id", "caseId", "name"):
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return os.path.basename(os.path.abspath(root)) or "case"


def build_uncertainty(graph, bundle, validation):
    ents = graph["entities"]
    types_present = {e["type"] for e in ents}
    not_reported = []
    for t in ("Researcher", "Material", "Method", "Task", "Metric", "Dataset", "Conclusion"):
        if t not in types_present:
            not_reported.append({"item": "entity_type:%s" % t,
                                 "reason": "no surface form of this type was found in the supplied "
                                           "paragraphs; the corpus may not contain it, or the "
                                           "extractor did not recognise it"})
    metrics_without_value = sorted(set(
        m["surface"] for m in graph["mentions"] if m["type"] == "Metric"
        and not m.get("value")))
    if metrics_without_value:
        not_reported.append({"item": "metric_values",
                             "reason": "these metrics are mentioned without a reported numeric value "
                                       "in the same sentence",
                             "metrics": metrics_without_value[:10]})
    empty_paras = []
    seen = set((m["paper_id"], m["paragraph_id"]) for m in graph["mentions"])
    for q in bundle.paragraphs:
        if (q["paper_id"], q["paragraph_id"]) not in seen:
            empty_paras.append({"paper_id": q["paper_id"], "paragraph_id": q["paragraph_id"],
                                "chars": len(q["text"])})
    if empty_paras:
        not_reported.append({"item": "paragraphs_without_entity",
                             "reason": "no entity matched the patterns in these paragraphs; they are "
                                       "kept in the corpus but contribute no node",
                             "paragraphs": empty_paras[:20],
                             "count": len(empty_paras)})
    limitations = [
        "位置只到 JATS 段落 ID；本包没有 PDF 页码，输出中也不存在任何 PDF 页码声明。",
        "行内公式与上下标在材料中是线性化文本，未还原为排版形式；引用原 secondary-publisher.xml 可核对。",
        "不解析图像像素、补充附件、底层临床或实验数据；这些内容未参与抽取得分。",
        "关系抽取基于显式语言线索（动词、比较词、对比词、引用标记），不基于共现，"
        "因此会漏掉依赖上下文指代的关系；这些以 undetermined 记录保留。",
        "抽取规则与词表是确定性的，未调用任何模型；代价是召回率取决于材料中的表述方式。",
    ]
    return {
        "not_reported": not_reported,
        "undetermined": (graph.get("undetermined") or []) + (graph.get("alias", {}).get("candidates") or []),
        "conflicts": graph.get("conflicts") or [],
        "divergences": graph.get("divergences") or [],
        "limitations": limitations,
        "validation": validation.get("stats") if validation else None,
    }


def _alias_contract_fields(case, result):
    """Expose every declared output_contract field as a top-level key."""
    contract = None
    for k in ("output_contract", "outputContract", "expected_outputs", "required_fields"):
        if isinstance(case.get(k), (dict, list)):
            contract = case[k]
            break
    if contract is None:
        return
    fields = list(contract.keys()) if isinstance(contract, dict) else [str(x) for x in contract]
    for f in fields:
        name = f.strip()
        if not name or name in result:
            continue
        key = CONTRACT_MAP.get(name.lower().replace(" ", "_"))
        if key and key in result:
            result[name] = result[key]
        else:
            # A declared field the resolver does not know is still a declared
            # field: it has to be present, and null is the honest value. Leaving
            # the key out reads as "the run ignored the contract".
            result[name] = None


def contract_echo(case, result):
    contract = None
    for k in ("output_contract", "outputContract", "expected_outputs", "required_fields"):
        if isinstance(case.get(k), (dict, list)):
            contract = case[k]
            break
    if contract is None:
        return {"declared": False,
                "note": "case.json declares no output_contract; the standard field set was emitted"}
    fields = list(contract.keys()) if isinstance(contract, dict) else [str(x) for x in contract]
    filled, unresolved = {}, []
    for f in fields:
        key = CONTRACT_MAP.get(f.strip().lower().replace(" ", "_"))
        if key and key in result and result[key] not in (None, [], {}):
            filled[f] = {"filled_from": key,
                         "size": len(result[key]) if isinstance(result[key], (list, dict)) else 1}
        elif key:
            filled[f] = {"filled_from": key, "size": 0, "empty": True}
        else:
            filled[f] = None
            unresolved.append(f)
    return {"declared": True, "n_fields": len(fields), "filled": filled,
            "unresolved": unresolved,
            "note": ("fields not in the resolver map are emitted as null rather than invented"
                     if unresolved else "all declared fields resolved")}


def _empty_result(case, case_id, reason, detail, extra=None):
    """A complete result.json for a run that produced nothing.

    The contract asks for all declared fields *and* an honest status. A failure
    that emits only {status, reason} satisfies neither half: the declared keys
    are missing, and a reader cannot tell an empty entity list from a field the
    run never wrote. This skeleton carries every key the successful path
    carries, with empty arrays and a status that says why.
    """
    stats = {"n_papers": 0, "n_paragraphs": 0, "n_entities": 0, "n_relations": 0,
             "n_observations": 0, "n_undetermined": 0,
             "entities_by_type": {}, "relations_by_type": {}}
    result = {
        "case_id": case_id,
        "status": "failed",
        "status_reasons": [detail],
        "reason": reason,
        "detail": detail,
        "next_step": ("point --input at the directory that holds the case material; "
                      "nothing was invented to fill the gap"),
        "generated_at": _now(),
        "skill_version": VERSION,
        "runtime": {"model_requests": 0, "network": False, "deterministic": True,
                    "note": "no model was called; the failure is reproducible"},
        "inputs": {"papers": {}, "material_files": [], "case_file": None, "task_file": None},
        "graph": {"stats": stats, "files": [], "schema_version": None},
        "entities": [],
        "relations": [],
        "observations": [],
        "queries": [],
        "evidence_index": {"n_records": 0, "file": None,
                           "position_kind": "jats_paragraph_id", "sample": []},
        "alias_resolution": {"policy": {}, "merges": [], "non_merges": [], "candidates": []},
        "incremental_update": {"performed": False, "reason": detail},
        "uncertainty": {"not_reported": [{"item": "all", "reason": detail}],
                        "undetermined": [], "conflicts": [], "divergences": [],
                        "limitations": [], "validation": None},
        "change_records": [],
        "validation": {"ok": False, "errors": [{"code": reason, "detail": detail}],
                       "warnings": [], "stats": {"n_errors": 1, "n_warnings": 0}},
        "self_check": {"every_mention_has_span": True, "every_relation_has_evidence": True,
                       "no_pdf_page_claimed": True, "queries_executed": 0,
                       "queries_answered": 0, "duplicate_paragraphs_dropped": 0,
                       "aggregate_files_folded": 0},
        "task_excerpt": None,
        "log": [],
    }
    if extra:
        result.update(extra)
    _alias_contract_fields(case if isinstance(case, dict) else {}, result)
    result["contract_echo"] = contract_echo(case if isinstance(case, dict) else {}, result)
    result["summary"] = summarize(result)
    return result


def _write_failure(out, case, case_id, reason, detail, extra=None):
    result = _empty_result(case, case_id, reason, detail, extra=extra)
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "validation_report.json"), "w", encoding="utf-8") as fh:
        json.dump({"ok": False, "errors": [{"code": reason, "detail": detail}],
                   "warnings": [], "stats": {"n_errors": 1, "n_warnings": 0}},
                  fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "result.md"), "w", encoding="utf-8") as fh:
        fh.write(render_markdown(result))
    print(json.dumps({"status": "failed", "case_id": case_id, "reason": reason,
                      "out": _show_path(out)}, ensure_ascii=False))
    return 2


def _default_input():
    """First input root that actually exists, else the bundled demo corpus."""
    for cand in ("/input", "/workspace/input", "/app/input"):
        if os.path.isdir(cand):
            return cand
    here = os.path.dirname(os.path.abspath(__file__))
    bundled = os.path.join(os.path.dirname(here), "examples", "minicorpus")
    return bundled if os.path.isdir(bundled) else "/input"


def _default_out():
    """First writable output root; never fails on a missing /app mount."""
    for cand in ("/app/output", "/workspace/output", "/output"):
        try:
            os.makedirs(cand, exist_ok=True)
        except OSError:
            continue
        if os.access(cand, os.W_OK):
            return cand
    return os.path.join(os.getcwd(), "output")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=None,
                    help="case directory (default: /input, else the bundled demo corpus)")
    ap.add_argument("--out", default=None,
                    help="output directory (default: first writable of /app/output, /workspace/output, ./output)")
    ap.add_argument("--skip-incremental", action="store_true")
    ap.add_argument("--csv", action="store_true",
                    help="also write nodes.csv / edges.csv table views")
    args = ap.parse_args()
    if args.input is None:
        args.input = _default_input()
    if args.out is None:
        args.out = _default_out()

    out = args.out
    os.makedirs(out, exist_ok=True)
    log = []

    def step(name, **kw):
        rec = {"step": name, "at": _now()}
        rec.update(kw)
        log.append(rec)
        print(json.dumps({"step": name, **{k: v for k, v in kw.items() if k != "detail"}},
                         ensure_ascii=False))

    case, case_path = _read_case(args.input)
    task_text, task_path = _read_task(args.input)
    case_id = _case_id(case, args.input)

    files = B.material_files(args.input)
    if not files:
        return _write_failure(
            out, case, case_id, "NO_MATERIAL_FOUND",
            "no .json/.jsonl/.xml/.md/.txt/.pdf material found under %s" % args.input,
            extra={"searched": _show_path(args.input),
                   "inputs": {"papers": {}, "material_files": [],
                              "case_file": os.path.basename(case_path) if case_path else None,
                              "task_file": os.path.basename(task_path) if task_path else None}})

    bundle = K.load_bundle(files)
    step("load", files=[os.path.basename(f) for f in files],
         n_papers=len(bundle.papers), n_paragraphs=len(bundle.paragraphs),
         warnings=len(bundle.warnings), duplicates=len(bundle.duplicates))
    if not bundle.paragraphs:
        return _write_failure(
            out, case, case_id, "NO_PARAGRAPH_PARSED",
            "material files were found but none yielded a paragraph: %s"
            % ", ".join(sorted({os.path.basename(w.get("where") or "?") for w in bundle.warnings})),
            extra={"warnings": bundle.warnings,
                   "inputs": {"papers": {}, "material_files": [os.path.basename(f) for f in files],
                              "case_file": os.path.basename(case_path) if case_path else None,
                              "task_file": os.path.basename(task_path) if task_path else None}})

    para_index = {(q["paper_id"], q["paragraph_id"]): q["text"] for q in bundle.paragraphs}
    paper_ids = [p["source_id"] for p in bundle.papers]
    graph = None
    validation = None
    base_validation = None
    update_res = None

    if not args.skip_incremental and len(paper_ids) >= 2:
        first = paper_ids[0]
        base = B.build(bundle, only=[first])
        base_path = os.path.join(out, "graph_base.json")
        with open(base_path, "w", encoding="utf-8") as fh:
            json.dump(base, fh, ensure_ascii=False, indent=1)
        base_validation = kg_validate.validate(base, para_index)
        step("build_base", papers=[first], entities=base["stats"]["n_entities"],
             relations=base["stats"]["n_relations"], validation_ok=base_validation["ok"])

        added_files = []
        for pid in paper_ids[1:]:
            for fn in bundle.paper_by_id(pid).get("files", []):
                for f in files:
                    if os.path.basename(f) == fn and f not in added_files:
                        added_files.append(f)
        if added_files:
            update_res = kg_update.update(base_path, added_files, out, "graph.json")
            if update_res.get("status") == "ok":
                with open(os.path.join(out, "graph.json"), "r", encoding="utf-8") as fh:
                    graph = json.load(fh)
            step("incremental_update", added=[os.path.basename(f) for f in added_files],
                 id_stability=(update_res.get("log") or {}).get("id_stability"))
    if graph is None:
        graph = B.build(bundle)
        with open(os.path.join(out, "graph.json"), "w", encoding="utf-8") as fh:
            json.dump(graph, fh, ensure_ascii=False, indent=1)
        step("build", papers=paper_ids, entities=graph["stats"]["n_entities"])

    validation = kg_validate.validate(graph, para_index)
    step("validate", ok=validation["ok"], errors=validation["stats"]["n_errors"],
         warnings=validation["stats"]["n_warnings"])

    queries = kg_query.run(os.path.join(out, "graph.json"), preset="all",
                           out_dir=os.path.join(out, "queries"))
    step("query", executed=[q["query_id"] for q in queries],
         answered=sum(1 for q in queries if q["status"] == "answered"))

    exported = kg_export.export(os.path.join(out, "graph.json"), out,
                                include_csv=args.csv)
    step("export", files=sorted(os.path.basename(v) for v in exported.values()
                                if isinstance(v, str)))

    uncertainty = build_uncertainty(graph, bundle, validation)
    change_records = []
    if update_res and update_res.get("status") == "ok":
        lg = update_res["log"]
        change_records.append({"kind": "incremental_add", "papers": sorted(lg["paper_remap"].keys()),
                               "files": lg["added_files"],
                               "new_entities": len(lg["new_entities"]),
                               "merged_into_existing": len([m for m in lg["merged_into_existing"]
                                                            if m.get("into")]),
                               "kept_separate": len(lg.get("non_merges") or [])})
        change_records.append({"kind": "id_stability", **lg["id_stability"]})
        for c in lg.get("conflicts") or []:
            change_records.append({"kind": "conflict", "detail": c})
    for f in graph.get("folded_files") or []:
        change_records.append({"kind": "file_folded", "detail": f})
    if graph.get("duplicates"):
        change_records.append({"kind": "duplicate_paragraph_dropped",
                               "count": len(graph["duplicates"]),
                               "examples": graph["duplicates"][:5]})

    status = "success"
    reasons = []
    if not validation["ok"]:
        status = "partial"
        reasons.append("evidence validation reported %d error(s); see validation_report.json"
                       % validation["stats"]["n_errors"])
    answered = sum(1 for q in queries if q["status"] == "answered")
    if answered < 3:
        status = "partial"
        reasons.append("only %d of the required queries could be answered from this material" % answered)
    if len(bundle.papers) < 2:
        status = "partial"
        reasons.append("fewer than two papers were supplied, so cross-paper alignment is untested")

    result = {
        "case_id": case_id,
        "status": status,
        "status_reasons": reasons,
        "generated_at": _now(),
        "skill_version": VERSION,
        "runtime": {"model_requests": 0, "network": False,
                    "deterministic": True,
                    "note": "all extraction, validation and querying is rule-based and re-runnable"},
        "inputs": {
            "dir": _show_path(args.input),
            "case_file": os.path.basename(case_path) if case_path else None,
            "task_file": os.path.basename(task_path) if task_path else None,
            "material_files": [os.path.basename(f) for f in files],
            "papers": {p["source_id"]: {"doi": p.get("doi"), "title": p.get("title"),
                                        "authors": p.get("authors"), "license": p.get("license"),
                                        "files": p.get("files"),
                                        "n_paragraphs": p.get("n_paragraphs")}
                       for p in bundle.papers},
            "declared_root_doi": (case.get("root_doi") if isinstance(case, dict) else None),
            "root_doi_note": ("root DOI/title/authors are attached to the first paper only"
                              if isinstance(case, dict) and case.get("root_doi") else None),
        },
        "graph": {"stats": graph["stats"],
                  "files": (["graph.json", "graph_nodelink.json",
                             "evidence.json", "graph.md", "evidence_report.md"]
                            + (["nodes.csv", "edges.csv"] if args.csv else [])),
                  "schema_version": graph.get("schema_version")},
        "entities": graph["entities"],
        "relations": graph["relations"],
        "observations": graph["observations"],
        "queries": [_trim_query(q) for q in queries],
        "evidence_index": {
            "n_records": sum(len(r.get("evidence") or []) for r in graph["relations"]),
            "file": "evidence.json",
            "position_kind": "jats_paragraph_id",
            "sample": [{"edge_id": r["edge_id"], "paper_id": e["paper_id"],
                        "paragraph_id": e["paragraph_id"], "quote": e["quote"][:220]}
                       for r in graph["relations"] for e in (r.get("evidence") or [])[:1]][:8],
        },
        "alias_resolution": {
            "policy": {
                "paper_scoped_types": sorted(B.PAPER_SCOPED_TYPES),
                "cross_paper_merge_types": sorted(B.MERGE_CROSS_TYPES),
                "rule": ("instance-level objects are never merged by name across papers; method/"
                         "task/metric nodes may merge only as definition_only with "
                         "instance_identity=not_verified"),
            },
            "merges": graph["alias"]["merges"],
            "non_merges": graph["alias"]["non_merges"],
            "candidates": graph["alias"]["candidates"],
        },
        "incremental_update": update_res.get("log") if update_res else {
            "performed": False,
            "reason": "single paper or --skip-incremental; rebuild was used instead",
        },
        "uncertainty": uncertainty,
        "change_records": change_records,
        "validation": validation,
        "self_check": {
            "every_mention_has_span": all(isinstance(m.get("span", [None])[0], int)
                                          for m in graph["mentions"]),
            "every_relation_has_evidence": all(
                bool(r.get("evidence")) for r in graph["relations"]
                if r["predicate"] not in ("same_as_candidate", "distinct_from")),
            "no_pdf_page_claimed": not any("page" in m for m in graph["mentions"]),
            "queries_executed": len(queries),
            "queries_answered": answered,
            "duplicate_paragraphs_dropped": len(graph["duplicates"]),
            "aggregate_files_folded": len(graph["folded_files"]),
        },
        "task_excerpt": task_text[:600] if task_text else None,
        "log": log,
    }
    # The contract says result.json must carry "all original output_contract
    # fields". Echoing them under contract_echo documents the mapping, but a
    # reader that looks the field up by its declared name needs the key present
    # at the top level, so alias each declared field onto its mapped value.
    _alias_contract_fields(case if isinstance(case, dict) else {}, result)
    result["contract_echo"] = contract_echo(case if isinstance(case, dict) else {}, result)
    result["summary"] = summarize(result)

    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "validation_report.json"), "w", encoding="utf-8") as fh:
        json.dump(validation, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "result.md"), "w", encoding="utf-8") as fh:
        fh.write(render_markdown(result))
    # Plain .json, and for a reason: the platform's bundle intake treats every
    # file under results/ and outputs/ as a "skill resource" and rejects
    # extensions outside its allow list. Both .log and .jsonl were refused there,
    # which fails the whole package before the skill is ever run. The steps are
    # the same; only the container is an array.
    with open(os.path.join(out, "run_log.json"), "w", encoding="utf-8") as fh:
        json.dump({"schema_version": "1.0", "n_steps": len(log), "steps": log},
                  fh, ensure_ascii=False, indent=1)

    print(json.dumps({"status": status, "case_id": case_id,
                      "stats": graph["stats"],
                      "validation_ok": validation["ok"],
                      "out": _show_path(out)}, ensure_ascii=False))
    return 0 if status != "failed" else 2


def _trim_query(q, cap=10):
    """Keep result.json readable when a query matched half the graph.

    The full subgraph, every evidence row and every node id stay in
    ``queries/<query_id>.json``; result.json keeps the answer, the first few
    rows of each list and the counts, so a reader can tell "shown 10 of 57"
    without paging through a megabyte of ids. Nothing is dropped from disk.
    """
    out = dict(q)
    sg = dict(out.get("subgraph") or {})
    nodes, edges = list(sg.get("nodes") or []), list(sg.get("edges") or [])
    if len(nodes) > cap or len(edges) > cap:
        sg.update({"nodes": nodes[:cap], "edges": edges[:cap],
                   "n_nodes": len(nodes), "n_edges": len(edges), "truncated": True,
                   "full_result": "queries/%s.json" % q.get("query_id")})
        out["subgraph"] = sg
    ev = list(out.get("evidence") or [])
    if len(ev) > 6:
        out["n_evidence"] = len(ev)
        out["evidence"] = ev[:6]
    nd = list(out.get("nodes") or [])
    if len(nd) > cap:
        out["n_nodes"] = len(nd)
        out["nodes"] = nd[:cap]
    return out


def summarize(result):
    g = result["graph"]["stats"]
    return {
        "papers": g["n_papers"],
        "paragraphs": g["n_paragraphs"],
        "entities": g["n_entities"],
        "relations": g["n_relations"],
        "observations": g["n_observations"],
        "merges": len(result["alias_resolution"]["merges"]),
        "non_merges": len(result["alias_resolution"]["non_merges"]),
        "conflicts": len(result["uncertainty"]["conflicts"]),
        "queries_answered": result["self_check"]["queries_answered"],
        "one_line": ("在 %d 篇文献、%d 个段落上抽出 %d 个实体、%d 条关系、%d 条带条件的数值观测；"
                     "%d 组别名合并、%d 组明确不合并、%d 处冲突保留未解决；"
                     "%d 个查询实际执行并可回到原文。"
                     % (g["n_papers"], g["n_paragraphs"], g["n_entities"], g["n_relations"],
                        g["n_observations"], len(result["alias_resolution"]["merges"]),
                        len(result["alias_resolution"]["non_merges"]),
                        len(result["uncertainty"]["conflicts"]),
                        result["self_check"]["queries_answered"])),
    }


def render_markdown(result):
    s = result["summary"]
    lines = ["# %s" % result["case_id"], "",
             "状态：`%s`　技能版本：%s　生成时间：%s" % (result["status"], result["skill_version"],
                                                   result["generated_at"]), "",
             "## 一句话结果", "", s["one_line"], ""]
    if result.get("status_reasons"):
        lines += ["## 为什么不是 complete", ""] + ["- %s" % r for r in result["status_reasons"]] + [""]
    lines += ["## 输入", ""]
    for pid, p in result["inputs"]["papers"].items():
        lines.append("- **%s** %s（%s），%d 段，文件 `%s`" % (
            pid, p.get("title") or "no title", p.get("doi") or "no doi",
            p.get("n_paragraphs") or 0, ", ".join(p.get("files") or [])))
    lines += ["", "> 位置只到 JATS 段落 ID。本包没有 PDF 页码，输出中也不存在 PDF 页码声明。", ""]
    lines += ["## 图谱规模", "",
              "| 指标 | 数量 |", "|---|---|",
              "| 实体 | %d |" % s["entities"],
              "| 关系 | %d |" % s["relations"],
              "| 数值观测 | %d |" % s["observations"],
              "| 别名合并 | %d |" % s["merges"],
              "| 明确不合并 | %d |" % s["non_merges"],
              "| 冲突（未解决） | %d |" % s["conflicts"], ""]
    lines += ["## 查询", ""]
    for q in result["queries"]:
        lines.append("- **%s** `%s` — %s" % (q["query_id"], q["status"], q["answer"]))
    lines += ["", "## 不合并与冲突", ""]
    for n in result["alias_resolution"]["non_merges"]:
        lines.append("- 保持分离：`%s`（%s）— %s" % (n["surface"], ", ".join(n["papers"]), n["reason"]))
    for c in result["uncertainty"]["conflicts"]:
        lines.append("- 冲突：%s · %s · %s" % (c["kind"], c.get("surface") or c.get("edge_id"),
                                             c["resolution"]))
    lines += ["", "## 无法判断与未报告", ""]
    for u in result["uncertainty"]["not_reported"][:8]:
        lines.append("- %s：%s" % (u["item"], u["reason"]))
    lines += ["", "## 自查", ""]
    for k, v in result["self_check"].items():
        lines.append("- `%s` = %s" % (k, v))
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        tb = traceback.format_exc()
        out = "/app/output"
        inp = None
        for i, a in enumerate(sys.argv):
            if a == "--out" and i + 1 < len(sys.argv):
                out = sys.argv[i + 1]
            if a == "--input" and i + 1 < len(sys.argv):
                inp = sys.argv[i + 1]
        try:
            os.makedirs(out, exist_ok=True)
            case, case_path = ({}, None)
            if inp:
                try:
                    case, case_path = _read_case(inp)
                except Exception:
                    case, case_path = {}, None
            cid = _case_id(case, inp) if inp else "unknown"
            # Same shape as every other run: a crash still owes the reader a
            # contract-complete result.json with the traceback attached.
            result = _empty_result(case, cid, "UNHANDLED_EXCEPTION", str(exc)[:500],
                                   extra={"traceback": tb[-3000:]})
            with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=1)
            with open(os.path.join(out, "validation_report.json"), "w", encoding="utf-8") as fh:
                json.dump({"ok": False, "errors": [{"code": "UNHANDLED_EXCEPTION",
                                                    "detail": str(exc)[:500]}],
                           "warnings": [], "stats": {"n_errors": 1, "n_warnings": 0}},
                          fh, ensure_ascii=False, indent=1)
        except Exception:
            pass
        print(json.dumps({"status": "failed", "reason": str(exc)[:300]}, ensure_ascii=False))
        sys.exit(3)
