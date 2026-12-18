"""
extract_arabic_borrowings.py  \u2014  1.0.0
=====================================
Arabic-source lexical borrowing, outward direction: which languages borrowed from Arabic.
Counterpart (inward direction): extract_arabic_received.py.

Reads the category-to-pages table of an English Wiktionary dump (02a_category_to_pages.jsonl or .jsonl.gz)
and extracts the pages listed under two category patterns:
  "<Language> terms borrowed from Arabic"            classical stream
  "<Language> terms borrowed from <Arabic dialect>"  dialect stream

Family labels: the curated map first, then the Wiktionary taxonomy (--families wiktionary_families.json,
built by build_wiktionary_families.py), then keyword rules, then Unknown; family_source records which one.
Borrowing density = Arabic pages / (lemmas + non-lemma forms) of the recipient language (inventories read from
the input, or from --totals language_totals.json with --denominator-source file); density_source records the
origin of the total.

Usage:
  python extract_arabic_borrowings.py -i 02a_category_to_pages.jsonl.gz -f wiktionary_families.json -o OUT --snapshot-date YYYY-MM-DD --overwrite
  python extract_arabic_borrowings.py --score-validation OUT/validation/validation_sample.csv

Outputs (in the folder given by -o):
  data/         borrowed_from_arabic.jsonl, borrowed_from_arabic_dialects.jsonl, language_stats.json,
                dialect_stats.json, corpus_metadata.json, unknown_languages.json
  analysis/     summary_statistics.json, rankings.json, typological_analysis.json, dialect_vs_classical.json,
                dialect_overlap.json, outliers.json, distribution.json, sensitivity.json, family_tables.json,
                layers_summary.json, dialect_streams.json
  paper/        tables 1-5 and the language-level and consistency files (CSV and JSON)
  reports/      arabic_loanwords_report.md
  validation/   validation_sample.csv
  run_log.txt, run_manifest.json
"""

import csv
import json
import re
import math
import argparse
import sys
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import arabic_contact_core as core
except ImportError:
    sys.exit("[ERROR] arabic_contact_core.py must be in the same folder as this script.")


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# LANGUAGE FAMILY TAXONOMY
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

LANGUAGE_FAMILY_MAP: dict = {
    # Indo-European > Italic
    "Latin": "Indo-European (Italic)",
    # Turkic
    "Turkish": "Turkic", "Ottoman Turkish": "Turkic", "Azerbaijani": "Turkic",
    "Uzbek": "Turkic", "Kazakh": "Turkic", "Uyghur": "Turkic", "Kyrgyz": "Turkic",
    "Turkmen": "Turkic", "Tatar": "Turkic", "Bashkir": "Turkic", "Chuvash": "Turkic",
    "Uighur": "Turkic", "Chagatai": "Turkic", "Kumyk": "Turkic", "Nogai": "Turkic",
    "Karachay-Balkar": "Turkic", "Salar": "Turkic", "Crimean Tatar": "Turkic",
    "Khorasani Turkish": "Turkic", "Old Anatolian Turkish": "Turkic",
    "Yakut": "Turkic",
    # Indo-European > Iranian
    "Persian": "Indo-European (Iranian)", "Dari": "Indo-European (Iranian)",
    "Tajik": "Indo-European (Iranian)", "Pashto": "Indo-European (Iranian)",
    "Kurdish": "Indo-European (Iranian)", "Baluchi": "Indo-European (Iranian)",
    "Zazaki": "Indo-European (Iranian)", "Gilaki": "Indo-European (Iranian)",
    "Mazanderani": "Indo-European (Iranian)", "Ossetian": "Indo-European (Iranian)",
    "Luri": "Indo-European (Iranian)", "Sorani": "Indo-European (Iranian)",
    "Kurmanji": "Indo-European (Iranian)", "Old Persian": "Indo-European (Iranian)",
    "Middle Persian": "Indo-European (Iranian)",
    # Indo-European > Indo-Aryan
    "Urdu": "Indo-European (Indo-Aryan)", "Hindi": "Indo-European (Indo-Aryan)",
    "Punjabi": "Indo-European (Indo-Aryan)", "Sindhi": "Indo-European (Indo-Aryan)",
    "Bengali": "Indo-European (Indo-Aryan)", "Gujarati": "Indo-European (Indo-Aryan)",
    "Marathi": "Indo-European (Indo-Aryan)", "Kashmiri": "Indo-European (Indo-Aryan)",
    "Nepali": "Indo-European (Indo-Aryan)", "Sinhala": "Indo-European (Indo-Aryan)",
    "Odia": "Indo-European (Indo-Aryan)", "Assamese": "Indo-European (Indo-Aryan)",
    "Maithili": "Indo-European (Indo-Aryan)", "Saraiki": "Indo-European (Indo-Aryan)",
    "Old Hindi": "Indo-European (Indo-Aryan)",
    # Indo-European > Slavic
    "Russian": "Indo-European (Slavic)", "Polish": "Indo-European (Slavic)",
    "Czech": "Indo-European (Slavic)", "Bulgarian": "Indo-European (Slavic)",
    "Serbian": "Indo-European (Slavic)", "Croatian": "Indo-European (Slavic)",
    "Ukrainian": "Indo-European (Slavic)", "Slovak": "Indo-European (Slavic)",
    "Bosnian": "Indo-European (Slavic)", "Macedonian": "Indo-European (Slavic)",
    "Slovene": "Indo-European (Slavic)", "Belarusian": "Indo-European (Slavic)",
    # Indo-European > Romance
    "Spanish": "Indo-European (Romance)", "Portuguese": "Indo-European (Romance)",
    "French": "Indo-European (Romance)", "Italian": "Indo-European (Romance)",
    "Romanian": "Indo-European (Romance)", "Catalan": "Indo-European (Romance)",
    "Occitan": "Indo-European (Romance)", "Galician": "Indo-European (Romance)",
    "Aragonese": "Indo-European (Romance)", "Sicilian": "Indo-European (Romance)",
    "Old Spanish": "Indo-European (Romance)", "Old French": "Indo-European (Romance)",
    "Old Portuguese": "Indo-European (Romance)",
    # Indo-European > Germanic
    "English": "Indo-European (Germanic)", "German": "Indo-European (Germanic)",
    "Dutch": "Indo-European (Germanic)", "Swedish": "Indo-European (Germanic)",
    "Norwegian": "Indo-European (Germanic)", "Danish": "Indo-European (Germanic)",
    "Afrikaans": "Indo-European (Germanic)", "Yiddish": "Indo-European (Germanic)",
    "Luxembourgish": "Indo-European (Germanic)",
    "Norwegian Bokm\u00e5l": "Indo-European (Germanic)",
    "Norwegian Nynorsk": "Indo-European (Germanic)",
    # Indo-European > Hellenic
    "Greek": "Indo-European (Hellenic)", "Ancient Greek": "Indo-European (Hellenic)",
    # Indo-European > Armenian
    "Armenian": "Indo-European (Armenian)", "Middle Armenian": "Indo-European (Armenian)",
    "Old Armenian": "Indo-European (Armenian)",
    # Indo-European > Albanian
    "Albanian": "Indo-European (Albanian)",
    # Indo-European > Celtic
    "Welsh": "Indo-European (Celtic)", "Irish": "Indo-European (Celtic)",
    # Afroasiatic > Semitic
    "Hebrew": "Afroasiatic (Semitic)", "Maltese": "Afroasiatic (Semitic)",
    "Amharic": "Afroasiatic (Semitic)", "Tigrinya": "Afroasiatic (Semitic)",
    "Syriac": "Afroasiatic (Semitic)", "Aramaic": "Afroasiatic (Semitic)",
    "Ge'ez": "Afroasiatic (Semitic)", "Tigre": "Afroasiatic (Semitic)",
    "Assyrian Neo-Aramaic": "Afroasiatic (Semitic)",
    # Afroasiatic > Berber
    "Tamazight": "Afroasiatic (Berber)", "Tachelhit": "Afroasiatic (Berber)",
    "Kabyle": "Afroasiatic (Berber)", "Tarifit": "Afroasiatic (Berber)",
    "Tuareg": "Afroasiatic (Berber)", "Shilha": "Afroasiatic (Berber)",
    "Riffian": "Afroasiatic (Berber)", "Nafusi": "Afroasiatic (Berber)",
    "Central Atlas Tamazight": "Afroasiatic (Berber)",
    "Northern Saharan Berber": "Afroasiatic (Berber)",
    "Ghomara": "Afroasiatic (Berber)", "Senhaja de Srair": "Afroasiatic (Berber)",
    "Zenaga": "Afroasiatic (Berber)", "Moroccan Amazigh": "Afroasiatic (Berber)",
    "N'Ko": "Niger-Congo", "Marwari": "Indo-European (Indo-Aryan)",
    "Old Ruthenian": "Indo-European (Slavic)",
    # Afroasiatic > Cushitic
    "Somali": "Afroasiatic (Cushitic)", "Oromo": "Afroasiatic (Cushitic)",
    "Afar": "Afroasiatic (Cushitic)", "Beja": "Afroasiatic (Cushitic)",
    # Afroasiatic > Chadic
    "Hausa": "Afroasiatic (Chadic)",
    # Niger-Congo
    "Swahili": "Niger-Congo", "Wolof": "Niger-Congo",
    "Fula": "Niger-Congo", "Bambara": "Niger-Congo", "Yoruba": "Niger-Congo",
    "Igbo": "Niger-Congo", "Lingala": "Niger-Congo", "Mandinka": "Niger-Congo",
    "Soninke": "Niger-Congo",
    # Nilo-Saharan
    "Kanuri": "Nilo-Saharan", "Nubian": "Nilo-Saharan",
    "Dinka": "Nilo-Saharan", "Zarma": "Nilo-Saharan",
    # Austronesian
    "Malay": "Austronesian", "Indonesian": "Austronesian", "Javanese": "Austronesian",
    "Tagalog": "Austronesian", "Sundanese": "Austronesian", "Acehnese": "Austronesian",
    "Malagasy": "Austronesian", "Tausug": "Austronesian", "Maguindanao": "Austronesian",
    "Banjarese": "Austronesian", "Minangkabau": "Austronesian", "Buginese": "Austronesian",
    "Maranao": "Austronesian", "Comorian": "Austronesian",
    "Brunei Malay": "Austronesian", "Central Malay": "Austronesian",
    # Sino-Tibetan
    "Chinese": "Sino-Tibetan", "Mandarin": "Sino-Tibetan", "Cantonese": "Sino-Tibetan",
    "Tibetan": "Sino-Tibetan", "Burmese": "Sino-Tibetan",
    # Dravidian
    "Tamil": "Dravidian", "Telugu": "Dravidian", "Kannada": "Dravidian",
    "Malayalam": "Dravidian", "Tulu": "Dravidian",
    # Kartvelian
    "Georgian": "Kartvelian", "Mingrelian": "Kartvelian",
    # Mongolic
    "Mongolian": "Mongolic",
    # Japonic
    "Japanese": "Japonic",
    # Koreanic
    "Korean": "Koreanic",
    # Tai-Kadai
    "Thai": "Tai-Kadai", "Lao": "Tai-Kadai",
    # Austroasiatic
    "Khmer": "Austroasiatic", "Vietnamese": "Austroasiatic",
    # Caucasian
    "Georgian": "Kartvelian",
    "Chechen": "Northeast Caucasian", "Avar": "Northeast Caucasian",
    "Lak": "Northeast Caucasian", "Lezgi": "Northeast Caucasian",
    "Ingush": "Northeast Caucasian",
    "Abkhaz": "Northwest Caucasian", "Kabardian": "Northwest Caucasian",
    "Adyghe": "Northwest Caucasian",
    # Uralic
    "Hungarian": "Uralic", "Finnish": "Uralic", "Estonian": "Uralic",
    # Constructed
    "Esperanto": "Constructed Language",
    # Other
    "Ladino": "Indo-European (Romance)",
    "Domari": "Indo-European (Indo-Aryan)",
    "Karakhanid": "Turkic",
    # ── Extended taxonomy (resolved from corpus unknowns) ─────────────────
    "Ammonite": "Afroasiatic (Semitic)",
    "Apabhramsa": "Indo-European (Indo-Aryan)",
    "Bari": "Nilo-Saharan",
    "Beja": "Afroasiatic (Cushitic)",
    "Betawi": "Austronesian",
    "Bhojpuri": "Indo-European (Indo-Aryan)",
    "Bishnupriya Manipuri": "Indo-European (Indo-Aryan)",
    "Bura": "Afroasiatic (Chadic)",
    "Bura Mabang": "Nilo-Saharan",
    "Burushaski": "Language Isolate",
    "Canaanite languages": "Afroasiatic (Semitic)",
    "Cebuano": "Austronesian",
    "Central Bikol": "Austronesian",
    "Chakma": "Indo-European (Indo-Aryan)",
    "Cherokee": "Language Isolate",
    "Cornish": "Indo-European (Celtic)",
    "Cushitic languages": "Afroasiatic (Cushitic)",
    "Dinka": "Nilo-Saharan",
    "Dravidian languages": "Dravidian",
    "Dungan": "Sino-Tibetan",
    "East Circassian": "Northeast Caucasian",
    "Eastern Maninkakan": "Niger-Congo",
    "Eastern Sudanic languages": "Nilo-Saharan",
    "Emilian": "Indo-European (Romance)",
    "Fala": "Indo-European (Romance)",
    "Friulian": "Indo-European (Romance)",
    "Gagauz": "Turkic",
    "Hadrami": "Afroasiatic (Semitic)",
    "Hindustani languages": "Indo-European (Indo-Aryan)",
    "Hokkien": "Sino-Tibetan",
    "Iban": "Austronesian",
    "Indo-Aryan languages": "Indo-European (Indo-Aryan)",
    "Kaitag": "Northeast Caucasian",
    "Kanuri": "Nilo-Saharan",
    "Karakhanid": "Turkic",
    "Karo Batak": "Austronesian",
    "Khalaj": "Turkic",
    "Kholosi": "Indo-European (Iranian)",
    "Khorezmian Turkic": "Turkic",
    "Kikuyu": "Niger-Congo",
    "Kipchak": "Turkic",
    "Kohistani Shina": "Indo-European (Indo-Aryan)",
    "Konkani": "Indo-European (Indo-Aryan)",
    "Krio": "Creole / Pidgin",
    "Laki": "Indo-European (Iranian)",
    "Ligurian": "Indo-European (Romance)",
    "Luganda": "Niger-Congo",
    "Madurese": "Austronesian",
    "Magahi": "Indo-European (Indo-Aryan)",
    "Makasar": "Austronesian",
    "Mandari": "Nilo-Saharan",
    "Mandinka": "Niger-Congo",
    "Manipuri": "Sino-Tibetan",
    "Maore Comorian": "Austronesian",
    "Medieval Tashelhit": "Afroasiatic (Berber)",
    "Middle Armenian": "Indo-European (Armenian)",
    "Mirandese": "Indo-European (Romance)",
    "Mogholi": "Mongolic",
    "Mon": "Austroasiatic",
    "Mozarabic": "Indo-European (Romance)",
    "Musi": "Austronesian",
    "Neapolitan": "Indo-European (Romance)",
    "Neo-Assyrian": "Afroasiatic (Semitic)",
    "Ngazidja Comorian": "Austronesian",
    "Northern Altai": "Turkic",
    "Northwest Semitic languages": "Afroasiatic (Semitic)",
    "Northwestern Indo-Aryan languages": "Indo-European (Indo-Aryan)",
    "Old Armenian": "Indo-European (Armenian)",
    "Old East Slavic": "Indo-European (Slavic)",
    "Old Gujarati": "Indo-European (Indo-Aryan)",
    "Old Leonese": "Indo-European (Romance)",
    "Old Nubian": "Nilo-Saharan",
    "Old Punjabi": "Indo-European (Indo-Aryan)",
    "Old Sundanese": "Austronesian",
    "Pahari-Potwari": "Indo-European (Indo-Aryan)",
    "Pangutaran Sama": "Austronesian",
    "Prakrit": "Indo-European (Indo-Aryan)",
    "Prasuni": "Indo-European (Indo-Aryan)",
    "Proto-Kurdish": "Indo-European (Iranian)",
    "Proto-Oghuz": "Turkic",
    "Quechua": "Quechuan",
    "Romance languages": "Indo-European (Romance)",
    "Romani": "Indo-European (Indo-Aryan)",
    "Saho": "Afroasiatic (Cushitic)",
    "Sauraseni Apabhramsa": "Indo-European (Indo-Aryan)",
    "Semitic languages": "Afroasiatic (Semitic)",
    "Seychellois Creole": "Creole / Pidgin",
    "Shan": "Tai-Kadai",
    "Shor": "Turkic",
    "Sicilian": "Indo-European (Romance)",
    "Southern Altai": "Turkic",
    "Southwestern Fars": "Indo-European (Iranian)",
    "Tabasaran": "Northeast Caucasian",
    "Tachawit": "Afroasiatic (Berber)",
    "Talysh": "Indo-European (Iranian)",
    "Tarifit": "Afroasiatic (Berber)",
    "Tat": "Indo-European (Iranian)",
    "Taymanitic": "Afroasiatic (Semitic)",
    "Ternate": "Language Isolate",
    "Tok Pisin": "Creole / Pidgin",
    "Tokelauan": "Austronesian",
    "Translingual": "Special",
    "Tulu": "Dravidian",
    "Tupian languages": "Tupian",
    "Turkic languages": "Turkic",
    "Ubykh": "Northwest Caucasian",
    "Ushojo": "Indo-European (Indo-Aryan)",
    "Vandalic": "Indo-European (Germanic)",
    "Venetan": "Indo-European (Romance)",
    "West Circassian": "Northwest Caucasian",
    "Western Neo-Aramaic": "Afroasiatic (Semitic)",
    "Yakan": "Austronesian",
    "Yao (Africa)": "Niger-Congo",
    "Yidgha": "Indo-European (Indo-Aryan)",
    "Zaghawa": "Nilo-Saharan",
    "Zande": "Niger-Congo",
    "substrate languages": "Special",
}

