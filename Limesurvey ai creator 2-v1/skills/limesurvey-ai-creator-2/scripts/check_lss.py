#!/usr/bin/env python3
"""Audit a .lss file (legacy or modern layout) before handing it to the user.

Usage:  python check_lss.py survey.lss [--expect-questions N] [--expect-min-groups N]
                                     [--one-question-per-group] [--numeric-codes]

--one-question-per-group  ERROR unless every group holds exactly one question
--numeric-codes           ERROR unless answer codes are 1,2,3... (None = 99, last) and checkbox
                          items are numbered the same way, with the exclusive-None attribute set

Exit code 0 = no errors (warnings may still be printed), 1 = errors found.
Checks: well-formed XML, groups/questions present, empty or duplicate text,
placeholder options, choice/array questions missing answers or subquestions,
single-group layout, over-use of mandatory, and logic expressions that refer
to question codes that do not exist.
"""
import os
import re
import sys
import collections
import difflib
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_lss import TYPES  # noqa: E402

PLACEHOLDER = re.compile(
    r"^\s*(option|item|choice|answer|row|column|sub\s*question|label|text)\s*[-_#:]?\s*\d+\s*$", re.I)
KEYWORDS = {"and", "or", "not", "true", "false", "naok", "if", "eq", "ne", "lt", "le",
            "gt", "ge", "lte", "gte", "is", "in"}


def rows(root, tag):
    node = root.find(tag)
    if node is None or node.find("rows") is None:
        return []
    return [{c.tag: (c.text or "") for c in r} for r in node.find("rows")]


def refs(expr):
    expr = re.sub(r"'[^']*'|\"[^\"]*\"", " ", expr or "")
    out = set()
    for m in re.finditer(r"(?<![\w.:])([A-Za-z][A-Za-z0-9_]*)(\.[A-Za-z]+)?(?![\w])(\s*\()?", expr):
        name, _suffix, call = m.group(1), m.group(2), m.group(3)
        if call or name.lower() in KEYWORDS:
            continue
        out.add(name.split("_")[0])
    return out


