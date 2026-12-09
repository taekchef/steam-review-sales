from pathlib import Path
import urllib.request,urllib.parse,hashlib,json,datetime,re,html,concurrent.futures
import fitz
B=Path(__file__).resolve().parent
s=(B/'raw/reports_index.html').read_text()
links=[]
for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',s,re.S):
 t=html.unescape(re.sub('<[^>]+>',' ',m[2])).strip();u=html.unescape(m[1])
 if ('gameops.pl/wp-content' in u and (('2020' in t and ('raport' in t.lower() or 'H1' in t)) or '2019 sprawozdanie z działalności' in t or t in ['GAMES OPERATORS_PSF_2020_raport (1)','SG 1H2020'] or ('Popremierowy' in t and any(x in t for x in ['Rustler','BE-A WALKER','112 Operator'])))):
  if u.lower().endswith('.pdf'):links.append((t,u.replace('http:','https:',1)))
def fetch(item):
 t,u=item;u=urllib.parse.quote(u,safe=':/?=&%');name='extra_'+hashlib.sha256(u.encode()).hexdigest()[:12];p=B/'raw'/(name+'.pdf')
 try:
  r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=25);b=r.read();p.write_bytes(b);rec=dict(title=t,url=u,final_url=r.url,status=r.status,bytes=len(b),retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),sha256=hashlib.sha256(b).hexdigest(),local_path=str(p));(B/'raw'/(name+'.pdf.receipt.json')).write_text(json.dumps(rec,ensure_ascii=False,indent=2));d=fitz.open(p);alltxt=[];hits=[]
  for i,pg in enumerate(d):
   z=pg.get_text();alltxt.append(f'\nPAGE {i+1}\n{z}')
   for mm in re.finditer(r'(?:30|60|sześćdzies|trzydzieś|72)\s*(?:dni|godzin)',z,re.I):hits.append(dict(page=i+1,text=z[max(0,mm.start()-150):mm.end()+350]))
  (B/'texts'/(name+'_full.txt')).write_text('\n'.join(alltxt));rec['hits']=hits;rec['pages']=len(d);return rec
 except Exception as e:return dict(title=t,url=u,error=repr(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:r=list(ex.map(fetch,dict.fromkeys(links)))
(B/'additional_report_results.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps(r,ensure_ascii=False,indent=2))
