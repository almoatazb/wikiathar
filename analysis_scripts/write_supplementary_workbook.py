import pandas as pd
import os
from pathlib import Path
# The dataset record is expected next to this software folder (WIKIATHAR_dataset);
# set the environment variable WIKIATHAR_DATA to use another location.
DATA = Path(os.environ.get("WIKIATHAR_DATA") or Path(__file__).resolve().parent.parent.parent / "WIKIATHAR_dataset")
OFF  = DATA / "official_output" / "out_jwl_outward"
MED  = DATA / "source_relation_analysis" / "mediation_by_recipient.csv"
VAL  = DATA / "validation_120"
RES  = DATA / "results"          # created on first run
RES.mkdir(parents=True, exist_ok=True)
from openpyxl import Workbook
from openpyxl.styles import Font,Alignment,PatternFill,Border,Side
from openpyxl.utils import get_column_letter as L
T=pd.read_pickle(RES/'tabs.pkl')
v=pd.read_csv(VAL/'val120.csv',encoding='utf-8-sig')
T['S5'].insert(5,'stratum_size',v.group_size.values);T['S5'].insert(6,'weight',v.weight.values)
ren={'basis':'Basis','group':'Group','languages_assigned':'Languages assigned','languages_included':'Languages included','pages_all_tiers':'Pages (all tiers)','share_of_pages_pct':'Share of pages (%)','mean_bd':'Mean BD','mean_bd_ci_low':'Mean BD, 95% CI low','mean_bd_ci_high':'Mean BD, 95% CI high','median_bd':'Median BD','pooled_bd_sum_pages_over_sum_inventory':'Pooled BD (sum pages / sum inventory)','min_bd':'Min BD','min_bd_language':'Min BD language','max_bd':'Max BD','max_bd_language':'Max BD language','note':'Note',
'classification':'Classification','languages':'Languages','pages':'Pages','languages_with_density':'Languages with density','mean_bd_all_tiers':'Mean BD (all tiers)',
'rank_BD':'BD rank (Tier A)','language':'Language','inventory':'Inventory (lemmas + non-lemma)','pages_table3':'Pages, classical stream (as Table 3)','borrowed_from_arabic':'Borrowed from Arabic (see README)','direct':'Direct','dual':'Dual','derived_from_arabic':'Derived from Arabic','derived_only':'Derived only','other_src':'Other source','unclassed':'Unclassified','share_dual_of_borrowed':'Dual as share of borrowed','share_other_src_of_union':'Other source as share of Arabic-related','BD':'BD','BD_direct':'BD_direct','BD_ext':'BD_ext','rank_BD_direct':'BD_direct rank','rank_BD_ext':'BD_ext rank','top_sources_dual':'Main other sources (dual pages)','top_sources_other_src':'Main other sources (other-source pages)',
'sample_id':'Sample ID','stratum':'Stratum','stream':'Stream','stratum_size':'Stratum size (frame)','weight':'Weight','title':'Page title','url':'URL','coding':'Coding of immediate source','non_arabic_ultimate_source_of_Arabic_word':'Non-Arabic ultimate source stated for the Arabic word','other_relation_detail':'Other relation (detail)','revision_timestamp':'Revision timestamp (UTC)','etymology_wikitext':'Etymology section (wikitext)'}
titles={
'S1':('Table S1. Family-level means of documented borrowing density (BD) by inclusion basis','Means over the languages included; "Languages included" counts languages with an available density under each basis. A bootstrap 95% interval is given only when at least five languages are included. Families with no Tier A language appear only under the bases Tiers A-B and All tiers.'),
'S2':('Table S2. Branch-level means of documented borrowing density (BD) by inclusion basis','Same conventions as Table S1; groups are the 33 branch-level groups (families without recognised subgroups are kept whole).'),
'S3':('Table S3. Constructed languages, creoles and pidgins, language isolates and special categories','Not genealogical families; reported outside all family-level means. None has a Tier A language.'),
'S4':('Table S4. Relations of Arabic-origin pages in the 48 Tier A languages (ordered by BD)','Direct = in a borrowed-from-Arabic category (see the README sheet) and in no borrowing category with another source; Dual = also in a borrowing category with another source; Other source = derived from Arabic but not borrowed from it, and in a borrowing category with another source; Unclassified = remaining derived-only pages. BD_direct = direct pages / inventory. BD_ext = (classical-stream pages + other-source pages) / inventory. Ranks are competition ranks among the 48 languages. Totals: borrowed 19,739; direct 19,108; dual 631; derived only 14,172 (other source 6,405; unclassified 7,767).'),
'S5':('Table S5. Complete coding of the 120-entry validation sample','Sample frame: 23,442 pages (21,206 classical-stream pages plus 2,236 dialect-stream records); 15 entries per stratum. Coded by the author from the etymology section of the page as retrieved. Coding rules, applied in order: (1) Arabic not mentioned: E; (2) the word comes from a non-Arabic language and an Arabic dialect form is given only as a possible conduit: C; (3) a calque, a coinage or adaptation, a derivation within the language from a borrowed word, a form inherited from an earlier stage that had borrowed the word, two sources given together, or an uncertain borrowing: D (other relation); (4) a possible intermediary language (“possibly via”): B; (5) otherwise, Arabic or a named Arabic dialect stated as the immediate source: A. Where a page has several etymologies, the one naming Arabic is coded. A note on the origin of the Arabic word itself (for example “ultimately from Akkadian”) does not change the code and is recorded separately. Revision timestamps are given because pages may be edited after the dump of 1 July 2026 (69 of the 120 pages have a later revision; see validation_120/revisions_at_dump.csv in the data record).')}
wb=Workbook();ws=wb.active;ws.title='README'
rd=['Supplementary tables S1–S5 of a study of documented Arabic lexical borrowing in the English Wiktionary',
'Source data: category-to-pages table derived from the English Wiktionary dump of 1 July 2026 (1,041,274 records).',
'BD (documented borrowing density) = pages attributed to Arabic as a source / (lemmas + non-lemma entries) of the recipient language. It describes proportional representation in a lexical database, not structural integration or frequency of use.',
'Tier A = at least 50 pages; Arabic varieties are excluded from classical-stream recipients.',
'Borrowed-from-Arabic categories (Table S4): the “terms borrowed from Arabic” categories of the classical and dialect streams, together with the related learned, semi-learned, unadapted, adapted and orthographic borrowing categories.',
'S1  Family-level means (Tier A; Tiers A-B; all tiers)','S2  Branch-level means (Tier A; Tiers A-B; all tiers)','S3  Non-genealogical categories and isolates','S4  Relation classification of Arabic-origin pages, 48 Tier A languages','S5  Coding of the 120-entry validation sample']
for i,t in enumerate(rd,1):
    ws.cell(i,1,t).alignment=Alignment(wrap_text=True,vertical='top')
