"""Construct decision sets at t-2 and apply the original matching rules to the new archives."""
from extract import pd,np,OUT,BASE,HERE,archive
from links import token,code,bond,slim,re
from collections import defaultdict
import hashlib,sys
sys.path.insert(0,str(BASE.parent/'v2/forecast'))
import train
CACHE=BASE/'.cache/policy'
CACHE.mkdir(exist_ok=True,parents=True)
train.OUT=CACHE
imprint=re.compile(r'^(?:chillas art|g mode|pixel game maker|the chronicles|chronicles of|artifex mundi|game house|8 floor|square enix|tiny build|arcade archives|sega ages|cute games|sega mega drive|capcom arcade|dorakone|big fish games|ea sports|jigsaw puzzle|hidden object|hidden objects|3 d puzzle|trivia vault)(?: |$)')
def metadata():
    m=archive('games_all')
    e=pd.read_csv(OUT/'calendar.csv.gz')
    e['t']=(e.date.str[:4].astype(int)-1970)*12+e.date.str[5:7].astype(int)-1
    e['confirmed']=True
    m=pd.concat([m,e],ignore_index=True).fillna({'known_ip':'','dev':'','pub':'','genres':'','name':''})
    assert m.id.is_unique
    return m.set_index('id')

def raw(name):
    if name=='legacy':return archive('activity_all')
    if name=='sales':return archive('steam_all').rename(columns={'units30':'mean'})
    if name=='peak':return pd.read_csv(OUT/'peak.csv.gz').rename(columns={'peak':'mean'})
    return pd.read_csv(OUT/'refresh.csv.gz')

def candidate(panel,m,last):
    g=m.reset_index()
    g['tk']=g.name.map(token)
    g['ip']=g.known_ip
    g['head']=g.name.map(lambda s:slim(re.split(r'\s[-–—]\s|[:：]',s)[0]))
    for key in ['dev','pub']:g[key]=g[key].str.split('|',regex=False).str[0]
    g=g[g.pub.ne('')]
    old=defaultdict(list)
    for r in g[g.id.isin(panel.id.unique())].itertuples():old[r.pub].append(r)
    z=panel.pivot(index='id',columns='t',values='mean').reindex(columns=range(520,682))
    months=z.to_numpy()
    idx=dict(zip(z.index,range(len(z))))
    # Sort the representative release in precisely the V2 order; do not filter on the outcome.
    units=[]
    for (t,pub),co in g[g.t.between(544,last)&~g.confirmed.eq(False)].groupby(['t','pub'],sort=True):
        if len(old[pub])<2:continue
        launches=list(co.itertuples())
        candidates=[]; flags=set()
        for o in old[pub]:
            if o.t>=t:continue
            hist=months[idx[o.id]]
            j=t-520
            b=hist[j-4:j-1].mean()
            if not b>0: continue
            matches=[]
            for p in launches:
                dev=int(bool(o.dev) and o.dev==p.dev)
                grade,_,cue=bond(p,o,dev,1)
                matches.append((grade,dev,-p.id,cue))
            grade,dev,k,cue=max(matches)
            fam=int(grade==4 or (grade==3 and not imprint.search(cue)))
            if grade and not fam:continue
            flags.add(fam)
            candidates.append([t,pub,o.id,-k,dev,t-o.t,grade,fam,b,hist[j-7:j-4].mean(),hist[j-1],hist[j]])
        if len(flags)>1:units.extend(candidates)
    u=pd.DataFrame(units,columns='t publisher old launch same_dev age grade fam a_base a_older a_pre a_open'.split())
    kinds={p.id:code(p) for p in g[g.id.isin(u.launch.unique())].itertuples()}
    u['kind']=u.launch.map(kinds)
    u['year']=1970+u.t//12
    u['date']=u.year.astype(str)+'-'+(u.t%12+1).astype(str).str.zfill(2)
    u['block']=u.publisher+'~'+u.t.astype(str)
    u['fold']=u.publisher.map(lambda x:int(hashlib.sha256(x.encode()).hexdigest()[:10],16)%5)
    u=u.sort_values(['t','block','old']).reset_index(drop=True)
    assert not u.duplicated(['old','t']).any()
    return u
def panel(name):
    return pd.read_pickle(CACHE/(name+'.pkl'))
def prepare():
    meta=metadata()
    import subprocess, zipfile
    from extract import ORIG
    work=BASE/'.cache'/'第11组-多市场研究复算包'
    if not (work/'data/observations.csv.gz').exists():
        with zipfile.ZipFile(ORIG) as z:z.extractall(work.parent)
        for job in ['roster.py','observe.py']:
            subprocess.run([sys.executable,'-B',job],cwd=work,check=True)
    q=pd.read_csv(work/'data/observations.csv.gz',low_memory=False)
    logs=[]
    for name,end in [('sales',656),('legacy',668),('refresh',680),('peak',646)]:
        a=raw(name)
        mode='sales' if name=='sales' else 'activity'
        if name in ('legacy','sales'):
            u=train.collect(q,mode)
            if name=='legacy':
                check=candidate(a,meta,end)
                cols=['old','launch','t','block','grade','fam','same_dev','age','kind','fold']
                pd.testing.assert_frame_equal(check[cols],u[cols],check_dtype=False)
        else:u=candidate(a,meta,end)
        k=mode[0]
        u['base']=u[k+'_base']
        u['prior_month']=u[k+'_pre']
        u['observed']=u[k+'_open']
        u['y']=(u.observed>u.base+1e-7).astype(float).where(u.observed.notna())
        u['y10']=(u.observed>1.10*u.base+1e-7).astype(float).where(u.observed.notna())
        u['outside']=u.old.map(meta.genres).map(lambda s: -1 if not s else int('Action' not in s.split('|')))
        u['recentid']=u.old.map(meta.t)>=612
        u['broad']=u.old.isin(q.loc[q.a_base.gt(0),'old'])
        u.to_pickle(CACHE/(name+'.pkl'))
        logs.append([name,len(a),a.id.nunique(),len(u),u.block.nunique(),u.publisher.nunique(),u[u.fam==1].launch.nunique(),u.old.nunique()])
        print(logs[-1],flush=True)
    pd.DataFrame(logs,columns='panel months ids n blocks firms launches old'.split()).to_csv(HERE/'support.csv',index=False)
if __name__=='__main__': prepare()
