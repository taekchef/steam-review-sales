"""Optional upstream build only. Emit monthly derived features, no raw ITAD data."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import pandas as pd
import numpy as np
OUT=Path(__file__).resolve().parent
CACHE=OUT.parent/'.cache'
ORIG=CACHE/'第11组-多市场研究复算包'/'data'
US=('YN2TB/Steam-Sales-Prediction','04b60a00e0d09dd3f7d319c69ded51b089a389c1')
CA=('Arya-Sardesai/Steam-SaleWaitingGame','d13a9b865eb051c783d5dcc4ab3a1b74aa62852a')
SOROKIN=('dmsorokin/Steam_Discounting','bc408113e33651957c719c3d4e7f483bdbcfbd47')
EPOCH=pd.Timestamp('2016-01-01')
START=pd.Timestamp('2015-01-01')
END=pd.Timestamp('2025-10-01')

def sources(folder):
    for (repo,rev),paths in [(US,['data/processed/history_cleaned.parquet']),
                         (CA,['site/data/index.json','site/data/games']),
                         (SOROKIN,['Build/Output/panel.Rda'])]:
        dest=folder/repo.split('/')[1]
        if not dest.exists():
            subprocess.run(['git','init','-q',str(dest)],check=True)
            subprocess.run(['git','remote','add','origin',f'https://github.com/{repo}.git'],cwd=dest,check=True)
        subprocess.run(['git','fetch','--depth=1','--filter=blob:none','origin',rev],cwd=dest,check=True)
        subprocess.run(['git','restore','--source='+rev,'--worktree','--',*paths],cwd=dest,check=True)

def verify(path,sha):
    with path.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==sha

def canada(path,ids):
    meta=json.loads((path/'index.json').read_text())
    assert meta['history_epoch']=='2016-01-01' and meta['shards']==64
    rows=[]
    for i in range(64):
        for k,item in json.loads((path/f'games/{i:02d}.json').read_text()).items():
            if int(k) in ids:
                rows.extend((int(k),d,c/100,cut) for d,c,cut in item['history'])
    df=pd.DataFrame(rows,columns=['id','date','price','cut'])
    df['date']=EPOCH+pd.to_timedelta(df.date,unit='D')
    return df

def america(path,ids):
    verify(path,'246402ba88f3433e1c947e4a7b40fadbea938c7ffbc32f32077403e6f469e362')
    p=pd.read_parquet(path,columns=['app_id','date','price','regular_price','sales_percentage','currency','shop_name'])
    assert len(p)==4204305 and p.currency.eq('USD').all() and p.shop_name.eq('Steam').all()
    p['id']=pd.to_numeric(p.app_id,errors='coerce')
    p=p[p.id.isin(ids)].copy()
    p['id']=p.id.astype(int)
    p.loc[(p.regular_price<=0)|(p.price>p.regular_price+.01),'price']=np.nan
    return p.rename(columns={'sales_percentage':'cut'})[['id','date','price','cut']]

def monthly(df,currency):
    # Use the cheapest listed quote that day. Stale promotions expire after 31 days.
    df=df[df.date<END].copy()
    raw=len(df)
    df=df.sort_values(['id','date','price','cut']).drop_duplicates(['id','date','price','cut'])
    conflict=df.duplicated(['id','date'],keep=False)
    df['conflict']=conflict
    df=df.drop_duplicates(['id','date'])
    valid=df.price.between(.01,500)&df.cut.between(0,100,inclusive='left')
    df.loc[~valid,'price']=np.nan
    ts=pd.date_range(START,END,inclusive='left')
    t=(ts-START).days.to_numpy()
    first=t[ts.day==1]
    days=ts.days_in_month.to_numpy()[first]
    df['dt']=(df.date-START).dt.days
    tables=[]
    for app,u in df.groupby('id',sort=True):
        day=u.dt.to_numpy()
        pos=np.searchsorted(day,t,side='right')-1
        dist=t-day[pos]
        px=u.price.to_numpy()[pos]
        cut=u.cut.to_numpy()[pos]
        conflict=u.conflict.to_numpy()[pos]
        ok=(pos>=0)&(dist<np.where(cut>0,31,180))&np.isfinite(px)&np.isfinite(cut)
        good=np.minimum.reduceat(ok,first)
        if not good.any():continue
        avg=lambda x:np.add.reduceat(x.astype(float),first)/days
        vals=[np.full(len(days),app),np.arange(540,540+len(days)),avg(px),avg(cut),
              avg(cut>0),np.maximum.reduceat(dist,first),np.maximum.reduceat(conflict,first)]
        tables.append(np.column_stack(vals)[good])
    z=pd.DataFrame(np.vstack(tables),columns=['id','t',currency,'cut','share','max_age','conflict'])
    for k in ['id','t','max_age','conflict']:z[k]=z[k].astype(int)
    print(currency,raw,len(df),int(df.conflict.sum()),'invalid',int((~valid).sum()),len(z),z.id.nunique(),flush=True)
    return z

def check_sorokin(path):
    import pyreadr
    verify(path,'6dcdfeb7fd8a3ae08d549004d04fe106cb6257c3c4faba5b0ae9574a379abeb4')
    p=pyreadr.read_r(path)['panel']
    dt=pd.Timestamp('2017-01-01')+pd.to_timedelta(p.t,'D')
    assert (dt.dt.day_name().str[:3]==p.day).all() and not p.duplicated(['ID','t']).any()
    p['t']=(dt.dt.year-1970)*12+dt.dt.month-1
    p['days']=dt.dt.daysinmonth
    q=p.groupby(['ID','t']).agg(price=('price','mean'),n=('price','count'),days=('days','max')).reset_index()
    return q[q.n==q.days].rename(columns={'ID':'id'})[['id','t','price']]

def write(df,name):
    df.to_csv(OUT/f'{name}.csv.gz',index=False,compression={'method':'gzip','mtime':0},float_format='%.8g')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--local',type=Path,help='Use the three source repositories already extracted in this directory')
    args=parser.parse_args()
    folder=args.local or CACHE/'sources'
    if not args.local:sources(folder)
    a=pd.read_csv(ORIG/'activity_all.csv.gz',usecols=['id'])
    s=pd.read_csv(ORIG/'steam_all.csv.gz',usecols=['id'])
    ids=set(a.id)|set(s.id)
    write(monthly(america(folder/'Steam-Sales-Prediction/data/processed/history_cleaned.parquet',ids),'usd'),'us')
    write(monthly(canada(folder/'Steam-SaleWaitingGame/site/data',ids),'cad'),'ca')
    write(check_sorokin(folder/'Steam_Discounting/Build/Output/panel.Rda'),'sorokin')
if __name__=='__main__':
    main()
