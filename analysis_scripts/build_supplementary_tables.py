import pandas as pd, json, io, numpy as np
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
from scipy.stats import spearmanr
P=str(OFF)+'/paper/'
la=pd.read_csv(P+'languages_all.csv',encoding='utf-8-sig')
# ---- S4 mediation
med=pd.read_csv(MED,encoding='utf-8-sig',keep_default_na=False)
med=med.drop_duplicates('language'); print(len(med))
for c in ['borrowed_from_arabic','derived_from_arabic','union_arabic_related','direct','dual','derived_only','other_src','unclassed']: med[c]=med[c].astype(int)
print(med[['borrowed_from_arabic','direct','dual','derived_only','other_src','unclassed']].sum().to_dict())
a=la[(la.tier=='A')&(~la.is_arabic_variety.astype(bool))].set_index('language')
med=med[med.language.isin(a.index)].copy()
print('48?',len(med))
med['inventory']=med.language.map(a.total)
assert med.inventory.notna().all()
med['pages_table3']=med.language.map(a.pages)
med['BD']=med.pages_table3/med.inventory
med['BD_direct']=med.direct/med.inventory
med['BD_ext']=(med.pages_table3+med.other_src)/med.inventory
chk=(med.BD-med.language.map(a.bd)).abs().max(); print('BD match',chk)
for c in['BD','BD_direct','BD_ext']: med['rank_'+c]=med[c].rank(ascending=False,method='min').astype(int)
print('rho direct',spearmanr(med.BD,med.BD_direct)[0],'rho ext',spearmanr(med.BD,med.BD_ext)[0])
print(med.set_index('language').loc[['Urdu','Bengali','Punjabi','Hindi','Tagalog','English','Spanish','French'],['rank_BD','rank_BD_ext']].T.to_string());print('tail ranks max BD diff vs ranks table3',(med.rank_BD.values!=med.language.map(a.density_rank_tierA if 'density_rank_tierA' in a else med.rank_BD)).sum())
print(med.sort_values('BD_ext',ascending=False).language.head(10).tolist())
print(med.sort_values('BD_direct',ascending=False).language.head(10).tolist(), med.sort_values('BD',ascending=False).language.head(10).tolist())
S4=med.sort_values('BD',ascending=False)[['rank_BD','language','inventory','pages_table3','borrowed_from_arabic','direct','dual','derived_from_arabic','derived_only','other_src','unclassed','share_dual_of_borrowed','share_other_src_of_union','BD','BD_direct','BD_ext','rank_BD_direct','rank_BD_ext','top_sources_dual','top_sources_other_src']]
# ---- S1,S2,S3
def stack(pref):
    L=[]
    for f,b in [('tier_A','Tier A'),('tiers_A_B','Tiers A-B'),('all_tiers_with_density','All tiers')]:
        d=pd.read_csv(P+f'table4_{pref}_{f}.csv',encoding='utf-8-sig'); d.insert(0,'basis',b); L.append(d)
    return pd.concat(L)
S1=stack('family');S2=stack('branch')
S3=pd.read_csv(P+'table4_non_genealogical_and_isolates.csv',encoding='utf-8-sig')
# ---- S5 validation
v=pd.read_csv(VAL/'val120.csv',encoding='utf-8-sig',keep_default_na=False)
cod=json.load(open(VAL/'coding.json'));ety=json.load(open(VAL/'ety.json',encoding='utf-8'))
E={str(e['sample_id']):e for e in ety}
lab={'direct':'Arabic stated as immediate source','direct_with_mediation_noted':'Possible intermediary noted','mediated_non_arabic_origin':'Non-Arabic origin, Arabic dialect as possible conduit','other_relation':'Other relation'}
v['sid']=v.sample_id.astype(str)
v['coding']=v.sid.map(lambda s:lab[cod['cls'][s]])
v['non_arabic_ultimate_source_of_Arabic_word']=v.sid.map(lambda s:cod['ult'].get(s,''))
v['other_relation_detail']=v.sid.map(lambda s:cod['other'].get(s,''))
v['revision_timestamp']=v.sid.map(lambda s:E[s]['timestamp'])
v['etymology_wikitext']=v.sid.map(lambda s:' | '.join(x['text'] for x in E[s]['etymology']))
print('revision later than the dump of 2026-07-01',(v.revision_timestamp>'2026-07-01T00:00:00Z').sum(), 'n',len(v))
print(v.groupby('group').coding.value_counts().unstack(fill_value=0))
print(v.coding.value_counts().to_dict(), (v.non_arabic_ultimate_source_of_Arabic_word!='').sum())
S5=v[['sample_id','group','stream','language','title','url','coding','non_arabic_ultimate_source_of_Arabic_word','other_relation_detail','revision_timestamp','etymology_wikitext']].rename(columns={'group':'stratum'})
S5.insert(0,'_',0);S5=S5.drop(columns='_')
pd.to_pickle(dict(S1=S1,S2=S2,S3=S3,S4=S4,S5=S5),str(RES/'tabs.pkl'))
print(S1.shape,S2.shape,S3.shape,S4.shape,S5.shape)
