"""Timing tests compare *the same two sets of old titles* across windows."""
import numpy as np
import pandas as pd
from data import BASE, WINDOWS, save, inference


def flags(c):
    # Evidence strength, sequence and substitution are separate fields. Missing
    # permission to begin here never implies that a previous purchase is required.
    d = c.plot_direct_main.eq(1)
    known = c.plot_direct_main.notna()
    safe = c.substitute_native.eq(0)
    substitute = c.substitute_native.eq(1)
    similar = c.play_close.eq(2)
    out = {
        'story': d & safe,
        'story_supported': d & safe & c.direct_corroborated.eq(1),
        'story_entry': d & safe & c.standalone_explicit.eq(1),
        'story_chain': c.relation.isin(['D','N','M']) & safe,
        'theme': c.relation.eq('W') & safe,
        'other': ~d & known & safe,
        'close_only': similar & safe & ~d & known,
        'different': ~similar & safe & ~d & known,
        'no_sub': safe,
        'sub': substitute,
        'sub_close': substitute & similar,
        'versus': substitute & c.versus_successor.eq(1),
        'remake': substitute & c.direct_content.eq(1),
        'mixed_story_versus': d & substitute,
    }
    return out


PAIRS = [('story','other'),('story_supported','other'),('story_entry','other'),
         ('story','theme'),('story_chain','theme'),('story','close_only'),
         ('sub','no_sub'),('sub_close','close_only'),('versus','no_sub'),
         ('remake','no_sub'),('close_only','different'),('mixed_story_versus','no_sub')]


def contrasts(c,metrics,context,include_levels=True):
    """One vote per launch. Drop missingness before grouping in each column."""
    output = []
    select = flags(c)
    series = c.groupby('launch').series.first()
    means = {key:metrics.loc[mask].groupby(c.loc[mask,'launch']).mean() for key,mask in select.items()}
    specs = PAIRS+([(k,'none') for k in means] if include_levels else [])
    detail = []
    for name,ref in specs:
        a = means[name]
        b = means[ref] if ref!='none' else a*0
        z = a-b
        for k in metrics:
            v = z[k].dropna()
            if v.empty:
                continue
            stat = inference(v,series.loc[v.index])
            output.append(dict(**context,focus=name,comparison=ref,measure=k,
                               left=a.loc[v.index,k].mean(),right=b.loc[v.index,k].mean(),
                               median=v.median(),**stat))
            if ref!='none':
                detail.append(pd.DataFrame(dict(launch=v.index,focus=name,comparison=ref,
                    measure=k,first=a.loc[v.index,k].to_numpy(),second=b.loc[v.index,k].to_numpy(),
                    contrast=v.to_numpy(),**context)))
    return pd.DataFrame(output),pd.concat(detail,ignore_index=True)


def surprise(data,pred):
    c = data.c
    results = []
    ledger = []
    for k in ['a','s']:
        p = pred[pred.metric.eq(k)]
        for scope,model in [('all','carry'),('all','prior'),('quoted','same_pool'),
                            ('quoted','observed_price')]:
            scores = {}
            for window in ['early','post','follow']:
                values = p.loc[p.window.eq(window)].set_index(['launch','old'])
                rows = values.reindex(pd.MultiIndex.from_frame(c[['launch','old']]))
                y = rows.growth.to_numpy()
                baseline = rows[model].to_numpy() if model!='carry' else 0
                scores[window] = y-baseline
            scores['post_less_early'] = scores['post']-scores['early']
            scores['follow_less_early'] = scores['follow']-scores['early']
            # Positive surprise frequency also records whether a few large errors
            # drive a result. Equality is never counted as a positive surprise.
            for w in ['early','post','follow']:
                err = scores[w]
                scores[w+'_positive'] = np.where(np.isfinite(err),100.*(err>1e-7),np.nan)
            stats,details = contrasts(c,pd.DataFrame(scores),dict(metric=k,panel=scope,model=model))
            results.append(stats)
            ledger.append(details[details.measure.isin(['early','post','follow','post_less_early'])])
    s = pd.concat(results,ignore_index=True)
    s['family'] = np.select([s.comparison.eq('none'),s.measure.str.endswith('positive')],
                           ['levels','frequencies'],default='contrasts')
    save('mechanisms',s,['metric','model','family'])
    details = pd.concat(ledger,ignore_index=True)
    details = details.merge(c[['series','launch','new']].drop_duplicates(),on='launch',validate='m:1')
    save('within_launch',details)


def timing(data):
    """Shift the exact old titles in each launch by one/two calendar years.
    Check every month in [-4,+3] for other links. No comparison across changing lists.
    """
    c = data.c
    records = []
    for metric in ['a','s']:
        def scores(df):
            base = data.mean(df,metric,BASE)
            columns = {}
            for w in ['pre','open','early','post']:
                avg = data.mean(df,metric,WINDOWS[w])
                columns[w] = np.where(base>0,np.log1p(avg)-np.log1p(base),np.nan)
            columns['post_less_early'] = columns['post']-columns['early']
            return pd.DataFrame(columns)
        now = scores(c)
        now = now.where(now.notna().all(axis=1))
        history = []
        for lag in [12,24]:
            pseudo = c.assign(t=c.t-lag)
            old = scores(pseudo)
            ok = ((data.raw(pseudo,'link',(-4,3))==0).all(axis=1) & old.notna().all(axis=1) &
                  (pseudo.t-pseudo.old_t>=5))
            history.append(old.where(ok))
        for label,prev in [('avg',pd.concat(history).groupby(level=0).mean()), ('lag12',history[0])]:
            both = now-prev
            for name,z in [('event',now.where(both.notna())),('ordinary',prev.where(both.notna())),
                           ('adjusted',both)]:
                out,_ = contrasts(c,z,dict(metric=metric,prior=label,period=name),include_levels=False)
                records.append(out)
    save('same_titles',pd.concat(records,ignore_index=True),['metric','prior','period'])


def examples(data,pred):
    """Reproducible evidence ledger for every high-information observation."""
    c=data.c
    cols=['launch','old','date','old_date','series','new','work','relation','relation_zh',
          'plot_direct_main','direct_corroborated','versus_successor','direct_content',
          'delayed_release','early_access','old_t','t','publisher',
          'previous_recommended','standalone_explicit','substitute_native','play_close','mechanism',
          'source','source_old','evidence_links','source_play','old_source','reason','reason_play']
    out = c[cols].copy()
    for f,flag in flags(c).items():
        out['group_'+f]=flag.astype(int)
    for k in ['s','a','p']:
        for w,win in [('base',BASE)]+[(w,WINDOWS[w]) for w in
                  ['pre','open','early','post','follow']]:
            out[k+'_'+w] = data.mean(c,k,win)
    for k in ['s','a']:
        for w in ['early','post','follow']:
            piece=pred[pred.metric.eq(k) & pred.window.eq(w)]
            values=piece.set_index(['launch','old']).reindex(pd.MultiIndex.from_frame(c[['launch','old']]))
            for model in ['prior','observed_price']:
                out[k+'_'+w+'_'+model] = (values.growth-values[model]).to_numpy()
    save('evidence',out)


def run(data,pred):
    surprise(data,pred)
    timing(data)
    examples(data,pred)
