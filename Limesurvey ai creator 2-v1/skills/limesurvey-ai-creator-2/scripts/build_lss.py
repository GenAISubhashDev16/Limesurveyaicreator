#!/usr/bin/env python3
"""Build a LimeSurvey survey-structure file (.lss) from a simple JSON spec.

Usage:
    python build_lss.py spec.json output.lss [--layout legacy|modern] [--db-version N] [--sid N]

--layout legacy (default): long-standing LSS layout (DBVersion 356). Questions, groups and
    answers carry a `language` column. LimeSurvey 3.x to 6.x import it (newer ones convert it).
--layout modern: LimeSurvey 5/6 layout (DBVersion 500) with *_l10ns tables and question themes.
    Use it if the legacy file is rejected on import.
"""
import argparse
import copy
import json
import random
import re
import sys
import xml.etree.ElementTree as ET

# --------------------------------------------------------------------------
# Question type metadata
#   answers: number of answer-option scales the type REQUIRES (0, 1 or 2)
#   sub:     number of subquestion scales the type REQUIRES (0, 1 or 2)
#   other:   whether the "Other" option is allowed
# --------------------------------------------------------------------------
TYPES = {
    "L": dict(name="List (radio)", answers=1, sub=0, other=True),
    "!": dict(name="List (dropdown)", answers=1, sub=0, other=True),
    "O": dict(name="List with comment", answers=1, sub=0, other=False),
    "M": dict(name="Multiple choice", answers=0, sub=1, other=True),
    "P": dict(name="Multiple choice with comments", answers=0, sub=1, other=True),
    "S": dict(name="Short free text", answers=0, sub=0, other=False),
    "T": dict(name="Long free text", answers=0, sub=0, other=False),
    "U": dict(name="Huge free text", answers=0, sub=0, other=False),
    "Y": dict(name="Yes/No", answers=0, sub=0, other=False),
    "G": dict(name="Gender", answers=0, sub=0, other=False),
    "N": dict(name="Numerical input", answers=0, sub=0, other=False),
    "K": dict(name="Multiple numerical input", answers=0, sub=1, other=False),
    "Q": dict(name="Multiple short text", answers=0, sub=1, other=False),
    "D": dict(name="Date/Time", answers=0, sub=0, other=False),
    "5": dict(name="5 point choice", answers=0, sub=0, other=False),
    "A": dict(name="Array (5 point)", answers=0, sub=1, other=False),
    "B": dict(name="Array (10 point)", answers=0, sub=1, other=False),
    "C": dict(name="Array (Yes/No/Uncertain)", answers=0, sub=1, other=False),
    "E": dict(name="Array (Increase/Same/Decrease)", answers=0, sub=1, other=False),
    "F": dict(name="Array (flexible labels)", answers=1, sub=1, other=False),
    "H": dict(name="Array by column", answers=1, sub=1, other=False),
    ";": dict(name="Array (texts)", answers=0, sub=2, other=False),
    ":": dict(name="Array (numbers)", answers=0, sub=2, other=False),
    "1": dict(name="Array dual scale", answers=2, sub=1, other=False),
    "R": dict(name="Ranking", answers=1, sub=0, other=False),
    "X": dict(name="Text display", answers=0, sub=0, other=False),
    "*": dict(name="Equation", answers=0, sub=0, other=False),
    "|": dict(name="File upload", answers=0, sub=0, other=False),
    "I": dict(name="Language switch", answers=0, sub=0, other=False),
}

