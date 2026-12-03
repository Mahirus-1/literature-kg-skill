#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kgcore.py - loading and evidence-anchored extraction for literature knowledge graphs.

Design rules enforced here (see reference/evidence-policy.md):

1. Standard library only. No network, no model call, no external service.
2. Every mention keeps a character span into the *raw* paragraph string, so a
   verbatim quote can be re-checked later without trusting the extractor.
3. Nothing is asserted from world knowledge. An entity exists only because its
   surface form occurs in a paragraph we were given.
4. Material / dataset / cohort / sample names are paper-scoped by default. A
   shared generic term is not evidence of a shared physical instance.
5. Attribution is recorded, never flattened: a sentence that reports someone
   else's result yields evidence_type "cited", not "direct".

Public API:
    load_bundle(paths)      -> Bundle
    extract_mentions(bundle) -> list of mention dicts
    extract_relations(bundle, mentions) -> (relations, extras)
"""

import hashlib
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET

SCHEMA_VERSION = "1.0"

ENTITY_TYPES = (
    "Researcher",    # a person or author group named in the text
    "Material",      # chemical, substance, sample, specimen, cohort of physical things
    "Method",        # model / algorithm / assay / pipeline / instrument
    "Task",          # prediction, classification, segmentation, ...
    "Metric",        # AUC, RMSE, accuracy, yield, ...
    "Dataset",       # named dataset, benchmark, corpus, registry, cohort series
    "Conclusion",    # a claim the text asserts, supports, or disputes
    "ExternalWork",  # a cited work that is not one of the loaded papers
    "Paper",         # one of the loaded papers
)

TYPE_ABBR = {
    "Researcher": "RS", "Material": "MA", "Method": "ME", "Task": "TA",
    "Metric": "MI", "Dataset": "DA", "Conclusion": "CO", "ExternalWork": "EW",
    "Paper": "PA",
}

RELATION_TYPES = (
    "uses",                # Method -> Material / Dataset / Method
    "prepared_by",         # Material / Dataset -> Method (the sample was made this way)
    "evaluated_on",        # Method -> Dataset / Task
    "measures",            # Method -> Metric   (carries value + conditions)
    "outperforms",         # Method -> Method   (carries metric + margin)
    "supports",            # Conclusion / Paper -> Conclusion
    "contradicts",         # Conclusion / Paper -> Conclusion
    "part_of",             # entity -> entity
    "variant_of",          # entity -> entity
    "cites",               # Paper -> ExternalWork
    "reports",             # Paper -> Conclusion
    "same_as_candidate",   # entity ~ entity   (undetermined alias)
    "distinct_from",       # entity != entity  (explicit non-merge)
)

# Relations that carry a measurement and therefore must never be averaged
# across papers or conditions.
VALUE_RELATIONS = ("measures", "outperforms")


# --------------------------------------------------------------------------
# text helpers
# --------------------------------------------------------------------------

_DASH_RE = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
_GREEK = {
    "\u03b1": "alpha", "\u03b2": "beta", "\u03b3": "gamma", "\u03b4": "delta",
    "\u03b5": "epsilon", "\u03b6": "zeta", "\u03b7": "eta", "\u03b8": "theta",
    "\u03ba": "kappa", "\u03bb": "lambda", "\u03bc": "mu", "\u03bd": "nu",
    "\u03c0": "pi", "\u03c1": "rho", "\u03c3": "sigma", "\u03c4": "tau",
    "\u03c6": "phi", "\u03c7": "chi", "\u03c8": "psi", "\u03c9": "omega",
}


def clean_text(s):
    """Normalise for comparison only. Never used to build a quote."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u00a0", " ").replace("\u2009", " ").replace("\u202f", " ")
    s = _DASH_RE.sub("-", s)
    s = (s.replace("\u2018", "'").replace("\u2019", "'")
          .replace("\u201c", '"').replace("\u201d", '"').replace("\u2026", "..."))
    s = re.sub(r"[ \t\u3000]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    return s.strip()


def norm_key(s):
    """Blocking key: casefold, strip punctuation, unify Greek letters."""
    s = clean_text(s).lower()
    for a, b in _GREEK.items():
        s = s.replace(a, b)
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def singular(s):
    """Very conservative de-pluralisation, used only for blocking keys."""
    if len(s) > 4 and s.endswith("s") and not s.endswith(("ss", "us", "is", "os", "ics", "sis")):
        return s[:-1]
    return s


_STOP = set("""
a an the this that these those our their its his her we they it is are was were be been being
and or but with without for from by on in at to of as than then thus so such not no can could may
might must shall should will would do does did has have had also more most less least both each
other others same different new novel using used use based via per among between within during
here there which who whom whose what when where why how all any some one two three first second
""".split())


def content_tokens(s):
    return [t for t in norm_key(s).split() if t and t not in _STOP and len(t) > 1]


def slugify(s, maxlen=44):
    s = norm_key(s)
    out = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "-", s).strip("-")
    return out[:maxlen].strip("-") or "x"


def h8(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:8]


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


_ABBR_TAIL = ("e.g.", "i.e.", "et al.", "vs.", "fig.", "figs.", "eq.", "eqs.", "ref.",
              "refs.", "approx.", "cf.", "no.", "dr.", "prof.", "sec.", "tab.", "al.")


def split_sentences(text):
    """Return [(start, end)] offsets. Conservative: never split on known abbreviations."""
    spans = []
    start = 0
    for m in re.finditer(r"[.!?\u3002\uff01\uff1f](?:\s+|$|(?=[\u4e00-\u9fff]))", text):
        cand = text[start:m.end()]
        low = cand.rstrip().lower()
        if any(low.endswith(a) for a in _ABBR_TAIL):
            continue
        if re.search(r"(?:^|\s)[A-Z]\.$", cand):          # single initial "J."
            continue
        if re.search(r"\d\.$", cand) and len(cand) < 12:   # "0." fragments
            continue
        spans.append((start, m.end()))
        start = m.end()
    if start < len(text):
        spans.append((start, len(text)))
    return spans or [(0, len(text))]


