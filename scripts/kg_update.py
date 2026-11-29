#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kg_update.py - add a paper without renumbering the graph.

The contract for incremental update is narrow and testable:
  * every entity id that existed before still exists, unchanged, after the update;
  * new material is attached as new mentions, never as rewritten nodes;
  * a name that already exists is merged only under the alias policy, and the
    merge records its scope and what was *not* verified;
  * a value that disagrees with an existing value becomes a recorded conflict,
    never an overwrite and never an average.

Usage:
    python3 kg_update.py --base out/graph_base.json --add /input/secondary-material.json \
                         --out out --name graph.json
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import kgcore as K
import kgbuild as B


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def can_merge(entity, existing):
    """Decide whether a new entity may be attached to an existing node."""
    if entity["type"] != existing["type"]:
        return False, None, "type mismatch"
    etype = entity["type"]
    if etype in B.PAPER_SCOPED_TYPES:
        return False, None, ("%s is instance-level; the same term in another paper is kept separate"
                             % etype)
    if etype == "Metric":
        return True, "definition_only", ("same metric definition; operationalisation, split and "
                                         "reporting threshold are not verified identical")
    if etype in ("Method", "Task"):
        if B.is_named_artifact(entity["canonical"]) or B.is_named_artifact(existing["canonical"]):
            return True, "definition_only", ("same named artefact; the trained instance, "
                                             "hyperparameters and implementation are not verified")
        return True, "definition_only", ("same generic method term; the trained model, sample and "
                                         "experimental condition are not verified identical")
    return False, None, "no merge rule for this type"


def _edge_key(e):
    return (e["subject"], e["predicate"], e["object"])


def remap(graph, mapping):
    """Rewrite paper ids in a freshly built graph so they cannot collide with the base.

    Entity ids, mention ids, relation endpoints, observation endpoints and alias
    records are all rewritten together; missing any of them leaves dangling ids.
    """
    if not mapping:
        return graph

    def rp(pid):
        return mapping.get(pid, pid)

    graph["papers"] = {rp(k): dict(v, source_id=rp(v["source_id"]))
                       for k, v in graph["papers"].items()}

    id_map = {}
    for e in graph["entities"]:
        old = e["id"]
        e["papers"] = [rp(p) for p in e.get("papers", [])]
        new = old
        for part in mapping:
            if new.endswith("@" + part):
                new = new[:-len(part)] + rp(part)
        e["id"] = new
        id_map[old] = new
        if e.get("first_seen"):
            e["first_seen"]["paper_id"] = rp(e["first_seen"]["paper_id"])

    for m in graph["mentions"]:
        m["paper_id"] = rp(m["paper_id"])
        m["entity_id"] = id_map.get(m["entity_id"], m["entity_id"])
        parts = m["mention_id"].split(":")
        if len(parts) == 3 and parts[0] == "M":
            m["mention_id"] = "M:%s:%s" % (rp(parts[1]), parts[2])

    for r in graph["relations"]:
        r["subject"] = id_map.get(r["subject"], r["subject"])
        r["object"] = id_map.get(r["object"], r["object"])
        for ev in r.get("evidence") or []:
            ev["paper_id"] = rp(ev["paper_id"])

    for o in graph.get("observations", []):
        o["paper_id"] = rp(o["paper_id"])
        o["metric_entity"] = id_map.get(o["metric_entity"], o["metric_entity"])
        if o.get("method_entity"):
            o["method_entity"] = id_map.get(o["method_entity"], o["method_entity"])

    a = graph.get("alias", {})
    for m in a.get("merges", []):
        m["papers"] = [rp(p) for p in m.get("papers", [])]
        m["entity_id"] = id_map.get(m["entity_id"], m["entity_id"])
    for n in a.get("non_merges", []):
        n["papers"] = [rp(p) for p in n.get("papers", [])]
        n["entity_ids"] = [id_map.get(i, i) for i in n.get("entity_ids", [])]
    for c in a.get("candidates", []):
        c["a"] = id_map.get(c["a"], c["a"])
        c["b"] = id_map.get(c["b"], c["b"])
    return graph