# \u2500\u2500 Auto-infer heuristics \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
_INFER_RULES: list = [
    ("arabic",      "Afroasiatic (Semitic)"),
    ("berber",      "Afroasiatic (Berber)"),
    ("tamazight",   "Afroasiatic (Berber)"),
    ("somali",      "Afroasiatic (Cushitic)"),
    ("oromo",       "Afroasiatic (Cushitic)"),
    ("hausa",       "Afroasiatic (Chadic)"),
    ("swahili",     "Niger-Congo"),
    ("wolof",       "Niger-Congo"),
    ("fula",        "Niger-Congo"),
    ("kurdish",     "Indo-European (Iranian)"),
    ("persian",     "Indo-European (Iranian)"),
    ("pashto",      "Indo-European (Iranian)"),
    ("dari",        "Indo-European (Iranian)"),
    ("tajik",       "Indo-European (Iranian)"),
    ("armenian",    "Indo-European (Armenian)"),
    ("turkish",     "Turkic"),
    ("uzbek",       "Turkic"),
    ("kazakh",      "Turkic"),
    ("kyrgyz",      "Turkic"),
    ("uyghur",      "Turkic"),
    ("azerbaijani", "Turkic"),
    ("turkmen",     "Turkic"),
    ("tatar",       "Turkic"),
    ("urdu",        "Indo-European (Indo-Aryan)"),
    ("hindi",       "Indo-European (Indo-Aryan)"),
    ("punjabi",     "Indo-European (Indo-Aryan)"),
    ("sindhi",      "Indo-European (Indo-Aryan)"),
    ("bengali",     "Indo-European (Indo-Aryan)"),
    ("malay",       "Austronesian"),
    ("indonesian",  "Austronesian"),
    ("javanese",    "Austronesian"),
    ("acehnese",    "Austronesian"),
    ("malagasy",    "Austronesian"),
    ("chinese",     "Sino-Tibetan"),
    ("tibetan",     "Sino-Tibetan"),
    ("burmese",     "Sino-Tibetan"),
    ("tamil",       "Dravidian"),
    ("telugu",      "Dravidian"),
    ("kannada",     "Dravidian"),
    ("malayalam",   "Dravidian"),
    ("georgian",    "Kartvelian"),
    ("chechen",     "Northeast Caucasian"),
    ("avar",        "Northeast Caucasian"),
    ("abkhaz",      "Northwest Caucasian"),
    ("spanish",     "Indo-European (Romance)"),
    ("portuguese",  "Indo-European (Romance)"),
    ("french",      "Indo-European (Romance)"),
    ("italian",     "Indo-European (Romance)"),
    ("catalan",     "Indo-European (Romance)"),
    ("occitan",     "Indo-European (Romance)"),
    ("english",     "Indo-European (Germanic)"),
    ("german",      "Indo-European (Germanic)"),
    ("dutch",       "Indo-European (Germanic)"),
    ("norwegian",   "Indo-European (Germanic)"),
    ("swedish",     "Indo-European (Germanic)"),
    ("danish",      "Indo-European (Germanic)"),
    ("russian",     "Indo-European (Slavic)"),
    ("polish",      "Indo-European (Slavic)"),
    ("bulgarian",   "Indo-European (Slavic)"),
    ("serbian",     "Indo-European (Slavic)"),
    ("croatian",    "Indo-European (Slavic)"),
    ("bosnian",     "Indo-European (Slavic)"),
    ("greek",       "Indo-European (Hellenic)"),
    ("albanian",    "Indo-European (Albanian)"),
    ("welsh",       "Indo-European (Celtic)"),
    ("irish",       "Indo-European (Celtic)"),
    ("esperanto",   "Constructed Language"),
]

def infer_family(language: str, wikt_families: dict = {}) -> tuple:
    """
    Resolve language family using a three-tier priority system:
      1. LANGUAGE_FAMILY_MAP — curated hand-checked mapping (exact match)
      2. wiktionary_families  — Wiktionary:List_of_languages (8242 languages, authoritative)
      3. _INFER_RULES         — keyword-based heuristics (fallback)
      4. "Unknown"            — unresolved

    Returns (family_string, source_tag) where source_tag is one of:
      "curated" | "wiktionary" | "inferred" | "unknown"
    """
    # Tier 1: curated hand-checked map
    if language in LANGUAGE_FAMILY_MAP:
        return LANGUAGE_FAMILY_MAP[language], "curated"
    # Tier 2: Wiktionary taxonomy (authoritative, 8242 languages)
    if language in wikt_families:
        top_fam = wikt_families[language].get("top_family", "Unknown")
        if top_fam and top_fam != "Unknown":
            return top_fam, "wiktionary"
    # Tier 3: keyword-based heuristic inference
    lang_lower = language.lower()
    for keyword, family in _INFER_RULES:
        if keyword in lang_lower:
            return family + " [inferred]", "inferred"
    return "Unknown", "unknown"

# \u2500\u2500 Geographic region map \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
GEO_REGION_MAP: dict = {
    "Turkish": "Middle East / Central Asia", "Azerbaijani": "Middle East / Central Asia",
    "Persian": "Middle East / Central Asia", "Pashto": "Middle East / Central Asia",
    "Kurdish": "Middle East / Central Asia", "Ottoman Turkish": "Middle East / Central Asia",
    "Luri": "Middle East / Central Asia", "Sorani": "Middle East / Central Asia",
    "Kurmanji": "Middle East / Central Asia",
    "Urdu": "South Asia", "Hindi": "South Asia", "Punjabi": "South Asia",
    "Sindhi": "South Asia", "Bengali": "South Asia", "Gujarati": "South Asia",
    "Nepali": "South Asia", "Sinhala": "South Asia", "Kashmiri": "South Asia",
    "Odia": "South Asia", "Assamese": "South Asia", "Marathi": "South Asia",
    "Tamil": "South Asia", "Malayalam": "South Asia", "Telugu": "South Asia",
    "Kannada": "South Asia", "Tulu": "South Asia",
    "Malay": "Southeast Asia", "Indonesian": "Southeast Asia", "Javanese": "Southeast Asia",
    "Tagalog": "Southeast Asia", "Acehnese": "Southeast Asia", "Sundanese": "Southeast Asia",
    "Buginese": "Southeast Asia", "Minangkabau": "Southeast Asia",
    "Tausug": "Southeast Asia", "Maguindanao": "Southeast Asia",
    "Thai": "Southeast Asia", "Khmer": "Southeast Asia",
    "Vietnamese": "Southeast Asia", "Burmese": "Southeast Asia",
    "Swahili": "Sub-Saharan Africa", "Hausa": "Sub-Saharan Africa",
    "Wolof": "Sub-Saharan Africa", "Yoruba": "Sub-Saharan Africa",
    "Fula": "Sub-Saharan Africa", "Bambara": "Sub-Saharan Africa",
    "Mandinka": "Sub-Saharan Africa", "Kanuri": "Sub-Saharan Africa",
    "Somali": "Horn of Africa", "Amharic": "Horn of Africa", "Oromo": "Horn of Africa",
    "Tigrinya": "Horn of Africa", "Afar": "Horn of Africa", "Ge'ez": "Horn of Africa",
    "Tigre": "Horn of Africa",
    "Tamazight": "North Africa", "Kabyle": "North Africa", "Tachelhit": "North Africa",
    "Tarifit": "North Africa", "Riffian": "North Africa", "Nafusi": "North Africa",
    "Central Atlas Tamazight": "North Africa", "Ghomara": "North Africa",
    "Senhaja de Srair": "North Africa",
    "Spanish": "Europe", "Portuguese": "Europe", "French": "Europe",
    "Italian": "Europe", "Greek": "Europe", "Maltese": "Europe",
    "Catalan": "Europe", "Occitan": "Europe", "Aragonese": "Europe",
    "Galician": "Europe", "Albanian": "Europe", "Welsh": "Europe",
    "Irish": "Europe", "Sicilian": "Europe",
    "Russian": "Europe / Eurasia", "Bulgarian": "Europe / Eurasia",
    "Polish": "Europe / Eurasia", "Romanian": "Europe / Eurasia",
    "Serbian": "Europe / Eurasia", "Croatian": "Europe / Eurasia",
    "Bosnian": "Europe / Eurasia", "Macedonian": "Europe / Eurasia",
    "Slovak": "Europe / Eurasia", "Belarusian": "Europe / Eurasia",
    "Ukrainian": "Europe / Eurasia", "Czech": "Europe / Eurasia",
    "Hungarian": "Europe / Eurasia", "Yiddish": "Europe / Eurasia",
    "Armenian": "Caucasus", "Georgian": "Caucasus",
    "Chechen": "Caucasus", "Avar": "Caucasus", "Abkhaz": "Caucasus",
    "Adyghe": "Caucasus", "Ingush": "Caucasus",
    "Uzbek": "Central Asia", "Kazakh": "Central Asia", "Kyrgyz": "Central Asia",
    "Turkmen": "Central Asia", "Tajik": "Central Asia",
    "Chinese": "East Asia", "Japanese": "East Asia", "Korean": "East Asia",
    "Cantonese": "East Asia", "Tibetan": "East Asia",
    "Mongolian": "East Asia / Central Asia",
    "Malagasy": "Indian Ocean Islands", "Comorian": "Indian Ocean Islands",
    "English": "Global", "Esperanto": "Global",
    "German": "Europe", "Dutch": "Europe", "Swedish": "Europe",
    "Norwegian": "Europe", "Danish": "Europe",
    "Norwegian Bokm\u00e5l": "Europe", "Norwegian Nynorsk": "Europe",
    "Afrikaans": "Southern Africa",
    "Nubian": "Northeast Africa", "Dinka": "Sub-Saharan Africa",
    "Zarma": "Sub-Saharan Africa",
}

def infer_region(language: str) -> str:
    return GEO_REGION_MAP.get(language, "Unknown")


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# REGEX PATTERNS
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

