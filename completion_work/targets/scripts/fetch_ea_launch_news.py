#!/usr/bin/env python3
"""Small, bounded public Steam developer-news retrieval; no review API calls."""
import csv,datetime as dt,hashlib,json,time,urllib.request,urllib.parse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'completion_work/targets/ea_playtime_diagnostic';RAW=OUT/'raw'
# Candidate cutoff dates are lookup parameters, not asserted launch evidence.
cases=[(285920,'2015-02-08'),(454350,'2017-01-28'),(1217060,'2020-05-25'),
       (1217060,'2020-05-08'),(1171690,'2023-08-19'),(686810,'2019-06-08'),
       (402710,'2016-09-30'),(290080,'2014-09-22'),(328070,'2014-11-07'),
       (320240,'2016-07-28'),(360170,'2015-10-31'),(552500,'2018-03-02'),
       (12210,'2020-03-25'),(360430,'2016-10-09'),(306130,'2014-07-20'),
       (702890,'2018-06-08'),(1238810,'2020-06-14'),(627270,'2017-12-01'),
       (285190,'2017-04-29'),(637090,'2018-04-25')]
for aid,cut in cases:
    p=RAW/f'{aid}_news_before_{cut}.json';receipt=p.with_suffix('.receipt.json')
    if receipt.exists():continue
    end=int(dt.datetime.fromisoformat(cut).replace(tzinfo=dt.timezone.utc).timestamp())
    url='https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?'+urllib.parse.urlencode({'appid':aid,'count':35,'maxlength':0,'enddate':end,'feeds':'steam_community_announcements'})
    rec={'url':url,'lookup_cutoff_date_not_evidence':cut,'attempted_at_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        with urllib.request.urlopen(url,timeout=20) as r:
            b=r.read();p.write_bytes(b);rec.update(status=r.status,bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
        items=json.loads(b).get('appnews',{}).get('newsitems',[])
        rec['news_items']=len(items)
        print(aid,cut,[(dt.datetime.fromtimestamp(x['date'],dt.timezone.utc).date().isoformat(),x['title']) for x in items],flush=True)
    except Exception as e:rec['error']=repr(e);print(aid,rec['error'],flush=True)
    receipt.write_text(json.dumps(rec,indent=2)+'\n');time.sleep(1)
