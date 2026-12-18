#!/usr/bin/env python3
"""
check_revisions_at_dump.py  --  read-only check (writes one CSV, changes nothing else).

For each of the 120 sampled entries: compare the Etymology section of the language in the revision that was current at the
date of the Wiktionary dump (2026-07-01) with the section read in December 2026 (ety.json).

Place this file next to fetch_etymologies.py (it imports from it), then run, e.g.:

    python check_revisions_at_dump.py ety.json revisions_at_dump.csv

Needs Python 3.8+ and internet access (about 120 requests, roughly one minute). Send back revisions_at_dump.csv.
"""
import csv
import json
import sys
import time

from fetch_etymologies import api_get, language_section, etymology_blocks

CUTOFF = "2026-07-01T00:00:00Z"   # start of the dump day: an edit made on that day shows as "different" (conservative)


def norm(blocks):
    return [(b.get("heading"), " ".join((b.get("text") or "").split())) for b in blocks]


def short(blocks, n=300):
    return " || ".join("%s: %s" % (h, t) for h, t in norm(blocks))[:n]


def main(src, dst):
    ety = json.load(open(src, encoding="utf-8"))
    rows = []
    for n, e in enumerate(ety, 1):
        r = {"sample_id": e.get("sample_id"), "language": e.get("language"), "title": e.get("title"),
             "live_revid": e.get("revid"), "live_timestamp": e.get("timestamp"),
             "dump_revid": "", "dump_timestamp": "", "same_revision": "", "etymology_same": "", "status": "",
             "dump_etymology_start": "", "live_etymology_start": ""}
        try:
            d = api_get({"action": "query", "prop": "revisions", "rvprop": "content|ids|timestamp", "rvslots": "main",
                         "rvlimit": "1", "rvstart": CUTOFF, "rvdir": "older", "titles": e["title"],
                         "format": "json", "formatversion": "2"})
            page = d["query"]["pages"][0]
            if page.get("missing") or not page.get("revisions"):
                r["status"] = "no revision at or before the cutoff"
            else:
                rev = page["revisions"][0]
                r["dump_revid"], r["dump_timestamp"] = rev["revid"], rev["timestamp"]
                r["same_revision"] = (rev["revid"] == e.get("revid"))
                sec, _ = language_section(rev["slots"]["main"]["content"], e["language"])
                if sec is None:
                    r["status"] = "language section not found at the cutoff"
                else:
                    old, new = etymology_blocks(sec), e.get("etymology", [])
                    r["etymology_same"] = (norm(old) == norm(new))
                    r["status"] = "ok"
                    if not r["etymology_same"]:
                        r["dump_etymology_start"], r["live_etymology_start"] = short(old), short(new)
        except Exception as ex:  # keep going; record the failure
            r["status"] = "error: %s" % ex
        rows.append(r)
        print("%d/%d %s %s %s" % (n, len(ety), r["language"], r["title"], r["status"]))
        time.sleep(0.4)

    with open(dst, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    ok = [r for r in rows if r["status"] == "ok"]
    unchanged = [r for r in ok if r["same_revision"] is True]
    edited = [r for r in ok if r["same_revision"] is False]
    print("\nentries checked:", len(rows), "| status ok:", len(ok), "| other status:", len(rows) - len(ok))
    print("same revision as in December (not edited since the cutoff):", len(unchanged))
    print("revision differs (edited after the cutoff):", len(edited),
          "| of these, Etymology section identical:", sum(1 for r in edited if r["etymology_same"] is True),
          "| different:", sum(1 for r in edited if r["etymology_same"] is False))
    print("saved", dst)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
