#!/usr/bin/env python3
"""
mediation_from_02a.py
=====================
Companion analysis for the Arabic-donor study. It reads the same 02a category-to-pages table and, for the
recipient languages of the chosen tiers, splits the pages documented as Arabic-origin by the relation under
which Wiktionary records them:

  direct      page is in "<R> terms borrowed from Arabic" (or an Arabic dialect) and in no "borrowed from <other language>" category
  dual        page is in the same set and also in a borrowing category with another source
  other_src   page is in "<R> terms derived from Arabic" (or from an Arabic dialect) but not in any borrowed-from-
              Arabic category, and is in a borrowing category whose source is another language
  unclassed   page is in "<R> terms derived from Arabic" only; no borrowing category with another source

It does not decide the historical route of a word. It shows under which relations the Arabic-origin material
of each recipient is recorded and which other source languages appear beside Arabic.

Usage (place this file next to arabic_contact_core.py; the extraction package is not modified):

  python mediation_from_02a.py --input 02a_category_to_pages.jsonl.gz ^
         --languages out_jwl_outward\\paper\\languages_all.csv --tiers A --output out_mediation

Output (in --output):
  mediation_by_recipient.csv   one row per recipient
  mediation_by_source.csv      recipient x other source language: pages in the three Arabic-related sets
  mediation_run.json           input path, records read, categories used, arguments

Standard library only.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arabic_contact_core as core  # noqa: E402

BORROW_PHRASES = ("terms borrowed", "learned borrowings", "semi-learned borrowings",
                  "unadapted borrowings", "adapted borrowings", "orthographic borrowings")
_REL_RE = re.compile(r"^(?P<rec>.+?) (?P<rel>(?:%s)|terms derived) from (?P<src>.+)$" % "|".join(re.escape(p) for p in BORROW_PHRASES))


def is_arabic_source(src):
    return src == "Arabic" or src.endswith(" Arabic")


def parse(cat, targets):
    m = _REL_RE.match(cat)
    if not m:
        return None
    rec = m.group("rec")
    if rec not in targets:
        return None
    return rec, ("derived" if m.group("rel") == "terms derived" else "borrowed"), m.group("src")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", "-i", required=True)
    ap.add_argument("--languages", required=True, help="paper/languages_all.csv of the official run")
    ap.add_argument("--tiers", default="A", help="comma-separated tiers to analyse (default A)")
    ap.add_argument("--output", "-o", default="out_mediation")
    a = ap.parse_args()

    tiers = {t.strip().upper() for t in a.tiers.split(",")}
    with open(a.languages, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    targets = {r["language"] for r in rows if r["tier"] in tiers and r["is_arabic_variety"] == "False"}
    if not targets:
        sys.exit("no recipients selected; check --languages and --tiers")
    print(f"recipients selected: {len(targets)} (tiers {','.join(sorted(tiers))})")

    def want(cat):
        return parse(cat, targets) is not None

    # per recipient: Arabic borrowed set, Arabic derived set (classical and dialect), other-source sets
    b_ar = defaultdict(set)
    d_ar = defaultdict(set)
    other = defaultdict(lambda: defaultdict(set))
    stats = {}
    used = 0
    for c in core.read_categories(a.input, lambda cat: True, stats, want=want):
        p = parse(c["category"], targets)
        if p is None:
            continue
        rec, kind, src = p
        ids = {pg.get("id") for pg in (c["pages"] or [])}
        used += 1
        if is_arabic_source(src):
            (b_ar if kind == "borrowed" else d_ar)[rec] |= ids
        elif kind == "borrowed":
            other[rec][src] |= ids
        # derived from a non-Arabic source is not used

    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    rows_out, rows_src = [], []
    for rec in sorted(targets):
        B, D = b_ar[rec], d_ar[rec]
        any_other = set().union(*other[rec].values()) if other[rec] else set()
        direct = B - any_other
        dual = B & any_other
        derived_only = D - B
        other_src = derived_only & any_other
        unclassed = derived_only - any_other
        top_dual = Counter({s: len(B & ids) for s, ids in other[rec].items() if B & ids}).most_common(3)
        top_oth = Counter({s: len(derived_only & ids) for s, ids in other[rec].items() if derived_only & ids}).most_common(3)
        union = len(B | D)
        rows_out.append({
            "language": rec, "borrowed_from_arabic": len(B), "derived_from_arabic": len(D),
            "union_arabic_related": union, "direct": len(direct), "dual": len(dual),
            "derived_only": len(derived_only), "other_src": len(other_src), "unclassed": len(unclassed),
            "share_other_src_of_union": round(len(other_src) / union, 4) if union else "",
            "share_dual_of_borrowed": round(len(dual) / len(B), 4) if B else "",
            "top_sources_dual": "; ".join(f"{s}:{n}" for s, n in top_dual),
            "top_sources_other_src": "; ".join(f"{s}:{n}" for s, n in top_oth)})
        for s, ids in other[rec].items():
            n_b, n_d = len(B & ids), len(derived_only & ids)
            if n_b or n_d:
                rows_src.append({"language": rec, "source": s, "pages_also_borrowed_from_arabic": n_b,
                                 "pages_derived_only_from_arabic": n_d})

    def write(name, rows):
        if not rows:
            return
        with open(out / name, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write("mediation_by_recipient.csv", rows_out)
    write("mediation_by_source.csv", sorted(rows_src, key=lambda r: (r["language"], -r["pages_derived_only_from_arabic"])))
    (out / "mediation_run.json").write_text(json.dumps({
        "input": str(a.input), "records_read": stats.get("records"), "records_parsed": stats.get("parsed"),
        "bad_lines": stats.get("bad_lines", 0), "categories_used": used, "recipients": len(targets),
        "tiers": sorted(tiers)}, indent=2), encoding="utf-8")
    print(f"categories used: {used}; records read: {stats.get('records')}; bad lines: {stats.get('bad_lines', 0)}")
    print(f"written to {out}")


if __name__ == "__main__":
    main()
