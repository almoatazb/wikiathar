# extract_arabic_borrowings.py - Arabic outward: which languages borrowed from Arabic
Version 1.0.0
Input: 02a_category_to_pages.jsonl.gz. Output folder: data/, analysis/, reports/, paper/, validation/, run_log.txt, run_manifest.json.
Rerun replaces only what the tool wrote; a non-empty folder written by something else is refused unless --overwrite.
Run: run_jwl_outward.bat, or python extract_arabic_borrowings.py -i 02a_category_to_pages.jsonl.gz -f wiktionary_families.json -o OUT --snapshot-date YYYY-MM-DD --overwrite
Score an annotated validation sample: python extract_arabic_borrowings.py --score-validation validation_sample.csv
