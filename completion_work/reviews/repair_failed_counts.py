#!/usr/bin/env python3
"""One bounded same-endpoint retry for unresolved positive-window summaries."""
import concurrent.futures,json,shutil
from pathlib import Path
import collect_full_reviews as core
OUT=Path(__file__).resolve().parent
def main():
    if not json.loads((OUT/'completion.json').read_text())['queue_finished']:raise RuntimeError('Wait for the primary queue first.')
    qp=OUT/'final_queue.csv' if (OUT/'final_queue.csv').exists() else OUT/'fixed_queue.csv';queue=core.read_csv(qp)
    todo=[];held=[]
    for row in queue:
        appid=int(row['app_id']);path=OUT/'game_state'/f'{appid}.json';state=json.loads(path.read_text())
        if state['counts']['window_query_success']:continue
        if state['counts'].get('http_status') in (401,402,403):held.append({'app_id':appid,'reason':'authorization_or_payment_response_not_retried'});continue
        row['app_id']=appid;row['launch_ts']=int(row['launch_ts']);row['window_start']=int(row['launch_ts'])//86400*86400;row['window_end']=row['window_start']+604799
        backup=OUT/'game_state_before_summary_retry';backup.mkdir(exist_ok=True)
        if not (backup/path.name).exists():shutil.copyfile(path,backup/path.name)
        path.unlink();todo.append(row)
    ids={r['app_id'] for r in todo};original=core.payload
    def alternate(row,review_type=0,cursor=None):
        q=original(row,review_type,cursor)
        if row['app_id'] in ids and review_type==0:q['num_per_page']=20
        return q
    core.payload=alternate;throttle=core.Throttle(4);results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(core.collect_game,row,throttle) for row in todo]
        for f in concurrent.futures.as_completed(futures):
            c,s=f.result();results.append({'app_id':c['app_id'],'success':c['window_query_success'],'status':c['validation_status'],'response_receipt':c['response_receipt']})
    output={'completed_at_utc':core.now(),'attempted_games':len(todo),'results':results,'held_without_permission_bypass':held,
            'same_appid_same_calendar_window_same_filters':True,'changed_summary_page_size':20,**throttle.summary()}
    core.atomic_json(OUT/'summary_retry_report.json',output);print(json.dumps(output,indent=2))
if __name__=='__main__':main()
