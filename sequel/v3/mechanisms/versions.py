"""A frozen, high-precision naming screen for an additional versioning test."""
import re
import numpy as np
import pandas as pd
from data import BASE, WINDOWS, archive, read, save, inference
from twins import roster

VERSION = re.compile(r'\b(?:remaster(?:ed)?|remake|hd|redux|definitive|enhanced|ultimate|reimagined|anniversary)\b', re.I)
NOISE = re.compile(r'\b(?:classic|deluxe|edition|extended|maximum|complete|\d+th)\b')


def stem(s):
    text = re.sub(r'\((?:19|20)\d\d\)','',s.casefold())
    text = re.sub('[^a-z0-9]+',' ',text)
    return ''.join(NOISE.sub('',VERSION.sub('',text)).split())


def run(data):
    n=roster()
    candidate=n.new_title.str.contains(VERSION,na=False)
    exact=candidate & n.new_title.map(stem).eq(n.old_title.map(stem)) & n.new_title.map(stem).ne('')
    idx=pd.MultiIndex.from_frame(n[['launch','old']])
    coded=pd.MultiIndex.from_frame(data.c[['launch','old']])
    z=n[exact].copy()
    z['coded']=idx.isin(coded)[exact]
    assert not z.coded.any() and len(z)==25
    z['strict']=z.new_title.str.contains(r'\b(?:remaster(?:ed)?|remake|hd|redux|reimagined)\b',case=False)
    z['launch_url']='https://store.steampowered.com/app/'+z.launch.astype(str)+'/'
    z['old_url']='https://store.steampowered.com/app/'+z.old.astype(str)+'/'
    z['stem']=z.new_title.map(stem)
    # If both old titles in the same calendar month receive a new edition, neither
    # is an unexposed control. Exclude such old titles from the intra-series comparison.
    contaminated = pd.MultiIndex.from_frame(n[['t','old']]).isin(pd.MultiIndex.from_frame(z[['t','old']]))
    n['exposed']=contaminated
    w=n[~contaminated].copy()
    with archive('第11组-多市场研究复算包.zip') as f:
        peers=read(f,'results/peer_list.csv')
    p=peers[(peers.measure=='s')&(peers.match=='same_publisher')]
    z=z.join(p.set_index(['launch','old'])[['other','reference','dist']].rename(columns={'other':'peer'}),
             on=['launch','old'],validate='1:1')
    results=[]
    for k in ['s','a']:
        for label in ['pre','open','early','post','follow']:
            name=k+'_'+label
            for df in [z,w]:
                y=data.mean(df,k,WINDOWS[label])
                ref=data.mean(df,k,BASE)
                df[name]=y
                df[name+'_change']=np.where(ref>0,np.log1p(y)-np.log1p(ref),np.nan)
            z[name+'_same_series']=z.launch.map(w.groupby('launch')[name+'_change'].mean())
            valid=z.peer.notna()
            peers=z[valid].copy()
            peers.peer=peers.peer.astype(int)
            p0=data.mean(peers,k,BASE,'peer')
            p1=data.mean(peers,k,WINDOWS[label],'peer')
            z.loc[valid,name+'_same_pub']=np.where(p0>0,np.log1p(p1)-np.log1p(p0),np.nan)
            for sample,sub in [('all',z),('strict',z[z.strict]),('omit_largest',z[z.publisher.ne(z.publisher.value_counts().index[0])])]:
                for tag in ['base','same_series','same_pub']:
                    delta = sub[name+'_change']
                    target = delta*0 if tag=='base' else sub[name+'_'+tag]
                    ok=(delta-target).notna()
                    if ok.any():
                        results.append(dict(metric=k,window=label,sample=sample,comparison=tag,
                                own=delta[ok].mean(),other=target[ok].mean(),
                                **inference((delta-target)[ok],sub.publisher[ok])))
    saved=z[['launch','old','publisher','date','new_title','old_title','stem','strict','coded',
             'peer','reference','dist','launch_url','old_url','s_base','a_base']+
            [k for k in z if k.endswith(('_change','_same_series','_same_pub')) or
             k in ['a_open','a_post','s_open','s_post','s_follow','a_follow']]]
    save('version_pairs',saved)
    save('version_results',pd.DataFrame(results),['sample','metric'])