ALIASES = {
    "single_choice": "L", "radio": "L", "list": "L",
    "dropdown": "!", "list_dropdown": "!",
    "list_comment": "O", "list_with_comment": "O",
    "multiple_choice": "M", "checkbox": "M", "multi": "M",
    "multiple_choice_comments": "P",
    "multi_short_text": "Q",
    "short_text": "S", "text": "S",
    "long_text": "T", "paragraph": "T", "huge_text": "U",
    "yes_no": "Y", "gender": "G",
    "numeric": "N", "number": "N", "numerical": "N",
    "multiple_numeric": "K", "multiple_short_text": "Q",
    "date": "D", "datetime": "D",
    "five_point": "5", "5_point": "5",
    "array_5": "A", "array_10": "B",
    "array_yes_no_uncertain": "C", "array_increase_same_decrease": "E",
    "array": "F", "likert": "F", "matrix": "F", "array_flexible": "F",
    "array_by_column": "H",
    "array_texts": ";", "array_numbers": ":",
    "dual_scale": "1", "array_dual_scale": "1",
    "ranking": "R", "rank": "R",
    "text_display": "X", "display": "X", "info": "X",
    "equation": "*", "file_upload": "|", "language_switch": "I",
}

# Question theme names used by the modern (LimeSurvey 5/6) layout.
THEMES = {
    "L": "listradio", "!": "list_dropdown", "O": "list_with_comment", "M": "multiplechoice",
    "P": "multiplechoice_with_comments", "S": "shortfreetext", "T": "longfreetext",
    "U": "hugefreetext", "Y": "yesno", "G": "gender", "N": "numerical", "K": "multiplenumeric",
    "Q": "multipleshorttext", "D": "date", "5": "5pointchoice", "A": "arrays/5point",
    "B": "arrays/10point", "C": "arrays/yesnouncertain", "E": "arrays/increasesamedecrease",
    "F": "arrays/array", "H": "arrays/column", ";": "arrays/texts", ":": "arrays/numbers",
    "1": "arrays/dualscale", "R": "ranking", "X": "boilerplate", "*": "equation",
    "|": "upload_files", "I": "language",
}

RE_QCODE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,19}$")
RE_SUBCODE = re.compile(r"^[A-Za-z0-9]{1,20}$")
RE_ANSCODE = re.compile(r"^[A-Za-z0-9]{1,5}$")
RE_LANG = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")


class SpecError(Exception):
    pass


# --------------------------------------------------------------------------
# XML helpers
# --------------------------------------------------------------------------
def cdata(value):
    s = "" if value is None else str(value)
    return "<![CDATA[" + s.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def yn(value, default="N"):
    if value is None:
        return default
    if isinstance(value, str):
        return "Y" if value.strip().upper() in ("Y", "YES", "TRUE", "1") else "N"
    return "Y" if value else "N"


def table(name, rows):
    if not rows:
        return ""
    fields = list(rows[0].keys())
    out = [" <%s>\n  <fields>\n" % name]
    out += ["   <fieldname>%s</fieldname>\n" % f for f in fields]
    out.append("  </fields>\n  <rows>\n")
    for r in rows:
        out.append("   <row>\n")
        for f in fields:
            out.append("    <%s>%s</%s>\n" % (f, cdata(r.get(f, "")), f))
        out.append("   </row>\n")
    out.append("  </rows>\n </%s>\n" % name)
    return "".join(out)


# --------------------------------------------------------------------------
# Spec normalisation / validation
# --------------------------------------------------------------------------
def norm_items(items, prefix, width, label, errors, code_re):
    """Accept ["text", ...] or [{"code":..,"text":..}, ...]; return list of dicts."""
    result, seen = [], set()
    for i, it in enumerate(items or [], start=1):
        if isinstance(it, str):
            it = {"text": it}
        elif not isinstance(it, dict):
            errors.append("%s item %d must be a string or object" % (label, i))
            continue
        code = str(it.get("code") or ("%s%0*d" % (prefix, width, i)))
        if not code_re.match(code):
            errors.append("%s: invalid code '%s'" % (label, code))
        if code in seen:
            errors.append("%s: duplicate code '%s'" % (label, code))
        seen.add(code)
        text = it.get("text")
        if text is None or str(text).strip() == "":
            errors.append("%s: item '%s' has no text" % (label, code))
        result.append({"code": code, "text": str(text or ""),
                       "assessment": it.get("assessment", 0)})
    return result


