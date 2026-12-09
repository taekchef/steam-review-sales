"""Bounded unauthenticated official public news/source retrieval; never reviews."""
import datetime as dt,hashlib,json,time,urllib.request,urllib.parse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
RAW=ROOT/'completion_work/targets/ea_playtime_diagnostic/raw'
sources=[
('eso_valve_launch','https://store.steampowered.com/oldnews/13925'),
('injustice2_valve_launch','https://store.steampowered.com/oldnews/34611'),
('secretworld_valve_launch','https://store.steampowered.com/oldnews/8586'),
('secretworld_2017_faq','https://www.secretworldlegends.com/faq/'),
('secretworld_paid_2012','https://store.steampowered.com/oldnews/?appgroupname=Secret+World+Legends&appids=215280&enddate=1451635200&feed=steam_release'),
('bf5_ea_steam_launch','https://careers.ea.com/games/battlefield/news/battlefield-returns-to-steam'),
('bf2042_ea_early_unlock','https://www.ea.com/inside-ea/news/battlefield-briefing-get-ready-for-launch'),
('blazblue_publisher_launch','https://www.arcsystemworks.com/blazblue-cross-tag-battle-officially-launches/'),
]
for aid,cut in [(232090,'2015-04-23'),(1030210,'2020-06-15'),(285920,'2015-02-08'),(290080,'2014-09-22'),(328070,'2014-11-07'),(344760,'2015-03-14'),(1517290,'2021-11-14')]:
 end=int(dt.datetime.fromisoformat(cut).replace(tzinfo=dt.timezone.utc).timestamp())
 sources.append((f'{aid}_allnews_before_{cut}','https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?'+urllib.parse.urlencode({'appid':aid,'count':50,'maxlength':0,'enddate':end})))
for stem,url in sources:
 ext='.json' if 'ISteamNews' in url else '.html';p=RAW/(stem+ext);recp=RAW/(stem+'.receipt.json')
 if recp.exists():continue
 rec={'url':url,'retrieved_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'lookup_dates_are_not_launch_assertions':True}
 try:
  with urllib.request.urlopen(url,timeout=20) as r:
   data=r.read();p.write_bytes(data);rec.update(status=r.status,final_url=r.url,bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
  print(stem,rec['status'],rec['bytes'],flush=True)
 except Exception as e:rec['error']=repr(e);print(stem,rec['error'],flush=True)
 recp.write_text(json.dumps(rec,indent=2)+'\n');time.sleep(2)
