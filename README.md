# WIKIATHAR: A Tool for Extracting, Measuring and Profiling Arabic-Source Lexical Borrowing across Languages from Wiktionary Category Data (v1.0.0)

Software record for a study of documented Arabic lexical borrowing in the English Wiktionary (Al-Said).
Companion data record (official outputs, validation sample, supplementary tables, figures): "Arabic-Source Borrowing in English Wiktionary: Category-Derived Tables for 267 Recipient Languages and 19 Arabic Dialects (Dump of 1 July 2026)" (Zenodo, listed under Related identifiers).
Repository: https://github.com/almoatazb/wikiathar. Licence: MIT (see `LICENSE`). Deposit date: 18 December 2026.

## Contents

| File | Role |
|---|---|
| `LICENSE`, `CITATION.cff`, `.gitattributes` | MIT licence; citation metadata; `.gitattributes` keeps file bytes (and so the SHA-256 digests) unchanged by Git line-ending conversion. |
| `extract_arabic_borrowings.py`, `arabic_contact_core.py`, `run_support.py`, `build_wiktionary_families.py`, `wiktionary_families.json`, `run_jwl_outward.bat` | Extraction package v1.0.0 (standard library only). Its own description is in `README_extraction_package.md`. |
| `mediation_from_02a.py` | Companion script (not part of the package): classification of the source relations (Table S4 of the supplementary material of the accompanying study). |
| `check_borrow_scope.py` | Companion script: read-only check of the scope of the borrowed-from-Arabic categories (see the data record). |
| `analysis_scripts/` | `make_figures.py`, `build_supplementary_tables.py`, `write_supplementary_workbook.py`, `fetch_etymologies.py`. |

## Use

1. Download the data record and unpack it as a folder `WIKIATHAR_dataset` next to this folder (or set the environment variable `WIKIATHAR_DATA` to its location).
2. Figures and supplementary tables (need only the data record): run, in this order, `analysis_scripts/make_figures.py`, `analysis_scripts/build_supplementary_tables.py`, `analysis_scripts/write_supplementary_workbook.py` (pandas, scipy, openpyxl, matplotlib, numpy >= 2.0). They read the official outputs in the data record and write to a folder `results/` created inside it.
3. Extraction, source relations and scope check start from the input table, which is not deposited (it is identified by its SHA-256 digest in the data record). With a table of that digest the official run was: `python extract_arabic_borrowings.py -i 02a_category_to_pages.jsonl.gz -f wiktionary_families.json -o OUT --snapshot-date 2026-07-01 --overwrite` (Python 3.13.1); then `python mediation_from_02a.py --input 02a_category_to_pages.jsonl.gz --languages OUT/paper/languages_all.csv --output OUT_MEDIATION` and `check_borrow_scope.py` (see its header).

## Version

The outputs deposited in the data record are those of the run of 17 December 2026, made with the file deposited here (SHA-256 `4c43e2e8dd260f7b11be5a43d6f83724fea08144890ec5ea06861ca6b9646f63`). The earlier run of 5 December 2026, from which the tables and figures of the accompanying study were built, used a version of `extract_arabic_borrowings.py` with SHA-256 `ffd598049d3d0762741f23c802cfc6dab1cc906fc61858cac38371fa7b6d34a8`, which differs from the deposited file only in the module docstring (identical abstract syntax tree after the docstring); all tables and statistics of the two runs are byte-identical. The version number remains 1.0.0. `run_manifest.json` in the data record records the digest of the input table, not of the script.

Source data and licence: the data derive from the English Wiktionary (Wikimedia Foundation), whose text is available under the Creative Commons Attribution-ShareAlike 4.0 licence.
