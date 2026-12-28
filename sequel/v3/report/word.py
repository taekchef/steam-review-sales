"""Build an editable Word report from the Chinese manuscript. Uses python-docx 1.2.0."""
import re
from pathlib import Path
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH as A,WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
HERE=Path(__file__).resolve().parent
d=Document()
s=d.sections[0]
s.page_width=Inches(8.5)
s.page_height=Inches(11)
s.left_margin=s.right_margin=Inches(.89)
s.top_margin=Inches(.84)
s.bottom_margin=Inches(.8)
s.header_distance=s.footer_distance=Inches(.39)
s.different_first_page_header_footer=True
def el(name,**attrs):
    a=OxmlElement('w:'+name)
    for k,v in attrs.items():a.set(qn('w:'+k),str(v))
    return a
def style(r,sz=11,bold=False,c="191F24",face='Noto Serif CJK SC'):
    r.font.name="Calibri"
    r.font.size=Pt(sz)
    r.bold=bold
    r.font.color.rgb=RGBColor.from_string(c)
    tags=r._element.get_or_add_rPr().rFonts
    tags.set(qn('w:eastAsia'),face)
    return r
def line(p,leading=20,before=0,after=7):
    pf=p.paragraph_format
    pf.space_before=Pt(before)
    pf.space_after=Pt(after)
    pf.line_spacing=Pt(leading)
    return pf
sans='Noto Sans CJK SC'
for key in ('Normal','Title','Heading 1','Heading 2'):
    obj=d.styles[key]
    obj.font.color.rgb=RGBColor.from_string('000000')
    obj.font.name='Calibri'
    obj.font.size=Pt(11.5)
    pp=obj._element.get_or_add_pPr()
    for rule in pp.findall(qn('w:pBdr')):pp.remove(rule)
for ishead,p in [(True,s.header.paragraphs[0]),(False,s.footer.paragraphs[0])]:
    p.style=d.styles["Normal"]
    line(p,14,0,0).tab_stops.add_tab_stop(Inches(6.7),WD_TAB_ALIGNMENT.RIGHT)
    style(p.add_run('经济金融机器学习　　第 11 组\t系列游戏的长尾销量研究' if ishead else '第 11 组　　课程研究报告\t'),9,False,'000000',sans)
    if not ishead:p._p.append(el('fldSimple',instr='PAGE'))
widths=[
 [.34,.16,.16,.17,.17],[.19,.40,.41],[.32,.16,.18,.34],[.31,.21,.21,.27],
 [.35,.65],[.31,.10,.20,.20,.19],[.50,.25,.25],[.50,.25,.25],[.34,.21,.21,.24],
 [.23,.12,.14,.14,.37],[.30,.13,.16,.17,.24],[.37,.22,.21,.20],[.31,.13,.20,.20,.16],
 [.43,.20,.21,.16],[.265,.14,.155,.30,.14],[.38,.17,.17,.28],[.31,.16,.17,.18,.18],
 [.30,.17,.19,.17,.17],[.40,.16,.19,.25],[.47,.18,.35],[.29,.37,.34]]
def table(rows,i):
    w=widths[i]
    assert abs(sum(w)-1)<.0001,(i,w)
    t=d.add_table(rows=len(rows),cols=len(w));t.alignment=WD_TABLE_ALIGNMENT.CENTER
    t.autofit=False
    for k,b in enumerate(w):t.columns[k].width=Inches(6.71*b)
    props=t._tbl.tblPr
    borders=el('tblBorders')
    for bit in ('top','left','bottom','right','insideH','insideV'):
        borders.append(el(bit,val='single',sz='5',color='D9D9D9'))
    props.append(borders)
    mar=el('tblCellMar')
    for k,v in zip(['top','bottom','left','right'],[95,95,100,100]):
        mar.append(el(k,w=v,type='dxa'))
    props.append(mar)
    for j,items in enumerate(rows):
        row=t.rows[j]
        row._tr.get_or_add_trPr().append(el('cantSplit'))
        if not j:row._tr.get_or_add_trPr().append(el('tblHeader'))
        assert len(items)==len(w)
        for k,txt in enumerate(items):
            c=t.cell(j,k);c.width=Inches(6.71*w[k]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            c._tc.get_or_add_tcPr().append(el('shd',fill='16384C' if not j else ('F0F5F7' if j%2==0 else 'FFFFFF')))
            p=c.paragraphs[0]
            line(p,15.4 if i!=12 else 14.3,0,0)
            p.alignment=A.LEFT if (k==0 or w[k]>.34) else A.CENTER
            style(p.add_run(txt),10.1 if i not in (5,9,12,13,14,17) else 9.5,not j,'FFFFFF' if not j else '182733',sans)
src=(HERE/'论文.md').read_text()
d.core_properties.title=src.splitlines()[0][2:]
d.core_properties.author='第 11 组'
d.core_properties.subject='经济金融机器学习'
ix=0
lines=src.splitlines()
n=0
while n<len(lines):
    a=lines[n];n+=1
    if not a.strip():continue
    if a.startswith('|'):
        cells=[a]
        while n<len(lines) and lines[n].startswith('|'):
            if not re.match(r'^\|[-:| ]+\|$',lines[n]):cells.append(lines[n])
            n+=1
        table([[v.strip() for v in s.strip('|').split('|')] for s in cells],ix)
        ix+=1
    elif a.startswith('# '):
        p=d.add_paragraph(style='Title');line(p,32,16,18)
        title,subtitle=a[2:].split('——')
        style(p.add_run(title),22.1,True,'000000',sans)
        style(p.add_run('\n——'+subtitle),16.8,True,'000000',sans)
    elif a.startswith('## '):
        p=d.add_paragraph(style='Heading 1')
        line(p,32,0,15).page_break_before=True
        style(p.add_run(a[3:]),19,True,'000000',sans)
    elif a.startswith('### '):
        p=d.add_paragraph(style='Heading 2')
        line(p,22,6,6)
        style(p.add_run(a[4:]),13.4,True,'000000',sans)
    elif a.startswith('表 '):
        p=d.add_paragraph()
        line(p,14.5,5,10)
        style(p.add_run(a),9,False,'435966',sans)
    elif a.startswith('> '):
        p=d.add_paragraph()
        line(p,22,1,10);p.alignment=A.CENTER
        style(p.add_run(a[2:]),11.7,True,'0E5F60',sans)
    elif a.startswith('［'):
        p=d.add_paragraph();line(p,15,0,6)
        style(p.add_run(a),10.15,False,'191F24',sans)
    elif a.startswith(('经济金融','成员','组长','关键词')):
        p=d.add_paragraph()
        line(p,21,0,4)
        style(p.add_run(a),10.5,a.startswith('经济'),'253D51',sans)
    else:
        p=d.add_paragraph();pf=line(p,22.5,0,9)
        p.alignment=A.JUSTIFY
        pf.first_line_indent=Pt(23)
        style(p.add_run(a),12)
assert ix==21
d.save(HERE.parent/'delivery/第11组研究报告V3.docx')
