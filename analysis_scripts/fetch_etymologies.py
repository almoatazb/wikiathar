#!/usr/bin/env python3
"""Fetch the etymology section of each sampled Wiktionary entry.

Usage:
    python fetch_etymologies.py validation_sample_120.csv etymologies_120.json

Needs Python 3.8+ and internet access. If the 'certifi' package is installed it is used for
certificate checking (pip install certifi); otherwise the system certificates are used.
"""
import csv
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://en.wiktionary.org/w/api.php"
UA = "ValidationSampleFetcher/1.0 (academic research; contact: moataz.alsaid@ku.edu.kw)"
try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
HEAD = re.compile(r"^(={2,6})\s*(.*?)\s*\1\s*$")


def api_get(params, tries=3):
    url = API + "?" + urllib.parse.urlencode(params)
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.URLError as e:
            if isinstance(e.reason, ssl.SSLError):
                sys.exit("Certificate check failed: %s\nRun:  python -m pip install --upgrade certifi   and try again." % e.reason)
            last = e
            time.sleep(1.5 * (k + 1))
        except (TimeoutError, ValueError) as e:
            last = e
            time.sleep(1.5 * (k + 1))
    raise RuntimeError(str(last))


def language_section(wikitext, language):
    lines = wikitext.split("\n")
    start = None
    for i, ln in enumerate(lines):
        m = HEAD.match(ln)
        if m and len(m.group(1)) == 2:
            if m.group(2) == language:
                start = i
            elif start is not None:
                return "\n".join(lines[start:i]), [h for h in headings(lines)]
    if start is None:
        return None, headings(lines)
    return "\n".join(lines[start:]), headings(lines)


def headings(lines):
    return [m.group(2) for m in (HEAD.match(x) for x in lines) if m and len(m.group(1)) == 2]


def etymology_blocks(section):
    lines = section.split("\n")
    blocks, cur, name = [], None, None
    for ln in lines:
        m = HEAD.match(ln)
        if m:
            if cur is not None:
                blocks.append({"heading": name, "text": "\n".join(cur).strip()})
                cur = None
            if m.group(2).startswith("Etymology"):
                name, cur = m.group(2), []
        elif cur is not None:
            cur.append(ln)
    if cur is not None:
        blocks.append({"heading": name, "text": "\n".join(cur).strip()})
    return blocks


def main(src, dst):
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    try:
        api_get({"action": "query", "titles": "water", "format": "json"})
    except RuntimeError as e:
        sys.exit("Cannot reach en.wiktionary.org: %s" % e)
    print("connection ok")
    out = []
    for n, r in enumerate(rows, 1):
        rec = {"sample_id": r["sample_id"], "language": r["language"], "title": r["title"], "id": r["id"]}
        try:
            d = api_get({"action": "query", "prop": "revisions", "rvprop": "content|ids|timestamp", "rvslots": "main",
                         "titles": r["title"], "format": "json", "formatversion": "2", "redirects": "0"})
            page = d["query"]["pages"][0]
            if page.get("missing"):
                rec["error"] = "page missing"
            else:
                rev = page["revisions"][0]
                text = rev["slots"]["main"]["content"]
                rec["revid"], rec["timestamp"] = rev["revid"], rev["timestamp"]
                sec, heads = language_section(text, r["language"])
                if sec is None:
                    rec["error"] = "language section not found"
                    rec["level2_headings"] = heads
                else:
                    rec["etymology"] = etymology_blocks(sec)
                    rec["section_head"] = sec[:1500]
        except Exception as e:  # keep going; record the failure
            rec["error"] = str(e)
        out.append(rec)
        print(f"{n}/{len(rows)} {r['language']} {r['title']} {'ERR ' + rec['error'] if 'error' in rec else 'ok'}")
        time.sleep(0.4)
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", dst, "errors:", sum(1 for x in out if "error" in x))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
