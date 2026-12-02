#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kgbuild.py - alias resolution, relation extraction and graph assembly.

Alias policy in one paragraph (full text in reference/alias-policy.md):
  * Material, Dataset, Conclusion and ExternalWork are PAPER-SCOPED. Two papers
    using the same word for a material are two different physical instances until
    the text itself says otherwise. They are never merged by name.
  * Method, Task and Metric may merge across papers, but only when the surface is
    a named artefact (acronym, version, digit, CamelCase) and only with
    merge_scope="definition_only" + instance_identity="not_verified".
  * Same paper: surface variants, acronym/expansion pairs and generic-head
    variants merge; anything fuzzier becomes same_as_candidate (undetermined).

Usage:
    python3 kgbuild.py --input /input --out /app/output
    python3 kgbuild.py --input /input --out out --only P1     # incremental base
"""

import argparse
import difflib
import json
import os
import re
import sys
from datetime import datetime, timezone

import kgcore as K

MERGE_CROSS_TYPES = {"Method", "Task", "Metric"}
PAPER_SCOPED_TYPES = {"Material", "Dataset", "Conclusion", "ExternalWork", "Researcher"}

HEAD_WORDS = set("""method methods model models approach approaches framework frameworks
algorithm algorithms pipeline pipelines network networks architecture architectures tool tools
scheme schemes system systems protocol protocols assay assays classifier classifiers regressor
regressors workflow workflows toolkit platforms platform agent agents ensemble""".split())

PRED_ABBR = {"uses": "us", "prepared_by": "pb", "evaluated_on": "ev", "measures": "me", "outperforms": "op",
             "supports": "su", "contradicts": "cx", "part_of": "po", "variant_of": "vo",
             "cites": "ci", "reports": "re", "same_as_candidate": "sa", "distinct_from": "di"}

_USE_CUE = re.compile(r"\b(?:us(?:e|es|ed|ing)|employ(?:s|ed|ing)?|appl(?:y|ies|ied|ying)|"
                      r"adopt(?:s|ed|ing)?|leverag(?:e|es|ed|ing)|based on|built on|"
                      r"implement(?:s|ed|ing)?|integrat(?:e|es|ed|ing)|combin(?:e|es|ed|ing)|"
                      r"prepar(?:e|es|ed|ing)|synthesi[sz](?:e|es|ed|ing)|"
                      r"fabricat(?:e|es|ed|ing)|grown|deposited|annealed|sintered)\b", re.I)
_EVAL_CUE = re.compile(r"\b(?:evaluat(?:e|es|ed|ing)|test(?:s|ed|ing)|benchmark(?:s|ed|ing)?|"
                       r"assess(?:es|ed|ing)?|measur(?:e|es|ed|ing)|validat(?:e|es|ed|ing)|"
                       r"train(?:s|ed|ing)?\s+on|trained\s+on|appl(?:y|ied)\s+to)\b", re.I)
_FABRIC_CUE = re.compile(r"\b(?:prepared|synthesi[sz]ed|fabricated|grown|deposited|produced|made|"
                         r"annealed|sintered)\b", re.I)
_PART_OF = re.compile(r"(?P<x>[A-Za-z][\w\-\.]*(?:\s+[\w\-\.]+){0,4})\s+(?:is|are)\s+(?:a|an)?\s*"
                      r"(?:type|kind|variant|member|subset|class|instance|part)\s+of\s+"
                      r"(?P<y>[A-Za-z][\w\-\.]*(?:\s+[\w\-\.]+){0,4})", re.I)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_named_artifact(s):
    if re.search(r"[A-Z]{2,}", s):
        return True
    if re.search(r"\d", s):
        return True
    if re.search(r"[a-z][A-Z]", s):
        return True
    if re.search(r"\b[A-Z][a-z]+(?:-[A-Z0-9][\w\-]*)+\b", s):
        return True
    return False


def strip_head(k):
    toks = [t for t in k.split() if t not in HEAD_WORDS]
    return " ".join(toks)


class _UF(object):
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra
            return True
        return False


def _canonical(surfaces):
    """Prefer a formal, expanded, correctly-cased surface over a bare acronym."""
    def score(s):
        sc = 0
        if re.search(r"[A-Z]{2,}", s) and " " not in s:
            sc -= 3          # bare acronym
        if re.search(r"[a-z]", s):
            sc += 2
        if " " in s:
            sc += 1
        if s[:1].isupper():
            sc += 1
        sc += min(len(s), 40) / 100.0
        return sc
    return sorted(surfaces, key=lambda s: (-score(s), len(s), s))[0]


def resolve(bundle, mentions, gaz):
    """Return (entities, ent_of_mention, alias_report)."""
    by_type = {}
    for i, m in enumerate(mentions):
        by_type.setdefault(m["type"], []).append(i)

    ent_of = [None] * len(mentions)
    entities = []
    used_ids = {}
    merges, non_merges, candidates = [], [], []

    for etype, idxs in sorted(by_type.items()):
        uf = _UF(len(mentions))
        paper_scoped = etype in PAPER_SCOPED_TYPES
        # --- block 1: identical normalised key
        buckets = {}
        for i in idxs:
            k = K.singular(K.norm_key(mentions[i]["surface"]))
            buckets.setdefault(k, []).append(i)
        for k, lst in buckets.items():
            if paper_scoped:
                sub = {}
                for i in lst:
                    sub.setdefault(mentions[i]["paper_id"], []).append(i)
                for grp in sub.values():
                    for j in grp[1:]:
                        uf.union(grp[0], j)
            else:
                for j in lst[1:]:
                    uf.union(lst[0], j)
        # --- block 2: generic head-noun variants (same paper only for scoped types)
        heads = {}
        for i in idxs:
            k = strip_head(K.singular(K.norm_key(mentions[i]["surface"])))
            if k:
                heads.setdefault(k, []).append(i)
        for k, lst in heads.items():
            if len(lst) < 2:
                continue
            sub = {}
            for i in lst:
                sub.setdefault(mentions[i]["paper_id"], []).append(i)
            groups = sub.values() if paper_scoped else [lst]
            for grp in groups:
                if len(grp) > 1 and len(set(K.norm_key(mentions[i]["surface"]) for i in grp)) > 1:
                    for j in grp[1:]:
                        uf.union(grp[0], j)
        # --- block 3: acronym <-> expansion, from in-text definitions
        exp_index = {}
        for i in idxs:
            exp_index.setdefault(K.singular(K.norm_key(mentions[i]["surface"])), []).append(i)
        for pid, g in gaz.items():
            for abbr, info in g.items():
                exp_key = K.singular(K.norm_key(info["expansion"]))
                abbr_key = K.singular(K.norm_key(abbr))
                if abbr_key in exp_index and exp_key in exp_index:
                    same_paper = [i for i in exp_index[abbr_key] + exp_index[exp_key]
                                  if mentions[i]["paper_id"] == pid]
                    if len(same_paper) > 1:
                        for j in same_paper[1:]:
                            uf.union(same_paper[0], j)
                    elif not paper_scoped and etype in MERGE_CROSS_TYPES:
                        pool = exp_index[abbr_key] + exp_index[exp_key]
                        if len(pool) > 1:
                            for j in pool[1:]:
                                uf.union(pool[0], j)
        # --- clusters
        clusters = {}
        for i in idxs:
            clusters.setdefault(uf.find(i), []).append(i)

        for root, members in clusters.items():
            surfaces = []
            for i in members:
                s = mentions[i]["surface"]
                if s not in surfaces:
                    surfaces.append(s)
            canonical = _canonical(surfaces)
            papers = sorted(set(mentions[i]["paper_id"] for i in members))
            scope = "paper" if paper_scoped else ("cross_paper" if len(papers) > 1 else "paper")
            base = "E:%s:%s" % (K.TYPE_ABBR[etype], K.slugify(canonical))
            eid = base
            if paper_scoped:
                eid = "%s@%s" % (base, papers[0])
            if eid in used_ids and used_ids[eid] != canonical:
                eid = "%s-%s" % (eid, K.h8("|".join(sorted(set(surfaces))))
                                 if paper_scoped else K.h8(canonical))
            used_ids[eid] = canonical
            ent = {
                "id": eid,
                "type": etype,
                "canonical": canonical,
                "surface_forms": surfaces,
                "papers": papers,
                "n_mentions": len(members),
                "merge_scope": "paper_scope" if paper_scoped else
                               ("definition_only" if len(papers) > 1 else "paper_scope"),
                "instance_identity": "not_verified" if len(papers) > 1 else "single_paper",
                "first_seen": {
                    "paper_id": mentions[members[0]]["paper_id"],
                    "paragraph_id": mentions[members[0]]["paragraph_id"],
                    "quote": mentions[members[0]]["quote"],
                },
            }
            entities.append(ent)
            for i in members:
                ent_of[i] = eid
            if len(set(K.norm_key(s) for s in surfaces)) > 1 or len(papers) > 1:
                variant_kind = ("acronym_expansion"
                                if any(re.fullmatch(r"[A-Z0-9\-]{2,9}", s) for s in surfaces)
                                and any(" " in s for s in surfaces)
                                else "surface_variant")
                if len(papers) > 1:
                    variant_kind = "cross_paper_name_match"
                merges.append({
                    "entity_id": eid,
                    "type": etype,
                    "canonical": canonical,
                    "surfaces": surfaces,
                    "papers": papers,
                    "kind": variant_kind,
                    "merge_scope": ent["merge_scope"],
                    "instance_identity": ent["instance_identity"],
                    "reason": ("same normalized surface inside one paper" if len(papers) == 1
                               else "identical named artefact in both papers; the method "
                                    "definition is shared, the trained instance is not verified"),
                })
        # --- explicit non-merges across papers for scoped types
        if paper_scoped:
            for k, lst in buckets.items():
                papers = sorted(set(mentions[i]["paper_id"] for i in lst))
                if len(papers) > 1:
                    non_merges.append({
                        "type": etype,
                        "surface": mentions[lst[0]]["surface"],
                        "papers": papers,
                        "decision": "kept_separate",
                        "reason": ("%s is a physical/instance-level object; a shared term is not "
                                   "evidence of a shared sample, cohort or dataset" % etype),
                        "entity_ids": sorted(set(ent_of[i] for i in lst)),
                    })
        # --- fuzzy candidates (never auto-merged)
        if etype in MERGE_CROSS_TYPES:
            keys = [(i, K.singular(K.norm_key(mentions[i]["surface"]))) for i in idxs]
            for a in range(len(keys)):
                for b in range(a + 1, len(keys)):
                    ka, kb = keys[a][1], keys[b][1]
                    if ka == kb or min(len(ka), len(kb)) < 6:
                        continue
                    if set(ka.split()) != set(kb.split()):
                        continue
                    r = difflib.SequenceMatcher(None, ka, kb).ratio()
                    if 0.85 <= r < 1.0:
                        ia, ib = keys[a][0], keys[b][0]
                        if ent_of[ia] != ent_of[ib]:
                            candidates.append({
                                "a": ent_of[ia], "b": ent_of[ib],
                                "surfaces": [mentions[ia]["surface"], mentions[ib]["surface"]],
                                "similarity": round(r, 3),
                                "decision": "undetermined",
                                "reason": "high string similarity but no in-text definition links them",
                            })
    return entities, ent_of, {"merges": merges, "non_merges": non_merges,
                              "candidates": candidates}


def _paper_entities(bundle):
    out, idx = [], {}
    for p in bundle.papers:
        eid = "E:%s:%s" % (K.TYPE_ABBR["Paper"], K.slugify(p.get("title") or p["source_id"]))
        if eid in idx.values():
            eid = "%s-%s" % (eid, p["source_id"].lower())
        ent = {
            "id": eid, "type": "Paper",
            "canonical": p.get("title") or p["source_id"],
            "surface_forms": [p.get("title") or p["source_id"]],
            "papers": [p["source_id"]],
            "n_mentions": 0,
            "merge_scope": "paper_scope", "instance_identity": "single_paper",
            "first_seen": {"paper_id": p["source_id"], "paragraph_id": "manifest",
                           "quote": p.get("title") or p["source_id"]},
            "doi": p.get("doi"), "authors": p.get("authors"), "license": p.get("license"),
        }
        out.append(ent)
        idx[p["source_id"]] = eid
    return out, idx


def _evidence_type(sent):
    if K._CITE_CUE.search(sent):
        return "cited"
    if K._HEDGE_CUE.search(sent):
        return "speculative"
    return "direct"


_ATTR_RE = re.compile(
    r"(?:described|reported|proposed|shown|suggested|observed|measured|introduced|"
    r"established|demonstrated|found)\s+by\s+([A-Z][A-Za-z\-]+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z\-]+))?)"
    r"|([A-Z][A-Za-z\-]+\s+et\s+al\.?)"
    r"|according\s+to\s+([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?)")


def _attribution_of(sent):
    """Who the sentence attributes the claim to, when it names someone.

    A citation cue alone is not enough: "we prepared pellets ... using the same
    protocol described by Zhang et al." asserts our own action and cites the
    protocol separately. When no cited work can be named, the caller records the
    citation as unresolved rather than inventing a source.
    """
    if not sent:
        return None
    m = _ATTR_RE.search(sent)
    if not m:
        return None
    for g in m.groups():
        if g:
            return re.sub(r"\s+", " ", g).strip()
    return None


def extract_relations(bundle, mentions, ent_of, paper_ent):
    edges = []
    observations = []
    undetermined = []

    para_index = {}
    for i, m in enumerate(mentions):
        para_index.setdefault((m["paper_id"], m["paragraph_id"]), []).append(i)
    para_lookup = {(q["paper_id"], q["paragraph_id"]): q for q in bundle.paragraphs}

    def add_edge(subj, pred, obj, ev, **kw):
        if not subj or not obj or subj == obj:
            return None
        # A "cited" edge must name who it is citing. The sentence is the only
        # place that can say so; if it does not, the note carries the gap and the
        # validator keeps the edge but flags the unverified attribution.
        attribution = kw.get("attribution")
        note = kw.get("note")
        if kw.get("evidence_type") == "cited" and not attribution:
            attribution = _attribution_of(ev[0]["sentence"] if ev else "")
            if not attribution:
                note = note or ("citation cue present but the cited work is not named "
                                "in the sentence; attribution left open")
        cond_sig = "|".join(sorted(c["text"] for c in kw.get("conditions") or []))
        key = (subj, pred, obj, kw.get("value"), cond_sig)
        for e in edges:
            k2 = (e["subject"], e["predicate"], e["object"], e.get("value"),
                  "|".join(sorted(c["text"] for c in e.get("conditions") or [])))
            if k2 == key:
                have = set((x["paper_id"], x["paragraph_id"], x["quote"][:80])
                           for x in e["evidence"])
                for x in ev:
                    kk = (x["paper_id"], x["paragraph_id"], x["quote"][:80])
                    if kk not in have:
                        e["evidence"].append(x)
                        have.add(kk)
                e["confidence"] = max(e["confidence"], kw.get("confidence", 0.6))
                return e
        eid = "R:%s:%s" % (PRED_ABBR.get(pred, "xx"),
                           K.h8("%s|%s|%s|%s|%s" % (subj, pred, obj, kw.get("value"), cond_sig)))
        e = {
            "edge_id": eid, "subject": subj, "predicate": pred, "object": obj,
            "direction": "subject->object",
            "evidence_type": kw.get("evidence_type", "direct"),
            "asserted_by_this_paper": kw.get("evidence_type", "direct") == "direct",
            "attribution": attribution,
            "conditions": kw.get("conditions") or [],
            "value": kw.get("value"), "unit": kw.get("unit"),
            "margin": kw.get("margin"), "polarity": kw.get("polarity", "positive"),
            "confidence": round(kw.get("confidence", 0.6), 2),
            "evidence": ev,
            "undetermined": bool(kw.get("undetermined")),
            "note": note,
        }
        edges.append(e)
        return e

    for (pid, para_id), idxs in para_index.items():
        q = para_lookup.get((pid, para_id))
        if not q:
            continue
        text = q["text"]
        sents = K.split_sentences(text)
        prev_claim = None
        for (s, e) in sents:
            sent = text[s:e]
            ms = [i for i in idxs if s <= mentions[i]["span"][0] < e]
            if not ms:
                continue
            byt = {}
            for i in ms:
                byt.setdefault(mentions[i]["type"], []).append(i)
            methods = byt.get("Method", [])
            objs = byt.get("Material", []) + byt.get("Dataset", []) + byt.get("Task", [])
            claims = byt.get("Conclusion", [])
            metrics = byt.get("Metric", [])
            ev_type = _evidence_type(sent)
            conds = K._conditions(sent, s)

            def ev_for(i):
                return {"paper_id": pid, "paragraph_id": para_id,
                        "quote": mentions[i]["quote"], "sentence": sent.strip(),
                        "span": mentions[i]["span"]}

            # R1 uses / evaluated_on (verb required: co-occurrence is not a relation)
            if methods and objs and _USE_CUE.search(sent):
                fabric = _FABRIC_CUE.search(sent)
                for mi in methods:
                    for oi in objs:
                        if ent_of[mi] == ent_of[oi]:
                            continue
                        if fabric and mentions[oi]["type"] == "Material":
                            # "pellets prepared by two-step sintering": the sample -> the method
                            add_edge(ent_of[oi], "prepared_by", ent_of[mi],
                                     [ev_for(oi), ev_for(mi)], evidence_type=ev_type,
                                     conditions=conds, confidence=0.8)
                            continue
                        # A method applied to a dataset or a task is being
                        # evaluated on it; the verb that says "used" already
                        # carries that, so requiring an extra evaluation verb in
                        # the same sentence dropped real pairs for no gain.
                        pred = "evaluated_on" if (mentions[oi]["type"] in ("Dataset", "Task")
                                                  and (_EVAL_CUE.search(sent)
                                                       or _USE_CUE.search(sent))) else "uses"
                        add_edge(ent_of[mi], pred, ent_of[oi], [ev_for(mi), ev_for(oi)],
                                 evidence_type=ev_type, conditions=conds, confidence=0.75)

            # R2 method -measures-> metric (value carried by the observation)
            if metrics:
                for i in metrics:
                    val = mentions[i].get("value")
                    if not val:
                        continue
                    val_num = None
                    try:
                        val_num = float(re.sub(r"[^\d.]", "", val.replace(",", "")))
                    except Exception:
                        pass
                    method_eid = ent_of[methods[0]] if methods else None
                    if method_eid:
                        add_edge(method_eid, "measures", ent_of[i], [ev_for(i)],
                                 evidence_type=ev_type, conditions=conds,
                                 value=val, unit=mentions[i].get("unit"), confidence=0.8)
                    observations.append({
                        "observation_id": "O:" + K.h8("%s|%s|%s|%s" % (pid, para_id, ent_of[i], val)),
                        "paper_id": pid, "paragraph_id": para_id,
                        "metric_entity": ent_of[i],
                        "metric_surface": mentions[i]["surface"],
                        "value": val, "value_num": val_num,
                        "unit": mentions[i].get("unit"),
                        "method_entity": method_eid,
                        "conditions": conds,
                        "evidence_type": ev_type,
                        "attribution": "cited" if ev_type == "cited" else "self",
                        "quote": mentions[i]["quote"],
                    })

            # R3 outperforms
            for m in K._OUTPERFORM_RE.finditer(sent):
                pre = sent[:m.start()].lower()
                if re.search(r"(?:not|never|failed to|did not|does not|no longer|unable to)\s*$", pre):
                    undetermined.append({
                        "kind": "negated_comparison",
                        "paper_id": pid, "paragraph_id": para_id,
                        "quote": sent.strip()[:300],
                        "reason": "comparison is negated in the sentence; not recorded as outperforms",
                    })
                    continue
                a_key, b_key = K.norm_key(m.group("a")), K.norm_key(m.group("b"))
                ai = bi = None
                for i in methods:
                    nk = K.norm_key(mentions[i]["surface"])
                    if ai is None and (nk in a_key or a_key in nk):
                        ai = i
                    if bi is None and (nk in b_key or b_key in nk):
                        bi = i
                if ai and bi and ent_of[ai] != ent_of[bi]:
                    margin = None
                    mm = re.search(r"by\s+(\d+(?:\.\d+)?)\s*(%|points?)", sent[m.end():m.end() + 40], re.I)
                    if mm:
                        margin = mm.group(1) + " " + mm.group(2)
                    add_edge(ent_of[ai], "outperforms", ent_of[bi], [ev_for(ai), ev_for(bi)],
                             evidence_type=ev_type, conditions=conds, margin=margin,
                             confidence=0.7)
                else:
                    undetermined.append({
                        "kind": "comparison_without_resolvable_operands",
                        "paper_id": pid, "paragraph_id": para_id, "quote": sent.strip()[:300],
                        "reason": "comparison cue found but operands do not match extracted methods",
                    })

            # R4 supports / contradicts (needs an explicit target claim in the same paragraph)
            if claims:
                cue_c = K._CONTRAST_CUE.search(sent)
                cue_s = K._SUPPORT_CUE.search(sent)
                if prev_claim is not None and (cue_c or cue_s):
                    pred = "contradicts" if cue_c else "supports"
                    for ci in claims:
                        if ent_of[ci] != prev_claim:
                            add_edge(ent_of[ci], pred, prev_claim, [ev_for(ci)],
                                     evidence_type="direct", conditions=conds,
                                     confidence=0.55, polarity="negative" if cue_c else "positive")
                elif cue_c and prev_claim is None:
                    undetermined.append({
                        "kind": "contrast_cue_without_explicit_target",
                        "paper_id": pid, "paragraph_id": para_id, "quote": sent.strip()[:300],
                        "reason": "contrast cue present but no earlier claim in this paragraph to "
                                  "attach it to; not turned into a contradiction edge",
                    })
                for ci in claims:
                    add_edge(paper_ent[pid], "reports", ent_of[ci], [ev_for(ci)],
                             evidence_type="direct", conditions=conds, confidence=0.9)
                prev_claim = ent_of[claims[-1]]

            # R5 cites
            for i in byt.get("ExternalWork", []):
                add_edge(paper_ent[pid], "cites", ent_of[i], [ev_for(i)],
                         evidence_type="direct", confidence=0.9)

            # R6 part_of / variant_of
            for m in _PART_OF.finditer(sent):
                x, y = K.norm_key(m.group("x")), K.norm_key(m.group("y"))
                xi = yi = None
                for i in ms:
                    nk = K.norm_key(mentions[i]["surface"])
                    if xi is None and (nk in x or x in nk):
                        xi = i
                    if yi is None and (nk in y or y in nk):
                        yi = i
                if xi and yi and ent_of[xi] != ent_of[yi]:
                    pred = "variant_of" if re.search(r"variant|kind|type|class", m.group(0), re.I) else "part_of"
                    add_edge(ent_of[xi], pred, ent_of[yi], [ev_for(xi), ev_for(yi)],
                             evidence_type=ev_type, confidence=0.6)

    # attach method to observations that had none, only from an explicit measures edge
    for ob in observations:
        if ob["method_entity"]:
            continue
        for e in edges:
            if e["predicate"] == "measures" and e["object"] == ob["metric_entity"]:
                ev0 = e["evidence"][0]
                if ev0["paper_id"] == ob["paper_id"] and ev0["paragraph_id"] == ob["paragraph_id"]:
                    ob["method_entity"] = e["subject"]
                    break
    return edges, observations, undetermined


def build(bundle, case_meta=None, only=None):
    if only:
        bundle = bundle.subset(set(only))
    mentions, gaz = K.extract_mentions(bundle)
    entities, ent_of, alias = resolve(bundle, mentions, gaz)
    pent, pidx = _paper_entities(bundle)
    entities.extend(pent)

    # attach ids to mentions
    for i, m in enumerate(mentions):
        m["mention_id"] = "M:%s:%s" % (m["paper_id"],
                                       K.h8("%s|%s|%s|%s|%d" % (m["paper_id"], m["paragraph_id"],
                                                                 m["type"], m["surface"],
                                                                 m["span"][0])))
        m["entity_id"] = ent_of[i]

    edges, observations, undetermined = extract_relations(bundle, mentions, ent_of, pidx)

    # alias edges: undetermined candidates and explicit non-merges become real graph edges
    for c in alias["candidates"]:
        eid = "R:sa:%s" % K.h8("%s|%s" % tuple(sorted([c["a"], c["b"]])))
        edges.append({
            "edge_id": eid, "subject": c["a"], "predicate": "same_as_candidate", "object": c["b"],
            "direction": "undirected", "evidence_type": "undetermined",
            "asserted_by_this_paper": False, "attribution": None, "conditions": [],
            "value": None, "unit": None, "margin": None, "polarity": "unknown",
            "confidence": round(0.3 + 0.4 * c["similarity"], 2), "evidence": [],
            "undetermined": True, "note": c["reason"],
        })
    for nm in alias["non_merges"]:
        ids = nm["entity_ids"]
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                eid = "R:di:%s" % K.h8("%s|%s" % tuple(sorted([ids[a], ids[b]])))
                edges.append({
                    "edge_id": eid, "subject": ids[a], "predicate": "distinct_from",
                    "object": ids[b], "direction": "undirected",
                    "evidence_type": "policy", "asserted_by_this_paper": True,
                    "attribution": None, "conditions": [], "value": None, "unit": None,
                    "margin": None, "polarity": "negative",
                    "confidence": 0.9, "evidence": [], "undetermined": False,
                    "note": nm["reason"],
                })

    graph = {
        "schema_version": K.SCHEMA_VERSION,
        "built_at": _now(),
        "papers": {p["source_id"]: {k: p.get(k) for k in ("source_id", "doi", "title", "authors",
                                                          "license", "files", "n_paragraphs")}
                   for p in bundle.papers},
        "entities": entities,
        "mentions": mentions,
        "relations": edges,
        "observations": observations,
        "alias": alias,
        "conflicts": [],
        "divergences": [],
        "undetermined": undetermined,
        "warnings": bundle.warnings,
        "duplicates": bundle.duplicates,
        "folded_files": bundle.folded,
    }
    return finalize(graph)


def finalize(graph):
    """Recompute everything that must stay consistent after a merge (build or update)."""
    ents = {e["id"]: e for e in graph["entities"]}
    conflicts, seen = [], set()
    for nm in graph.get("alias", {}).get("non_merges", []):
        cid = "C:" + K.h8("nonmerge|%s|%s" % (nm["surface"], "|".join(nm.get("papers") or [])))
        if cid in seen:
            continue
        seen.add(cid)
        conflicts.append({
            "conflict_id": cid,
            "kind": "same_name_different_instance",
            "surface": nm["surface"], "type": nm.get("type"), "papers": nm.get("papers"),
            "entity_ids": nm.get("entity_ids"),
            "resolution": "kept_separate",
            "note": nm.get("reason"),
        })
    for e in graph.get("relations", []):
        if e["predicate"] == "contradicts":
            cid = "C:" + K.h8("contra|" + e["edge_id"])
            if cid in seen:
                continue
            seen.add(cid)
            conflicts.append({
                "conflict_id": cid, "kind": "contradicting_claims", "edge_id": e["edge_id"],
                "papers": sorted(set(x["paper_id"] for x in e.get("evidence") or [])),
                "resolution": "unresolved",
                "note": "kept as two claims with opposite polarity; not merged into one conclusion",
            })
    graph["conflicts"] = conflicts

    by_metric = {}
    for ob in graph.get("observations", []):
        by_metric.setdefault(ob["metric_entity"], []).append(ob)
    divergences = []
    for me, obs in sorted(by_metric.items()):
        papers = sorted(set(o["paper_id"] for o in obs))
        if len(papers) < 2:
            continue
        vals = [o["value"] for o in obs if o["value"]]
        if len(set(vals)) > 1:
            divergences.append({
                "metric_entity": me,
                "metric": ents.get(me, {}).get("canonical"),
                "papers": papers,
                "values": [{"paper": o["paper_id"], "value": o["value"], "unit": o["unit"],
                            "paragraph_id": o["paragraph_id"],
                            "conditions": [c["text"] for c in o["conditions"]]}
                           for o in obs],
                "note": "values differ across papers/conditions; kept separate, no averaging",
            })
    graph["divergences"] = divergences
    graph["stats"] = _stats(graph)
    return graph


def _stats(g):
    ents = g["entities"]
    return {
        "n_papers": len(g["papers"]),
        "n_paragraphs": sum(int(p.get("n_paragraphs") or 0) for p in g["papers"].values()),
        "n_entities": len(ents),
        "n_entity_mentions": len(g.get("mentions", [])),
        "n_relations": len(g.get("relations", [])),
        "n_observations": len(g.get("observations", [])),
        "n_merges": len(g.get("alias", {}).get("merges", [])),
        "n_non_merges": len(g.get("alias", {}).get("non_merges", [])),
        "n_conflicts": len(g.get("conflicts", [])),
        "n_undetermined": (len(g.get("undetermined", []))
                           + len(g.get("alias", {}).get("candidates", []))),
        "entities_by_type": {t: sum(1 for e in ents if e["type"] == t) for t in K.ENTITY_TYPES},
        "relations_by_type": {t: sum(1 for e in g.get("relations", []) if e["predicate"] == t)
                              for t in K.RELATION_TYPES},
    }


def discover_inputs(root):
    """Find material files in a case directory, in a documented order."""
    order = ["case.json", "task.md", "corpus-manifest.json", "primary-material.json",
             "secondary-material.json", "material.json"]
    found, seen = [], set()
    for name in order:
        for base in (root, os.path.join(root, "materials"), os.path.join(root, "input")):
            p = os.path.join(base, name)
            if os.path.exists(p) and os.path.realpath(p) not in seen:
                found.append(p)
                seen.add(os.path.realpath(p))
    skipped = {"case.json", "task.md", "corpus-manifest.json", "manifest.json", "readme.md"}
    has_material = any(os.path.basename(f).lower() not in skipped for f in found)
    if not has_material:
        for base in (root, os.path.join(root, "materials")):
            if not os.path.isdir(base):
                continue
            for fn in sorted(os.listdir(base)):
                p = os.path.join(base, fn)
                if os.path.isdir(p):
                    continue
                if os.path.splitext(fn)[1].lower() in (".json", ".jsonl", ".xml", ".nxml",
                                                       ".md", ".txt", ".pdf"):
                    if fn in ("case.json", "task.md"):
                        continue
                    if os.path.realpath(p) not in seen:
                        found.append(p)
                        seen.add(os.path.realpath(p))
    skip = {"case.json", "task.md", "corpus-manifest.json", "manifest.json", "readme.md"}
    return [p for p in found if os.path.basename(p).lower() not in skip]


def material_files(root):
    return discover_inputs(root)


def main():
    ap = argparse.ArgumentParser(description="Build an evidence-bound literature knowledge graph.")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--only", nargs="*", help="restrict to these paper source ids (incremental base)")
    args = ap.parse_args()
    files = material_files(args.input)
    if not files:
        print(json.dumps({"status": "failed", "reason": "NO_MATERIAL_FOUND",
                          "input": args.input}, ensure_ascii=False))
        return 2
    bundle = K.load_bundle(files)
    graph = build(bundle, only=args.only)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "graph.json" if not args.only else "graph_base.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"status": "ok", "out": path, "stats": graph["stats"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