ws.column_dimensions['A'].width=120;ws['A1'].font=Font(bold=True,size=12)
hf=PatternFill('solid',fgColor='E7E6E6');th=Side(style='thin',color='999999')
for k in ['S1','S2','S3','S4','S5']:
    d=T[k].copy();w=wb.create_sheet(k)
    w.cell(1,1,titles[k][0]).font=Font(bold=True,size=12)
    c=w.cell(2,1,titles[k][1]);c.alignment=Alignment(wrap_text=True,vertical='top');w.merge_cells(start_row=2,start_column=1,end_row=2,end_column=min(len(d.columns),10));w.row_dimensions[2].height=62
    for j,col in enumerate(d.columns,1):
        h=w.cell(4,j,ren.get(col,col));h.font=Font(bold=True);h.fill=hf;h.alignment=Alignment(wrap_text=True,vertical='center');h.border=Border(bottom=th)
    for i,row in enumerate(d.itertuples(index=False),5):
        for j,val in enumerate(row,1):
            if isinstance(val,float) and pd.isna(val): val=None
            if isinstance(val,str) and val=='': val=None
            if hasattr(val,'item'): val=val.item()
            x=w.cell(i,j,val); col=d.columns[j-1]
            if col in('url','etymology_wikitext'): x.alignment=Alignment(wrap_text=False)
            if isinstance(val,float):
                if col.startswith('share_') and 'pct' in col: x.number_format='0.00'
                elif col.startswith('share_'): x.number_format='0.0%'
                elif 'bd' in col.lower(): x.number_format='0.0000'
                elif col=='weight': x.number_format='0.0'
    for j,col in enumerate(d.columns,1):
        m=max([len(str(ren.get(col,col)))*0.6]+[len(str(x)) for x in d[col].head(200)])
        w.column_dimensions[L(j)].width=min(max(10,m+2),45 if col!='etymology_wikitext' else 70)
    w.row_dimensions[4].height=48;w.freeze_panes=w.cell(5,3 if k in('S4','S5') else 3)
    w.sheet_view.zoomScale=100
wb.save(RES/'Supplementary_Tables_S1-S5.xlsx')
print({k:T[k].shape for k in T})