def update(base_path, add_files, out_dir, name="graph.json"):
    with open(base_path, "r", encoding="utf-8") as fh:
        base = json.load(fh)
    before_ids = set(e["id"] for e in base["entities"])
    before_edges = len(base["relations"])

    bundle = K.load_bundle(add_files)
    if not bundle.paragraphs:
        return {"status": "failed", "reason": "NO_NEW_MATERIAL",
                "files": [os.path.basename(f) for f in add_files]}
    new = B.build(bundle)

    mapping, offset = {}, len(base["papers"])
    for i, pid in enumerate(sorted(new["papers"].keys())):
        mapping[pid] = "P%d" % (offset + 1 + i)
    new = remap(new, mapping)

    base_ents = {e["id"]: e for e in base["entities"]}
    lookup = {}
    for e in base["entities"]:
        for k in (K.norm_key(e["canonical"]),
                  B.strip_head(K.norm_key(e["canonical"])),
                  K.singular(K.norm_key(e["canonical"]))):
            if k:
                lookup.setdefault((e["type"], k), e)

    new_entities, merged_into, kept_separate, id_map = [], [], [], {}
    for e in new["entities"]:
        if e["type"] == "Paper":
            id_map[e["id"]] = e["id"]
            base["entities"].append(e)
            base_ents[e["id"]] = e
            new_entities.append(e)
            continue
        cand = (lookup.get((e["type"], K.norm_key(e["canonical"])))
                or lookup.get((e["type"], B.strip_head(K.norm_key(e["canonical"]))))
                or lookup.get((e["type"], K.singular(K.norm_key(e["canonical"])))))
        allowed, scope, why = (False, None, None)
        if cand is not None:
            allowed, scope, why = can_merge(e, cand)
        if allowed:
            cand["papers"] = sorted(set(cand.get("papers", []) + e["papers"]))
            for sf in e["surface_forms"]:
                if sf not in cand["surface_forms"]:
                    cand["surface_forms"].append(sf)
            cand["n_mentions"] = cand.get("n_mentions", 0) + e["n_mentions"]
            cand["merge_scope"] = "definition_only"
            cand["instance_identity"] = "not_verified"
            cand["merge_caveat"] = why
            id_map[e["id"]] = cand["id"]
            merged_into.append({"new_entity": e["id"], "into": cand["id"], "type": e["type"],
                                "canonical": e["canonical"], "papers": e["papers"],
                                "merge_scope": scope, "reason": why})
            base.setdefault("alias", {}).setdefault("merges", []).append({
                "entity_id": cand["id"], "type": e["type"], "canonical": cand["canonical"],
                "surfaces": cand["surface_forms"], "papers": cand["papers"],
                "kind": "cross_paper_name_match", "merge_scope": "definition_only",
                "instance_identity": "not_verified", "reason": why,
            })
        else:
            old_id = e["id"]
            eid = old_id
            if eid in base_ents:
                eid = "%s-%s" % (eid, K.h8(eid + "|" + "|".join(e["papers"])))
            e["id"] = eid
            base["entities"].append(e)
            base_ents[eid] = e
            id_map[old_id] = eid
            new_entities.append(e)
            if cand is not None:
                rec = {"type": e["type"], "surface": e["canonical"],
                       "papers": sorted(set(cand.get("papers", []) + e["papers"])),
                       "decision": "kept_separate", "reason": why,
                       "entity_ids": [cand["id"], eid]}
                kept_separate.append(rec)
                base.setdefault("alias", {}).setdefault("non_merges", []).append(rec)
                base["relations"].append({
                    "edge_id": "R:di:%s" % K.h8("%s|%s" % tuple(sorted([cand["id"], eid]))),
                    "subject": cand["id"], "predicate": "distinct_from", "object": eid,
                    "direction": "undirected", "evidence_type": "policy",
                    "asserted_by_this_paper": True, "attribution": None, "conditions": [],
                    "value": None, "unit": None, "margin": None, "polarity": "negative",
                    "confidence": 0.9, "evidence": [], "undetermined": False, "note": why,
                })

    base.setdefault("alias", {}).setdefault("merges", []).extend(
        m for m in new["alias"]["merges"] if len(m.get("papers", [])) == 1)
    base.setdefault("alias", {}).setdefault("candidates", []).extend(new["alias"]["candidates"])

    for m in new["mentions"]:
        m["entity_id"] = id_map.get(m["entity_id"], m["entity_id"])
        base["mentions"].append(m)

    existing = {}
    for r in base["relations"]:
        existing.setdefault(_edge_key(r), []).append(r)
    value_conflicts, added_edges = [], 0
    for r in new["relations"]:
        r["subject"] = id_map.get(r["subject"], r["subject"])
        r["object"] = id_map.get(r["object"], r["object"])
        same = existing.get(_edge_key(r), [])
        dup = None
        for s in same:
            if s.get("value") == r.get("value"):
                dup = s
                break
        if dup is not None:
            for ev in r.get("evidence") or []:
                if ev not in dup["evidence"]:
                    dup["evidence"].append(ev)
            continue
        if same and r["predicate"] in K.VALUE_RELATIONS:
            value_conflicts.append({
                "conflict_id": "C:" + K.h8("value|%s|%s" % (r["edge_id"], same[0]["edge_id"])),
                "kind": "value_disagreement", "predicate": r["predicate"],
                "subject": r["subject"], "object": r["object"],
                "values": [{"edge_id": s["edge_id"], "value": s.get("value"), "unit": s.get("unit"),
                            "papers": sorted(set(ev["paper_id"] for ev in s.get("evidence") or []))}
                           for s in same]
                          + [{"edge_id": r["edge_id"], "value": r.get("value"),
                              "unit": r.get("unit"),
                              "papers": sorted(set(ev["paper_id"] for ev in r.get("evidence") or []))}],
                "resolution": "unresolved",
                "note": "same relation asserted with different values; kept separately, not averaged",
            })
        base["relations"].append(r)
        existing.setdefault(_edge_key(r), []).append(r)
        added_edges += 1

    base.setdefault("observations", []).extend(new.get("observations", []))
    base.setdefault("papers", {}).update(new["papers"])
    base.setdefault("undetermined", []).extend(new.get("undetermined", []))

    base = B.finalize(base)
    if value_conflicts:
        base["conflicts"].extend(value_conflicts)

    after_ids = set(e["id"] for e in base["entities"])
    log = {
        "updated_at": _now(),
        "base_graph": os.path.basename(base_path),
        "added_files": [os.path.basename(f) for f in add_files],
        "paper_remap": mapping,
        "id_stability": {
            "preserved": len(before_ids & after_ids),
            "before": len(before_ids),
            "after": len(after_ids),
            "removed": sorted(before_ids - after_ids),
            "new": sorted(after_ids - before_ids)[:80],
            "preserved_ratio": round(len(before_ids & after_ids) / float(len(before_ids) or 1), 3),
        },
        "counts_before": {"entities": len(before_ids), "relations": before_edges},
        "counts_after": {"entities": len(after_ids), "relations": len(base["relations"])},
        "new_entities": [{"id": e["id"], "type": e["type"], "canonical": e["canonical"]}
                         for e in new_entities if e["type"] != "Paper"],
        "merged_into_existing": merged_into,
        "non_merges": kept_separate,
        "new_relations": added_edges,
        "new_mentions": len(new["mentions"]),
        "value_conflicts": value_conflicts,
    }
    base["update_log"] = log

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, name)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(base, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "update_log.json"), "w", encoding="utf-8") as fh:
        json.dump(log, fh, ensure_ascii=False, indent=1)
    return {"status": "ok", "out": out_path, "log": log}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--add", nargs="+", required=True)
    ap.add_argument("--out", default=".")
    ap.add_argument("--name", default="graph.json")
    args = ap.parse_args()
    res = update(args.base, args.add, args.out, args.name)
    print(json.dumps({"status": res.get("status"), "out": res.get("out"),
                      "id_stability": (res.get("log") or {}).get("id_stability")},
                     ensure_ascii=False))
    return 0 if res.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
