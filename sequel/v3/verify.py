"""Cross-check the classroom files, summary tables and retained totals."""
import json,re
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parent
DEL=ROOT/'delivery'
def csv(n):return pd.read_csv(ROOT/n)
def main():
    x=csv('usa/sku_weeks.csv.gz').merge(csv('usa/catalog.csv'),on='sku',validate='m:1')
    added=x[(x.source=='added')&(x.wk<=260)]
    assert (len(added),added.sku.nunique(),added.units.sum(),added.cents.sum())==(456,278,476,1341614)
    m=csv('markets/results/coverage.csv').set_index('group').loc['broad']
    assert (m.units,m.priced,m.net_units)==(357450,357450,114342)
    z=csv('markets/results/forecast.csv').query("mode=='calendar_ip' and subset=='all'").set_index('model')
    assert z.loc['hurdle','n']==6116 and abs(z.loc['hurdle','auc']-.678094)<1e-6
    pp=csv('delivery/287组逐款预测.csv')
    assert len(pp)==4715 and pp.groupby(['上架月','发行标签']).ngroups==287
    for key,hits in [('历史在线概率',153),('系列在线概率',167),('历史估销概率',155),('系列估销概率',156)]:
        winner=pp.groupby(['上架月','发行标签'])[key].idxmax()
        assert pp.loc[winner,'在线是否增长' if '在线' in key else '估销量是否增长'].sum()==hits
    html=(DEL/'一个推荐位.html').read_text()
    rows=json.loads(html.split('const data=',1)[1].split(';\nconst id=',1)[0])
    assert len(rows)==287 and sum(len(r['games']) for r in rows)==4715
    title=(ROOT/'report/论文.md').read_text().splitlines()[0][2:]
    def text(el):return ''.join(x.text or '' for x in el.findall('.//{*}t'))
    with ZipFile(DEL/'第11组研究报告V3.docx') as z:
        doc=ET.fromstring(z.read('word/document.xml'))
        assert not z.testzip() and len(doc.findall('.//{*}tbl'))==21 and title in text(doc)
    with ZipFile(DEL/'第11组课堂展示V3.pptx') as z:
        assert not z.testzip() and len([k for k in z.namelist() if k.endswith('.xlsx')])==8
        n=0
        for i in range(1,27):
            slide=ET.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
            n+=len(slide.findall('.//{*}tbl'))
            if i==1:assert title in text(slide)
            notes=text(ET.fromstring(z.read(f'ppt/notesSlides/notesSlide{i}.xml')))
            assert len(notes)>45 and '资料' in notes
        assert n==11,n
    with ZipFile(DEL/'图表底数与核对V3.xlsx') as z:
        assert not z.testzip()
        sheet=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        out=sheet.find(".//{*}c[@r='I10']")
        assert out.find('{*}f') is not None and abs(float(out.find('{*}v').text)-1300/287)<1e-7
        for i in range(1,4):
            assert b't="e"' not in z.read(f'xl/worksheets/sheet{i}.xml')
    print('Verified paired records, real units, 21 paper tables, 26 notes, 8 native charts, 11 native tables, workbook and offline demo.')
if __name__=='__main__':main()
