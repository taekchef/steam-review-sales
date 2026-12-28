"""Learn ordinary paths from earlier observations of unrelated publishers and series."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from data import BASE, WINDOWS, SEED, save, inference


def training_pool(data):
    # Work at the title level. Exclude every visible publisher tag of the old
    # AND new coded titles. Only known first-party tags are usable for exclusion.
    coded = data.c
    ids = set(coded.old)|set(coded.launch)
    meta = data.all_games.reindex(sorted(ids))
    banned_pubs = set(meta.pub.dropna().str.split('|',regex=False).explode())
    banned_pubs |= set(coded.publisher.dropna())
    banned_pubs.discard('')
    banned_ip = set(meta.known_ip.dropna()) | set(coded.series)
    row = data.games
    blocked = row.pub.fillna('').str.split('|',regex=False).map(
        lambda pubs: any(x in banned_pubs for x in pubs))
    ok = row.pub.notna() & ~blocked & ~row.index.isin(ids) & ~row.known_ip.isin(banned_ip)
    games = row[ok & row.t.notna()]
    assert not set(games.index)&ids and not set(games.known_ip.dropna())&banned_ip
    assert not set(games.pub.str.split('|',regex=False).explode())&banned_pubs
    # A deterministic phase per game ensures that all calendar months occur.
    month = np.arange(532,649)
    app = games.index.to_numpy()
    offset = np.random.default_rng(SEED).integers(0,12,len(app))
    ii,jj = np.where(((month[None,:]+offset[:,None])%6)==0)
    train = pd.DataFrame({'old':app[ii],'t':month[jj],'offset':offset[ii]})
    train['old_t'] = train.old.map(games.t)
    train['publisher'] = train.old.map(games.pub.str.split('|',regex=False).str[0])
    return train.loc[(train.t-train.old_t)>=5].reset_index(drop=True)


def features(data,df,k):
    past = data.raw(df,k,(-16,-2))
    base = past[:,-3:].mean(axis=1)
    x = np.log1p(past)
    log = np.log1p(base)
    out = dict(level=log,age=np.log1p((df.t-df.old_t).clip(lower=0)),
               slope=x[:,-1]-x[:,-3],latest=x[:,-1]-log,
               volatility=x[:,-3:].std(axis=1), prior=np.log1p(past[:,-6:-3].mean(axis=1))-log,
               last_year=x[:,-11]-log,
               season1=np.sin(df.t*2*np.pi/12),season2=np.cos(df.t*2*np.pi/12))
    out.update({'month_'+str(j):df.t.mod(12).eq(j).astype(int) for j in range(12)})
    return pd.DataFrame(out,index=df.index),base


def observed_price(data,df,win):
    px = data.mean(df,'p',BASE)
    now = data.mean(df,'p',win)
    x = pd.DataFrame({'price_level':np.log(px),'price_change':np.log(now/px),
                      'discount':data.mean(df,'discount',win),
                      'promo_days':data.mean(df,'share',win),
                      'base_discount':data.mean(df,'discount',BASE)},index=df.index)
    return x


def train(data):
    c = data.c.reset_index(drop=True)
    pool = training_pool(data)
    audit = []
    preds = []
    for k in ('a','s'):
        candidates = pool[pool.old.map(data.games['seen_'+k]).notna()].copy()
        x,base = features(data,candidates,k)
        x0,b0 = features(data,c,k)
        for w in ['early','post','follow']:
            win = WINDOWS[w]
            # Reserve a full year between selected annual targets.
            spacing = 12 if w=='follow' else 6
            observed = data.mean(candidates,k,win)
            actual = data.mean(c,k,win)
            hist = data.raw(candidates,'link',(-4,win[1])).sum(axis=1)
            target = np.log1p(observed)-np.log1p(base)
            eligible = np.isfinite(target)&(base>0)&(hist==0)&(
                (candidates.t+candidates.offset).mod(spacing).eq(0))
            px = observed_price(data,candidates,win)
            px0 = observed_price(data,c,win)
            scores = pd.DataFrame({'launch':c.launch,'old':c.old,'series':c.series,
                                   't':c.t,'metric':k,'window':w,'base':b0,'actual':actual,
                                   'growth':np.log1p(actual)-np.log1p(b0),
                                   'discount':px0.discount,'log_price_change':px0.price_change})
            for spec in ['prior','same_pool','observed_price']:
                if spec=='prior':
                    a,b = x,x0
                elif spec=='same_pool':
                    # Exact same training rows and base prices as the ex-post specification.
                    common = ['price_level','base_discount']
                    a,b = x.join(px[common]),x0.join(px0[common])
                else:
                    a,b = x.join(px),x0.join(px0)
                valid = eligible & (True if spec=='prior' else px.notna().all(axis=1))
                test_ok = (b0>0)&np.isfinite(actual)&(
                    True if spec=='prior' else px0.notna().all(axis=1))
                year_t = (c.t//12)*12
                scores[spec] = np.nan
                for jan in sorted(year_t.unique()):
                    test = (year_t==jan)&test_ok
                    prior = (candidates.t+win[1]<=jan-2)&valid
                    if not test.any() or prior.sum()<300:
                        continue
                    sample = candidates[prior]
                    assert sample.t.max()+win[1] <= c.loc[test,'t'].min()-2
                    assert not set(sample.old) & (set(c.old)|set(c.launch))
                    audit.append(dict(metric=k,window=w,spec=spec,year=int(jan//12+1970),
                                      train=len(sample),games=sample.old.nunique(),
                                      publishers=sample.publisher.nunique(),last_target=int(sample.t.max()+win[1]),
                                      first_launch=int(c.loc[test,'t'].min()),test=int(test.sum())))
                    model = HistGradientBoostingRegressor(max_iter=55,max_leaf_nodes=8,
                          learning_rate=.08,min_samples_leaf=40,l2_regularization=4.,
                          random_state=SEED,early_stopping=False)
                    model.fit(a[prior].to_numpy(),target[prior])
                    scores.loc[test,spec] = model.predict(b[test].to_numpy())
            scores = scores[scores.prior.notna()].copy()
            preds.append(scores)
    save('training',pd.DataFrame(audit))
    pred = save('ordinary_predictions',pd.concat(preds,ignore_index=True))
    results = []
    for (k,w),rows in pred.groupby(['metric','window']):
        for test in ('all','priced'):
            z = rows if test=='all' else rows.dropna(subset=['observed_price'])
            for name in (['prior'] if test=='all' else ['prior','same_pool','observed_price']):
                error = (z.growth-z[name]).abs()
                for comparator in (['carry'] if name=='prior' else
                                   ['carry','prior'] if name=='same_pool' else ['carry','prior','same_pool']):
                    other = (z.growth-(0 if comparator=='carry' else z[comparator])).abs()
                    tbl = pd.DataFrame({'model':error,'other':other,'launch':z.launch,
                                        'series':z.series}).groupby('launch').agg(
                                        model=('model','mean'),other=('other','mean'),series=('series','first'))
                    results.append(dict(metric=k,window=w,panel=test,model=name,baseline=comparator,
                         pairs=len(z),mae=tbl.model.mean(),baseline_mae=tbl.other.mean(),
                         **inference(tbl.other-tbl.model,tbl.series)))
    save('prediction_errors',pd.DataFrame(results),['panel'])
    return pred
