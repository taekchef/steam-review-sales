#!/usr/bin/env python3
"""Bounded official-store follow-up for a frozen 31-game playtime diagnostic."""
import csv, datetime as dt, hashlib, html, json, re, time, urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'completion_work/targets/ea_playtime_diagnostic'
OUT.mkdir(exist_ok=True);(OUT/'raw').mkdir(exist_ok=True)
snapshot=OUT/'input31_playtime_diagnostic.csv'
source=ROOT/'completion_work/reviews/playtime_exceeds_calendar_week_diagnostic.csv'
if not snapshot.exists():snapshot.write_bytes(source.read_bytes())
rows=list(csv.DictReader(snapshot.open(encoding='utf-8-sig')))
assert len(rows)==31
class Parser(HTMLParser):
    def __init__(self):super().__init__();self.hidden=0;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ['script','style']:self.hidden+=1
    def handle_endtag(self,tag):
        if tag in ['script','style']:self.hidden=max(0,self.hidden-1)
    def handle_data(self,d):
        if not self.hidden and d.strip():self.parts.append(d.strip())
def stamp():return dt.datetime.now(dt.timezone.utc).isoformat()
out=[]
for r in sorted(rows,key=lambda r:-int(r['review_count_above_7d_minutes'])):
    appid=int(r['app_id']);url=f'https://store.steampowered.com/app/{appid}/?l=english&cc=us'
    p=OUT/'raw'/f'{appid}_store.html';receipt=p.with_suffix('.receipt.json')
    if not receipt.exists():
        rec={'url':url,'attempted_at_utc':stamp()}
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Research data-quality audit (public store metadata only)'})
            with urllib.request.urlopen(req,timeout=20) as resp:
                body=resp.read();p.write_bytes(body);rec.update(status=resp.status,final_url=resp.url,bytes=len(body),sha256=hashlib.sha256(body).hexdigest())
        except Exception as e:rec['error']=repr(e)
        receipt.write_text(json.dumps(rec,indent=2)+'\n')
        time.sleep(2)
    rec=json.loads(receipt.read_text());text=''
    if p.exists():
        par=Parser();par.feed(p.read_text(errors='replace'));text='\n'.join(par.parts)
        p.with_suffix('.txt').write_text(text+'\n')
    ea=re.search(r'Early Access Release Date:\s*([^\n]+)',text)
    dates=re.findall(r'(?<!Early Access )Release Date:\s*([^\n]+)',text)
    r.update(official_store_url=url,official_store_retrieval_status=rec.get('status','failed'),
             official_store_ea_date_text=ea.group(1) if ea else '',
             official_store_release_date_text='; '.join(dict.fromkeys(dates)),
             official_store_raw_sha256=rec.get('sha256',''),official_store_raw_path=str(p.relative_to(ROOT)) if p.exists() else '',
             official_store_queried_at_utc=rec['attempted_at_utc'])
    out.append(r)
    print(json.dumps({k:r[k] for k in ['app_id','name','official_store_retrieval_status','official_store_ea_date_text','official_store_release_date_text']},ensure_ascii=False),flush=True)
with (OUT/'official_store_date_extracts.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
