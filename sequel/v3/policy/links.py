"""Title matching from frozen roster.py and common.py, kept constant across panels."""
import re,unicodedata as un
def clean(t):return un.normalize('NFKC',str(t).replace('®','').replace('™','').replace('©','')).strip().casefold()
def slim(t):return re.sub(r'[^a-z0-9\u3040-\u9fff\uac00-\ud7a3\u0400-\u04ff]+','',clean(t))
def token(title):
    s=re.sub(r"['’]s\b","s",clean(title))
    s=re.sub(r'^(the|a|an) +','',s)
    s=re.sub(r'([a-z])(\d)',r'\1 \2',s)
    s=re.sub(r'(\d)([a-z])',r'\1 \2',s)
    return tuple(re.findall(r"[a-z]+|\d+|[\u3040-\u9fff]+|[\u0400-\u04ff]+|[\uac00-\ud7a3]+",s))
num=re.compile(r'^(?:\d{1,4}|[ivx]{1,5})$')
other=re.compile(r'\b(remake|remaster(?:ed)?|definitive|anniversary|redux|hd|collection|remix|enhanced|reboot|reloaded|reimagined|classic|trilogy|directors cut|complete edition|deluxe edition|ultimate edition)\b')
addon=re.compile(r'\b(soundtrack|artbook|episode|chapter|prologue|demo|test server|playtest|dlc|bonus|teaser|expansion|beta|pack|season pass|vr)\b')
generic=set('a the an in of i on to and quest simulator games game puzzle jigsaw hidden escape tales love sex hentai anime girls girl war battles wars battle space dragon world worlds story stories adventures adventure my simulator big little team idle pixel castle city darkness dark horror magic zombie night mystery secrets lost football run super legends legend project vr fantasy dead ultimate warhammer time age racing rise new kingdom days beyond strange cat dream sniper journey challenge mahjong epic clicker tycoon heroes last modern dungeon best train action hero battle black danger star sword 3d 2d'.split())
def family_name(z):
    words=[]
    for a in z:
        if num.fullmatch(a) and words:break
        words.append(a)
    return ' '.join(words[:3])
def code(r):
    s=clean(r.name)
    if addon.search(s):return 'episode_or_extra'
    if other.search(s):return 'new_version'
    if any(num.fullmatch(x) for x in r.tk[1:]):return 'numbered'
    return 'other_named'
def bond(p,q,dev,pub):
    if p.ip and p.ip==q.ip:return 4,'registry',p.ip
    a=p.tk;b=q.tk
    if not a or not b or a[0]!=b[0]:return 0,'unlinked',''
    n=0
    for i,j in zip(a,b):
        if i!=j:break
        n+=1
    common=a[:n]
    sig=' '.join(common)
    if num.fullmatch(common[0]) and len(common)==1:return 0,'unlinked',''
    width=sum(len(t)for t in common)
    numbered=any(len(z)>n and num.fullmatch(z[n])for z in [a,b])
    unique=bool(set(common)-generic)
    exact=len(a)==n or len(b)==n
    punct=p.head==q.head and p.head and len(p.head)>=4
    sizeok=(width>=6 and n>=2 and (unique or width>=10)) or (unique and width>=4 and (numbered or exact or punct))
    if p.ip and q.ip and p.ip!=q.ip:return 0,'distinct_registry',''
    if (dev or pub) and sizeok:
        return (3,'name_owner',sig) if a!=b else (2,'same_name',sig)
    if (sizeok and (exact or numbered or punct or n>=3) and (unique or width>=11) and width>=5) and a!=b:
        return 2,'name_only',sig
    if (dev or pub) and ((unique and width>=4) or n>=2 or numbered or punct):
        return 1,'loose',sig
    return 0,'unlinked',''