def resolve_type(raw):
    t = str(raw).strip()
    if t in TYPES:
        return t
    key = t.lower().replace(" ", "_").replace("-", "_")
    if key in ALIASES:
        return ALIASES[key]
    raise SpecError("Unknown question type '%s'" % raw)


def attr_value(v):
    if isinstance(v, bool):
        return "1" if v else "0"
    return str(v)


def pick(row, keys):
    return {k: row.get(k, "") for k in keys}


def serialize_modern(db_version, lang, sid, group_rows, question_rows, sub_rows,
                     answer_rows, attr_rows, survey_row, lang_row):
    """LimeSurvey 5/6 layout: texts live in *_l10ns tables, questions carry a theme name."""
    q_keys = ["qid", "parent_qid", "sid", "gid", "type", "title", "preg", "other", "mandatory",
              "encrypted", "question_order", "scale_id", "same_default", "relevance"]
    groups, group_l10n = [], []
    for g in group_rows:
        groups.append(dict(gid=g["gid"], sid=sid, group_order=g["group_order"] - 1,
                           randomization_group=g["randomization_group"], grelevance=g["grelevance"]))
        group_l10n.append(dict(gid=g["gid"], group_name=g["group_name"],
                               description=g["description"], language=lang))
    questions, subs, q_l10n = [], [], []
    for q in question_rows:
        row = pick(q, q_keys)
        row.update(encrypted="N", question_order=q["question_order"] - 1,
                   question_theme_name=THEMES.get(q["type"], ""))
        questions.append(row)
        q_l10n.append(dict(qid=q["qid"], question=q["question"], help=q["help"],
                           script="", language=lang))
    for q in sub_rows:
        row = pick(q, q_keys)
        row.update(encrypted="N", question_order=q["question_order"] - 1)
        subs.append(row)
        q_l10n.append(dict(qid=q["qid"], question=q["question"], help="", script="", language=lang))
    answers, a_l10n = [], []
    for aid, a in enumerate(answer_rows, start=1):
        answers.append(dict(aid=aid, qid=a["qid"], code=a["code"], sortorder=a["sortorder"],
                            assessment_value=a["assessment_value"], scale_id=a["scale_id"]))
        a_l10n.append(dict(aid=aid, answer=a["answer"], language=lang))
    s_keys = ["sid", "active", "anonymized", "format", "savetimings", "language",
              "additional_languages", "datestamp", "allowsave", "allowprev", "showxquestions",
              "showgroupinfo", "showqnumcode", "showwelcome", "showprogress", "questionindex"]
    parts = ['<?xml version="1.0" encoding="UTF-8"?>\n<document>\n',
             " <LimeSurveyDocType>Survey</LimeSurveyDocType>\n",
             " <DBVersion>%s</DBVersion>\n" % db_version,
             " <languages>\n  <language>%s</language>\n </languages>\n" % lang,
             table("groups", groups), table("group_l10ns", group_l10n),
             table("questions", questions), table("subquestions", subs),
             table("answers", answers), table("answer_l10ns", a_l10n),
             table("question_l10ns", q_l10n), table("question_attributes", attr_rows),
             table("surveys", [pick(survey_row, s_keys)]),
             table("surveys_languagesettings", [lang_row]),
             "</document>\n"]
    return "".join(parts)