def main():
    argv = sys.argv[1:]
    opts = {}
    one_per_group = "--one-question-per-group" in argv
    numeric_codes = "--numeric-codes" in argv
    argv = [a for a in argv if a not in ("--one-question-per-group", "--numeric-codes")]
    for flag in ("--expect-questions", "--expect-min-groups"):
        if flag in argv:
            i = argv.index(flag)
            try:
                opts[flag] = int(argv[i + 1])
            except (IndexError, ValueError):
                sys.exit("%s needs a number" % flag)
            del argv[i:i + 2]
    if len(argv) != 1:
        sys.exit(__doc__)
    path = argv[0]
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        sys.exit("ERROR: cannot parse %s: %s" % (path, e))

    errors, warnings = [], []
    groups = rows(root, "groups")
    allq = rows(root, "questions")
    subs = rows(root, "subquestions")
    answers = rows(root, "answers")

    # Modern layout keeps text in *_l10ns tables; fold it in when present.
    l10n = {r.get("qid"): r for r in rows(root, "question_l10ns")}
    a_l10n = {r.get("aid"): r.get("answer", "") for r in rows(root, "answer_l10ns")}
    g_l10n = {r.get("gid"): r.get("group_name", "") for r in rows(root, "group_l10ns")}
    for a in answers:
        if not a.get("answer") and a.get("aid") in a_l10n:
            a["answer"] = a_l10n[a["aid"]]
    for g in groups:
        if not g.get("group_name") and g.get("gid") in g_l10n:
            g["group_name"] = g_l10n[g["gid"]]
    main_q = [q for q in allq if q.get("parent_qid", "0") in ("0", "")]
    sub_q = [q for q in allq if q.get("parent_qid", "0") not in ("0", "")] + subs
    for x in sub_q:
        if not x.get("question") and x.get("qid") in l10n:
            x["question"] = l10n[x["qid"]].get("question", "")
    if not main_q:
        errors.append("no questions found")
    exp_q = opts.get("--expect-questions")
    if exp_q is not None and len(main_q) != exp_q:
        errors.append("expected exactly %d questions, file has %d" % (exp_q, len(main_q)))
    exp_g = opts.get("--expect-min-groups")
    if exp_g is not None and len(groups) < exp_g:
        errors.append("expected at least %d groups, file has %d" % (exp_g, len(groups)))

    gname = {g["gid"]: (g.get("group_name") or "").strip() for g in groups}
    per_group = collections.Counter(q.get("gid") for q in main_q)
    ans_by_q = collections.defaultdict(list)
    for a in answers:
        ans_by_q[a.get("qid")].append(a)
    sub_by_q = collections.defaultdict(list)
    for s in sub_q:
        sub_by_q[s.get("parent_qid")].append(s)

    codes, seen_text = {}, {}
    type_count = collections.Counter()
    mandatory = 0
    for q in main_q:
        code, t = q.get("title", ""), q.get("type", "")
        text = (q.get("question") or l10n.get(q.get("qid"), {}).get("question", "")).strip()
        type_count[t] += 1
        if code in codes:
            errors.append("duplicate question code %s" % code)
        codes[code] = q
        if t not in TYPES:
            errors.append("%s: unknown type '%s'" % (code, t))
            continue
        meta = TYPES[t]
        if not text:
            errors.append("%s: empty question text" % code)
        key = re.sub(r"\W+", " ", text.lower()).strip()
        if key and key in seen_text:
            warnings.append("%s repeats the text of %s" % (code, seen_text[key]))
        seen_text.setdefault(key, code)
        if q.get("mandatory") == "Y":
            mandatory += 1

        a = ans_by_q.get(q["qid"], [])
        scales = {x.get("scale_id", "0") for x in a}
        if meta["answers"] >= 1 and "0" not in scales:
            errors.append("%s (%s): has no answer options" % (code, meta["name"]))
        if meta["answers"] >= 2 and "1" not in scales:
            errors.append("%s (%s): missing second answer scale" % (code, meta["name"]))
        for x in a:
            if PLACEHOLDER.match(x.get("answer", "")) or not x.get("answer", "").strip():
                warnings.append("%s: placeholder/empty answer '%s'" % (code, x.get("answer", "")))
        sq = sub_by_q.get(q["qid"], [])
        sscales = {x.get("scale_id", "0") for x in sq}
        if meta["sub"] >= 1 and "0" not in sscales:
            errors.append("%s (%s): has no subquestions" % (code, meta["name"]))
        if meta["sub"] >= 2 and "1" not in sscales:
            errors.append("%s (%s): missing column labels" % (code, meta["name"]))
        for x in sq:
            if PLACEHOLDER.match(x.get("question", "")) or not x.get("question", "").strip():
                warnings.append("%s: placeholder/empty subquestion '%s'" % (code, x.get("question", "")))

    # Near-duplicate question text
    items = sorted(seen_text.items(), key=lambda kv: kv[1])
    near = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if difflib.SequenceMatcher(None, items[i][0], items[j][0]).ratio() > 0.85:
                near.append("%s and %s are nearly identical" % (items[i][1], items[j][1]))
    warnings.extend(near[:15])
    if len(near) > 15:
        warnings.append("... and %d more near-identical question pairs (first 15 shown): "
                        "the question wording is too repetitive" % (len(near) - 15))

    # Group-level checks
    if len(groups) == 1 and len(main_q) > 3:
        warnings.append("all %d questions are in ONE group (one page)" % len(main_q))
    names = [n.lower() for n in gname.values()]
    for g in groups:
        if not gname[g["gid"]]:
            warnings.append("group %s has no name" % g["gid"])
        if per_group.get(g["gid"], 0) == 0:
            warnings.append("group '%s' has no questions" % gname[g["gid"]])
    for n in {n for n in names if names.count(n) > 1}:
        warnings.append("duplicate group name '%s'" % n)
    if main_q and mandatory / len(main_q) > 0.8 and len(main_q) > 4:
        warnings.append("%d of %d questions are mandatory; consider relaxing" % (mandatory, len(main_q)))

    # Logic references
    known = set(codes)
    for q in main_q:
        exprs = [q.get("relevance", "")]
        if q.get("type") == "*":
            exprs.append(q.get("question", ""))
        for e in exprs:
            if e in ("", "1"):
                continue
            for r in sorted(refs(e) - known):
                warnings.append("%s: logic refers to unknown code '%s'" % (q.get("title"), r))
    for g in groups:
        for r in sorted(refs(g.get("grelevance", "")) - known):
            warnings.append("group '%s': logic refers to unknown code '%s'" % (gname[g["gid"]], r))

    # Layout / numbering checks requested by flags (additions)
    if one_per_group:
        for g in groups:
            if per_group.get(g["gid"], 0) != 1:
                errors.append("group '%s' holds %d questions; expected exactly 1"
                              % (gname[g["gid"]], per_group.get(g["gid"], 0)))
    if numeric_codes:
        attrs = collections.defaultdict(dict)
        for r in rows(root, "question_attributes"):
            attrs[r.get("qid")][r.get("attribute")] = r.get("value", "")

        def seq_ok(codes):
            """1..n, optionally followed by a single 99 at the end."""
            body = codes[:-1] if codes and codes[-1] == "99" else codes
            return body == [str(i) for i in range(1, len(body) + 1)]

        for q in main_q:
            code, t = q.get("title", ""), q.get("type", "")
            if t in ("L", "!", "O", "R", "F", "H", "1"):
                for scale in ("0", "1"):
                    sc = sorted((x for x in ans_by_q.get(q["qid"], []) if x.get("scale_id", "0") == scale),
                                key=lambda x: int(x.get("sortorder", "0") or 0))
                    cs = [x.get("code", "") for x in sc]
                    if cs and not seq_ok(cs):
                        errors.append("%s: answer codes %s are not 1,2,3... (None must be 99 and last)" % (code, cs))
            if t in ("M", "P"):
                sq = sorted(sub_by_q.get(q["qid"], []), key=lambda x: int(x.get("question_order", "0") or 0))
                cs = [x.get("title", "") for x in sq]
                if cs and not seq_ok(cs):
                    errors.append("%s: checkbox codes %s are not 1,2,3... (None must be 99 and last)" % (code, cs))
                if "99" in cs:
                    a = attrs.get(q["qid"], {})
                    if a.get("exclusive_option") != "99" and a.get("exclude_all_others") != "99":
                        errors.append("%s: None (99) exists but is not set as the exclusive option" % code)

    # Report
    print("File: %s" % path)
    print("Groups: %d | Questions: %d | Subquestions: %d | Answer options: %d"
          % (len(groups), len(main_q), len(sub_q), len(answers)))
    print("Layout: " + " | ".join("%s (%d)" % (gname[g["gid"]] or "?", per_group.get(g["gid"], 0)) for g in groups))
    print("Types:  " + ", ".join("%s x%d" % (TYPES.get(t, {}).get("name", t), n)
                                  for t, n in type_count.most_common()))
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:", e)
    print("RESULT: %s" % ("FAILED (%d errors)" % len(errors) if errors else "OK (%d warnings)" % len(warnings)))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
