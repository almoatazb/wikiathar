#!/usr/bin/env python3
"""
check_borrow_scope.py  --  read-only check; changes nothing in the official outputs.

Question answered: for the 48 Tier A languages, does the count of Arabic-borrowed pages used in the
source-relation analysis (Table 7 / S4) differ from the extraction output (union of the two streams),
and if so, which pages and which categories account for the difference?

  narrow = pages in "<R> terms borrowed from Arabic / <dialect> Arabic"  (the two extraction streams)
  broad  = narrow + pages in learned / semi-learned / unadapted / adapted / orthographic borrowings from Arabic
           (the set used by mediation_from_02a.py)

Place this file next to mediation_from_02a.py and arabic_contact_core.py, then run, e.g.:

  python check_borrow_scope.py --input 02a_category_to_pages.jsonl.gz ^
         --languages 2_official_output/out_jwl_outward/paper/languages_all.csv --output out_scope_check

Send back: out_scope_check/scope_summary.csv and out_scope_check/scope_extra_pages.csv
"""
import argparse, csv, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mediation_from_02a as M  # reuses its category pattern and Arabic-source rule

core = M.core


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", "-i", required=True)
    ap.add_argument("--languages", required=True, help="paper/languages_all.csv of the official run")
    ap.add_argument("--output", "-o", default="out_scope_check")
    a = ap.parse_args()

    with open(a.languages, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    targets = {r["language"]: r for r in rows if r["tier"] == "A" and r["is_arabic_variety"] == "False"}
    print(f"Tier A, Arabic varieties excluded: {len(targets)} languages")

    narrow = defaultdict(dict)   # language -> {page id: title}
    extra = defaultdict(dict)    # language -> {page id: (title, set of categories)}

    def want(cat):
        m = M._REL_RE.match(cat)
        return bool(m) and m.group("rec") in targets and m.group("rel") != "terms derived"

    stats = {}
    for c in core.read_categories(a.input, lambda cat: True, stats, want=want):
        m = M._REL_RE.match(c["category"])
        if not m:
            continue
        rec, rel, src = m.group("rec"), m.group("rel"), m.group("src")
        if rec not in targets or rel == "terms derived" or not M.is_arabic_source(src):
            continue
        pages = {pg.get("id"): pg.get("title") for pg in (c["pages"] or [])}
        if rel == "terms borrowed":
            narrow[rec].update(pages)
        else:
            for pid, title in pages.items():
                extra[rec].setdefault(pid, [title, set()])[1].add(c["category"])

    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    summary, detail = [], []
    for lang in sorted(targets):
        n_ids = set(narrow[lang])
        x_ids = set(extra[lang]) - n_ids              # pages found ONLY in the related categories
        union_official = int(targets[lang]["union_pages"] or 0)
        summary.append({"language": lang, "narrow_terms_borrowed": len(n_ids),
                        "union_pages_official": union_official,
                        "narrow_equals_official": len(n_ids) == union_official,
                        "pages_only_in_related_categories": len(x_ids),
                        "broad_total": len(n_ids) + len(x_ids)})
        for pid in sorted(x_ids, key=str):
            title, cats = extra[lang][pid]
            detail.append({"language": lang, "page_id": pid, "title": title, "categories": " | ".join(sorted(cats))})

    with open(out / "scope_summary.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0])); w.writeheader(); w.writerows(summary)
    with open(out / "scope_extra_pages.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["language", "page_id", "title", "categories"]); w.writeheader(); w.writerows(detail)

    n_eq = sum(1 for s in summary if s["narrow_equals_official"])
    n_extra = sum(s["pages_only_in_related_categories"] for s in summary)
    print(f"narrow count equals the official union for {n_eq} of {len(summary)} languages")
    print(f"pages found only in the related borrowing categories: {n_extra}")
    for s in summary:
        if not s["narrow_equals_official"] or s["pages_only_in_related_categories"]:
            print("  ", s)


if __name__ == "__main__":
    main()
