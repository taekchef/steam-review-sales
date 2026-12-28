"""Price expansion. Use the new archive alone, no filling from older vintages."""
from copy import copy
import numpy as np
import pandas as pd


def replace_prices(original, here):
    panel = copy(original)
    panel.data = original.data.copy()
    q = pd.read_csv(here.parent/'pricing/us.csv.gz',
                    usecols=['id','t','usd','cut','share','max_age','conflict'])
    q = q[q.id.isin(panel.ids)]
    assert not q.duplicated(['id','t']).any()
    assert q.usd.gt(0).all() and q.cut.between(0,100).all() and q.share.between(0,1).all()
    assert q.cut.max()>1
    for key,col in [('p','usd'), ('share','share'), ('cut','cut'), ('age','max_age'), ('conflict','conflict')]:
        values = np.full_like(panel.data['p'],np.nan)
        values[panel.ids.get_indexer(q.id),q.t-panel.origin] = q[col]
        panel.data[key] = values
    return panel


def run(original,j,n,here,base,periods,price_groups,outcomes,store,summarize,
        split_metric,prices,run_fe):
    panel = replace_prices(original,here)
    counts = []
    for source,p in [('snapshot',original), ('us',panel)]:
        for data,df,sides in [('expanded',n,['old']),('matched',j,['old','peer'])]:
            for windows in (['open'],['pre','open'],['open','post'],['pre','open','post']):
                flags = {}
                for side in sides:
                    mask = np.isfinite(p.mean(df,'p',base,side))
                    for k in windows:
                        mask &= np.isfinite(p.mean(df,'p',periods[k][0],side))
                    flags[side] = mask
                if len(sides)==2:
                    flags['both'] = flags['old'] & flags['peer']
                for side,mask in flags.items():
                    r = df[mask]
                    counts.append(dict(source=source,panel=data,window='+'.join(windows),side=side,
                                       rows=len(r),launches=r.launch.nunique(),blocks=r.block.nunique(),
                                       publishers=r.publisher.nunique(),old_games=r.old.nunique()))
    pd.DataFrame(counts).to_csv(here/'us_coverage.csv',index=False,encoding='utf-8-sig')

    a = price_groups(panel,j)
    b = price_groups(panel,j,'peer')
    ok = (a!='missing')&(b!='missing')
    flat = (a=='stable')&(b=='stable')
    def delta(side,key):
        return panel.mean(j,key,(0,0),side) - panel.mean(j,key,base,side)
    same_price_move = abs(panel.mean(j,'p',(0,0))/panel.mean(j,'p',base) -
                          panel.mean(j,'p',(0,0),'peer')/panel.mean(j,'p',base,'peer'))<=.05
    same_cut_move = abs(delta('old','cut')-delta('peer','cut'))<=5
    no_promo = (panel.mean(j,'share',(-4,0))==0)&(panel.mean(j,'share',(-4,0),'peer')==0)
    # Month 0 and the three base months, all four on both sides.
    def maximum(field):
        return np.maximum.reduce([panel.series(j,field,w,side).max(axis=1)
                                  for side in ['old','peer'] for w in (base,(0,0))])
    fresh = (maximum('age')<=90)&(maximum('conflict')==0)
    open_nopromo = (panel.mean(j,'share',(0,0))==0)&(panel.mean(j,'share',(0,0),'peer')==0)
    unique = j[flat].sort_values('distance').drop_duplicates(['block','peer']).index
    masks = {
        'both_known': ok, 'incomplete':~ok, 'same_band':ok&(a==b),
        'old_cut_only':ok&(a=='cut')&(b!='cut'), 'peer_cut_only':ok&(a!='cut')&(b=='cut'),
        'neither_cut':ok&(a!='cut')&(b!='cut'), 'stable_no_promos':flat&no_promo,
        'similar_price_move':ok&same_price_move,'similar_discount_move':ok&same_cut_move,
        'stable_fresh90':flat&fresh,'both_known_fresh90':ok&fresh,
        'stable_no_promo_open':flat&open_nopromo,
        'stable_recent':flat&j.t.ge(612),
        'stable_isolated':flat&~panel.other_link(j,3),
        'stable_unique':j.index.isin(unique),
    }
    for left in ('cut','stable','rise'):
        for right in ('cut','stable','rise'):
            masks[left+'_'+right] = (a==left)&(b==right)
    pd.DataFrame([dict(sample=k,rows=int(v.sum()),blocks=j.loc[v,'block'].nunique(),
                       publishers=j.loc[v,'publisher'].nunique()) for k,v in masks.items()]
                 ).to_csv(here/'us_cells.csv',encoding='utf-8-sig',index=False)
    pieces = []
    scores = [outcomes(panel,j,side,periods={w:periods[w] for w in
              ['pre','open','post','follow','total']}) for side in ['old','peer']]
    for sample,mask in masks.items():
        if not np.any(mask):
            continue
        r = split_metric(summarize(j[mask],scores[0][mask],scores[1][mask]))
        pieces.append(r.assign(sample=sample))
    store('us_matched',pieces,['sample'])
    prices(panel,n,prefix='us_')
    run_fe(panel,n,base,periods,price_groups,outcomes,store,prefix='us_')


def content_prices(original,lab,here,base,summarize,store):
    """Pairwise comparisons *within* a hand-coded launch, first keeping all rates,
    then limiting differential price changes using the new monthly archive."""
    panel = replace_prices(original,here)
    close = lab.play_close.eq(2).astype(float).where(lab.play_close.notna())
    sub = lab.substitute_native
    features = {
        'story_main': lab.plot_direct_main,
        'story_vs_world': lab.relation.eq('D').astype(float).where(lab.relation.isin(['D','W'])),
        'play_only': close.where(sub.eq(0)),
        'substitution': sub,
        'sub_when_close': sub.where(close.eq(1)),
    }
    parts = []
    for label,w in [('open',(0,0)),('post',(1,3))]:
        df = lab[['launch','series','old']].copy()
        df['price'] = panel.mean(lab,'p',w)/panel.mean(lab,'p',base)
        for k in ['s','a']:
            start = panel.mean(lab,k,base)
            df['log_'+k] = np.where(start>0,np.log1p(panel.mean(lab,k,w))-np.log1p(start),np.nan)
        for key,feature in features.items():
            x = df[feature.eq(1)].merge(df[feature.eq(0)],on=['launch','series'],suffixes=['_x','_y'])
            assert (x.old_x!=x.old_y).all()
            known = x.price_x.notna() & x.price_y.notna()
            distance = (x.price_x-x.price_y).abs()
            masks = {'raw':x.launch.notna(), 'priced':known, 'within10pp':distance.le(.1),
                     'within05pp':distance.le(.05),
                     'both_stable':x.price_x.between(.9,1.1)&x.price_y.between(.9,1.1)}
            for name,mask in masks.items():
                pair = x[mask]
                if pair.empty:
                    continue
                a,b = [pair[['log_s_'+k,'log_a_'+k]].set_axis(['log_s','log_a'],axis=1)
                       for k in ['x','y']]
                r = summarize(pair,a,b,unit='launch',cluster='series')
                if r.empty:
                    continue
                r['negative'] = r.metric.map(((a-b).groupby(pair.launch).mean() < -1e-7).sum())
                parts.append(r.assign(window=label,feature=key,match=name))
    store('us_content',parts,['match'])