PATTERN_ARABIC  = re.compile(r"^(?P<language>.+?)\s+terms borrowed from Arabic$", re.IGNORECASE)
PATTERN_DIALECT = re.compile(r"^(?P<language>.+?)\s+terms borrowed from (?P<dialect>.+?)\s+Arabic$", re.IGNORECASE)


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# STATISTICAL HELPERS
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def shannon_entropy(counts: list) -> float:
    total = sum(counts)
    if not total: return 0.0
    return -sum((c/total)*math.log2(c/total) for c in counts if c > 0)

def gini_coefficient(counts: list) -> float:
    n = len(counts)
    if not n: return 0.0
    s = sorted(counts); total = sum(s)
    if not total: return 0.0
    return (2*sum((i+1)*v for i,v in enumerate(s)))/(n*total) - (n+1)/n

def herfindahl_hirschman(counts: list) -> float:
    total = sum(counts)
    if not total: return 0.0
    return sum((c/total)**2 for c in counts)

def normalized_entropy(counts: list) -> float:
    n = len(counts)
    if n <= 1: return 0.0
    me = math.log2(n)
    return shannon_entropy(counts)/me if me else 0.0

def mean(values: list) -> float:
    return sum(values)/len(values) if values else 0.0

def std_dev(values: list) -> float:
    if len(values) < 2: return 0.0
    m = mean(values)
    return math.sqrt(sum((x-m)**2 for x in values)/len(values))

def z_score(value: float, mu: float, sigma: float) -> float:
    return (value-mu)/sigma if sigma else 0.0