# --------------------------------------------------------------------------
# Spec normalisation (additions): one question per group, numeric answer codes
# (1, 2, 3 ...) and a "None" option with code 99.
#
# settings (all optional):
#   group_per_question  true (default)  every question gets its own group = its own page
#   numeric_codes       true (default)  answer codes become 1,2,3... and None 99 (explicit codes are replaced)
#   auto_none           true (default)  multiple-choice (M/P) gets a "None" (99) option automatically
#   none_label          text of the None option (default: by language, "None" in English)
# per question:  "none_option": true  adds None (99) to L ! O M P;   false  suppresses it
# --------------------------------------------------------------------------
NONE_CODE = "99"
NONE_RE = re.compile(
    r"^\s*(none|none of (the )?(above|these|them)|none of the options|no one|nothing|nobody|"
    r"कोई नहीं|कोई भी नहीं|इनमें से कोई नहीं|उपरोक्त में से कोई नहीं|"
    r"ninguno|ninguna|ninguno de los anteriores|aucun|aucune|keine|keiner|nessuno|"
    r"nenhum|nenhuma|لا شيء|لا أحد|کوئی نہیں)\s*[.!]?\s*$", re.I)
NONE_LABELS = {"en": "None", "hi": "कोई नहीं", "es": "Ninguno", "fr": "Aucun", "de": "Keine",
               "pt": "Nenhum", "it": "Nessuno", "ar": "لا شيء", "ur": "کوئی نہیں"}
NONE_TYPES = ("L", "!", "O", "M", "P")          # types that may carry a None (99) item
OPTION_TYPES = ("L", "!", "O", "R", "F", "H", "1")   # types whose `options` get numbered
SUB_NUMBER_TYPES = ("M", "P")                    # types whose `subquestions` (checkbox items) get numbered


def _truthy(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "y", "yes", "true", "on")
    return bool(v)


def _renumber(items, numeric, handle_none, add_none, label):
    """Number items 1..n; move a None item to the end with code 99.
    With numeric=True explicit codes are replaced too (the house rule is 1,2,3 ... and None = 99).
    Returns (items, none_code or None, none_was_added, explicit_codes_replaced)."""
    out, none_item, replaced = [], None, False
    for it in items or []:
        if isinstance(it, str):
            d = {"text": it}
        elif isinstance(it, dict):
            d = dict(it)
        else:
            out.append(it)          # invalid item: let the normal validation report it
            continue
        txt = str(d.get("text") or "").strip()
        if handle_none and (str(d.get("code") or "") == NONE_CODE or NONE_RE.match(txt)):
            if none_item is None:
                none_item = d
            continue
        out.append(d)
    if numeric:
        for i, d in enumerate(out, start=1):
            if isinstance(d, dict):
                if d.get("code") and str(d["code"]) != str(i):
                    replaced = True
                d["code"] = str(i)
    added = False
    if handle_none:
        if none_item is None and add_none:
            none_item, added = {"text": label}, True
        if none_item is not None:
            if numeric:
                if none_item.get("code") and str(none_item["code"]) != NONE_CODE:
                    replaced = True
                none_item["code"] = NONE_CODE
            elif not none_item.get("code"):
                none_item["code"] = NONE_CODE
            out.append(none_item)
            return out, str(none_item["code"]), added, replaced
    return out, None, False, replaced