def window_quote(text, start, end, limit=320):
    """Quote that fully contains [start,end] and stays readable."""
    for s, e in split_sentences(text):
        if s <= start and end <= e:
            if e - s <= limit:
                return text[s:e].strip()
            break
    a = max(0, start - limit // 2)
    b = min(len(text), end + limit // 2)
    return text[a:b].strip()


# --------------------------------------------------------------------------
# material loading: schema sniffing
# --------------------------------------------------------------------------

PID_KEYS = ("paragraph_id", "paragraphId", "para_id", "pid", "p_id", "pId",
            "passage_id", "chunk_id", "id", "uid", "key")
TEXT_KEYS = ("text", "content", "paragraph", "passage", "body", "value", "raw",
             "plain_text", "plainText", "sentence", "chunk")
SEC_KEYS = ("section", "section_title", "sectionTitle", "heading", "sec", "chapter")
KIND_KEYS = ("kind", "type", "element", "tag", "role")
DOI_KEYS = ("doi", "DOI", "Doi")
TITLE_KEYS = ("title", "article_title", "articleTitle", "paper_title", "name")
AUTHOR_KEYS = ("authors", "author", "contributors", "creator")
LICENSE_KEYS = ("license", "licence", "license_type", "rights")


class Bundle(object):
    """Loaded scientific material, normalised into papers + paragraphs."""

    def __init__(self):
        self.papers = []          # ordered list of paper dicts
        self.paragraphs = []      # ordered list of paragraph dicts
        self.files = []           # [{path, kind, sha256, n_paragraphs, note}]
        self.warnings = []        # [{code, message, where}]
        self.duplicates = []      # dropped duplicate paragraphs
        self.folded = []          # anonymous aggregate files folded into a paper

    def paper_by_id(self, pid):
        for p in self.papers:
            if p["source_id"] == pid:
                return p
        return None

    def paragraphs_of(self, pid):
        return [q for q in self.paragraphs if q["paper_id"] == pid]

    def subset(self, paper_ids):
        """A view over some papers. The caller's bundle is never mutated."""
        b = Bundle()
        b.papers = [p for p in self.papers if p["source_id"] in paper_ids]
        b.paragraphs = [q for q in self.paragraphs if q["paper_id"] in paper_ids]
        b.files = list(self.files)
        b.warnings = list(self.warnings)
        b.duplicates = list(self.duplicates)
        b.folded = list(self.folded)
        return b


def _first(d, keys, types=(str,)):
    for k in keys:
        v = d.get(k)
        if isinstance(v, types) and (not isinstance(v, str) or v.strip()):
            return v
    return None


def _looks_like_paragraph(d):
    if not isinstance(d, dict) or len(d) > 40:
        return False
    text = _first(d, TEXT_KEYS, (str,))
    if not isinstance(text, str) or len(text.strip()) < 2:
        return False
    return any(k in d for k in PID_KEYS) or any(k in d for k in ("paragraph", "passage"))


def _authors_from(v):
    if isinstance(v, str) and v.strip():
        return [x.strip() for x in re.split(r"[;,]| and ", v) if x.strip()]
    if isinstance(v, list):
        names = []
        for a in v:
            if isinstance(a, str) and a.strip():
                names.append(a.strip())
            elif isinstance(a, dict):
                n = a.get("name") or ((a.get("given") or a.get("given-names") or "") + " " +
                                      (a.get("family") or a.get("surname") or ""))
                n = (n or "").strip()
                if n:
                    names.append(n)
        return names
    return []


def _collect_json(node, ctx, out, depth=0):
    """Recursively collect paragraph dicts, attributing them to the nearest paper context."""
    if depth > 24:
        return
    if isinstance(node, dict):
        c = dict(ctx)
        doi = _first(node, DOI_KEYS)
        if isinstance(doi, str) and len(doi) < 200:
            c["doi"] = doi.strip()
        title = _first(node, TITLE_KEYS)
        if isinstance(title, str) and 0 < len(title) < 500 and " " in title or (isinstance(title, str) and 0 < len(title) < 200):
            if not _looks_like_paragraph(node):
                c["title"] = title.strip()
        lic = _first(node, LICENSE_KEYS)
        if isinstance(lic, str) and len(lic) < 200:
            c["license"] = lic.strip()
        auth = _first(node, AUTHOR_KEYS, (str, list))
        if auth:
            names = _authors_from(auth)
            if names:
                c["authors"] = names
        if _looks_like_paragraph(node):
            text = _first(node, TEXT_KEYS, (str,))
            pid = _first(node, PID_KEYS, (str, int))
            out.append({
                "paragraph_id": str(pid) if pid is not None else None,
                "text": text,
                "section": _first(node, SEC_KEYS, (str,)) or c.get("section"),
                "kind": (_first(node, KIND_KEYS, (str,)) or "p").lower(),
                "doi": c.get("doi"),
                "title": c.get("title"),
                "authors": c.get("authors"),
                "license": c.get("license"),
            })
            return
        for k, v in node.items():
            if isinstance(v, (dict, list)):
                if k in SEC_KEYS and isinstance(v, str):
                    c["section"] = v
                    continue
                if k.lower() in ("section", "sections"):
                    c["section"] = node.get("title") or node.get("heading") or c.get("section")
                _collect_json(v, c, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, str) and _looks_like_prose(v):
                # A material file may list paragraphs as bare strings rather than
                # as {"paragraph_id", "text"} objects. Those are real paragraphs
                # and dropping them loses the whole paper.
                out.append({
                    "paragraph_id": None,
                    "text": v.strip(),
                    "section": ctx.get("section"),
                    "kind": "p",
                    "doi": ctx.get("doi"),
                    "title": ctx.get("title"),
                    "authors": ctx.get("authors"),
                    "license": ctx.get("license"),
                })
            else:
                _collect_json(v, ctx, out, depth + 1)


def _looks_like_prose(s):
    """Is this bare string a paragraph, or a label/author/keyword?"""
    t = s.strip()
    if len(t) < 40:
        return False
    if t.count(" ") < 5:
        return False
    # author lists and keyword lists are short comma runs, not sentences
    if t.count(",") > max(6, len(t) // 40) and "." not in t:
        return False
    return any(ch.isalpha() for ch in t) and ("." in t or "。" in t or len(t) > 120)


def _local(tag):
    return tag.split("}")[-1].lower()


def _load_jats(raw, label):
    """JATS / publisher XML. Paragraph ids are the authoritative position."""
    root = ET.fromstring(raw.encode("utf-8") if isinstance(raw, str) else raw)
    meta = {"doi": None, "title": None, "authors": [], "license": None}
    for el in root.iter():
        t = _local(el.tag)
        if t == "article-id" and (el.get("pub-id-type") or "").lower() == "doi" and not meta["doi"]:
            meta["doi"] = (el.text or "").strip()
        elif t == "article-title" and not meta["title"]:
            meta["title"] = "".join(el.itertext()).strip()[:400]
        elif t == "surname":
            given = ""
            parent = None
            for cand in root.iter():
                if el in list(cand):
                    parent = cand
                    break
            if parent is not None:
                for ch in parent:
                    if _local(ch.tag) in ("given-names", "given-name"):
                        given = "".join(ch.itertext()).strip()
            nm = (given + " " + "".join(el.itertext()).strip()).strip()
            if nm:
                meta["authors"].append(nm)
        elif t == "license" and not meta["license"]:
            meta["license"] = (el.get("license-type") or "".join(el.itertext()).strip())[:200]

    sec_titles = {}
    for sec in root.iter():
        if _local(sec.tag) != "sec":
            continue
        title = None
        for ch in list(sec):
            if _local(ch.tag) == "title":
                title = "".join(ch.itertext()).strip()
                break
        if not title:
            continue
        for el in sec.iter():
            if _local(el.tag) in ("p", "caption", "list-item"):
                if el.get("id"):
                    sec_titles[el.get("id")] = title

    paras = []
    used = set()
    for el in root.iter():
        if _local(el.tag) not in ("p", "caption", "table-wrap", "fig", "list-item"):
            continue
        text = clean_text("".join(el.itertext()))
        if len(text) < 2:
            continue
        pid = el.get("id")
        derived = False
        if not pid:
            derived = True
            pid = "xml-%04d" % (len(paras) + 1)
        if pid in used:
            continue
        used.add(pid)
        paras.append({
            "paragraph_id": pid,
            "text": text,
            "section": sec_titles.get(el.get("id")),
            "kind": _local(el.tag),
            "position_kind": "derived_paragraph" if derived else "jats_paragraph_id",
        })
    return meta, paras


def _load_plain(raw, label):
    paras = []
    blocks = re.split(r"\n\s*\n", raw)
    for b in blocks:
        t = clean_text(b)
        if len(t) < 2:
            continue
        paras.append({
            "paragraph_id": "L%04d" % (len(paras) + 1),
            "text": t,
            "section": None,
            "kind": "p",
            "position_kind": "derived_paragraph",
        })
    return {"doi": None, "title": None, "authors": [], "license": None}, paras


def _load_pdf_text(path):
    """Best effort. Never invents text: if no extractor exists, raise."""
    try:
        import subprocess
        out = subprocess.run(["pdftotext", "-layout", path, "-"],
                             capture_output=True, timeout=120)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.decode("utf-8", "replace")
    except Exception:
        pass
    try:
        import pypdf  # optional
        reader = pypdf.PdfReader(path)
        return "\n\n".join((pg.extract_text() or "") for pg in reader.pages)
    except Exception:
        pass
    raise RuntimeError("NO_TEXT_EXTRACTOR: install pdftotext or pypdf, or supply the paper as "
                       "JSON/XML/Markdown. The skill refuses to guess PDF content.")


def _json_rows(obj):
    """Yield rows for jsonl-like payloads."""
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for k in ("paragraphs", "passages", "items", "records", "rows", "data", "chunks"):
            v = obj.get(k)
            if isinstance(v, list):
                return v
    return []


def load_bundle(paths):
    """Load every material file we were given and normalise it into one bundle."""
    b = Bundle()
    raw_docs = []   # [(label, meta, paragraphs, position_kind)]

    for path in paths:
        if not os.path.exists(path):
            b.warnings.append({"code": "FILE_MISSING", "message": "input path not found", "where": path})
            continue
        ext = os.path.splitext(path)[1].lower()
        sha = None
        try:
            if ext == ".pdf":
                raw = _load_pdf_text(path)
                meta, paras = _load_plain(raw, path)
                paras = [p for p in paras]
                for p in paras:
                    p["position_kind"] = "derived_paragraph"
            elif ext in (".xml", ".jats", ".nxml"):
                with open(path, "rb") as fh:
                    data = fh.read()
                sha = hashlib.sha256(data).hexdigest()
                meta, paras = _load_jats(data, path)
            elif ext in (".jsonl", ".ndjson"):
                rows = []
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rows.append(json.loads(line))
                        except Exception:
                            b.warnings.append({"code": "JSONL_BAD_LINE", "message": "skipped unparsable line",
                                               "where": path})
                meta, paras = {"doi": None, "title": None, "authors": [], "license": None}, []
                out = []
                _collect_json(rows, {}, out)
                for o in out:
                    paras.append(o)
                paras = [{"paragraph_id": o.get("paragraph_id") or "L%04d" % (i + 1),
                          "text": o["text"], "section": o.get("section"), "kind": o.get("kind", "p"),
                          "position_kind": "derived_paragraph"} for i, o in enumerate(paras)]
            else:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    raw = fh.read()
                sha = sha256_text(raw)
                if ext in (".md", ".markdown", ".txt", ".text"):
                    meta, paras = _load_plain(raw, path)
                else:
                    try:
                        obj = json.loads(raw)
                    except Exception:
                        meta, paras = _load_plain(raw, path)
                    else:
                        out = []
                        _collect_json(obj, {}, out)
                        if not out:
                            rows = _json_rows(obj)
                            _collect_json(rows, {}, out)
                        # top-level metadata
                        meta = {"doi": None, "title": None, "authors": [], "license": None}
                        if isinstance(obj, dict):
                            meta["doi"] = _first(obj, DOI_KEYS)
                            meta["title"] = _first(obj, TITLE_KEYS)
                            meta["license"] = _first(obj, LICENSE_KEYS)
                            auth = _first(obj, AUTHOR_KEYS, (str, list))
                            if auth:
                                meta["authors"] = _authors_from(auth)
                        paras = []
                        for i, o in enumerate(out):
                            paras.append({
                                "paragraph_id": o.get("paragraph_id") or "P%04d" % (i + 1),
                                "text": o["text"],
                                "section": o.get("section"),
                                "kind": o.get("kind", "p"),
                                "position_kind": "jats_paragraph_id",
                                "doi": o.get("doi"),
                                "title": o.get("title"),
                                "authors": o.get("authors"),
                                "license": o.get("license"),
                            })
        except Exception as exc:
            b.warnings.append({"code": "FILE_UNREADABLE", "message": str(exc)[:300], "where": path})
            continue

        b.files.append({"path": os.path.basename(path), "ext": ext, "sha256": sha,
                        "n_paragraphs": len(paras), "note": ""})
        if not paras:
            b.warnings.append({"code": "NO_PARAGRAPH", "message": "file parsed but yielded no paragraph",
                               "where": path})
        raw_docs.append({"label": os.path.basename(path), "meta": meta or {}, "paras": paras})

    # ---- assign papers -------------------------------------------------
    seen_text = {}
    for doc in raw_docs:
        meta = doc["meta"] or {}
        key = (meta.get("doi") or "").strip() or (meta.get("title") or "").strip()
        paper = None
        if key:
            for p in b.papers:
                if p.get("_key") and p["_key"] == key:
                    paper = p
                    break
        if paper is None:
            for p in b.papers:
                if key and p.get("_key") == key:
                    paper = p
                    break
        if paper is None:
            paper = {
                "_key": key or None,
                "source_id": "P%d" % (len(b.papers) + 1),
                "doi": (meta.get("doi") or "").strip() or None,
                "title": (meta.get("title") or "").strip() or None,
                "authors": meta.get("authors") or [],
                "license": (meta.get("license") or "").strip() or None,
                "files": [],
                "n_paragraphs": 0,
            }
            b.papers.append(paper)
        paper["files"].append(doc["label"])

        for i, q in enumerate(doc["paras"]):
            text = q["text"]
            tk = norm_key(text)
            if len(tk) < 12:
                continue
            if tk in seen_text:
                b.duplicates.append({"paper_id": paper["source_id"],
                                     "paragraph_id": q["paragraph_id"],
                                     "duplicate_of": seen_text[tk],
                                     "reason": "identical paragraph text already loaded"})
                continue
            seen_text[tk] = {"paper_id": paper["source_id"], "paragraph_id": q["paragraph_id"]}
            pid = str(q.get("paragraph_id") or ("P%04d" % (i + 1)))
            b.paragraphs.append({
                "paper_id": paper["source_id"],
                "paragraph_id": pid,
                "text": text,
                "section": q.get("section"),
                "kind": q.get("kind") or "p",
                "position_kind": q.get("position_kind") or "jats_paragraph_id",
            })
            paper["n_paragraphs"] += 1

    _fold_anonymous_papers(b)
    for p in b.papers:
        p.pop("_key", None)
    return b


def _fold_anonymous_papers(b):
    """A bare aggregate index (no DOI/title/authors) whose text is already covered by a
    real paper is a duplicate view of that paper, not a second paper. Fold and record it."""
    real = [p for p in b.papers if p.get("doi") or p.get("title") or p.get("authors")]
    for p in list(b.papers):
        if p in real:
            continue
        if not real:
            continue
        target = real[0]
        covered = 0
        mine = b.paragraphs_of(p["source_id"])
        theirs = set(norm_key(q["text"]) for q in b.paragraphs_of(target["source_id"]))
        for q in mine:
            if norm_key(q["text"]) in theirs:
                covered += 1
        if not mine:
            b.papers.remove(p)
            b.folded.append({"file": p["files"], "into": target["source_id"],
                             "reason": "contained no unique paragraph (full duplicate of another file)"})
            continue
        if covered >= max(1, int(0.5 * len(mine))):
            for q in mine:
                b.duplicates.append({"paper_id": target["source_id"],
                                     "paragraph_id": q["paragraph_id"],
                                     "duplicate_of": {"paper_id": target["source_id"],
                                                      "paragraph_id": None},
                                     "source_file": p["files"],
                                     "reason": "paragraph of an anonymous aggregate file already present"})
                for d in b.duplicates:
                    if d.get("paper_id") == p["source_id"]:
                        d["paper_id"] = target["source_id"]
            b.paragraphs = [q for q in b.paragraphs if q["paper_id"] != p["source_id"]]
            b.papers.remove(p)
            target["files"].extend(p["files"])
            b.folded.append({"file": p["files"], "into": target["source_id"],
                             "reason": "no DOI/title/authors and >=50% paragraphs already covered"})
        else:
            p["source_id"] = "P%d" % (len(real) + 1)
            real.append(p)


# --------------------------------------------------------------------------
# extraction
# --------------------------------------------------------------------------

ELEMENTS = ("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
            "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce "
            "Pr Nd Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi").split()
_ELEM_ALT = "|".join(sorted(ELEMENTS, key=len, reverse=True))
_FORMULA_RE = re.compile(
    r"\b(?:%s)(?:\d+(?:\.\d+)?)?(?:(?:%s)(?:\d+(?:\.\d+)?)?){1,6}\b"
    % (_ELEM_ALT, _ELEM_ALT))

_HEAD = (r"(?:methods?|approaches?|frameworks?|models?|algorithms?|pipelines?|workflows?|assays?|"
         r"protocols?|classifiers?|regressors?|networks?|architectures?|tools?|toolkits?|platforms?|"
         r"agents?|systems?|schemes?|strategies?|procedures?|ensembles?|spectroscopy|"
         r"diffraction|microscopy|spectrometry|chromatography|diffractometer|calorimetry)")

_VERB = (r"(?:propose[sd]?|proposing|develop(?:s|ed|ing)?|present(?:s|ed|ing)?|introduc(?:e|es|ed|ing)|"
         r"use[sd]?|using|employ(?:s|ed|ing)?|"
         r"appl(?:y|ies|ied|ying)|adopt(?:s|ed|ing)?|train(?:s|ed|ing)?|fine-tun(?:e|es|ed|ing)|"
         r"design(?:s|ed|ing)?|build(?:s|built|ing)?|construct(?:s|ed|ing)?|implement(?:s|ed|ing)?|"
         r"leverag(?:e|es|ed|ing)|integrat(?:e|es|ed|ing)|combin(?:e|es|ed|ing))")

_SELF = r"(?:we|our (?:study|work|team|group|approach|method|model)|this (?:study|work|paper)|the authors?|here)"

_METRIC_LEX = [
    "auc", "auroc", "auprc", "aupr", "accuracy", "balanced accuracy", "precision", "recall",
    "f1", "f1-score", "f1 score", "f-score", "rmse", "rmsep", "mae", "mse", "mape", "r2", "r^2",
    "pearson", "pearson r", "spearman", "spearman r", "sensitivity", "specificity", "ppv", "npv",
    "kappa", "cohen kappa", "icc", "hr", "hazard ratio", "odds ratio", "or", "rr", "p-value",
    "bleu", "rouge", "rouge-l", "meteor", "cider", "ndcg", "map", "iou", "dice", "dice score",
    "log loss", "cross-entropy", "ccc", "rpd", "lod", "loq", "ee", "yield", "purity",
    "conductivity", "capacity", "efficiency", "selectivity", "conversion", "retention",
    "resolution", "snr", "psnr", "ssim", "wer", "cer", "perplexity", "throughput", "latency",
]
_METRIC_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(sorted(_METRIC_LEX, key=len, reverse=True)) + r")(?![A-Za-z])",
    re.I)
_NUM = r"([<>]?\s*\d+(?:[.,]\d+)?(?:\s*[eE][-+]?\d+)?)"
_UNIT = (r"(%|percent|percentage points?|points?|mS\s?cm-?1|S\s?cm-?1|mS/cm|S/cm|eV|meV|"
         r"keV|MPa|GPa|kPa|nm|um|\u00b5m|mm|mV|kV|V|mA|A|kHz|MHz|Hz|ppm|wt%|at%|mol%|"
         r"kDa\b|\bDa\b|mg|g/kg|mg/L|\u00b5g|ug|ng|mL|\u00b5L|uL|mM|\u00b5M|uM|nM|K|\u00b0C|"
         r"ohm\s?cm2?|\u03a9\s?cm2?|ohm|\u03a9)")

GENERIC_HEADS = set("""method methods approach approaches framework frameworks model models
algorithm algorithms pipeline pipelines workflow workflows protocol protocols assay assays system systems
tool tools platform platforms network networks architecture architectures classifier classifiers
regressor regressors scheme schemes strategy strategies procedure procedures spectroscopy diffraction
microscopy analysis technique techniques""".split())

_REF_LIKE = re.compile(r"^\s*(?:\[\d+\]|\d+\.)\s+[A-Z][^.]{5,120}\.(?:\s|$)")

_SELF_CUE = re.compile(_SELF, re.I)
_CITE_CUE = re.compile(
    r"(?:\bet al\.|\bprevious(?:ly)? (?:studies|work|reports?|research)|\bprior (?:studies|work)|"
    r"\breported by\b|\baccording to\b|\bwas reported\b|\bhave been reported\b|\bcited\b|"
    r"\[\d+(?:[,\-]\d+)*\]|\((?:[A-Z][A-Za-z\-]+(?: et al\.?)?,?\s*(?:19|20)\d{2}[a-z]?)\))")
_HEDGE_CUE = re.compile(r"\b(?:may|might|could|possibly|potentially|likely|presumably|suggest(?:s|ed)?|"
                        r"hypothesi[sz]e[sd]?|we assume|it is plausible)\b", re.I)
_CONTRAST_CUE = re.compile(r"\b(?:in contrast|by contrast|however|whereas|although|despite|"
                           r"contradict(?:s|ed|ing)?|inconsisten(?:t|cy)|conflict(?:s|ing)?|"
                           r"failed to (?:reproduce|replicate)|did not (?:replicate|reproduce)|"
                           r"unlike|differs? from)\b", re.I)
_SUPPORT_CUE = re.compile(r"\b(?:consistent with|in line with|corroborat(?:e|es|ed|ing)|"
                          r"support(?:s|ed|ing)?|confirm(?:s|ed|ing)?|agree(?:s|d)? with|"
                          r"in agreement with|replicat(?:e|es|ed|ing))\b", re.I)
_OUTPERFORM_RE = re.compile(
    r"(?P<a>[A-Za-z][\w\-\.]*(?:\s+[\w\-\.]+){0,3})\s+"
    r"(?:outperform(?:ed|s)?|surpass(?:ed|es)?|exceed(?:ed|s)?|"
    r"improve[sd]?\s+(?:up)?on|better than|superior to|beat(?:s)?)\s+"
    r"(?P<b>[A-Za-z][\w\-\.]*(?:\s+[\w\-\.]+){0,3})", re.I)

_COND_PATTERNS = [
    (r"\bn\s*=\s*\d+", "sample_size"),
    (r"\b\d[\d,]*\s+(?:patients|participants|subjects|samples|images|cells|mice|rats|scans|records|cases|volunteers)\b", "sample_size"),
    (r"\bat\s+\d+(?:\.\d+)?\s*(?:K|°C|C|MPa|GPa|eV|keV|kV|mV|pH|rpm)\b", "condition"),
    (r"\bpH\s*(?:=|\s)\s*\d+(?:\.\d+)?", "ph"),
    (r"\b(?:in|ex)\s+(?:vitro|vivo|situ|silico)\b", "setting"),
    (r"\b(?:in|among|for)\s+(?:the\s+)?[A-Za-z\-]+(?:\s+[A-Za-z\-]+){0,2}\s+(?:cohort|group|arm|population)\b", "population"),
    (r"\b\d+(?:\.\d+)?\s*(?:h|hours|min|minutes|days|weeks|months)\s+(?:of\s+)?(?:incubation|treatment|training|follow-up|storage|annealing)?", "duration"),
    (r"\b(?:batch|lot|sample)\s+(?:no\.?\s*)?[A-Z0-9\-]+", "batch"),
]
_COND_RE = [(re.compile(p, re.I), k) for p, k in _COND_PATTERNS]

_ACR_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,7})\b")
_ACR_ME = re.compile(r"diffraction|spectroscop|microscop|spectrometr|chromatograph|imaging|"
                     r"analysis|milling|sintering|annealing|calorimetr|titration|polishing", re.I)
