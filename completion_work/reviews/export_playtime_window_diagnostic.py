#!/usr/bin/env python3
"""Report, without excluding or changing, eligible playtimes above 7 days."""
import json
from pathlib import Path
import collect_full_reviews as core

OUT = Path(__file__).resolve().parent


def main():
    queue_path = OUT / ('final_queue.csv' if (OUT / 'final_queue.csv').exists() else 'fixed_queue.csv')
    queue = {int(row['app_id']): row for row in core.read_csv(queue_path)}
    rows = []
    states = total_eligible = 0
    for path in (OUT / 'game_state').glob('*.json'):
        state = json.loads(path.read_text())
        counts = state['counts']
        appid = int(counts['app_id'])
        if appid not in queue:
            continue
        states += 1
        eligible = [r for r in state['reviews'] if r['eligible_trilingual_unmodified_with_playtime']]
        high = [r for r in eligible if r['author_playtime_at_review_minutes'] > 10080]
        total_eligible += len(eligible)
        if not high:
            continue
        row = queue[appid]
        rows.append({
            'app_id': appid, 'name': row['name'],
            'canonical_launch_utc_date': row['canonical_launch_utc_date'],
            'canonical_launch_basis': row['canonical_launch_basis'],
            'window_start': counts['window_start'], 'window_end': counts['window_end'],
            'window_protocol_id': counts['window_protocol_id'],
            'eligible_playtime_records': len(eligible),
            'eligible_playtime_records_above_7_calendar_days': len(high),
            'max_eligible_playtime_at_review_minutes': max(r['author_playtime_at_review_minutes'] for r in eligible),
            'high_playtime_recommendationids': '|'.join(r['recommendationid'] for r in high),
            'diagnostic_only_no_clipping_or_automatic_exclusion': True,
        })
    rows.sort(key=lambda r: (-r['eligible_playtime_records_above_7_calendar_days'], r['app_id']))
    core.atomic_csv(OUT / 'playtime_exceeds_calendar_week_diagnostic_current.csv', rows)
    summary = {
        'computed_at_utc': core.now(), 'queue_games': len(queue), 'states_scanned': states,
        'full_queue_scanned': states == len(queue), 'eligible_playtime_records': total_eligible,
        'games_with_above_week_playtimes': len(rows),
        'eligible_above_week_playtimes': sum(r['eligible_playtime_records_above_7_calendar_days'] for r in rows),
        'diagnostic_only_no_clipping_or_automatic_exclusion': True,
        'may_indicate_earlier_access_or_accounting_not_proof_of_invalid_time': True,
    }
    core.atomic_json(OUT / 'playtime_exceeds_calendar_week_diagnostic_current.summary.json', summary)
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
