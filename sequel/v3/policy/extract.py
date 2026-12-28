"""Retrieve pinned public activity snapshots, remove partial month, retain disk-efficient observed monthly series."""
import os
for v in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[v]='1'
import numpy as np,pandas as pd
from pathlib import Path
import gzip,json,re,zipfile,hashlib,urllib.request,io
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
RAW=BASE/'.cache/raw'
OUT=HERE/'inputs'
ORIG=BASE.parent/'restored/第11组-多市场研究复算包.zip'
def archive(name):
    with zipfile.ZipFile(ORIG) as z:
        k=next(s for s in z.namelist() if s.endswith('data/'+name+'.csv.gz'))
        return pd.read_csv(z.open(k),compression='gzip',low_memory=False)

def put(d,name):
    OUT.mkdir(exist_ok=True)
    d.to_csv(OUT/(name+'.csv.gz'),index=False,compression={'method':'gzip','mtime':0},float_format='%.10g')

def file(repo,sha,src,dest,h):
    p=RAW/dest
    RAW.mkdir(exist_ok=True,parents=True)
    if not p.exists():
        p.write_bytes(urllib.request.urlopen(f'https://raw.githubusercontent.com/{repo}/{sha}/{src}',timeout=180).read())
    assert hashlib.sha256(p.read_bytes()).hexdigest()==h
    return p

def charts():
    p=file('Artysuk/Steam-Project','9d5646b56aa32f48ab75f269b72ce302a941bb4a','timestamps.csv','ts.csv','48896df37e979550237d6e82414f8db5603fcd2ad2adbc2f2c81cbe62de8ad70')
    x=pd.read_csv(p,index_col=0)
    assert x.shape==(68653,138) and x.index.nunique()==66194
    x=x.iloc[:,:-1].reset_index().drop_duplicates().set_index('index')
    x=x[~x.index.duplicated(keep=False)].sort_index()
    x.columns=np.array([int(k[:4])*12+int(k[5:7])-1-1970*12 for k in x])
    m=x.stack().rename('peak')
    m.index.names=['id','t']
    peak=m[m.ge(0)].astype(int).reset_index()
    assert peak.t.max()==646
    put(peak,'peak')
    p=file('erwan-mg/steamcharts-scraping','c3f145fc8db12e9bcb5d0694bc01a62049d1cc7f','data/steamcharts.json.gz','month.json.gz','86b8a15b6e8313c44a2fbe780298a770a0b8007f605430edd377675e11c3a438')
    j=json.load(gzip.open(p,'rt'))['jeux']
    trend=pd.DataFrame([(i['appid'],w['mois'],w['avg_players'],w['peak_players']) for i in j for w in (i['historique'] or [])],columns=['id','m','mean','maximum'])
    trend['t']=(trend.m.str[:4].astype(int)-1970)*12+trend.m.str[5:7].astype(int)-1
    trend=trend.drop(columns=['m']).sort_values(['id','t'])
    assert len(trend)==600796 and not trend.duplicated(['id','t']).any()
    a=peak.merge(trend);b=archive('activity_all').merge(trend,on=['id','t'])
    print('two panels',len(peak),peak.id.nunique(),len(trend),trend.id.nunique())
    print('peak',len(a),a.peak.eq(a.maximum).mean(),'mean',len(b),b.mean_x.eq(b.mean_y).mean(),(b.mean_x-b.mean_y).abs().quantile(.95))
    assert a.peak.eq(a.maximum).mean()>.99
    put(trend,'refresh')


def extension():
    # Add a twelve-month calendar after the end of V2. Preserve V2 catalog and dates as-is.
    z=file('Yookiop/SteamDataOfficial','3931a6e061ee75be5dc3d9091a88a455ed91aadf','data/games.jsonl','yk.jsonl','19fb58b341276afb1057a5e822ebe141ea8578c1c3a5ecaacb0d07aee78e3123')
    import unicodedata
    def norm(v):
        return re.sub(r'[^a-z0-9぀-鿿가-힣Ѐ-ӿ]+','',unicodedata.normalize('NFKC',v.replace('®','').replace('™','').replace('©','')).strip().casefold())
    idx=set(archive('games_all').id)
    skip={'unknown','self','selfpublished','none','na','null','indie','independent','tba','various','tbd','nobody','no',''}
    rows=[]
    for line in z.read_text(encoding='utf-8').splitlines():
        o=json.loads(line)
        d=o['release_date_format'] or ''
        if o['appid'] in idx or o['type']!='game' or not o['name'] or not '2025-10-01'<=d<'2026-10-01':continue
        pub='|'.join(dict.fromkeys(norm(k) for k in (o['publishers'] or []) if norm(k) not in skip))
        rows.append([o['appid'],o['name'],d,pub,'|'.join(o['genres'] or [])])
    extra=pd.DataFrame(rows,columns=['id','name','date','pub','genres'])
    extra=extra[~extra.id.duplicated(keep=False)].sort_values('id')
    print('Next 12 months calendar',len(extra),extra.date.min(),extra.date.max())
    put(extra,'calendar')

if __name__=='__main__':
    import sys
    if '--calendar-only' not in sys.argv:charts()
    extension()