def normalize_spec(spec):
    """Return a normalised deep copy of the spec (idempotent). See the block comment above."""
    if spec.get("_normalized"):
        return spec
    spec = copy.deepcopy(spec)
    st = spec.get("settings")
    if not isinstance(st, dict):
        st = {}
    spec["settings"] = st
    numeric = _truthy(st.get("numeric_codes", True))
    per_q = _truthy(st.get("group_per_question", True))
    auto_none = _truthy(st.get("auto_none", True))
    lang = str(spec.get("language", "en"))
    label = st.get("none_label") or NONE_LABELS.get(lang) or NONE_LABELS.get(lang.split("-")[0]) or "None"
    notes = []

    groups_in = spec.get("groups")
    if not isinstance(groups_in, list):
        spec["_normalized"], spec["_per_question"], spec["_notes"] = True, False, notes
        return spec

    used = set()
    for g in groups_in:
        if isinstance(g, dict):
            for q in g.get("questions") or []:
                if isinstance(q, dict) and q.get("code"):
                    used.add(str(q["code"]))
    auto_q = 0
    new_groups = []

    for g in groups_in:
        if not isinstance(g, dict):
            new_groups.append(g)
            continue
        qs = g.get("questions") or []
        section = str(g.get("name") or "")
        for q in qs:
            if not isinstance(q, dict):
                continue
            try:
                qtype = resolve_type(q.get("type", ""))
            except SpecError:
                qtype = None

            none_code = None
            if qtype in OPTION_TYPES and q.get("options") is not None:
                handle = qtype in NONE_TYPES
                want = _truthy(q.get("none_option", False))   # single-choice lists: only when asked for
                q["options"], none_code, added, repl = _renumber(q["options"], numeric, handle, want, label)
                if added:
                    q["_none_added"] = True
                if qtype == "1" and q.get("options2") is not None:
                    q["options2"], _, _, repl2 = _renumber(q["options2"], numeric, False, False, label)
                    repl = repl or repl2
                if repl:
                    q["_codes_replaced"] = True
            if qtype in SUB_NUMBER_TYPES and q.get("subquestions") is not None:
                if "none_option" in q:
                    add = _truthy(q["none_option"])
                else:
                    add = auto_none
                q["subquestions"], none_code, added, repl = _renumber(q["subquestions"], numeric, True, add, label)
                if added:
                    q["_none_added"] = True
                if repl:
                    q["_codes_replaced"] = True

            # exclusive "None" for checkbox questions (new name + legacy name, so any LimeSurvey version works)
            if qtype in SUB_NUMBER_TYPES:
                attrs = dict(q.get("attributes") or {})
                if none_code and numeric:
                    old_ex = attrs.get("exclusive_option", attrs.get("exclude_all_others"))
                    if old_ex is not None and str(old_ex) != none_code:
                        q["_codes_replaced"] = True      # a stale exclusive code was replaced
                    attrs["exclusive_option"] = attrs["exclude_all_others"] = none_code
                elif none_code and "exclusive_option" not in attrs and "exclude_all_others" not in attrs:
                    attrs["exclusive_option"] = attrs["exclude_all_others"] = none_code
                if "exclusive_option" in attrs and "exclude_all_others" not in attrs:
                    attrs["exclude_all_others"] = attrs["exclusive_option"]
                if "exclude_all_others" in attrs and "exclusive_option" not in attrs:
                    attrs["exclusive_option"] = attrs["exclude_all_others"]
                if attrs:
                    q["attributes"] = attrs
            if none_code and _truthy((q.get("attributes") or {}).get("random_order", False)):
                q["attributes"] = dict(q.get("attributes") or {})
                q["attributes"].setdefault("keep_codes_order", none_code)

            if per_q and not q.get("code"):
                while True:
                    auto_q += 1
                    cand = "Q%03d" % auto_q
                    if cand not in used:
                        break
                q["code"] = cand
                used.add(cand)
            q["_section"] = section
            if q.pop("_none_added", False):
                notes.append("%s: added a None option (code %s)" % (q.get("code") or "a question", NONE_CODE))
            if q.pop("_codes_replaced", False):
                notes.append("%s: explicit answer/exclusive codes were replaced by 1,2,3... and None=99 "
                             "(numeric_codes is on); update any relevance that used the old codes"
                             % (q.get("code") or "a question"))

        if not per_q:
            new_groups.append(g)
            continue
        for q in qs:
            if not isinstance(q, dict):
                continue
            code = str(q.get("code"))
            if section and len(qs) == 1:
                gname = section
            elif section:
                gname = "%s - %s" % (section[:60], code)
            else:
                gname = code
            new_groups.append({"name": gname, "description": g.get("description", ""),
                               "relevance": g.get("relevance", ""), "questions": [q]})

    spec["groups"] = new_groups
    spec["_normalized"], spec["_per_question"], spec["_notes"] = True, per_q, notes
    return spec


