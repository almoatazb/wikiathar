@echo off
chcp 65001 >nul
rem Location-independent: this file sits in the "See" folder; the run folder is its parent.
set SNAP=2026-07-01
set S=%~dp0
if "%S:~-1%"=="\" set S=%S:~0,-1%
for %%I in ("%S%\..") do set B=%%~fI
set IN=%B%\02_categories\02a_category_to_pages.jsonl.gz
if not exist "%IN%" (
  echo [ERROR] not found: %IN%
  pause
  exit /b 1
)
echo Run folder: %B%
python "%S%\extract_arabic_borrowings.py" -i "%IN%" -f "%S%\wiktionary_families.json" -o "%B%\out_jwl_outward" --snapshot-date %SNAP% --overwrite
pause
