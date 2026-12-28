"""Stress test whole decision sets on the frozen out-of-sample forecasts."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'forecast'))
from score import boot, DATA, OUT

def cohorts(df):
    clean=(df.early==0) & df.kind.isin(['numbered','other_named'])
    return pd.DataFrame(dict(all_sets=True, no_extra=~df.kind.isin(['episode_or_extra','new_version']),
        consistent=clean, numbered=clean & df.kind.eq('numbered'), registry=df.rel.eq('registry'),
        registry_consistent=clean & df.rel.eq('registry')),index=df.index)

def main():
    items=pd.read_csv(DATA.parent/'results/named_events.csv',usecols=['old','launch','kind','rel','early'])
    items=items[items.rel.isin(['registry','title_company'])]
    records=[]
    for name in ['activity','sales']:
        r=pd.read_csv(OUT/f'pred_{name}.csv.gz')
        r=r[r.groupby('block').y.transform('count')==r.groupby('block').y.transform('size')].copy()
        fam=r[r.fam==1][['launch','old','block']].merge(items,how='left',validate='one_to_one')
        assert fam.rel.notna().all()
        incl=cohorts(fam).groupby(fam.block).all()
        info=r.groupby('block').agg(date=('date','first'),publisher=('publisher','first'),n=('old','size'))
        for model in ['blend_history','blend_family']:
            pick=r[r[model]>=r.groupby('block')[model].transform('max')-1e-10]
            info[model]=pick.groupby('block').y.mean()
            info[model+'_bs']=((r[model]-r.y)**2).groupby(r.block).mean()
        assert not info.isna().any().any() and set(incl.index)==set(info.index)
        for label in incl:
            for period in ['all','recent']:
                x=info[incl[label]&((period=='all')|(info.date>='2021'))]
                d=np.column_stack([x.blend_family-x.blend_history,x.blend_family_bs-x.blend_history_bs])
                interval=boot(d,x.publisher)
                records.append(dict(task=name,cohort=label,period=period,blocks=len(x),publishers=x.publisher.nunique(),
                        n=x.n.sum(),history=x.blend_history.sum(),family=x.blend_family.sum(),
                        change=d[:,0].mean(),lo=interval[0,0],hi=interval[1,0],brier_change=d[:,1].mean(),
                        brier_lo=interval[0,1],brier_hi=interval[1,1]))
    z=pd.DataFrame(records)
    z.to_csv(HERE/'editions.csv',index=False,float_format='%.10g')
    print(z.loc[:,:'hi'].round(4).to_string(index=False))
if __name__=='__main__':
    main()