def build(spec, db_version=None, sid=None, layout="legacy"):
    db_version = db_version or ("500" if layout == "modern" else "356")
    spec = normalize_spec(spec)
    errors, warnings = [], []
    lang = spec.get("language", "en")
    title = spec.get("title", "").strip()
    if not RE_LANG.match(str(lang)):
        errors.append("Invalid language code '%s' (use e.g. en, hi, es, fr, ar, pt-BR)" % lang)
    if not title:
        errors.append("Survey 'title' is required")
    groups_in = spec.get("groups") or []
    if not groups_in:
        errors.append("At least one group is required in 'groups'")

    sid = sid or random.randint(100000, 999999)
    st = spec.get("settings", {}) or {}

    used_qcodes = set()
    for g in groups_in:
        for q in g.get("questions", []):
            if q.get("code"):
                used_qcodes.add(str(q["code"]))

    group_rows, question_rows, sub_rows, answer_rows, attr_rows = [], [], [], [], []
    gid_counter = 0
    qid_counter = 0
    auto_q = 0
    seen_qcodes = set()

    for g_index, g in enumerate(groups_in, start=1):
        gid_counter += 1
        gid = gid_counter
        gname = g.get("name") or "Group %d" % g_index
        group_rows.append(dict(
            gid=gid, sid=sid, group_name=gname, group_order=g_index,
            description=g.get("description", ""), language=lang,
            randomization_group=g.get("randomization_group", ""),
            grelevance=g.get("relevance", "")))

        for q_index, q in enumerate(g.get("questions", []), start=1):
            where = "Group '%s' question %d" % (gname, q_index)
            try:
                qtype = resolve_type(q.get("type", ""))
            except SpecError as e:
                errors.append("%s: %s" % (where, e))
                continue
            meta = TYPES[qtype]

            code = q.get("code")
            if not code:
                while True:
                    auto_q += 1
                    code = "Q%03d" % auto_q
                    if code not in used_qcodes:
                        break
            code = str(code)
            where = "Question '%s'" % code
            if not RE_QCODE.match(code):
                errors.append("%s: code must start with a letter, be alphanumeric, max 20 chars" % where)
            if code in seen_qcodes:
                errors.append("%s: duplicate question code" % where)
            seen_qcodes.add(code)

            text = q.get("text", "")
            if not str(text).strip():
                errors.append("%s: 'text' is required" % where)

            qid_counter += 1
            qid = qid_counter

            # answers (scale 0 / 1)
            opts0 = norm_items(q.get("options"), "A", 1, where + " options", errors, RE_ANSCODE)
            opts1 = norm_items(q.get("options2"), "A", 1, where + " options2", errors, RE_ANSCODE)
            if meta["answers"] >= 1 and not opts0:
                errors.append("%s (type %s %s) requires 'options'" % (where, qtype, meta["name"]))
            if meta["answers"] >= 2 and not opts1:
                errors.append("%s (type %s) requires 'options2' (second scale)" % (where, qtype))
            if meta["answers"] == 0 and (opts0 or opts1):
                warnings.append("%s: type %s ignores 'options'" % (where, qtype))
                opts0, opts1 = [], []
            if meta["answers"] < 2 and opts1:
                warnings.append("%s: 'options2' ignored" % where)
                opts1 = []

            # subquestions (scale 0 = rows, scale 1 = columns)
            subs0 = norm_items(q.get("subquestions"), "SQ", 3, where + " subquestions", errors, RE_SUBCODE)
            subs1 = norm_items(q.get("columns"), "SQ", 3, where + " columns", errors, RE_SUBCODE)
            if meta["sub"] >= 1 and not subs0:
                errors.append("%s (type %s %s) requires 'subquestions'" % (where, qtype, meta["name"]))
            if meta["sub"] >= 2 and not subs1:
                errors.append("%s (type %s) requires 'columns' (column labels)" % (where, qtype))
            if meta["sub"] == 0 and (subs0 or subs1):
                warnings.append("%s: type %s ignores 'subquestions'" % (where, qtype))
                subs0, subs1 = [], []
            if meta["sub"] < 2 and subs1:
                warnings.append("%s: 'columns' ignored" % where)
                subs1 = []

            other = yn(q.get("other"))
            if other == "Y" and not meta["other"]:
                warnings.append("%s: 'other' not supported by type %s, ignored" % (where, qtype))
                other = "N"

            mand = q.get("mandatory", False)
            if isinstance(mand, str) and mand.lower() == "soft":
                mand = "S"
            else:
                mand = yn(mand)
            if qtype in ("X", "*", "I"):
                mand = "N"

            question_rows.append(dict(
                qid=qid, parent_qid=0, sid=sid, gid=gid, type=qtype, title=code,
                question=text, preg=q.get("validation_regex", ""),
                help=q.get("help", ""), other=other, mandatory=mand,
                question_order=q_index, language=lang, scale_id=0,
                same_default=0, relevance=q.get("relevance") or "1",
                modulename=""))

            for scale, items in ((0, opts0), (1, opts1)):
                for order, it in enumerate(items):
                    answer_rows.append(dict(
                        qid=qid, code=it["code"], answer=it["text"], sortorder=order + 1,
                        assessment_value=it["assessment"], language=lang, scale_id=scale))

            for scale, items in ((0, subs0), (1, subs1)):
                for order, it in enumerate(items):
                    qid_counter += 1
                    sub_rows.append(dict(
                        qid=qid_counter, parent_qid=qid, sid=sid, gid=gid, type="T",
                        title=it["code"], question=it["text"], preg="", help="",
                        other="N", mandatory="", question_order=order + 1, language=lang,
                        scale_id=scale, same_default=0, relevance="1", modulename=""))

            for k, v in (q.get("attributes") or {}).items():
                attr_rows.append(dict(qid=qid, attribute=k, value=attr_value(v)))

    total_q = len(question_rows)
    if len(group_rows) == 1 and total_q > 3:
        warnings.append("GROUPING: all %d questions are in ONE group (one page). "
                        "Split them into thematic groups unless the user asked for one group." % total_q)
    if groups_in and total_q == 0:
        errors.append("No valid questions found")

    if errors:
        raise SpecError("\n".join(errors))

    survey_row = dict(
        sid=sid, owner_id=1, admin=spec.get("admin", ""), active="N",
        adminemail=spec.get("admin_email", ""),
        anonymized=yn(st.get("anonymized")), faxto="",
        format=st.get("format", "G"), savetimings=yn(st.get("save_timings")),
        template=st.get("template", "vanilla"), language=lang,
        additional_languages="", datestamp=yn(st.get("datestamp")),
        usecookie="N", allowregister="N", allowsave=yn(st.get("allow_save", True), "Y"),
        autonumber_start=0, autoredirect="N",
        allowprev=yn(st.get("allow_prev", True), "Y"), printanswers="N",
        ipaddr=yn(st.get("ipaddr")), refurl="N", publicstatistics="N",
        publicgraphs="N", listpublic="N", htmlemail="Y", sendconfirmation="Y",
        tokenanswerspersistence="N", assessments="N", showxquestions="Y",
        showgroupinfo=st.get("show_group_info", "X" if spec.get("_per_question") else "B"), shownoanswer="Y",
        showqnumcode=st.get("show_qnum_code", "X"),
        showwelcome=yn(st.get("show_welcome", True), "Y"),
        showprogress=yn(st.get("show_progress", True), "Y"),
        questionindex=st.get("question_index", 0), navigationdelay=0,
        nokeyboard="N", alloweditaftercompletion="N")

    lang_row = dict(
        surveyls_survey_id=sid, surveyls_language=lang, surveyls_title=title,
        surveyls_description=spec.get("description", ""),
        surveyls_welcometext=spec.get("welcome", ""),
        surveyls_endtext=spec.get("end_message", ""),
        surveyls_url="", surveyls_urldescription="",
        surveyls_dateformat=st.get("date_format", 1), surveyls_numberformat=0)

    if layout == "modern":
        xml = serialize_modern(db_version, lang, sid, group_rows, question_rows, sub_rows,
                               answer_rows, attr_rows, survey_row, lang_row)
    else:
        parts = ['<?xml version="1.0" encoding="UTF-8"?>\n<document>\n',
                 " <LimeSurveyDocType>Survey</LimeSurveyDocType>\n",
                 " <DBVersion>%s</DBVersion>\n" % db_version,
                 " <languages>\n  <language>%s</language>\n </languages>\n" % lang,
                 table("answers", answer_rows),
                 table("groups", group_rows),
                 table("questions", question_rows),
                 table("subquestions", sub_rows),
                 table("question_attributes", attr_rows),
                 table("surveys", [survey_row]),
                 table("surveys_languagesettings", [lang_row]),
                 "</document>\n"]
        xml = "".join(parts)

    counts = {}
    for r in question_rows:
        counts[r["gid"]] = counts.get(r["gid"], 0) + 1
    layout_desc = ["%s (%d Q)" % (g["group_name"], counts.get(g["gid"], 0)) for g in group_rows]
    stats = dict(layout=layout_desc, sid=sid, groups=len(group_rows), questions=total_q,
                 subquestions=len(sub_rows), answers=len(answer_rows),
                 attributes=len(attr_rows), notes=spec.get("_notes", []))
    return xml, stats, warnings


