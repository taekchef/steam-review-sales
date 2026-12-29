"""Typeset the two short, editable teammate notes as a printable handout."""
from pathlib import Path
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
root=Path(__file__).resolve().parents[1]
d=Document()
s=d.sections[0];s.page_width=Inches(8.27);s.page_height=Inches(11.69)
s.left_margin=s.right_margin=Inches(.82)
s.top_margin=Inches(.7);s.bottom_margin=Inches(.68)
def style(p,txt,size,heading=False,c='183543'):
    a=p.add_run(txt)
    a.font.name='Calibri';a._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Noto Sans CJK SC')
    a.bold=heading;a.font.color.rgb=RGBColor.from_string(c);a.font.size=Pt(size)
def add(t,sz=11.5,lead=20.7,after=7,pre=0,heading=False,new=False,c='183543'):
    p=d.add_paragraph();f=p.paragraph_format
    f.line_spacing=Pt(lead);f.space_after=Pt(after);f.space_before=Pt(pre)
    if new:f.page_break_before=True
    for i,k in enumerate(t.split('**')):style(p,k,sz,heading or i%2==1,c)
    return p
style(s.footer.paragraphs[0],'第 11 组　　经济金融机器学习　　  /　　 系列游戏的长尾销量研究　　  /　　 排练用',9,False,'43606C')
for n,file in enumerate(('00队友交接.md','答辩速查.md')):
    for t in (root/'delivery'/file).read_text().splitlines():
        if not t.strip():continue
        if t.startswith('# '):
            if not n:add(t[2:],20,33,12,heading=True)
        elif t.startswith('## '):
            if n:add('答辩速查　'+t[3:],20,32,12,heading=True,new=True)
            else:add(t[3:],14,25,6,2,True,c='006D70')
        elif t.startswith('《') and '——' in t:
            add(t.replace('——', '\n——', 1),12,20,8,c='43606C')
        elif t.startswith('### '):add(t[4:],13,22,4,4,True,c='006D70')
        else:add(t.removeprefix('- '),11 if not n else 11.5,19 if not n else 20)
(root/'.cache').mkdir(exist_ok=True)
d.save(root/'.cache/三人排练与答辩.docx')
