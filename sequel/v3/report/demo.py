"""Single-file classroom experiment from the exact out-of-sample rows of the paired test."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'policy'))
from data import pd,np,metadata
OUT=ROOT/'delivery'
def main():
    p=pd.read_csv(ROOT/'policy/joint.csv.gz')
    p=p[p.groupby('block')[['a','s']].transform('count').min(axis=1)==p.groupby('block').old.transform('size')].copy()
    assert len(p)==4715 and p.block.nunique()==287
    m=metadata()
    p['作品']=p.old.map(m.name)
    p['新作']=p.launch.map(m.name)
    assert p.作品.notna().all()
    rows=[]
    for block,g in p.groupby('block',sort=False):
        f=g.iloc[0]
        event=dict(date=f.date,pub=f.publisher,fold=int(f.fold)+1,
             titles=' / '.join(g.loc[g.fam==1,'新作'].unique()),games=g[['作品','fam','a_history','a_family','s_history','s_family','a','s','old']].values.tolist())
        rows.append(event)
    for key,k in [(2,153),(3,167),(4,155),(5,156)]:
        assert sum(max(row['games'],key=lambda x:x[key])[6+(key>=4)] for row in rows)==k
    html=(ROOT/'report/template.html').read_text()
    val=json.dumps(rows,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    (OUT/'一个推荐位.html').write_text(html.replace('__DATA__',val))
    for col in ['作品','新作','publisher']:
        p[col]=p[col].map(lambda s:"'"+s if s.lstrip().startswith(('=','-','@','+')) else s)
    p['fold']+=1
    cols='date publisher fold old 作品 launch 新作 fam age a_history a_family a s_history s_family s'.split()
    labels='上架月 发行标签 测试折 旧作编号 旧作名 代表上架编号 代表上架名 是否系列 月龄 历史在线概率 系列在线概率 在线是否增长 历史估销概率 系列估销概率 估销量是否增长'.split()
    p[cols].to_csv(OUT/'287组逐款预测.csv',header=labels,index=False,float_format='%.12g',encoding='utf-8-sig')
if __name__=='__main__':main()
