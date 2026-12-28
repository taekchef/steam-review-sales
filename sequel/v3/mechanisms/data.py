"""Load frozen versions without writing into them. Month 0 is January 1970."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from functools import lru_cache
import json
import hashlib
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVES = ROOT/'restored'
SEED = 11371
BASE = (-4,-2)
WINDOWS = {'prior':(-7,-5),'pre':(-1,-1),'open':(0,0),'early':(-1,0),
           'post':(1,3),'late':(4,6),'year':(7,12),'follow':(1,12),'full':(-1,12)}


def archive(name):
    """Read the original split snapshot in memory, even in a fresh checkout."""
    file=ROOT/'archives.json'
    if file.exists():
        key='replication/'+name
        info=json.loads(file.read_text(encoding='utf-8'))[key]
        parts=[ROOT/p for p in (info['parts'] or [key])]
        if all(p.is_file() for p in parts):
            content=b''.join(p.read_bytes() for p in parts)
            if len(content)!=info['size'] or hashlib.sha256(content).hexdigest()!=info['sha256']:
                raise ValueError('Archive checksum mismatch for '+name)
            return ZipFile(BytesIO(content))
    return archive(name)


def member(z, name):
    hits = [k for k in z.namelist() if k.endswith(name)]
    if len(hits)!=1:
        raise ValueError((name,hits))
    return BytesIO(z.read(hits[0]))


def read(z, name):
    return pd.read_csv(member(z,name),low_memory=False,
                       compression='gzip' if name.endswith('gz') else None)


def save(name, df, family=None):
    if family:
        df['p_holm'] = np.nan
        for _,g in df.groupby(family):
            p = g.p.dropna().sort_values()
            df.loc[p.index,'p_holm'] = (p*np.arange(len(p),0,-1)).cummax().clip(upper=1.)
    df.to_csv(HERE/(name+'.csv'), index=False, encoding='utf-8-sig', float_format='%.10g')
    return df


class Data:
    def __init__(self):
        with archive('第11组-多市场研究复算包.zip') as z:
            j = read(z,'results/joint_matches.csv')
            games = read(z,'data/games_all.csv.gz').set_index('id')
            links = read(z,'results/title_check.csv')
            a = read(z,'data/activity_all.csv.gz')
            s = read(z,'data/steam_all.csv.gz')
        with archive('第11组-数据和模型复算包.zip') as z:
            with ZipFile(member(z,'用途替代与销量-复算包.zip')) as q:
                c = read(q,'data/labels.csv.gz')
                reg = read(q,'data/registry.csv.gz').query('rel=="coded"')
                c = c.merge(reg[['launch','old','t','old_t','publisher']],on=['launch','old'],
                            validate='1:1')
        p = pd.read_csv(ROOT/'v2/pricing/us.csv.gz')
        ids = pd.Index(np.unique(np.r_[s.id,a.id,c.old]))
        self.games = games.reindex(ids)
        self.all_games = games
        self.ids = ids
        self.origin = 450
        self.values = {}
        for key,frame,col in [('s',s,'units30'),('a',a,'mean'),('p',p,'usd'),('days',s,'days'),
                              ('discount',p,'cut'),('share',p,'share')]:
            v = np.full((len(ids),240),np.nan)
            assert not frame.duplicated(['id','t']).any()
            pos = ids.get_indexer(frame.id)
            assert np.min(pos)>=0
            v[pos,frame.t-self.origin] = frame[col]
            self.values[key] = v
        link = links[links.grade.ge(3)&links.old.isin(ids)]
        linked = np.zeros((len(ids),240),dtype=np.int8)
        pos = ids.get_indexer(link.old)
        assert np.min(pos)>=0
        linked[pos,link.t-self.origin] = 1
        self.values['link'] = linked
        self.j = j.assign(t=pd.PeriodIndex(j.month,freq='M').asi8)
        self.c = c
        assert (len(j),j.block.nunique(),len(c),c.launch.nunique())==(959,358,754,178)
        assert (pd.PeriodIndex(c.date,freq='M').asi8==c.t).all()
        assert not c.duplicated(['old','launch']).any()
        for side,prefix in [('old',''),('peer','ref_')]:
            for k in ['s','a']:
                np.testing.assert_allclose(self.mean(self.j,k,BASE,side),j[prefix+k+'_base'],rtol=1e-7)

    def raw(self, df, key, win, side='old'):
        pos = self.ids.get_indexer(df[side])
        assert pos.min()>=0
        offset = df.t.to_numpy(dtype=int)-self.origin
        x,y = win
        assert offset.min()+x>=0 and offset.max()+y<240
        return self.values[key][pos[:,None],offset[:,None]+np.arange(x,y+1)]

    def mean(self, df, key, win, side='old'):
        return self.raw(df,key,win,side).mean(axis=1)


@lru_cache(maxsize=48)
def bootstrap(g):
    return np.random.default_rng(SEED).multinomial(g,np.ones(g)/g,size=4000)


def inference(series,clusters):
    """Equal weight per input row. Cluster percentile CI and cluster t test."""
    x = pd.DataFrame({'y':np.asarray(series),'c':np.asarray(clusters)}).dropna()
    agg = x.groupby('c').y.agg(['sum','size'])
    g = len(agg)
    a,b = agg['sum'].to_numpy(), agg['size'].to_numpy()
    v = x.y.mean() if len(x) else np.nan
    lo = hi = p = np.nan
    if g>=5:
        w = bootstrap(g)
        lo,hi = np.quantile((w@a)/(w@b), [.025,.975])
        se = np.linalg.norm(a-v*b)*np.sqrt(g/(g-1))/b.sum()
        if se>1e-10:
            p = 2*student_t.sf(abs(v)/se,g-1)
    return dict(n=len(x),clusters=g,estimate=v,lo=lo,hi=hi,p=p,
                positive=int((x.y>1e-7).sum()),negative=int((x.y< -1e-7).sum()))
