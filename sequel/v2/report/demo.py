"""Export the 446 held-out events as an offline exercise and an auditable CSV."""
import json
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'delivery'
def main():
    OUT.mkdir(exist_ok=True)
    p=pd.read_csv(ROOT/'allocation/results/predictions.csv')
    names=pd.read_csv(ROOT/'.cache/第11组-多市场研究复算包/data/games_all.csv.gz',
                      usecols=['id','name']).set_index('id').name
    keys=['transfer_blend','hier_full','direct_full','trailing','transfer','blend']
    assert len(p)==1619 and p.launch.nunique()==446
    p['new']=p.launch.map(names)
    p['earlier']=p.old.map(names)
    assert p[['earlier','new']+keys].notna().all().all()
    events=[]
    for launch,g in p.groupby('launch',sort=False):
        first=g.iloc[0]
        e=dict(id=int(launch),name=first.new,date=first.date,pub=first.pub,fold=int(first.split)+1,
               games=g[['earlier','old','s_base','s_post']+keys].values.tolist())
        events.append(e)
    html=(ROOT/'report/template.html').read_text(encoding='utf-8')
    val=json.dumps(events,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    (OUT/'课堂实验.html').write_text(html.replace('__DATA__',val),encoding='utf-8')
    p['delta_est']=p.transfer_blend-p.s_base
    p['delta']=p.s_post-p.s_base
    p['fold']=p.split+1
    for v in ['transfer_blend','s_post','delta_est','delta']:
        p[v+'_first']=(p[v]>=p.groupby('launch')[v].transform('max')-1e-7).astype(int)
    ref=p[p.delta_est_first==1]
    assert len(ref)==446 and ref.delta_first.sum()==255 and (ref.delta>1e-7).sum()==206
    assert p[p.transfer_blend_first==1].s_post_first.sum()==351
    # Do not allow external titles to become spreadsheet formulas.
    for key in ['new','earlier','pub']:
        p[key]=p[key].map(lambda s:"'"+s if s.lstrip().startswith(('=','+','-','@')) else s)
    cols=['date','pub','fold','launch','new','old','earlier','age','s_base','s_post','delta',
          'transfer_blend','delta_est','transfer_blend_first','s_post_first','delta_est_first','delta_first']+keys[1:]
    labels=['上架月','发行标签','测试折（1至5）','上架编号','上架名','旧作编号','旧作名','月龄',
            '基期估销量','后三月估销量','估销量增量','混合模型预测','混合模型预测增量','选为销量冠军',
            '确为销量冠军','选为增量冠军','确为增量冠军','分层预测','逐款树','近一年均值','外部训练','三路集成']
    p[cols].to_csv(OUT/'逐款预测核对.csv',header=labels,index=False,encoding='utf-8-sig',float_format='%.12g')

if __name__=='__main__':
    main()
