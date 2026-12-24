#!/usr/bin/env python3
"""Freeze a resumable partial checkpoint while the collector continues running."""
import argparse,csv,datetime as dt,hashlib,io,json,time,zipfile
from pathlib import Path
OUT=Path(__file__).resolve().parent;ROOT=OUT.parent.parent

def decode_csv(body):return list(csv.DictReader(io.StringIO(body.decode('utf-8-sig'))))
def stable_snapshot(threshold):
    while True:
        p0=json.loads((OUT/'progress.json').read_text())
        if p0['completed_games']<threshold:time.sleep(10);continue
        cb=(OUT/'firstweek_counts.csv').read_bytes();fb=(OUT/'negative_game_features.csv').read_bytes()
        p1=json.loads((OUT/'progress.json').read_text());cs=decode_csv(cb);fs=decode_csv(fb)
        ids={int(r['app_id']) for r in cs}
        if p0==p1 and len(ids)==len(cs)==len(fs)==p0['completed_games'] and ids=={int(r['app_id']) for r in fs}:
            return p0,cb,fb,ids
        time.sleep(1)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--threshold',type=int,default=7500);ap.add_argument('--output',type=Path,default=ROOT/'completion_work/checkpoints/reviews_7500_resume.zip');args=ap.parse_args()
    progress,counts,features,ids=stable_snapshot(args.threshold)
    created=dt.datetime.now(dt.timezone.utc).isoformat();sources=set();states={}
    for appid in sorted(ids):
        path=OUT/'game_state'/f'{appid}.json';body=path.read_bytes();state=json.loads(body);states[path]=body
        if int(state['counts']['app_id'])!=appid:raise ValueError('State identity mismatch')
        for ref in [state['counts'].get('response_receipt')]+[p.get('receipt_file') for p in state['pages']]:
            if ref:
                source=(ROOT/ref).resolve()
                if ROOT not in source.parents:raise ValueError('Outside-project reference')
                sources.add(source)
    # Only atomically committed JSON files are listed. A .tmp file is never read.
    sources.update((OUT/'raw').glob('*.json'))
    sources.update(OUT.glob('*.py'));sources.update(OUT.glob('*.md'))
    sources.update((OUT/'code_versions').glob('*.py'))
    for name in ['collection_plan.json','fixed_queue.csv','ea_correction_supplement_plan.json','ea_correction_supplement_queue.csv','ea_correction_source_snapshot.csv']:
        p=OUT/name
        if p.exists():sources.add(p)
    required=[ROOT/'fullscale_work/launch/history_firstweek_queue/full_anchored_firstweek_queue.csv',
              ROOT/'fullscale_work/new_history/outputs/nicokuo_conditional_candidates_official_utc_calendar_history_utc_assumption_inclusive_calendar.csv',
              ROOT/'fullscale_work/launch/history_firstweek_calendar_run/initial_200_calendar_review_counts.csv',
              ROOT/'fullscale_work/launch/negative_features_v1/negative_game_features.csv']
    sources.update(required)
    supplemental_inputs=[ROOT/'completion_work/legacy_recovered/income15.csv',ROOT/'completion_work/targets/provider_anchor_supplement/provider_supplement_windows.csv']
    for p in supplemental_inputs:
        if p.exists():sources.add(p)
    for p in sources:
        if not p.is_file():raise FileNotFoundError(p)
    args.output.parent.mkdir(parents=True,exist_ok=True);tmp=args.output.with_suffix('.zip.tmp');manifest=[]
    root_name='steam_reviews_partial_checkpoint/'
    def put(z,relative,body,origin):
        z.writestr(root_name+relative,body)
        manifest.append({'path':relative,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'origin':origin})
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
        for path in sorted(sources):put(z,str(path.relative_to(ROOT)),path.read_bytes(),'committed_source_file')
        for path,body in sorted(states.items()):put(z,str(path.relative_to(ROOT)),body,'completed_game_state_at_checkpoint')
        put(z,'completion_work/reviews/firstweek_counts.csv',counts,'consistent_partial_csv_snapshot')
        put(z,'completion_work/reviews/negative_game_features.csv',features,'consistent_partial_csv_snapshot')
        pb=(json.dumps(progress,ensure_ascii=False,indent=2)+'\n').encode()
        put(z,'completion_work/reviews/progress.json',pb,'consistent_partial_progress_snapshot')
        put(z,'completion_work/reviews/completion.json',pb,'explicit_partial_not_final')
        log=OUT/'collection.log'
        if log.exists():put(z,'completion_work/reviews/collection_log_at_checkpoint.txt',log.read_bytes(),'live_log_read_once')
        readme=f'''# 可续采的部分检查点\n\n创建于 {created}。已完成 {len(ids)} / {progress['queue_rows']} 款，尚余 {progress['queue_rows']-len(ids)} 款。这不是最终研究结果，也不是完整全量样本。采集没有因为保存此文件而中断。\n\n在本目录运行：\n\n```bash\npython completion_work/reviews/collect_full_reviews.py --execute --rate {progress['effective_max_requests_per_second']} --workers 16\n```\n\n已封存的窗口和原始 JSON 会复用；保存时尚在请求或写临时文件的内容未纳入。新原始缓存包括部分尚未形成完整游戏状态的已完成分页，断点继续时可复用。源队列、所需的旧 200 样本元数据、所有完成状态引用的旧凭据均已带入。继续请求会成为新的采集时间，原始 fetched_at_utc 各自保留。\n\nSHA256_MANIFEST.json 列出每个输入的字节数和 SHA-256。检查点为原 14,929 官方队列的部分结果，之后的 EA/实际收入/provider 情景仍按独立队列执行。\n'''
        put(z,'CHECKPOINT_README_ZH.md',readme.encode(),'generated_checkpoint_explanation')
        metadata={'created_at_utc':created,'partial':True,'final':False,'completed_games':len(ids),'queue_games':progress['queue_rows'],
                  'new_raw_receipts_captured':sum(p.parent==OUT/'raw' for p in sources),'file_count_before_manifest':len(manifest),'files':manifest}
        z.writestr(root_name+'SHA256_MANIFEST.json',json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(args.output)
    result={'path':str(args.output),'bytes':args.output.stat().st_size,'sha256':hashlib.sha256(args.output.read_bytes()).hexdigest(),
            'completed_games':len(ids),'queue_games':progress['queue_rows'],'partial':True,'created_at_utc':created,'files':len(manifest)+1}
    args.output.with_suffix('.manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result),flush=True)
if __name__=='__main__':main()