def iqr_bounds(sorted_vals: list):
    n = len(sorted_vals)
    if n < 4: return float("-inf"), float("inf")
    q1 = sorted_vals[n//4]; q3 = sorted_vals[(3*n)//4]
    iqr = q3 - q1
    return q1 - 1.5*iqr, q3 + 1.5*iqr

def percentile_rank(sorted_values: list, value: float) -> float:
    if not sorted_values: return 0.0
    return round(100*sum(1 for v in sorted_values if v < value)/len(sorted_values), 2)

def sr(val, digits=6):
    return round(val, digits) if isinstance(val, float) else val

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# LOAD LANGUAGE TOTALS
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def load_language_totals(totals_path: Path) -> dict:
    """
    Load language_totals.json \u2192 {language: {"total": int, "lemmas": int,
                                              "non_lemma": int, "source": str}}
    Falls back gracefully if file is missing.
    """
    if not totals_path.exists():
        print(f"  [WARN] --totals file not found: {totals_path}")
        print(f"         Density metrics will be unavailable.")
        print(f"         Run extract_language_totals.py first.")
        return {}
    with totals_path.open(encoding="utf-8") as f:
        data = json.load(f)
    # Normalise: accept both flat int and dict formats
    result = {}
    for lang, val in data.items():
        if isinstance(val, dict):
            result[lang] = val
        else:
            result[lang] = {"total": int(val), "lemmas": int(val), "non_lemma": 0, "source": "flat"}
    print(f"  Loaded {len(result):,} language totals from {totals_path.name}")
    return result


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# CORE EXTRACTION
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def load_wiktionary_families(families_path: Path) -> dict:
    """
    Load wiktionary_families.json → {canonical_name: {top_family, geo_region, ...}}
    Produced by build_wiktionary_families.py. Falls back gracefully if missing.
    """
    if not families_path.exists():
        print(f"  [INFO] --families file not found: {families_path}")
        print(f"         Family resolution uses LANGUAGE_FAMILY_MAP + keyword rules only.")
        return {}
    with families_path.open(encoding="utf-8") as f:
        data = json.load(f)
    print(f"  Loaded {len(data):,} Wiktionary language families from {families_path.name}")
    return data


def extract_records(input_path: Path, lang_totals: dict, wikt_families: dict = {}, scan: dict = None):
    """Build the classical-stream and dialect-stream records. One record per category: the chunks of a category
    are merged and its pages are unique by page id, so page_count is the number of distinct pages."""
    scan = scan or scan_input(input_path)
    classical_records, dialect_records, unknown_langs = [], [], {}

    for c in scan["candidates"]:
        category = c["category"]
        pages = c["pages"]
        obj = {"category": category, "page_count": len(pages), "page_count_source": c["page_count_source"],
               "total_pages_in_wiki": c["total_pages_in_wiki"], "subcategories": c["subcategories"], "files": c["files"],
               "chunk_total": c["declared_chunks"], "chunks_read": c["chunks"], "pages": pages}

        m = PATTERN_DIALECT.match(category)        # more specific, checked first
        if m:
            language = m.group("language").strip()
            dialect  = m.group("dialect").strip() + " Arabic"
            family, inferred = infer_family(language, wikt_families)
            density, density_source = _compute_density(language, obj["page_count"], lang_totals)
            dialect_records.append({**obj, "extracted_language": language, "extracted_dialect": dialect,
                                    "language_family": family, "family_inferred": inferred, "family_source": inferred,
                                    "geo_region": infer_region(language), "borrowing_density": density, "density_source": density_source})
            if inferred == "unknown":
                _track_unknown(unknown_langs, language, obj["page_count"], "dialect")
            continue

        m = PATTERN_ARABIC.match(category)
        if m:
            language = m.group("language").strip()
            family, inferred = infer_family(language, wikt_families)
            density, density_source = _compute_density(language, obj["page_count"], lang_totals)
            classical_records.append({**obj, "extracted_language": language, "language_family": family,
                                      "family_inferred": inferred, "family_source": inferred,
                                      "geo_region": infer_region(language), "borrowing_density": density, "density_source": density_source})
            if inferred == "unknown":
                _track_unknown(unknown_langs, language, obj["page_count"], "classical")

    st = scan["stats"]
    print(f"  Read {st.get('records', 0):,} records  |  {st.get('bad_lines', 0)} unreadable  |  {st.get('noncontiguous_chunks', 0)} non-contiguous chunk records")
    print(f"  Classical Arabic : {len(classical_records):,} categories")
    print(f"  Dialect Arabic   : {len(dialect_records):,} categories")
    print(f"  Unknown family   : {len(unknown_langs):,} languages")
    return classical_records, dialect_records, unknown_langs


def _compute_density(language: str, arabic_pages: int, lang_totals: dict):
    """
    density = arabic_pages / total_language_pages
    Returns (density_float_or_None, source_string)
    """
    entry = lang_totals.get(language)
    if not entry:
        return None, "no_total_available"
    total = entry.get("total", 0)
    if total == 0:
        return None, "total_is_zero"
    density = arabic_pages / total
    source  = entry.get("source", "unknown")
    return sr(density), source


def _track_unknown(store: dict, language: str, page_count: int, source: str):
    if language not in store:
        store[language] = {"page_count": 0, "sources": set()}
    store[language]["page_count"] += page_count
    store[language]["sources"].add(source)


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# AGGREGATION
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def aggregate_by_language(records: list, lang_totals: dict) -> dict:
    lang_data = defaultdict(lambda: {
        "page_count": 0, "chunk_count": 0, "page_lengths": [],
        "language_family": "Unknown", "family_inferred": None,
        "geo_region": "Unknown",
    })
    for r in records:
        lang = r["extracted_language"]
        d    = lang_data[lang]
        d["page_count"]      += r.get("page_count", 0)
        d["chunk_count"]     += 1
        d["language_family"]  = r.get("language_family", "Unknown")
        d["family_inferred"]  = r.get("family_inferred")
        d["geo_region"]       = r.get("geo_region", "Unknown")
        for p in r.get("pages", []):
            d["page_lengths"].append(p.get("page_length", 0))

    result = {}
    for lang, d in lang_data.items():
        lengths = d["page_lengths"]
        arabic_pages = d["page_count"]
        # Compute density from aggregated page_count (more accurate than per-chunk)
        density, density_source = _compute_density(lang, arabic_pages, lang_totals)
        entry = lang_totals.get(lang, {})
        result[lang] = {
            "page_count":           arabic_pages,
            "chunk_count":          d["chunk_count"],
            "avg_page_length":      round(mean(lengths), 2) if lengths else 0,
            "total_content_length": sum(lengths),
            "lang_total_pages":     entry.get("total"),
            "lang_lemmas":          entry.get("lemmas"),
            "lang_non_lemma":       entry.get("non_lemma"),
            "borrowing_density":    density,
            "density_source":       density_source,
            "language_family":      d["language_family"],
            "family_inferred":      d["family_inferred"],
            "geo_region":           d["geo_region"],
        }
    return result


def aggregate_by_dialect(records: list, lang_totals: dict) -> dict:
    dialect_data = defaultdict(lambda: defaultdict(lambda: {
        "page_count": 0, "chunk_count": 0,
        "language_family": "Unknown", "geo_region": "Unknown", "page_lengths": [],
    }))
    for r in records:
        dialect  = r["extracted_dialect"]
        language = r["extracted_language"]
        d = dialect_data[dialect][language]
        d["page_count"]      += r.get("page_count", 0)
        d["chunk_count"]     += 1
        d["language_family"]  = r.get("language_family", "Unknown")
        d["geo_region"]       = r.get("geo_region", "Unknown")
        for p in r.get("pages", []):
            d["page_lengths"].append(p.get("page_length", 0))

    result = {}
    for dialect, langs in dialect_data.items():
        result[dialect] = {}
        for lang, d in langs.items():
            lengths = d["page_lengths"]
            density, dsrc = _compute_density(lang, d["page_count"], lang_totals)
            result[dialect][lang] = {
                "page_count":        d["page_count"],
                "chunk_count":       d["chunk_count"],
                "language_family":   d["language_family"],
                "geo_region":        d["geo_region"],
                "avg_page_length":   round(mean(lengths), 2) if lengths else 0,
                "borrowing_density": density,
                "density_source":    dsrc,
            }
    return result


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# DIALECT OVERLAP
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def compute_dialect_overlap(dialect_stats: dict) -> dict:
    lang_dialects = defaultdict(lambda: {"dialects": {}, "total_dialect_pages": 0})
    for dialect, langs in dialect_stats.items():
        for lang, data in langs.items():
            lang_dialects[lang]["dialects"][dialect] = data["page_count"]
            lang_dialects[lang]["total_dialect_pages"] += data["page_count"]

    result = {}
    for lang, d in lang_dialects.items():
        n = len(d["dialects"])
        result[lang] = {
            "dialect_count":       n,
            "is_multi_dialect":    n >= 2,
            "dialects":            dict(sorted(d["dialects"].items(), key=lambda x: x[1], reverse=True)),
            "total_dialect_pages": d["total_dialect_pages"],
            "dominant_dialect":    max(d["dialects"], key=d["dialects"].get) if d["dialects"] else None,
        }

    multi = {l: v for l, v in result.items() if v["is_multi_dialect"]}
    sorted_by_overlap = sorted(result.items(), key=lambda x: x[1]["dialect_count"], reverse=True)

    return {
        "per_language": result,
        "multi_dialect_borrowers_count":  len(multi),
        "single_dialect_borrowers_count": len(result) - len(multi),
        "max_dialect_overlap": sorted_by_overlap[0][1]["dialect_count"] if sorted_by_overlap else 0,
        "top_multi_dialect_languages": [
            {"language": l, **v}
            for l, v in sorted_by_overlap[:20]
            if v["dialect_count"] >= 2
        ],
        "dialect_co_occurrence": _dialect_cooccurrence(result),
    }


def _dialect_cooccurrence(per_lang: dict) -> list:
    pair_counts = defaultdict(int)
    for lang, d in per_lang.items():
        dialects = sorted(d["dialects"].keys())
        for i in range(len(dialects)):
            for j in range(i+1, len(dialects)):
                pair_counts[(dialects[i], dialects[j])] += 1
    return [
        {"dialect_a": a, "dialect_b": b, "co_occurrences": n}
        for (a,b), n in sorted(pair_counts.items(), key=lambda x: x[1], reverse=True)
    ]


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# OUTLIER DETECTION
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def detect_outliers(lang_stats: dict, dialect_overlap: dict) -> dict:
    def _analyse(metric_name: str, values_map: dict) -> dict:
        vals = list(values_map.values())
        if not vals: return {}
        sorted_vals = sorted(vals)
        mu = mean(vals); sigma = std_dev(vals)
        lo, hi = iqr_bounds(sorted_vals)
        outliers = {}
        for lang, v in values_map.items():
            z = z_score(v, mu, sigma)
            iqr_flag = v < lo or v > hi
            if abs(z) > 2.5 or iqr_flag:
                outliers[lang] = {
                    "value":     v,
                    "z_score":   sr(z, 4),
                    "iqr_flag":  iqr_flag,
                    "severity":  "extreme" if abs(z) > 3.5 else "mild",
                    "direction": "high" if v > mu else "low",
                }
        return {
            "metric": metric_name, "mean": sr(mu), "std_dev": sr(sigma),
            "iqr_lower_fence": sr(lo), "iqr_upper_fence": sr(hi),
            "outlier_count": len(outliers),
            "outliers": dict(sorted(outliers.items(), key=lambda x: abs(x[1]["z_score"]), reverse=True)),
        }

    pages_map   = {l: d["page_count"]        for l, d in lang_stats.items()}
    lengths_map = {l: d["avg_page_length"]   for l, d in lang_stats.items() if d["avg_page_length"] > 0}
    density_map = {l: d["borrowing_density"] for l, d in lang_stats.items() if d.get("borrowing_density") is not None}
    overlap_map = {l: d["dialect_count"]     for l, d in dialect_overlap["per_language"].items()}

    return {
        "page_count_outliers":      _analyse("page_count",           pages_map),
        "page_length_outliers":     _analyse("avg_page_length",      lengths_map),
        "density_outliers":         _analyse("borrowing_density",    density_map),
        "dialect_overlap_outliers": _analyse("dialect_count",        overlap_map),
    }


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# CORPUS STATISTICS
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def compute_corpus_statistics(lang_stats: dict, dialect_stats: dict) -> dict:
    page_counts = [v["page_count"] for v in lang_stats.values()]
    total_pages = sum(page_counts)
    n_languages = len(lang_stats)

    density_vals = [(l, v["borrowing_density"]) for l, v in lang_stats.items()
                    if v.get("borrowing_density") is not None]
    density_nums = [d for _, d in density_vals]

    family_pages = defaultdict(int)
    family_langs = defaultdict(list)
    family_dens  = defaultdict(list)
    for lang, data in lang_stats.items():
        fam = data["language_family"].replace(" [inferred]", "")
        family_pages[fam] += data["page_count"]
        family_langs[fam].append(lang)
        if data.get("borrowing_density") is not None:
            family_dens[fam].append(data["borrowing_density"])

    region_pages = defaultdict(int)
    for lang, data in lang_stats.items():
        region_pages[data["geo_region"]] += data["page_count"]

    dialect_totals      = {d: sum(l["page_count"] for l in langs.values()) for d, langs in dialect_stats.items()}
    dialect_lang_counts = {d: len(langs) for d, langs in dialect_stats.items()}
    total_dialect_pages = sum(dialect_totals.values())
    sorted_pages        = sorted(page_counts)

    n_curated  = sum(1 for d in lang_stats.values() if d.get("family_inferred") in ("curated", False))
    n_wiktionary = sum(1 for d in lang_stats.values() if d.get("family_inferred") == "wiktionary")
    n_inferred = sum(1 for d in lang_stats.values() if d.get("family_inferred") in ("inferred", True) or (isinstance(d.get("family_inferred"), str) and "[inferred]" in str(d.get("language_family", ""))))
    n_unknown  = sum(1 for d in lang_stats.values() if d.get("family_inferred") in ("unknown", None))
    n_density  = len(density_vals)

    top_density_lang = max(density_vals, key=lambda x: x[1])[0] if density_vals else None

    return {
        "overview": {
            "total_languages_borrowing_classical_arabic": n_languages,
            "total_pages_classical":                      total_pages,
            "total_dialect_pages":                        total_dialect_pages,
            "total_pages_all_sources":                    total_pages + total_dialect_pages,
            "total_dialects_documented":                  len(dialect_stats),
            "total_languages_borrowing_any_dialect":      len({lang for langs in dialect_stats.values() for lang in langs}),
            "classical_vs_dialect_ratio":                 sr(total_pages / total_dialect_pages) if total_dialect_pages else None,
            "family_resolution": {
                "curated":    n_curated,
                "wiktionary": n_wiktionary,
                "inferred":   n_inferred,
                "unknown":    n_unknown,
            },
            "density_coverage": f"{n_density}/{n_languages} languages have density data",
            "generated_at": now_iso(),
        },
        "distribution_metrics": {
            "mean_pages_per_language":    sr(total_pages / n_languages) if n_languages else 0,
            "median_pages":               core.median(page_counts) if page_counts else 0,
            "max_pages":                  max(page_counts) if page_counts else 0,
            "min_pages":                  min(page_counts) if page_counts else 0,
            "std_dev_pages":              sr(std_dev(page_counts)),
            "top_language_by_volume":     max(lang_stats, key=lambda l: lang_stats[l]["page_count"]) if lang_stats else None,
            "top_10_languages_share_pct": sr(100 * sum(sorted(page_counts, reverse=True)[:10]) / total_pages) if total_pages else 0,
        },
        "density_metrics": {
            "mean_borrowing_density":   sr(mean(density_nums)),
            "median_borrowing_density": sr(core.median(density_nums)) if density_nums else None,
            "max_borrowing_density":    sr(max(density_nums)) if density_nums else None,
            "min_borrowing_density":    sr(min(density_nums)) if density_nums else None,
            "std_dev_density":          sr(std_dev(density_nums)),
            "top_density_language":     top_density_lang,
            "languages_with_density":   n_density,
            "note": (
                "Density = arabic_pages / (lemmas + non-lemma forms). "
                "Computed from language_totals.json (lemmas+non_lemma where available). "
                "Represents the true proportional weight of Arabic loanwords in a language's lexicon."
            ),
        },
        "inequality_metrics": {
            "gini_coefficient":           sr(gini_coefficient(page_counts)),
            "herfindahl_hirschman_index": sr(herfindahl_hirschman(page_counts)),
            "shannon_entropy_bits":       sr(shannon_entropy(page_counts)),
            "normalized_entropy_0_to_1":  sr(normalized_entropy(page_counts)),
        },
        "typological_breakdown": {
            "by_family": {
                fam: {
                    "total_pages":    family_pages[fam],
                    "language_count": len(family_langs[fam]),
                    "share_pct":      sr(100 * family_pages[fam] / total_pages) if total_pages else 0,
                    "mean_density":   sr(mean(family_dens[fam])) if family_dens.get(fam) else None,
                    "max_density":    sr(max(family_dens[fam])) if family_dens.get(fam) else None,
                    "languages":      sorted(family_langs[fam]),
                }
                for fam in sorted(family_pages, key=family_pages.get, reverse=True)
            },
            "family_diversity_entropy": sr(shannon_entropy(list(family_pages.values()))),
            "family_gini":             sr(gini_coefficient(list(family_pages.values()))),
        },
        "geographical_breakdown": {
            "by_region": {
                region: {
                    "total_pages": region_pages[region],
                    "share_pct":   sr(100 * region_pages[region] / total_pages) if total_pages else 0,
                }
                for region in sorted(region_pages, key=region_pages.get, reverse=True)
            }
        },
        "dialect_analysis": {
            "dialect_rankings": {
                d: {
                    "total_pages":                 dialect_totals[d],
                    "language_count":              dialect_lang_counts[d],
                    "share_of_dialect_corpus_pct": sr(100 * dialect_totals[d] / total_dialect_pages) if total_dialect_pages else 0,
                }
                for d in sorted(dialect_totals, key=dialect_totals.get, reverse=True)
            },
            "dialect_diversity_entropy": sr(shannon_entropy(list(dialect_totals.values()))),
            "dialect_concentration_hhi": sr(herfindahl_hirschman(list(dialect_totals.values()))),
        },
    }


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# RANKINGS
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def compute_language_rankings(lang_stats: dict, total_pages: int) -> dict:
    sorted_by_pages   = sorted(lang_stats.items(), key=lambda x: x[1]["page_count"], reverse=True)
    sorted_by_density = sorted(
        [(l, d) for l, d in lang_stats.items() if d.get("borrowing_density") is not None],
        key=lambda x: x[1]["borrowing_density"], reverse=True
    )
    all_counts   = sorted(v["page_count"] for v in lang_stats.values())
    density_rank = {lang: rank for rank, (lang, _) in enumerate(sorted_by_density, 1)}

    rankings = {}
    for rank, (lang, data) in enumerate(sorted_by_pages, 1):
        rankings[lang] = {
            "rank_by_volume":        rank,
            "rank_by_density":       density_rank.get(lang),
            "rank_divergence":       (rank - density_rank[lang]) if density_rank.get(lang) else None,
            "page_count":            data["page_count"],
            "share_of_corpus_pct":   sr(100 * data["page_count"] / total_pages) if total_pages else 0,
            "percentile":            percentile_rank(all_counts, data["page_count"]),
            "borrowing_density":     data.get("borrowing_density"),
            "density_source":        data.get("density_source"),
            "lang_total_pages":      data.get("lang_total_pages"),
            "avg_page_length":       data["avg_page_length"],
            "total_content_length":  data.get("total_content_length", 0),
            "language_family":       data["language_family"],
            "family_inferred":       data.get("family_inferred"),
            "geo_region":            data["geo_region"],
        }
    return rankings


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# CLASSICAL vs. DIALECT
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def compute_dialect_vs_classical(lang_stats: dict, dialect_stats: dict) -> dict:
    dialect_per_lang = defaultdict(lambda: {"total_dialect_pages": 0, "dialects": {}})
    for dialect, langs in dialect_stats.items():
        for lang, data in langs.items():
            dialect_per_lang[lang]["total_dialect_pages"] += data["page_count"]
            dialect_per_lang[lang]["dialects"][dialect]    = data["page_count"]

    combined      = {}
    all_languages = set(lang_stats.keys()) | set(dialect_per_lang.keys())
    for lang in sorted(all_languages):
        classical = lang_stats.get(lang, {}).get("page_count", 0)
        dialect   = dialect_per_lang[lang]["total_dialect_pages"]
        total     = classical + dialect
        combined[lang] = {
            "classical_pages":   classical,
            "dialect_pages":     dialect,
            "total_pages":       total,
            "classical_share":   sr(100 * classical / total) if total else 0,
            "dialect_share":     sr(100 * dialect   / total) if total else 0,
            "primary_source":    "Classical" if classical >= dialect else "Dialect",
            "dialects_involved": dialect_per_lang[lang]["dialects"],
            "language_family":   lang_stats.get(lang, {}).get("language_family", "Unknown"),
        }
    return {
        "per_language":                       combined,
        "languages_borrowing_only_classical": sum(1 for v in combined.values() if v["dialect_pages"]==0 and v["classical_pages"]>0),
        "languages_borrowing_only_dialects":  sum(1 for v in combined.values() if v["classical_pages"]==0 and v["dialect_pages"]>0),
        "languages_borrowing_both":           sum(1 for v in combined.values() if v["classical_pages"]>0 and v["dialect_pages"]>0),
    }


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# MARKDOWN REPORT
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def generate_markdown_report(corpus_stats, lang_rankings, dialect_vs_classical,
                              dialect_stats, dialect_overlap, outliers, input_file):
    ov   = corpus_stats["overview"]
    dm   = corpus_stats["distribution_metrics"]
    dens = corpus_stats["density_metrics"]
    ineq = corpus_stats["inequality_metrics"]
    typ  = corpus_stats["typological_breakdown"]
    geo  = corpus_stats["geographical_breakdown"]
    da   = corpus_stats["dialect_analysis"]
    dvc  = dialect_vs_classical

    top_langs    = sorted(lang_rankings.items(), key=lambda x: x[1]["rank_by_volume"])[:20]
    top_density  = sorted(
        [(l, d) for l, d in lang_rankings.items() if d.get("borrowing_density") is not None],
        key=lambda x: x[1]["borrowing_density"], reverse=True
    )[:20]
    top_dialects = sorted(da["dialect_rankings"].items(), key=lambda x: x[1]["total_pages"], reverse=True)

    L = []; a = L.append

    a("# Arabic Loanword Influence: A Quantitative Analysis of Wiktionary Data")
    a(f"\n> **Generated:** {ov['generated_at']}  \n> **Source:** `{input_file}`  \n> **Pipeline:** 1.0.0\n")
    a("---\n")
    a("## Table of Contents\n")
    for i, title in enumerate([
        "Corpus Overview", "Distribution & Inequality Metrics",
        "Borrowing Density Analysis (True Lexical Proportions)",
        "Top Languages \u2014 Volume Ranking", "Top Languages \u2014 Density Ranking",
        "Typological Analysis: Language Families", "Geographical Spread",
        "Arabic Dialect Analysis", "Cross-Dialect Overlap",
        "Classical vs. Dialect Arabic", "Statistical Outliers",
        "Unknown & Inferred Languages", "Research Implications & Next Steps",
    ], 1):
        slug = title.lower().replace(" ", "-").replace("(","").replace(")","").replace(":","").replace("&","").replace("'","").replace(",","")
        slug = re.sub(r"-+", "-", slug).strip("-")
        a(f"{i}. [{title}](#{i}-{slug})")
    a("\n---\n")

    # 1. Overview
    a("## 1. Corpus Overview\n")
    a("| Metric | Value |")
    a("|--------|-------|")
    a(f"| Languages borrowing from Classical Arabic | **{ov['total_languages_borrowing_classical_arabic']:,}** |")
    a(f"| Total pages \u2014 Classical Arabic | {ov['total_pages_classical']:,} |")
    a(f"| Languages borrowing from Arabic dialects | {ov['total_languages_borrowing_any_dialect']:,} |")
    a(f"| Total pages \u2014 Dialect Arabic | {ov['total_dialect_pages']:,} |")
    a(f"| Total pages \u2014 all Arabic sources | **{ov['total_pages_all_sources']:,}** |")
    a(f"| Arabic dialects documented | {ov['total_dialects_documented']} |")
    ratio = ov['classical_vs_dialect_ratio']
    a(f"| Classical-to-Dialect ratio | {ratio if ratio else 'N/A'} |")
    fr = ov["family_resolution"]
    a(f"| Family: curated / inferred / unknown | {fr['curated']} / {fr['inferred']} / {fr['unknown']} |")
    a(f"| Density data coverage | {ov['density_coverage']} |")
    a("")

    # 2. Inequality
    a("## 2. Distribution & Inequality Metrics\n")
    a("| Metric | Value |")
    a("|--------|-------|")
    a(f"| Mean pages per language | {dm['mean_pages_per_language']} |")
    a(f"| Median pages | {dm['median_pages']:,} |")
    a(f"| Max \u2014 top language | {dm['max_pages']:,} (**{dm['top_language_by_volume']}**) |")
    a(f"| Min | {dm['min_pages']:,} |")
    a(f"| Std. deviation | {dm['std_dev_pages']} |")
    a(f"| Top 10 languages' share | **{dm['top_10_languages_share_pct']}%** |")
    a("")
    a("| Index | Value | Note |")
    a("|-------|-------|------|")
    a(f"| Gini Coefficient | **{ineq['gini_coefficient']}** | 0=equality \u00b7 1=full concentration |")
    a(f"| HHI | **{ineq['herfindahl_hirschman_index']}** | 1/n = equal shares \u00b7 1 = one recipient holds all pages |")
    a(f"| Shannon Entropy | **{ineq['shannon_entropy_bits']} bits** | higher = more even spread |")
    a(f"| Normalized Entropy | **{ineq['normalized_entropy_0_to_1']}** | 1.0 = perfectly uniform |")
    a("")
    a("> **Note on Gini vs HHI:** Gini describes how unequally pages are spread across recipient languages;")
    a("> HHI describes how much of the total the largest recipients hold. Neither index identifies a")
    a("> particular distribution family; see analysis/distribution.json for the tail-model comparison.\n")

    # 3. Density
    a("## 3. Borrowing Density Analysis (True Lexical Proportions)\n")
    a("> **Borrowing density** = Arabic loanword pages \u00f7 (lemmas + non-lemma forms)")
    a("> computed from `language_totals.json`. This is the *true* proportional weight of Arabic")
    a("> in a language's Wiktionary lexicon, normalised for wiki size and morphological richness.\n")
    a("| Metric | Value |")
    a("|--------|-------|")
    a(f"| Mean density | {dens['mean_borrowing_density']} |")
    a(f"| Median density | {dens['median_borrowing_density']} |")
    a(f"| Max density | {dens['max_borrowing_density']} \u2014 **{dens['top_density_language']}** |")
    a(f"| Min density | {dens['min_borrowing_density']} |")
    a(f"| Std. deviation | {dens['std_dev_density']} |")
    a(f"| Languages with density data | {dens['languages_with_density']} |")
    a(f"\n> *{dens['note']}*\n")

    # 4. Volume ranking
    a("## 4. Top Languages \u2014 Volume Ranking\n")
    a("| Rank | Language | Pages | Share% | Density | Family | Region |")
    a("|------|----------|-------|--------|---------|--------|--------|")
    for lang, d in top_langs:
        dens_val = f"{d['borrowing_density']:.4f}" if d.get("borrowing_density") is not None else "\u2014"
        a(f"| {d['rank_by_volume']} | {lang} | {d['page_count']:,} | {d['share_of_corpus_pct']:.2f} | {dens_val} | {d['language_family']} | {d['geo_region']} |")
    a("")

    # 5. Density ranking
    a("## 5. Top Languages \u2014 Density Ranking\n")
    a("> Languages ranked by *proportional* Arabic influence (density).")
    a("> The rank divergence column shows how many places a language moves")
    a("> between volume and density rankings \u2014 large divergence = important research signal.\n")
    a("| Rank | Language | Density | Pages | Lang Total | Rank Divergence | Family |")
    a("|------|----------|---------|-------|------------|-----------------|--------|")
    for rank, (lang, d) in enumerate(top_density, 1):
        div = d.get("rank_divergence")
        div_str = f"{div:+d}" if div is not None else "\u2014"
        lang_total = f"{d['lang_total_pages']:,}" if d.get("lang_total_pages") else "\u2014"
        a(f"| {rank} | {lang} | {d['borrowing_density']:.4f} | {d['page_count']:,} | {lang_total} | {div_str} | {d['language_family']} |")
    a("")

    # 6. Typological
    a("## 6. Typological Analysis: Language Families\n")
    a(f"- Family diversity entropy: **{typ['family_diversity_entropy']} bits**")
    a(f"- Family Gini coefficient: **{typ['family_gini']}**\n")
    a("| Family | Pages | Languages | Share% | Mean Density | Max Density | Sample Languages |")
    a("|--------|-------|-----------|--------|--------------|-------------|-----------------|")
    for fam, data in typ["by_family"].items():
        sample = ", ".join(data["languages"][:4])
        if len(data["languages"]) > 4:
            sample += f" +{len(data['languages'])-4}"
        md  = f"{data['mean_density']:.4f}" if data.get("mean_density") is not None else "\u2014"
        mxd = f"{data['max_density']:.4f}"  if data.get("max_density")  is not None else "\u2014"
        a(f"| {fam} | {data['total_pages']:,} | {data['language_count']} | {data['share_pct']:.2f} | {md} | {mxd} | {sample} |")
    a("")

    # 7. Geography
    a("## 7. Geographical Spread\n")
    a("| Region | Pages | Share% |")
    a("|--------|-------|--------|")
    for region, data in geo["by_region"].items():
        a(f"| {region} | {data['total_pages']:,} | {data['share_pct']:.2f} |")
    a("")

    # 8. Dialects
    a("## 8. Arabic Dialect Analysis\n")
    a(f"- Dialect diversity entropy: **{da['dialect_diversity_entropy']} bits**")
    a(f"- Dialect concentration HHI: **{da['dialect_concentration_hhi']}**\n")
    a("| Dialect | Pages | Languages | Share% |")
    a("|---------|-------|-----------|--------|")
    for dialect, data in top_dialects:
        a(f"| {dialect} | {data['total_pages']:,} | {data['language_count']} | {data['share_of_dialect_corpus_pct']:.2f} |")
    a("")

    # 9. Dialect overlap
    a("## 9. Cross-Dialect Overlap\n")
    ov2 = dialect_overlap
    a(f"- Multi-dialect borrowers (\u22652): **{ov2['multi_dialect_borrowers_count']}**")
    a(f"- Single-dialect borrowers: **{ov2['single_dialect_borrowers_count']}**")
    a(f"- Maximum dialects for one language: **{ov2['max_dialect_overlap']}**\n")
    if ov2["top_multi_dialect_languages"]:
        a("| Language | Dialects | Total Pages | Dominant Dialect |")
        a("|----------|----------|-------------|-----------------|")
        for entry in ov2["top_multi_dialect_languages"]:
            a(f"| {entry['language']} | {entry['dialect_count']} | {entry['total_dialect_pages']:,} | {entry['dominant_dialect']} |")
    a("")
    if ov2["dialect_co_occurrence"]:
        a("### Most Co-occurring Dialect Pairs\n")
        a("| Dialect A | Dialect B | Co-occurrences |")
        a("|-----------|-----------|---------------|")
        for pair in ov2["dialect_co_occurrence"][:10]:
            a(f"| {pair['dialect_a']} | {pair['dialect_b']} | {pair['co_occurrences']} |")
    a("")

    # 10. Classical vs Dialect
    a("## 10. Classical vs. Dialect Arabic\n")
    a("| Category | Count |")
    a("|----------|-------|")
    a(f"| Only Classical Arabic | {dvc['languages_borrowing_only_classical']} |")
    a(f"| Only dialect Arabic | {dvc['languages_borrowing_only_dialects']} |")
    a(f"| Both | {dvc['languages_borrowing_both']} |")
    a("")
    top_both = sorted(
        [(l, d) for l, d in dvc["per_language"].items() if d["dialect_pages"] > 0],
        key=lambda x: x[1]["total_pages"], reverse=True
    )[:15]
    if top_both:
        a("| Language | Classical | Dialect | Total | Classical% | Primary | Family |")
        a("|----------|-----------|---------|-------|------------|---------|--------|")
        for lang, d in top_both:
            a(f"| {lang} | {d['classical_pages']:,} | {d['dialect_pages']:,} | {d['total_pages']:,} | {d['classical_share']:.1f} | {d['primary_source']} | {d['language_family']} |")
    a("")

    # 11. Outliers
    a("## 11. Statistical Outliers\n")
    a("Detection: Z-score |z|>2.5 and IQR fence (1.5\u00d7IQR).\n")
    for block_key, label in [
        ("page_count_outliers",      "Page Count"),
        ("density_outliers",         "Borrowing Density"),
        ("page_length_outliers",     "Average Page Length"),
        ("dialect_overlap_outliers", "Dialect Overlap"),
    ]:
        block = outliers.get(block_key, {})
        if not block or not block.get("outliers"):
            continue
        a(f"### {label} Outliers (n={block['outlier_count']})")
        a(f"mean={block['mean']}  \u03c3={block['std_dev']}  IQR=[{block['iqr_lower_fence']}, {block['iqr_upper_fence']}]\n")
        a("| Language | Value | Z-score | Severity | Direction |")
        a("|----------|-------|---------|----------|-----------|")
        for lang, info in list(block["outliers"].items())[:12]:
            a(f"| {lang} | {info['value']} | {info['z_score']} | {info['severity']} | {info['direction']} |")
        a("")

    # 12. Unknown/Inferred
    a("## 12. Unknown & Inferred Languages\n")
    fr = ov["family_resolution"]
    a(f"- **{fr['curated']}** languages matched the curated taxonomy exactly.")
    a(f"- **{fr.get('wiktionary', 0)}** languages resolved via Wiktionary:List_of_languages.")
    a(f"- **{fr['inferred']}** languages had family inferred from name patterns.")
    a(f"- **{fr['unknown']}** languages remain unresolved \u2192 listed in `unknown_languages.json`.\n")
    a("> Cross-reference with [Glottolog](https://glottolog.org) to resolve unknown families.\n")

    # 13. Implications
    a("## 13. Research Implications & Next Steps\n")
    a("### Key Findings\n")
    a(f"- **Gini={ineq['gini_coefficient']}** with **HHI={ineq['herfindahl_hirschman_index']}**: pages are unequally spread across recipients and no single recipient holds a majority of them.")
    a("- **Density and volume rankings differ** \u2014 see paper/table2_volume_top25.csv and paper/table3_density_tierA.csv for the rankings and their comparison sets.")
    a("- **Dialect pages are concentrated in a few varieties** \u2014 see paper/table5_dialects.csv; the role of documentation practice in this concentration is not tested here.\n")
    a("### Caveats\n")
    a("- **Page \u2260 token.** Each Wiktionary page = one entry. Frequency of use is unknown.")
    a("- **Density denominator.** Even with lemmas+non_lemma, Wiktionary coverage \u2260 actual lexicon size.")
    a("  Languages with sparse Wiktionary presence may show inflated density.")
    a("- **Category inconsistency.** Dialect loanwords sometimes filed under generic *Arabic*.")
    a("- **Wiktionary bias.** Well-documented languages are overrepresented.\n")
    a("### Recommended Next Steps\n")
    a("1. **Resolve `unknown_languages.json`** using Glottolog codes.")
    a("2. **Fetch entry content** via Wiktionary API to count loanword *tokens* and semantic domains.")
    a("3. **Semantic domain tagging** \u2014 categorise by domain (religion, trade, science, food, military).")
    a("4. **Historical periodisation** \u2014 map contact episodes (Islamic expansion, Abbasid, Ottoman, colonial).")
    a("5. **Phonological adaptation** \u2014 analyse how Arabic phonemes are adapted per borrowing language.")
    a("6. **Baseline comparison** \u2014 run same pipeline for Persian and Turkish to contextualise Arabic influence.")
    a("7. **Density validation** \u2014 cross-check density with independent lexical frequency corpora.\n")
    a("---\n*Pipeline 1.0.0 \u2014 Wiktionary category metadata analysis.*  ")
    a("*Cite both source corpus and pipeline when using these results.*")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════════════════
# SINGLE-PASS SCAN, DENOMINATORS FROM THE SAME FILE, PAPER TABLES
# ═══════════════════════════════════════════════════════════════════════════

scan_input = core.scan_input
derive_totals = core.derive_totals
membership_pass = core.membership_pass
parse_candidates = core.parse_candidates


def _pages_map(records):
    """{language: {id: (title, page_length)}} from the records of the classical stream."""
    out = defaultdict(dict)
    for r in records:
        for p in r.get("pages", []):
            out[r["extracted_language"]].setdefault(p.get("id"), (p.get("title"), p.get("page_length", 0)))
    return out


def _fmt(v, nd=6):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return v


def _write_csv(path: Path, header: list, rows: list):
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for r in rows:
            w.writerow([_fmt(v) for v in r])
    print(f"  ✓ {str(path.relative_to(path.parent.parent)):<54} {len(rows):>6,} rows")


def _rank_in(items: list, key) -> dict:
    """Competition ranks (descending) of items by key within the list."""
    vals = [key(i) for i in items]
    ranks = core.rank_values(vals, descending=True)
    return {id(i): r for i, r in zip(items, ranks)}


def _inventory_band(total):
    if total is None:
        return "no inventory"
    for hi, lab in ((1000, "<1,000"), (3000, "1,000-2,999"), (10000, "3,000-9,999"), (30000, "10,000-29,999")):
        if total < hi:
            return lab
    return "≥30,000"


def paper_pipeline(scan, classical_records, dialect_records, totals, file_totals, wikt_families, args, out_root: Path, run_info: dict):
    paper, valid, ana = out_root / "paper", out_root / "validation", out_root / "analysis"
    for d in (paper, valid):
        d.mkdir(parents=True, exist_ok=True)
    checks = []

    def check(label, expected, actual, tol=0):
        ok = (expected == actual) if tol == 0 else abs(expected - actual) <= tol
        checks.append({"check": label, "expected": expected, "actual": actual, "ok": bool(ok)})

    outward, inward, unresolved = parse_candidates(scan)

    # ── streams (the two category patterns of the pipeline) ──
    cls_pages = _pages_map(classical_records)
    dia_pages = defaultdict(lambda: defaultdict(dict))        # language -> dialect -> {id: (title, len)}
    for r in dialect_records:
        for p in r.get("pages", []):
            dia_pages[r["extracted_language"]][r["extracted_dialect"]].setdefault(p.get("id"), (p.get("title"), p.get("page_length", 0)))
    langs = sorted(set(cls_pages) | set(dia_pages))

    # ── layer structure (all relation phrases whose source is an Arabic variety) ──
    layers = defaultdict(lambda: defaultdict(set))            # layer -> recipient -> ids   (source 'Arabic' exactly)
    layers_dialect = defaultdict(lambda: defaultdict(set))    # layer -> recipient -> ids   (source '<X> Arabic')
    layer_phrase, layer_categories = {}, defaultdict(int)
    ids_all = defaultdict(set)
    for rec in outward:
        ids = {p.get("id") for p in rec["pages"]}
        tgt = layers if rec["source"] == "Arabic" else layers_dialect
        tgt[rec["layer"]][rec["recipient"]] |= ids
        layer_phrase[rec["layer"]] = rec["relation"]
        layer_categories[rec["layer"]] += 1
        ids_all[rec["recipient"]] |= ids
    for lang in langs:
        ids_all[lang] |= set(cls_pages.get(lang, {}))
        for d in dia_pages.get(lang, {}).values():
            ids_all[lang] |= set(d)

    # ── numerator split between lemma and non-lemma pages (same file) ──
    if args.no_membership:
        hits = {lang: {"lemma": set(), "non_lemma": set()} for lang in ids_all}
        membership_done = False
    else:
        print("  Membership pass (lemma / non-lemma split of the numerator) ...")
        hits = membership_pass(Path(args.input), ids_all)
        membership_done = True

    # ── language table ──
    rows = []
    for lang in langs:
        ids = set(cls_pages.get(lang, {}))
        fam_label, fam_src = infer_family(lang, wikt_families)
        fam, branch, kind = core.split_family(fam_label)
        tot = totals.get(lang) or {}
        L, N, T = tot.get("lemmas"), tot.get("non_lemma"), tot.get("total")
        A = len(ids)
        A_l = len(ids & hits[lang]["lemma"]) if membership_done else None
        A_n = len(ids & hits[lang]["non_lemma"]) if membership_done else None
        A_b = len(ids & hits[lang]["lemma"] & hits[lang]["non_lemma"]) if membership_done else None
        A_x = (A - len(ids & (hits[lang]["lemma"] | hits[lang]["non_lemma"]))) if membership_done else None
        bd = (A / T) if (T and A) else None
        ci = core.wilson_interval(A, T) if (T and A) else (None, None)
        bd_lem = (A_l / L) if (membership_done and L) else None
        ci_l = core.wilson_interval(A_l, L) if (membership_done and L and A_l is not None) else (None, None)
        bd_all_over_L = (A / L) if L else None
        d_union = set()
        for d in dia_pages.get(lang, {}).values():
            d_union |= set(d)
        rows.append({
            "language": lang, "is_arabic_variety": core.is_arabic_variety(lang), "family_label": fam_label, "family": fam, "branch": branch,
            "classification": kind, "family_source": fam_src, "region": infer_region(lang),
            "pages": A, "pages_lemma": A_l, "pages_non_lemma": A_n, "pages_both": A_b, "pages_neither": A_x,
            "lemmas": L, "non_lemma": N, "total": T, "denominator_source": tot.get("source"),
            "bd": bd, "bd_ci_low": ci[0], "bd_ci_high": ci[1],
            "bd_lemma_numerator_over_lemmas": bd_lem, "bd_lemma_ci_low": ci_l[0], "bd_lemma_ci_high": ci_l[1],
            "bd_all_pages_over_lemmas": bd_all_over_L,
            "tier": core.tier_of(A) if A else "", "inventory_band": _inventory_band(T),
            "dialect_pages": len(d_union), "classical_dialect_overlap": len(ids & d_union), "union_pages": len(ids | d_union),
            "dialects": sorted(dia_pages.get(lang, {})),
        })
    R = {r["language"]: r for r in rows}
    cls_rows = [r for r in rows if r["pages"] > 0]
    nv_rows = [r for r in cls_rows if not r["is_arabic_variety"]]
    tierA = [r for r in nv_rows if r["tier"] == "A" and r["bd"] is not None]

    # ── rankings: one explicit comparison set per column ──
    rk_vol_corpus = _rank_in(nv_rows, lambda r: r["pages"])
    dens_set = [r for r in nv_rows if r["bd"] is not None]
    rk_den_corpus = _rank_in(dens_set, lambda r: r["bd"])
    rk_vol_A = _rank_in(tierA, lambda r: r["pages"])
    rk_den_A = _rank_in(tierA, lambda r: r["bd"])
    for r in nv_rows:
        r["volume_rank_corpus"] = rk_vol_corpus[id(r)]
        r["density_rank_corpus"] = rk_den_corpus.get(id(r))
        r["divergence_corpus"] = (r["volume_rank_corpus"] - r["density_rank_corpus"]) if r["density_rank_corpus"] else None
        r["volume_rank_tierA"] = rk_vol_A.get(id(r))
        r["density_rank_tierA"] = rk_den_A.get(id(r))
        r["divergence_tierA"] = (r["volume_rank_tierA"] - r["density_rank_tierA"]) if id(r) in rk_vol_A else None

    # ── distribution of pages over recipients ──
    counts_nv = [r["pages"] for r in nv_rows]
    counts_all = [r["pages"] for r in cls_rows]

    def dist(c):
        n = len(c)
        return {"n_recipients": n, "total_pages": sum(c), "median_pages": core.median(c), "max_pages": max(c) if c else None,
                "gini": core.gini(c), "gini_normalised_by_n_over_n_minus_1": core.gini_normalised(c), "hhi": core.hhi(c),
                "hhi_minimum_possible_1_over_n": (1 / n) if n else None, "shannon_entropy_bits": core.shannon_entropy(c),
                "max_entropy_bits_log2_n": math.log2(n) if n > 1 else None, "normalised_entropy": core.normalized_entropy(c),
                "effective_number_of_recipients_2_to_H": core.effective_number(c),
                "top10_share_pct": 100 * sum(sorted(c, reverse=True)[:10]) / sum(c) if sum(c) else None}

    distribution = {"excluding_arabic_varieties": dist(counts_nv), "including_arabic_varieties": dist(counts_all),
                    "tier_A_only": dist([r["pages"] for r in tierA]),
                    "definitions": {"gini": "G = 2*sum_i(i*x_(i)) / (n*sum x) - (n+1)/n, x ascending; maximum (n-1)/n for n recipients",
                                    "hhi": "sum of squared page shares; ranges from 1/n to 1; no interpretive threshold is applied",
                                    "shannon_entropy": "H = -sum p_i log2 p_i with p_i the page share of recipient i; normalised entropy = H / log2 n",
                                    "population": "recipients with at least one page in the borrowed-from-Arabic category; languages with none are not in the vector"}}
    if not args.no_fit:
        print(f"  Heavy-tail model comparison (bootstrap reps = {args.fit_reps}) ...")
        distribution["tail_model_comparison_excluding_arabic_varieties"] = core.distribution_fit_report(counts_nv, reps=args.fit_reps, seed=args.seed)
    (ana / "distribution.json").write_text(json.dumps(distribution, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── sensitivity of density rankings ──
    def ranking_names(rs, key):
        return [r["language"] for r in sorted(rs, key=lambda r: (-key(r), r["language"]))]

    sens = {"set": "Tier A, Arabic varieties excluded", "n": len(tierA), "denominators": {}, "minimum_inventory": {}, "inventory_bands": {}, "size_vs_density": {}}
    watch = ["Uzbek", "Uyghur", "Hausa", "Tigre", "Persian", "English", "Spanish", "French", "Swahili", "Turkish", "Ottoman Turkish"]
    variants = {"A_over_lemmas+non_lemma (paper)": lambda r: r["bd"],
                "A_over_lemmas": lambda r: r["bd_all_pages_over_lemmas"],
                "A_lemma_pages_over_lemmas": lambda r: r["bd_lemma_numerator_over_lemmas"]}
    for name, fn in variants.items():
        sub = [r for r in tierA if fn(r) is not None]
        if len(sub) < 3:
            continue
        names = ranking_names(sub, fn)
        base_vals = [r["bd"] for r in sub]
        alt_vals = [fn(r) for r in sub]
        pos = {lang: (names.index(lang) + 1) for lang in watch if lang in names}
        sens["denominators"][name] = {"n": len(sub), "spearman_with_paper_ranking": core.spearman(base_vals, alt_vals), "kendall_tau_b_with_paper_ranking": core.kendall_tau_b(base_vals, alt_vals),
                                      "top10_overlap_with_paper_top10": core.top_k_overlap(ranking_names(sub, lambda r: r["bd"]), names, 10), "top5": names[:5],
                                      "rank_of_watched_languages": pos}
    for thr in (500, 1000, 2000, 5000):
        sub = [r for r in tierA if (r["total"] or 0) >= thr]
        if len(sub) < 3:
            sens["minimum_inventory"][str(thr)] = {"n": len(sub), "note": "too few languages"}
            continue
        names = ranking_names(sub, lambda r: r["bd"])
        sens["minimum_inventory"][str(thr)] = {"n": len(sub), "excluded": sorted(set(r["language"] for r in tierA) - set(r["language"] for r in sub)),
                                               "top10": names[:10]}
    for label, rs in (("tier_A", tierA), ("tiers_A_B_C", [r for r in nv_rows if r["tier"] in "ABC" and r["bd"] is not None])):
        bands = defaultdict(list)
        for r in rs:
            bands[r["inventory_band"]].append(r["bd"])
        sens["inventory_bands"][label] = {b: {"n": len(v), "median_bd": core.median(v), "mean_bd": core.mean(v), "min_bd": min(v), "max_bd": max(v)} for b, v in sorted(bands.items())}
        if len(rs) >= 3:
            sens["size_vs_density"][label] = {"n": len(rs), "spearman_log_total_vs_bd": core.spearman([math.log(r["total"]) for r in rs], [r["bd"] for r in rs]),
                                              "spearman_log_total_vs_pages": core.spearman([math.log(r["total"]) for r in rs], [r["pages"] for r in rs])}
    (ana / "sensitivity.json").write_text(json.dumps(sens, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── family level ──
    def family_table(level, sel_label, pred):
        groups = defaultdict(list)
        for r in nv_rows:
            if r["classification"] != "genealogical":
                continue
            key = r["family"] if level == "family" else (r["family"] + (" / " + r["branch"] if r["branch"] else " / (no branch given)"))
            groups[key].append(r)
        out = []
        total_pages = sum(r["pages"] for r in nv_rows)
        for k, rs in groups.items():
            inc = [r for r in rs if r["bd"] is not None and pred(r)]
            vals = [r["bd"] for r in inc]
            lo, hi = core.bootstrap_mean_ci(vals, reps=args.ci_reps, seed=args.seed) if len(vals) >= 5 else (None, None)
            mx = max(inc, key=lambda r: r["bd"]) if inc else None
            mn = min(inc, key=lambda r: r["bd"]) if inc else None
            tA = sum(r["total"] for r in inc)
            out.append({"group": k, "languages_assigned": len(rs), "languages_included": len(inc), "pages_all_tiers": sum(r["pages"] for r in rs),
                        "share_of_pages_pct": 100 * sum(r["pages"] for r in rs) / total_pages if total_pages else None,
                        "mean_bd": core.mean(vals), "mean_bd_ci_low": lo, "mean_bd_ci_high": hi, "median_bd": core.median(vals),
                        "pooled_bd_sum_pages_over_sum_inventory": (sum(r["pages"] for r in inc) / tA) if tA else None,
                        "min_bd": mn["bd"] if mn else None, "min_bd_language": mn["language"] if mn else "",
                        "max_bd": mx["bd"] if mx else None, "max_bd_language": mx["language"] if mx else "",
                        "note": ("fewer than 5 languages included: descriptive only, no interval" if 0 < len(inc) < 5 else ("no language meets the inclusion rule" if not inc else ""))})
        return sorted(out, key=lambda x: -x["pages_all_tiers"])

    fam_sets = {"tier_A": lambda r: r["tier"] == "A", "tiers_A_B": lambda r: r["tier"] in ("A", "B"), "all_tiers_with_density": lambda r: True}
    fam_cols = ["group", "languages_assigned", "languages_included", "pages_all_tiers", "share_of_pages_pct", "mean_bd", "mean_bd_ci_low", "mean_bd_ci_high", "median_bd",
                "pooled_bd_sum_pages_over_sum_inventory", "min_bd", "min_bd_language", "max_bd", "max_bd_language", "note"]
    fam_json = {}
    for level in ("family", "branch"):
        for lab, pred in fam_sets.items():
            t = family_table(level, lab, pred)
            fam_json[f"{level}__{lab}"] = t
            _write_csv(paper / f"table4_{level}_{lab}.csv", fam_cols, [[x[c] for c in fam_cols] for x in t])
    nong = defaultdict(list)
    for r in nv_rows:
        if r["classification"] != "genealogical":
            nong[r["family_label"]].append(r)
    _write_csv(paper / "table4_non_genealogical_and_isolates.csv", ["group", "classification", "languages", "pages", "languages_with_density", "mean_bd_all_tiers"],
               [[k, v[0]["classification"], len(v), sum(r["pages"] for r in v), sum(1 for r in v if r["bd"] is not None), core.mean([r["bd"] for r in v if r["bd"] is not None])] for k, v in sorted(nong.items())])
    ar_var = sorted([r for r in cls_rows if r["is_arabic_variety"]], key=lambda r: -r["pages"])
    _write_csv(paper / "arabic_varieties_as_recipients.csv", ["language", "pages", "total", "bd", "bd_ci_low", "bd_ci_high", "tier"],
               [[r["language"], r["pages"], r["total"], r["bd"], r["bd_ci_low"], r["bd_ci_high"], r["tier"]] for r in ar_var])

    # ── dialect stream ──
    dial_totals = defaultdict(set)
    dial_langs = defaultdict(set)
    for lang, dd in dia_pages.items():
        for d, ids in dd.items():
            dial_totals[d] |= {(lang, i) for i in ids}
            dial_langs[d].add(lang)
    dial_counts = {d: len(v) for d, v in dial_totals.items()}
    dial_list = sorted(dial_counts, key=lambda d: (-dial_counts[d], d))
    dvals = [dial_counts[d] for d in dial_list]
    d_langs_all = sorted({l for ls in dial_langs.values() for l in ls})
    d_langs_nv = [l for l in d_langs_all if not core.is_arabic_variety(l)]
    cl_set = {r["language"] for r in nv_rows}
    dialect_summary = {
        "dialects": len(dial_list), "pages_unique_per_recipient_and_dialect": sum(dvals),
        "distinct_recipient_languages_borrowing_from_any_dialect": len(d_langs_all), "of_which_not_arabic_varieties": len(d_langs_nv),
        "sum_of_per_dialect_language_counts": sum(len(v) for v in dial_langs.values()),
        "hhi": core.hhi(dvals), "shannon_entropy_bits": core.shannon_entropy(dvals), "max_entropy_bits_log2_n_dialects": math.log2(len(dvals)) if len(dvals) > 1 else None,
        "configurations_excluding_arabic_varieties": {
            "classical_only": len(cl_set - set(d_langs_nv)), "classical_and_dialect": len(cl_set & set(d_langs_nv)), "dialect_only": len(set(d_langs_nv) - cl_set)},
        "pages_in_both_streams_for_the_same_recipient": sum(r["classical_dialect_overlap"] for r in rows),
        "unique_pages_all_streams_union_per_recipient": sum(r["union_pages"] for r in rows),
    }
    (ana / "dialect_streams.json").write_text(json.dumps(dialect_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    t5 = [[i + 1, d, dial_counts[d], 100 * dial_counts[d] / sum(dvals) if sum(dvals) else None, len(dial_langs[d])] for i, d in enumerate(dial_list)]
    _write_csv(paper / "table5_dialects.csv", ["rank", "dialect", "pages", "share_pct", "recipient_languages"], t5)

    # ── layers (other relation phrases with an Arabic source) ──
    lay_rows = []
    borrowed_layer = "terms_borrowed"
    for lang in sorted(set(l for d in list(layers.values()) + list(layers_dialect.values()) for l in d)):
        row = {"language": lang, "is_arabic_variety": core.is_arabic_variety(lang)}
        b_all = layers.get(borrowed_layer, {}).get(lang, set()) | layers_dialect.get(borrowed_layer, {}).get(lang, set())
        row["borrowed_any_arabic"] = len(b_all)
        for ly in sorted(layers):
            row[f"{ly}__source_Arabic"] = len(layers[ly].get(lang, set()))
        for ly in sorted(layers_dialect):
            row[f"{ly}__source_dialect"] = len(layers_dialect[ly].get(lang, set()))
        der = layers.get("terms_derived", {}).get(lang, set()) | layers_dialect.get("terms_derived", {}).get(lang, set())
        row["derived_not_in_borrowed"] = len(der - b_all)
        row["derived_and_borrowed"] = len(der & b_all)
        lay_rows.append(row)
    lay_cols = sorted({k for r in lay_rows for k in r}, key=lambda k: (k not in ("language", "is_arabic_variety", "borrowed_any_arabic"), k))
    _write_csv(paper / "layers_by_recipient.csv", lay_cols, [[r.get(c, 0) if c not in ("language", "is_arabic_variety") else r[c] for c in lay_cols] for r in lay_rows])
    layer_summary = {ly: {"relation_phrase": layer_phrase[ly], "categories": layer_categories[ly],
                          "recipients_source_Arabic": len(layers.get(ly, {})), "pages_source_Arabic": sum(len(v) for v in layers.get(ly, {}).values()),
                          "recipients_source_dialect": len(layers_dialect.get(ly, {})), "pages_source_dialect": sum(len(v) for v in layers_dialect.get(ly, {}).values())}
                     for ly in sorted(layer_phrase)}
    (ana / "layers_summary.json").write_text(json.dumps(layer_summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── Arabic-related categories outside the two streams ──
    pat_cats = {r["category"] for r in classical_records} | {r["category"] for r in dialect_records}
    outside = [c for c in outward if c["relation"] == "terms borrowed" and c["category"] not in pat_cats]
    _write_csv(paper / "arabic_related_categories_outside_the_two_streams.csv", ["category", "recipient", "relation", "source", "pages", "reason"],
               [[c["category"], c["recipient"], c["relation"], c["source"], len(c["pages"]), c.get("reason", "borrowed-from category with an Arabic source not matched by the two patterns")] for c in outside] +
               [[u["category"], u.get("recipient", ""), u.get("relation", ""), u.get("source", ""), len(u["pages"]), u["reason"]] for u in unresolved])

    # ── tables ──
    lang_cols = ["language", "is_arabic_variety", "family", "branch", "classification", "family_source", "region", "tier", "pages", "pages_lemma", "pages_non_lemma", "pages_both", "pages_neither",
                 "lemmas", "non_lemma", "total", "denominator_source", "bd", "bd_ci_low", "bd_ci_high", "bd_lemma_numerator_over_lemmas", "bd_lemma_ci_low", "bd_lemma_ci_high",
                 "bd_all_pages_over_lemmas", "inventory_band", "volume_rank_corpus", "density_rank_corpus", "divergence_corpus", "volume_rank_tierA", "density_rank_tierA", "divergence_tierA",
                 "dialect_pages", "classical_dialect_overlap", "union_pages"]
    all_sorted = sorted(rows, key=lambda r: (-r["pages"], r["language"]))
    _write_csv(paper / "languages_all.csv", lang_cols, [[r.get(c) for c in lang_cols] for r in all_sorted])
    t2 = [r for r in nv_rows if r["volume_rank_corpus"] <= 25 or False]
    t2 = sorted([r for r in nv_rows if r["volume_rank_corpus"] <= 25], key=lambda r: (r["volume_rank_corpus"], r["language"]))
    _write_csv(paper / "table2_volume_top25.csv", ["volume_rank_corpus", "language", "pages", "share_of_pages_pct_excl_arabic_varieties", "bd", "density_rank_corpus", "divergence_corpus", "tier",
                                                    "volume_rank_tierA", "density_rank_tierA", "divergence_tierA", "family_label", "region"],
               [[r["volume_rank_corpus"], r["language"], r["pages"], 100 * r["pages"] / sum(counts_nv), r["bd"], r["density_rank_corpus"], r["divergence_corpus"], r["tier"], r["volume_rank_tierA"],
                 r["density_rank_tierA"], r["divergence_tierA"], r["family_label"], r["region"]] for r in t2])
    t3 = sorted(tierA, key=lambda r: (r["density_rank_tierA"], r["language"]))
    _write_csv(paper / "table3_density_tierA.csv", ["density_rank_tierA", "language", "bd", "bd_ci_low", "bd_ci_high", "pages", "total", "volume_rank_tierA", "divergence_tierA", "family_label"],
               [[r["density_rank_tierA"], r["language"], r["bd"], r["bd_ci_low"], r["bd_ci_high"], r["pages"], r["total"], r["volume_rank_tierA"], r["divergence_tierA"], r["family_label"]] for r in t3])
    tier_counts = {t: sum(1 for r in nv_rows if r["tier"] == t) for t in "ABCD"}
    tier_counts_all = {t: sum(1 for r in cls_rows if r["tier"] == t) for t in "ABCD"}
    total_cls = sum(counts_all)
    total_dia = sum(dvals)
    t1 = [["Languages with pages in 'terms borrowed from Arabic' (all recipients)", len(cls_rows)],
          ["  of which Arabic varieties", len(ar_var)], ["  of which not Arabic varieties", len(nv_rows)],
          ["Pages, classical stream (unique per recipient)", total_cls], ["Pages, classical stream, Arabic varieties excluded", sum(counts_nv)],
          ["Recipient languages with at least one dialect page", len(d_langs_all)], ["Arabic dialects documented as source", len(dial_list)],
          ["Pages, dialect stream (unique per recipient and dialect)", total_dia],
          ["Pages in both streams for the same recipient (counted once in the union)", dialect_summary["pages_in_both_streams_for_the_same_recipient"]],
          ["Pages, union of both streams per recipient", dialect_summary["unique_pages_all_streams_union_per_recipient"]],
          ["Classical-to-dialect page ratio", (total_cls / total_dia) if total_dia else None],
          ["Languages with a denominator", sum(1 for r in cls_rows if r["total"])], ["Languages without a denominator", sum(1 for r in cls_rows if not r["total"])]]
    t1 += [[f"Tier {t} languages (Arabic varieties excluded)", tier_counts[t]] for t in "ABCD"]
    t1 += [[f"Tier {t} languages (all recipients)", tier_counts_all[t]] for t in "ABCD"]
    t1 += [["Family source: curated / wiktionary / inferred / unknown"] + ["/".join(str(sum(1 for r in cls_rows if r["family_source"] == s)) for s in ("curated", "wiktionary", "inferred", "unknown"))]]
    _write_csv(paper / "table1_corpus_summary.csv", ["metric", "value"], t1)

    # ── complete extraction record ──
    cat_rows = []
    for c in sorted(outward, key=lambda c: c["category"]) + sorted(inward, key=lambda c: c["category"]):
        cat_rows.append([c["category"], c.get("recipient"), c.get("relation"), c.get("source"), "outward" if c in outward else "inward", len(c["pages"]), c["page_count_source"], c["chunks"], c["declared_chunks"]])
    _write_csv(paper / "categories_extracted.csv", ["category", "recipient", "relation", "source", "direction", "pages_unique", "page_count_in_source", "chunks", "declared_chunks"], cat_rows)
    _write_csv(paper / "recipient_inventories.csv", ["language", "lemmas", "non_lemma", "total", "source"],
               [[l, totals[l]["lemmas"], totals[l]["non_lemma"], totals[l]["total"], totals[l]["source"]] for l in sorted(totals) if l in R])
    _write_csv(paper / "family_classification.csv", ["language", "family_label", "family", "branch", "classification", "family_source", "region"],
               [[r["language"], r["family_label"], r["family"], r["branch"], r["classification"], r["family_source"], r["region"]] for r in sorted(rows, key=lambda r: r["language"])])
    if file_totals:
        cc = []
        for l in sorted(R):
            f = file_totals.get(l)
            t = totals.get(l)
            if f and t:
                cc.append([l, t["lemmas"], f.get("lemmas"), t["non_lemma"], f.get("non_lemma"), t["total"], f.get("total"), "" if (t["total"] == f.get("total")) else "different"])
            elif f or t:
                cc.append([l, t and t["lemmas"], f and f.get("lemmas"), t and t["non_lemma"], f and f.get("non_lemma"), t and t["total"], f and f.get("total"), "present in one source only"])
        _write_csv(valid / "denominator_crosscheck_02a_vs_file.csv", ["language", "lemmas_02a", "lemmas_file", "non_lemma_02a", "non_lemma_file", "total_02a", "total_file", "status"], cc)

    # ── validation sample ──
    entries = []
    for lang in langs:
        r = R[lang]
        for pid, (title, ln) in cls_pages.get(lang, {}).items():
            tg = "A" if r["tier"] == "A" else ("B" if r["tier"] == "B" else "C-D")
            entries.append({"stratum": f"classical | {r['family']} | tier {tg}", "stream": "classical", "language": lang, "family": r["family"], "tier": r["tier"],
                            "category": f"{lang} terms borrowed from Arabic", "id": pid, "title": title, "page_length": ln})
        for d, pm in dia_pages.get(lang, {}).items():
            for pid, (title, ln) in pm.items():
                entries.append({"stratum": f"dialect | {d}", "stream": "dialect", "language": lang, "family": r["family"], "tier": r["tier"],
                                "category": f"{lang} terms borrowed from {d}", "id": pid, "title": title, "page_length": ln})
    sample = core.build_validation_sample(entries, total=args.validation_size, seed=args.seed)
    vrows = [[i + 1, s["stratum"], s["stratum_size"], s["sampled_n"], s["weight"], s["stream"], s["language"], s["family"], s["tier"], s["category"], s["id"], s["title"],
              core.wiktionary_url(s["title"], s["language"]), "", "", ""] for i, s in enumerate(sample)]
    _write_csv(valid / "validation_sample.csv", ["sample_id", "stratum", "stratum_size", "sampled_n", "weight", "stream", "language", "family", "tier", "category", "id", "title", "url",
                                                  "verdict", "proximate_source", "notes"], vrows)

    # ── consistency ──
    check("pages: table 'languages_all' == sum of per-recipient unique pages", total_cls, sum(r["pages"] for r in rows))
    check("pages: classical-stream records (unique pages) == per-recipient unique pages", sum(len(r["pages"]) for r in classical_records), total_cls)
    check("tier counts sum to recipients (all)", len(cls_rows), sum(tier_counts_all.values()))
    check("tier counts sum to recipients (Arabic varieties excluded)", len(nv_rows), sum(tier_counts.values()))
    check("family-level pages (family table, all tiers) == pages of non-variety genealogical recipients",
          sum(r["pages"] for r in nv_rows if r["classification"] == "genealogical"), sum(x["pages_all_tiers"] for x in fam_json["family__all_tiers_with_density"]))
    check("branch-level pages == family-level pages", sum(x["pages_all_tiers"] for x in fam_json["branch__all_tiers_with_density"]), sum(x["pages_all_tiers"] for x in fam_json["family__all_tiers_with_density"]))
    check("BD recomputed from pages / total (max abs difference < 1e-12)", True, all(abs(r["bd"] - r["pages"] / r["total"]) < 1e-12 for r in rows if r["bd"] is not None))
    check("volume ranks within Tier A: ties only between equal page counts", True,
          all((a["pages"] == b["pages"]) == (a["volume_rank_tierA"] == b["volume_rank_tierA"]) for a, b in zip(sorted(tierA, key=lambda r: r["volume_rank_tierA"]), sorted(tierA, key=lambda r: r["volume_rank_tierA"])[1:])))
    check("divergence = volume rank - density rank for every Tier A language", True, all(r["divergence_tierA"] == r["volume_rank_tierA"] - r["density_rank_tierA"] for r in tierA))
    check("Tier A languages are the Tier A languages with a denominator", sum(1 for r in nv_rows if r["tier"] == "A" and r["bd"] is not None), len(tierA))
    check("distinct dialect-borrowing recipients == classical-and-dialect + dialect-only (+ Arabic varieties among them)",
          len(d_langs_all), dialect_summary["configurations_excluding_arabic_varieties"]["classical_and_dialect"] + dialect_summary["configurations_excluding_arabic_varieties"]["dialect_only"] + (len(d_langs_all) - len(d_langs_nv)))
    check("dialect pages: Table 5 total == sum over dialects", total_dia, sum(dial_counts.values()))
    check("union of streams == classical + dialect - overlap", dialect_summary["unique_pages_all_streams_union_per_recipient"],
          total_cls + sum(r["dialect_pages"] for r in rows) - dialect_summary["pages_in_both_streams_for_the_same_recipient"])
    b_layer_pairs = {(rec, i) for rec, ids in layers.get(borrowed_layer, {}).items() for i in ids}
    cls_pairs = {(lang, i) for lang, m in cls_pages.items() for i in m}
    check("stream definitions: pages of the 'terms borrowed' layer with source 'Arabic' == classical stream pages", len(cls_pairs), len(b_layer_pairs))
    check("stream definitions: same (recipient, page) pairs", True, cls_pairs == b_layer_pairs)
    bad_counts = sum(1 for c in scan["candidates"] if c["complete"] and c["page_count_source"] is not None and len(c["pages"]) != c["page_count_source"])
    check("Arabic-related categories whose listed pages differ from page_count in the source", 0, bad_counts)
    check("Arabic-related categories with incomplete chunks", 0, sum(1 for c in scan["candidates"] if not c["complete"]))
    check("noncontiguous chunk records in the input", 0, scan["stats"].get("noncontiguous_chunks", 0))
    check("unreadable lines", 0, scan["stats"].get("bad_lines", 0))
    dup = sum(c["duplicate_ids"] for c in scan["candidates"])
    check("duplicate page ids across chunks of Arabic-related categories", 0, dup)
    no_denom = [r["language"] for r in cls_rows if not r["total"]]
    check("recipients without a denominator", 0, len(no_denom))
    failed = [c for c in checks if not c["ok"]]
    (paper / "consistency_report.json").write_text(json.dumps({"checks": checks, "failed": len(failed), "recipients_without_denominator": no_denom}, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── numbers cited in the paper, in one place ──
    nums = {"run": run_info, "classical": {"recipients_all": len(cls_rows), "recipients_excluding_arabic_varieties": len(nv_rows), "pages_all": total_cls, "pages_excluding_arabic_varieties": sum(counts_nv),
                                           "tier_counts_excluding_arabic_varieties": tier_counts, "tier_counts_all": tier_counts_all},
            "dialect": dialect_summary, "distribution": distribution, "layers": layer_summary,
            "rank_divergence": {"max_abs_tierA": max((abs(r["divergence_tierA"]) for r in tierA), default=None),
                                "max_abs_corpus_ranks": max((abs(r["divergence_corpus"]) for r in nv_rows if r["divergence_corpus"] is not None), default=None),
                                "definitions": "divergence = volume rank - density rank; ranks are competition ranks (ties share the smaller rank) computed within the stated set: "
                                               "'tierA' = Tier A languages with a denominator, Arabic varieties excluded; 'corpus' = all non-variety recipients (volume) and all non-variety recipients with a denominator (density)"},
            "tier_A_top5_by_bd": [r["language"] for r in t3[:5]], "consistency_failed": len(failed)}
    (paper / "paper_numbers.json").write_text(json.dumps(nums, ensure_ascii=False, indent=2), encoding="utf-8")
    (ana / "family_tables.json").write_text(json.dumps(fam_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Consistency checks: {len(checks)} | failed: {len(failed)}")
    for c in failed:
        print("   FAILED:", c)
    return {"rows": rows, "checks": checks, "failed": len(failed)}


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# OUTPUT WRITERS
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"  \u2713 {path.name:<54} {len(records):>6,} records")

def write_json(path, data):
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  \u2713 {path.name:<54} {path.stat().st_size/1024:>6.1f} KB")

def write_text(path, content):
    path.write_text(content, encoding="utf-8")
    print(f"  \u2713 {path.name:<54} {path.stat().st_size/1024:>6.1f} KB")


# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550
# MAIN
# \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550

def _definitions_block() -> str:
    return "\n".join([
        "", "---", "## Definitions used by the paper tables", "",
        "- **Pages** are distinct Wiktionary page ids in the category; the chunks of a category are merged and a page counted once per category.",
        "- **BD (borrowing density)** = pages in '<language> terms borrowed from Arabic' / (pages in '<language> lemmas' + pages in '<language> non-lemma forms'), both read from the same input file. "
        "A Wilson 95% interval treats the pages as a binomial sample and describes precision of the ratio, not sampling of the lexicon.",
        "- **Lemma-based variants**: pages that are in '<language> lemmas' divided by the lemma count, and all pages divided by the lemma count (paper/languages_all.csv).",
        "- **Tiers** by number of pages: A ≥ 50, B 20-49, C 5-19, D 1-4.",
        "- **Arabic varieties** (names equal to 'Arabic' or ending in ' Arabic' or '-Arabic') are flagged and excluded from rankings, family tables and distribution statistics unless stated; they are listed in paper/arabic_varieties_as_recipients.csv.",
        "- **Ranks** are competition ranks (ties share the smaller rank) computed inside the named set; divergence = volume rank - density rank.",
        "- **Gini** G = 2·Σ i·x(i) / (n·Σx) − (n+1)/n for x in ascending order (maximum (n−1)/n); **HHI** = Σ share²; **Shannon entropy** H = −Σ p log2 p, normalised by log2 n.",
        "- **Family / branch**: the label 'Family (Branch)' is split into two levels; constructed languages, creoles and special codes are reported apart from genealogical families.",
        ""])


def _main_core():
    parser = argparse.ArgumentParser(
        description="Arabic Loanword Analysis — 1.0.0",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__
    )
    parser.add_argument("--input",   "-i", default="02a_category_to_pages.jsonl")
    parser.add_argument("--totals",  "-t", default="language_totals.json",
                        help="language_totals.json from extract_language_totals.py (cross-check, or denominators with --denominator-source file)")
    parser.add_argument("--denominator-source", choices=["02a", "file"], default="02a",
                        help="02a: lemma and non-lemma counts are read from the input file itself (default); file: from --totals")
    parser.add_argument("--families","-f", default=None,
                        help="wiktionary_families.json from build_wiktionary_families.py")
    parser.add_argument("--output",  "-o", default="arabic_borrowing_output")
    parser.add_argument("--snapshot-date", default=None, help="dump date of the input (recorded in the metadata)")
    parser.add_argument("--seed", type=int, default=20261123, help="seed for bootstrap, sampling and goodness-of-fit simulation")
    parser.add_argument("--fit-reps", type=int, default=300, help="bootstrap repetitions for the power-law goodness of fit")
    parser.add_argument("--ci-reps", type=int, default=2000, help="bootstrap repetitions for family-level intervals")
    parser.add_argument("--validation-size", type=int, default=600, help="size of the stratified validation sample")
    parser.add_argument("--no-membership", action="store_true", help="skip the second read that splits the numerator into lemma and non-lemma pages")
    parser.add_argument("--no-fit", action="store_true", help="skip the heavy-tail model comparison")
    parser.add_argument("--no-hash", action="store_true", help="skip the SHA-256 of the input file")
    parser.add_argument("--overwrite", action="store_true", help="output folder not written by this tool: remove only what this tool writes, keep every other file")
    parser.add_argument("--score-validation", default=None, metavar="CSV", help="score an annotated validation_sample.csv and exit")
    args = parser.parse_args()

    if args.score_validation:
        res = core.score_validation_csv(args.score_validation)
        out = Path(args.score_validation).with_suffix(".scores.json")
        out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        print(f"Written: {out}")
        return

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"[ERROR] Input not found: {input_path}", file=sys.stderr); sys.exit(1)

    out_root = Path(args.output)
    for d in [out_root/"data", out_root/"analysis", out_root/"reports"]:
        d.mkdir(parents=True, exist_ok=True)

    print(f"\n{'═'*64}")
    print(f"  Arabic Loanword Analysis Pipeline  —  1.0.0")
    print(f"  Input   : {input_path}")
    print(f"  Totals  : {args.denominator_source} (cross-check file: {args.totals})")
    print(f"  Families: {args.families or '(none)'}")
    print(f"  Output  : {out_root}/")
    print(f"{'═'*64}\n")

    print("[ 0/6 ] Reading the input once (categories merged across chunks)...")
    file_totals   = load_language_totals(Path(args.totals)) if (args.totals and Path(args.totals).exists()) else {}
    wikt_families = load_wiktionary_families(Path(args.families)) if args.families else {}
    scan = scan_input(input_path)
    derived = derive_totals(scan, set(scan["lemma"]) | set(scan["non_lemma"]))
    print(f"  Inventories read from the input for {len(derived):,} languages")
    if args.denominator_source == "02a":
        lang_totals = dict(derived)
        for lang, v in file_totals.items():
            if lang not in lang_totals:
                lang_totals[lang] = {**v, "source": "file (not in input): " + str(v.get("source"))}
    else:
        lang_totals = file_totals if file_totals else dict(derived)

    print("\n[ 1/6 ] Extracting & enriching records...")
    classical_records, dialect_records, unknown_langs = extract_records(input_path, lang_totals, wikt_families, scan=scan)

    print("\n[ 2/6 ] Writing raw data files...")
    write_jsonl(out_root/"data"/"borrowed_from_arabic.jsonl",          classical_records)
    write_jsonl(out_root/"data"/"borrowed_from_arabic_dialects.jsonl", dialect_records)

    print("\n[ 3/6 ] Aggregating statistics...")
    lang_stats    = aggregate_by_language(classical_records, lang_totals)
    dialect_stats = aggregate_by_dialect(dialect_records, lang_totals)
    write_json(out_root/"data"/"language_stats.json",  lang_stats)
    write_json(out_root/"data"/"dialect_stats.json",   dialect_stats)
    run_info = {
        "input_file": str(input_path), "input_bytes": input_path.stat().st_size,
        "input_sha256": None if args.no_hash else core.file_sha256(input_path),
        "snapshot_date": args.snapshot_date or "not supplied",
        "records_read": scan["stats"].get("records", 0), "unreadable_lines": scan["stats"].get("bad_lines", 0),
        "pipeline_version": "1.0.0", "pipeline_files": ["extract_arabic_borrowings.py", "arabic_contact_core.py"],
        "python": sys.version.split()[0], "denominator_source": args.denominator_source,
        "seed": args.seed, "generated_at": now_iso(),
        "arguments": {k: v for k, v in vars(args).items() if k != "score_validation"},
    }
    write_json(out_root/"data"/"corpus_metadata.json", {
        **run_info,
        "classical_categories": len(classical_records), "dialect_categories": len(dialect_records),
        "unique_languages": len(lang_stats), "unique_dialects": len(dialect_stats),
        "unknown_families": len(unknown_langs),
    })
    unknown_out = {
        lang: {"page_count": d["page_count"], "sources": list(d["sources"])}
        for lang, d in sorted(unknown_langs.items(), key=lambda x: x[1]["page_count"], reverse=True)
    }
    write_json(out_root/"data"/"unknown_languages.json", unknown_out)

    print("\n[ 4/6 ] Computing advanced statistics...")
    total_pages          = sum(v["page_count"] for v in lang_stats.values())
    corpus_stats         = compute_corpus_statistics(lang_stats, dialect_stats)
    lang_rankings        = compute_language_rankings(lang_stats, total_pages)
    dialect_vs_classical = compute_dialect_vs_classical(lang_stats, dialect_stats)
    write_json(out_root/"analysis"/"summary_statistics.json",   corpus_stats)
    write_json(out_root/"analysis"/"rankings.json",             lang_rankings)
    write_json(out_root/"analysis"/"typological_analysis.json", corpus_stats["typological_breakdown"])
    write_json(out_root/"analysis"/"dialect_vs_classical.json", dialect_vs_classical)

    print("\n[ 5/6 ] Dialect overlap & outlier detection...")
    dialect_overlap = compute_dialect_overlap(dialect_stats)
    outliers        = detect_outliers(lang_stats, dialect_overlap)
    write_json(out_root/"analysis"/"dialect_overlap.json", dialect_overlap)
    write_json(out_root/"analysis"/"outliers.json",        outliers)

    print("\n[ 6/6 ] Generating research report and paper tables...")
    report = generate_markdown_report(
        corpus_stats, lang_rankings, dialect_vs_classical,
        dialect_stats, dialect_overlap, outliers, str(input_path)
    )
    write_text(out_root/"reports"/"arabic_loanwords_report.md", report + _definitions_block())
    paper = paper_pipeline(scan, classical_records, dialect_records, lang_totals, file_totals if args.denominator_source == "02a" else {},
                           wikt_families, args, out_root, run_info)

    ov   = corpus_stats["overview"]
    ineq = corpus_stats["inequality_metrics"]
    dens = corpus_stats["density_metrics"]
    fr   = ov["family_resolution"]
    print(f"\n{'═'*64}")
    print(f"  DONE  —  {out_root}/")
    print(f"{'═'*64}")
    print(f"  Classical Arabic : {ov['total_languages_borrowing_classical_arabic']:>5,} languages | {ov['total_pages_classical']:>7,} pages")
    print(f"  Dialect Arabic   : {ov['total_dialects_documented']:>5,} dialects  | {ov['total_dialect_pages']:>7,} pages")
    print(f"  Family           : curated={fr['curated']}  inferred={fr['inferred']}  unknown={fr['unknown']}")
    print(f"  Gini             : {ineq['gini_coefficient']}")
    print(f"  Entropy          : {ineq['shannon_entropy_bits']} bits")
    print(f"  Mean density     : {dens['mean_borrowing_density']}")
    print(f"  Top density      : {dens['top_density_language']} ({dens['max_borrowing_density']})")
    print(f"  Consistency      : {len(paper['checks'])} checks, {paper['failed']} failed")
    print(f"{'═'*64}\n")
    if paper["failed"]:
        sys.exit(1)


def main():
    """Prepares the output folder and writes run_log.txt and run_manifest.json around the pipeline."""
    try:
        import run_support as rs
    except ImportError:
        sys.exit("[ERROR] run_support.py must be in the same folder as this script.")
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--input", "-i", default="02a_category_to_pages.jsonl")
    pre.add_argument("--output", "-o", default="arabic_borrowing_output")
    pre.add_argument("--overwrite", action="store_true")
    pre.add_argument("--no-hash", action="store_true")
    pre.add_argument("--score-validation", default=None)
    pa, _ = pre.parse_known_args()
    if pa.score_validation or "-h" in sys.argv or "--help" in sys.argv:
        return _main_core()
    if not Path(pa.input).exists():
        print(f"[ERROR] Input not found: {pa.input}", file=sys.stderr); sys.exit(1)
    TOOL, VERSION = "extract_arabic_borrowings", "1.0.0"
    out = Path(pa.output)
    rs.prepare_output_dir(out, TOOL, VERSION, ["data", "analysis", "reports", "paper", "validation", "run_log.txt", "run_manifest.json"], overwrite=pa.overwrite)
    started = rs.now()
    log = rs.RunLog(out, TOOL, VERSION)
    log.__enter__()
    status = "failed"
    code = 0
    try:
        _main_core()
        status = "finished"
    except SystemExit as e:
        code = e.code if e.code is not None else 0
        status = "finished" if code == 0 else "finished with failed checks or error"
    finally:
        log.status = status
        rs.write_manifest(out, TOOL, VERSION, pa, {"input": pa.input}, status=status, started=started, hash_inputs=not pa.no_hash)
        log.__exit__(None, None, None)
    sys.exit(code)


if __name__ == "__main__":
    main()
