#!/usr/bin/env python3
"""Resume only requests interrupted by the documented environment reconnect.

The old execution's network tunnel ended during reconnect, leaving seven
summary requests and three negative-page requests without a Steam HTTP result.
The normal authorized route has since returned HTTP 200. Retry the same public
endpoint, query and rate; never change routes, credentials or access controls.
All successful cached pages and all failed-attempt evidence are retained.
"""
import concurrent.futures, json, shutil
from pathlib import Path
import collect_full_reviews as core

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent.parent
BACKUP = BASE / 'game_state_before_transport_retry'
LOGS = BASE / 'transport_retry'
START = '2026-12-09T03:44:00'
END = '2026-12-09T03:47:00'


def candidates():
    rows = []
    for path in (BASE / 'game_state').glob('*.json'):
        state = json.loads(path.read_text())
        failed = []
        blocked = False
        for page in state['pages']:
            status = page.get('http_status')
            if status in {401, 402, 403}:
                blocked = True
            if status is None and START <= (page.get('fetched_at_utc') or '') < END:
                failed.append(page)
        if failed and not blocked:
            rows.append({'app_id': int(state['counts']['app_id']), 'state_file': str(path.relative_to(BASE)),
                         'before_state_sha256': core.sha(path), 'failed_pages': failed})
    return rows


def repair(item, queue, throttle):
    appid = item['app_id']
    path = BASE / item['state_file']
    backup = BACKUP / path.name
    if not backup.exists():
        shutil.copyfile(path, backup)
    path.unlink()
    row = dict(queue[appid])
    for key in ['app_id', 'launch_ts', 'window_start', 'window_end']:
        row[key] = int(row[key])
    try:
        counts, features = core.collect_game(row, throttle)
    except Exception:
        if not path.exists():
            shutil.copyfile(backup, path)
        raise
    result = {
        'app_id': appid, 'retried_at_utc': core.now(), 'old_state_sha256': item['before_state_sha256'],
        'new_state_sha256': core.sha(path), 'count_query_success': counts['window_query_success'],
        'negative_retrieval_complete': features['negative_retrieval_complete'],
        'negative_stop_reason': features['pagination_stop_reason'],
        'same_endpoint_query_rate_and_authorized_network_route': True,
        'old_state_backup': str(backup.relative_to(ROOT)),
    }
    core.atomic_json(LOGS / f'{appid}.json', result)
    print(json.dumps(result), flush=True)
    return result


def main():
    assert json.loads((BASE / 'completion.json').read_text())['queue_finished']
    queue_path = BASE / ('final_queue.csv' if (BASE / 'final_queue.csv').exists() else 'fixed_queue.csv')
    queue = {int(row['app_id']): row for row in core.read_csv(queue_path)}
    items = candidates()
    if not (BASE / 'interrupted_transport_repair_plan.json').exists():
        core.atomic_json(BASE / 'interrupted_transport_repair_plan.json', {
            'prepared_at_utc': core.now(), 'known_environment_interruption_start': START,
            'known_environment_interruption_end': END, 'games': items,
            'same_public_endpoint_only': True, 'no_route_or_access_control_changes': True,
            'retrying_no_steam_http_response_after_confirmed_normal_route_recovery': True,
        })
    BACKUP.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    throttle = core.Throttle(4)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(repair, item, queue, throttle) for item in items]
        for future in concurrent.futures.as_completed(futures):
            future.result()
    results = [json.loads(path.read_text()) for path in sorted(LOGS.glob('*.json'))]
    summary = {
        'completed_at_utc': core.now(), 'games_retried_this_execution': len(items),
        'games_retried_total': len(results), 'count_success_after_retry': sum(r['count_query_success'] is True for r in results),
        'still_partial_negative_games': sum(r['negative_retrieval_complete'] is False for r in results),
        'results': results, **throttle.summary(),
    }
    core.atomic_json(BASE / 'interrupted_transport_repair_summary.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