_ACR_DS = re.compile(r"dataset|cohort|database|registry|corpus|biobank", re.I)


_LEAD_WORDS = set("""by with using via of for in on at from and or a an the our their this
these those that which was were is are as compared relative here we report reported prepared prepare
prepares synthesised synthesized synthesizes fabricated fabricate produces produced made called termed
named denoted denote defined define define abbreviation abbreviated obtained consists consisting
namely""".split())


def _strip_lead(phrase):
    toks = phrase.strip().split()[-6:]
    while toks and toks[0].lower().strip(",;:") in _LEAD_WORDS:
        toks = toks[1:]
    out = " ".join(toks)
    # "argyrodite Li6PS5Cl (LPSC)" defines LPSC as the formula, not the phrase
    m = _FORMULA_RE.search(out)
    if m and m.end() == len(out):
        # an abbreviation attached to "argyrodite Li6PS5Cl" names the formula itself
        out = m.group(0)
    return out


def _gazetteer(bundle):
    """Per-paper acronym definitions, plus a corpus-wide map. Evidence for alias merges,
    not world knowledge: an abbreviation only exists if the text defines it."""
    gaz, gaz_all = {}, {}
    for p in bundle.papers:
        g = {}
        for q in bundle.paragraphs_of(p["source_id"]):
            for m in re.finditer(r"\b([A-Za-z][A-Za-z0-9\-]+(?:\s+[A-Za-z0-9\-]+){0,5})\s*"
                                 r"\(([A-Z][A-Z0-9\-]{1,9})\)", q["text"]):
                exp = _strip_lead(m.group(1))
                if exp and 1 <= len(exp.split()) <= 6:
                    g.setdefault(m.group(2), {"expansion": exp,
                                              "paragraph_id": q["paragraph_id"]})
            for m in re.finditer(r"\b([A-Z][A-Z0-9\-]{1,9})\s*\(([A-Za-z][A-Za-z0-9\-]+"
                                 r"(?:\s+[A-Za-z0-9\-]+){0,5})\)", q["text"]):
                exp = _strip_lead(m.group(2))
                if exp and 1 <= len(exp.split()) <= 6:
                    g.setdefault(m.group(1), {"expansion": exp,
                                              "paragraph_id": q["paragraph_id"]})
        gaz[p["source_id"]] = g
        for k, v in g.items():
            gaz_all.setdefault(k, v)
    return gaz, gaz_all