def self_check(xml):
    """Re-parse the generated XML and verify cross references."""
    root = ET.fromstring(xml.encode("utf-8"))

    def rows(tag):
        node = root.find(tag)
        if node is None:
            return []
        return [{c.tag: (c.text or "") for c in r} for r in node.find("rows")]

    gids = {r["gid"] for r in rows("groups")}
    qids = {r["qid"] for r in rows("questions")}
    problems = []
    for r in rows("questions"):
        if r["gid"] not in gids:
            problems.append("question %s points to missing group %s" % (r["title"], r["gid"]))
    for r in rows("subquestions"):
        if r["parent_qid"] not in qids:
            problems.append("subquestion %s has missing parent" % r["title"])
    for r in rows("answers"):
        if r["qid"] not in qids:
            problems.append("answer %s has missing question" % r["code"])
    for r in rows("question_attributes"):
        if r["qid"] not in qids:
            problems.append("attribute %s has missing question" % r["attribute"])
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", help="path to JSON spec")
    ap.add_argument("output", help="path of .lss file to write")
    ap.add_argument("--layout", choices=["legacy", "modern"], default="legacy",
                    help="legacy (default, DBVersion 356) or modern (LimeSurvey 5/6, DBVersion 500)")
    ap.add_argument("--db-version", default=None,
                    help="override the DBVersion written in the file (legacy must stay below 400)")
    ap.add_argument("--sid", type=int, help="fixed survey id (default random 6-digit)")
    args = ap.parse_args()

    try:
        with open(args.spec, encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        sys.exit("Cannot read spec: %s" % e)

    try:
        xml, stats, warnings = build(spec, args.db_version, args.sid, args.layout)
    except SpecError as e:
        sys.exit("Spec errors:\n%s" % e)

    problems = []
    try:
        problems = self_check(xml)
    except ET.ParseError as e:
        sys.exit("Generated XML is not well-formed: %s" % e)
    if problems:
        sys.exit("Internal consistency problems:\n" + "\n".join(problems))

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(xml)

    for n in stats.get("notes", []):
        print("NOTE:", n)
    for w in warnings:
        print("WARNING:", w)
    print("Group layout: " + " | ".join("G%d %s" % (i, l) for i, l in enumerate(stats["layout"], 1)))
    print("OK: wrote %s  (%d groups, %d questions, %d subquestions, %d answer options, %d attributes)"
          % (args.output, stats["groups"], stats["questions"], stats["subquestions"],
             stats["answers"], stats["attributes"]))


if __name__ == "__main__":
    main()