_LEAD_VERBS = set("""used using use uses employ employed employing applied apply applies
applying proposed propose proposes developed develop develops presented present introduces introduce
introduced reported report reports measured measure measures obtained obtain obtains achieved achieve
showed shown show demonstrated demonstrate designed design designs built build adopted adopt prepared
prepare prepares described describe describes investigated investigate examined examine assessed assess
evaluated evaluate compared compare combined combine integrated integrate implemented implement""".split())


def _trim_np(s):
    if re.match(r"^\s*(?:that|which|whether|how|why|what|when|where)\b", s, re.I):
        return ""
    s = re.sub(r"^\s*(?:the|a|an|this|these|those|our|their|its|his|her|such|both|all|each)\s+", "", s, flags=re.I)
    s = re.sub(r"\s+(?:that|which|who|is|are|was|were|and|or|with|for|in|on|by|to|of|from|as|than|"
               r"can|could|may|might|will|would|has|have|had|using|used|based)\b.*$", "", s, flags=re.I)
    s = s.strip(" \t,;:.()[]'\"")
    toks = s.split()
    while toks and toks[0].lower().strip(",;:") in _LEAD_VERBS:
        toks = toks[1:]
    return " ".join(toks)


def _accept_surface(s, maxlen=80, maxtok=None):
    if not s:
        return False
    s = s.strip()
    if len(s) < 2 or len(s) > maxlen:
        return False
    toks = s.split()
    if not toks or len(toks) > (maxtok or max(8, maxlen // 5)):
        return False
    if norm_key(s) in ("", "the", "this", "these", "we", "it"):
        return False
    if norm_key(s) in GENERIC_HEADS:
        return False
    if all(t.lower() in _STOP for t in toks):
        return False
    if re.fullmatch(r"[\d\s.,%\-]+", s):
        return False
    return True


class _MentionSink(object):
    def __init__(self):
        self.items = []
        self._seen = set()

    def add(self, paper_id, para, etype, surface, start, end, near=None, **kw):
        surface = surface.strip()
        if not _accept_surface(surface, maxlen=kw.pop("maxlen", 80)):
            return None
        # snap span to the exact surface occurrence, preferring the hinted offset so
        # that a mention stays inside the sentence it was extracted from
        if start is None or end is None or para["text"][start:end] != surface:
            idx = -1
            if near is not None:
                idx = para["text"].find(surface, max(0, near))
            if idx < 0:
                idx = para["text"].find(surface)
            if idx < 0:
                m2 = re.search(re.escape(surface), para["text"], re.I)
                if not m2:
                    return None
                start, end = m2.start(), m2.end()
                surface = para["text"][start:end]
            else:
                start, end = idx, idx + len(surface)
        key = (paper_id, para["paragraph_id"], etype, norm_key(surface), start)
        if key in self._seen:
            return None
        self._seen.add(key)
        m = {
            "paper_id": paper_id,
            "paragraph_id": para["paragraph_id"],
            "section": para.get("section"),
            "type": etype,
            "surface": surface,
            "span": [start, end],
            "quote": window_quote(para["text"], start, end),
            "paragraph_kind": para.get("kind"),
            "position_kind": para.get("position_kind"),
        }
        m.update(kw)
        self.items.append(m)
        return m


def _sentence_of(para, start):
    for s, e in split_sentences(para["text"]):
        if s <= start < e:
            return para["text"][s:e], s, e
    return para["text"], 0, len(para["text"])


def _extract_from_paragraph(bundle, paper, para, gaz, sink):
    text = para["text"]
    if (len(text) < 300 and _REF_LIKE.match(text)) or \
            (len(text) < 200 and text.count("doi:") + text.count("http") >= 1):
        return
    pid = paper["source_id"]

    # --- chemical formulas -> Material
    for m in _FORMULA_RE.finditer(text):
        sink.add(pid, para, "Material", m.group(0), m.start(), m.end(),
                 extraction="formula")

    # --- "we propose/use X" -> Method
    pat_verb = re.compile(_SELF + r"\s+(?:also\s+)?" + _VERB + r"\s+(?:a|an|the|our)?\s*"
                          r"([A-Za-z][A-Za-z0-9\-\.\+/ ]{2,60})", re.I)
    for m in pat_verb.finditer(text):
        np_ = _trim_np(m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(1))
        if np_:
            sink.add(pid, para, "Method", np_, None, None, near=m.start(), extraction="verb_pattern")

    # --- NP + head noun -> Method
    pat_head = re.compile(r"\b((?:[A-Z][\w\-\.\+]*|[a-z][\w\-]*)(?:\s+[\w\-]{2,}){0,3})\s+(" + _HEAD + r")\b")
    for m in pat_head.finditer(text):
        np_ = _trim_np(m.group(1))
        if np_:
            sink.add(pid, para, "Method", np_ + " " + m.group(2), None, None,
                     near=m.start(1), extraction="head_noun")

    # --- acronym before/after a head noun, e.g. "GNN model"
    # --- dataset / benchmark
    pat_ds = re.compile(r"\b((?:the\s+)?[A-Z][A-Za-z0-9\-]*(?:\s+[A-Z][A-Za-z0-9\-]*){0,4})\s+"
                        r"(?:dataset|benchmark|corpus|database|registry|cohort|library)\b")
    for m in pat_ds.finditer(text):
        np_ = _trim_np(m.group(1))
        if np_ and norm_key(np_) not in ("the", "this", "our"):
            sink.add(pid, para, "Dataset", np_, None, None, near=m.start(1), extraction="dataset_np")
    for m in re.finditer(r"\b(?:dataset|benchmark|corpus|database|cohort)\s+(?:called|named|termed|"
                         r"referred to as)\s+([A-Z][\w\-\.]{1,40})", text):
        sink.add(pid, para, "Dataset", m.group(1), None, None, near=m.start(1), extraction="dataset_named")

    # --- task
    pat_task = re.compile(r"\b([a-z][a-z\-]*(?:\s+[a-z][a-z\-]*){0,2}\s+"
                          r"(?:prediction|classification|detection|segmentation|regression|"
                          r"estimation|generation|retrieval|ranking|translation|summarization|"
                          r"recognition|diagnosis|screening|profiling|identification|annotation))\b")
    for m in pat_task.finditer(text):
        # the pattern is deliberately loose (lowercase words plus a task head noun),
        # which lets it start on a conjunction or a relative pronoun: "which makes
        # phase identification". Trim first, and drop it when nothing is left.
        np_ = _trim_np(m.group(1))
        if np_ and len(np_.split()) <= 4:
            sink.add(pid, para, "Task", np_, None, None, near=m.start(1), extraction="task_np")
    for m in re.finditer(r"\b(?:task|problem)\s+of\s+([a-z][a-z\-]*(?:\s+[a-z][a-z\-]*){0,3})", text):
        np_ = _trim_np(m.group(1))
        if np_ and len(np_.split()) <= 4:
            sink.add(pid, para, "Task", np_, None, None, near=m.start(1), extraction="task_of")

    # --- metric + value
    for m in _METRIC_RE.finditer(text):
        tail = text[m.end():m.end() + 30]
        vm = re.match(r"\s*(?:of|=|:|was|were|is|are|reached|achieved|attained|reported at|"
                      r"stood at|exceeded|exceeds|amounted to|corresponds to|decreased to|"
                      r"increased to|dropped to|rose to|fell to|reduced to|improved to|"
                      r"limited to|obtained|recorded|yielded|gave|showed|exhibited|exhibits|"
                      r"measured|determined|estimated|calculated|approached|averaged)?\s*" + _NUM + r"\s*" + _UNIT + r"?", tail, re.I)
        val = unit = None
        if vm:
            val = vm.group(1).replace(" ", "")
            unit = (vm.group(2) or "").strip() or None
        else:
            # the value may sit later in the same sentence ("conductivity of Li6PS5Cl
            # by EIS and obtained 2.4 mS cm-1"): only accept a number that carries a
            # unit, so a bare integer is never mistaken for a measurement
            _sent, s0, _e = _sentence_of(para, m.start())
            seg = text[m.end():s0 + len(_sent)][:120]
            m3 = re.search(_NUM + r"\s*(" + _UNIT + r")", seg, re.I)
            if m3 and m3.start() < 80:
                val = m3.group(1).replace(" ", "")
                unit = m3.group(2).strip()
        sink.add(pid, para, "Metric", m.group(0), m.start(), m.end(),
                 extraction="metric_lexicon", value=val, unit=unit,
                 value_span=[m.end() + vm.start(1), m.end() + vm.end(1)] if vm else None)

    # --- defined acronyms -> typed entity (Material / Method / Dataset only when the
    #     definition itself says so; an undefined all-caps token is not an entity)
    for m in _ACR_RE.finditer(text):
        tok = m.group(1)
        info = gaz.get(tok)
        if not info:
            continue
        exp = info["expansion"]
        etype = None
        if _ACR_DS.search(exp):
            etype = "Dataset"
        elif _ACR_ME.search(exp):
            etype = "Method"
        elif re.search(r"\d", exp) and len(exp.split()) <= 3 and not re.search(r"[a-z]{2,}", exp):
            etype = "Material"
        elif len(exp.split()) <= 2:
            etype = "Method"
        if etype:
            sink.add(pid, para, etype, tok, m.start(), m.end(), extraction="acronym_defined")

    # --- claim / conclusion
    claim_re = re.compile(
        r"\b(?:we|our (?:[\w\-]+\s+){0,2}(?:results?|findings?|data|analysis|measurements?|"
        r"observations?|experiments?|spectra|images|curves|patterns|profiles|signals)|"
        r"this (?:study|work|paper)|these (?:findings|results|data)|"
        r"the results?|[A-Z][a-z]+\s+et\s+al\.|the original (?:report|study|paper|work)|"
        r"(?:previous|prior|earlier)\s+(?:work|studies|reports?))\s+"
        r"(?:[\w\-]+\s+){0,4}?(?:show(?:s|ed|n)?|demonstrat(?:e|es|ed|ing)|"
        r"indicat(?:e|es|ed|ing)|suggest(?:s|ed|ing)?|find(?:s|ings)?|found|"
        r"conclud(?:e|es|ed|ing)|report(?:s|ed|ing)?|observ(?:e|es|ed|ing)|"
        r"propos(?:e|es|ed|ing)|attribut(?:e|es|ed|ing)|hypothesi[sz](?:e|es|ed|ing)|"
        r"argu(?:e|es|ed|ing)|estimates?)\b", re.I)
    for s, e in split_sentences(text):
        sent = text[s:e]
        if not claim_re.search(sent):
            continue
        if len(sent) > 400:
            continue
        core = re.sub(r"^(?:however|moreover|furthermore|in addition|therefore|thus|overall|interestingly)[,\s]+",
                      "", sent.strip(), flags=re.I)
        sink.add(pid, para, "Conclusion", core.strip(), None, None, near=s, maxlen=320,
                 extraction="claim_sentence",
                 attribution="cited" if _CITE_CUE.search(sent) else "self",
                 hedged=bool(_HEDGE_CUE.search(sent)))

    # --- cited external work
    for m in re.finditer(r"\b([A-Z][a-z]+(?:\s+(?:and|&)\s+[A-Z][a-z]+)?)\s+et\s+al\.?", text):
        sink.add(pid, para, "ExternalWork", m.group(1) + " et al.", None, None, near=m.start(1),
                 extraction="citation_etal")
    for m in re.finditer(r"\(([A-Z][A-Za-z\-]+)(?:\s+et\s+al\.?)?,\s*((?:19|20)\d{2})[a-z]?\)", text):
        sink.add(pid, para, "ExternalWork", "%s %s" % (m.group(1), m.group(2)),
                 None, None, near=m.start(1), extraction="citation_apa")

    # --- authors of this paper, when named in the text
    for name in paper.get("authors") or []:
        fam = name.split()[-1] if name.split() else ""
        if not fam or len(fam) < 3:
            continue
        m2 = re.search(r"\b%s\b" % re.escape(fam), text)
        if m2:
            sink.add(pid, para, "Researcher", m2.group(0), m2.start(), m2.end(),
                     extraction="author_manifest", declared_name=name)


def extract_mentions(bundle):
    sink = _MentionSink()
    gaz, gaz_all = _gazetteer(bundle)
    for p in bundle.papers:
        for q in bundle.paragraphs_of(p["source_id"]):
            _extract_from_paragraph(bundle, p, q, gaz_all, sink)
    return sink.items, gaz


def _conditions(text, base_start):
    out = []
    for rx, ctype in _COND_RE:
        for m in rx.finditer(text):
            out.append({"type": ctype, "text": m.group(0).strip(),
                        "span": [base_start + m.start(), base_start + m.end()]})
    return out[:6]
