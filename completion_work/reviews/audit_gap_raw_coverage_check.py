#!/usr/bin/env python3
"""Independently recompute cached-negative coverage from original API receipts.

Does not import collection code or trust stored coverage/completion flags.
Only the new coverage optimization is in scope; older full-pagination results
are counted separately and remain covered by the full corpus recomputation.
"""
import argparse, collections, csv, hashlib, json
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent.parent
METHOD = 'cached_negative_ids_plus_segment_indices_then_targeted_all_sentiment'
FIELDS = ['review_text', 'timestamp_created', 'timestamp_updated', 'author_playtime_at_review_minutes',
          'voted_up', 'steam_purchase', 'language']


def integer(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def signature(ids):
    return hashlib.sha256(('\n'.join(sorted(ids)) + '\n').encode()).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


@lru_cache(maxsize=128)
def receipt(relative_path):
    obj = json.loads((ROOT / relative_path).read_text())
    data = (obj.get('response') or {}).get('response') or {}
    return obj, data


def canonical(raw):
    return {
        'recommendationid': str(raw['recommendationid']) if raw.get('recommendationid') is not None else None,
        'review_text': raw.get('review'), 'timestamp_created': integer(raw.get('timestamp_created')),
        'timestamp_updated': integer(raw.get('timestamp_updated')),
        'author_playtime_at_review_minutes': integer((raw.get('author') or {}).get('playtime_at_review')),
        'voted_up': raw.get('voted_up'), 'steam_purchase': raw.get('steam_purchase'), 'language': raw.get('language'),
    }


def payload_tuple(row):
    return tuple(row.get(key) for key in FIELDS)


def validate_directory(name):
    out = BASE if name == 'primary' else BASE / name
    errors, proof_rows = [], []
    stats = collections.Counter()
    for state_path in sorted((out / 'game_state').glob('*.json')):
        state = json.loads(state_path.read_text())
        verification = state.get('all_sentiment_gap_verification')
        if not verification:
            continue
        if verification.get('verification_method') != METHOD:
            stats['older_full_pagination_games_separate_scope'] += 1
            continue
        stats['optimized_game_windows_audited'] += 1
        appid = int(state['counts']['app_id'])
        start, end = state['counts']['window_start'], state['counts']['window_end']
        initial_errors = len(errors)

        def check(ok, label, partition=None):
            if not ok:
                errors.append({'app_id': appid, 'window': state_path.stem, 'partition': partition, 'check': label})

        backup_path = ROOT / verification['baseline_state_backup']
        check(file_sha(backup_path) == verification['baseline_state_sha256'], 'baseline backup hash')
        baseline_state = json.loads(backup_path.read_text())
        baseline, baseline_conflicted = {}, set()
        raw_seen = {}
        source_paths = {r['receipt_file'] for r in baseline_state['reviews']}
        complete_all_method=baseline_state['summary'].get('negative_collection_method')=='complete_all_sentiment_page'
        source_paths.update(p['receipt_file'] for p in baseline_state['pages'] if p.get('receipt_file') and (p.get('page_kind')=='negative' or (complete_all_method and p.get('page_kind')=='all')))
        for source_path in source_paths:
            _, data = receipt(source_path)
            for raw in data.get('reviews') or []:
                row = canonical(raw)
                rid = row['recommendationid']
                if rid is None:
                    continue
                if rid in raw_seen and payload_tuple(raw_seen[rid]) != payload_tuple(row):
                    baseline_conflicted.add(rid)
                raw_seen[rid] = row
        for flat in baseline_state['reviews']:
            rid = flat['recommendationid']
            obj, data = receipt(flat['receipt_file'])
            candidates = [canonical(raw) for raw in data.get('reviews') or [] if str(raw.get('recommendationid')) == rid]
            matching = [r for r in candidates if payload_tuple(r) == payload_tuple(flat)]
            check(bool(matching), 'cached negative payload agrees with original response')
            check(obj['query']['appid'] == appid, 'cached negative raw app identity')
            check(obj.get('http_status')==200,'cached negative raw response succeeded')
            if not matching:
                continue
            row = matching[0]
            row['conflicted'] = bool(flat['duplicate_payload_conflict'] or rid in baseline_conflicted)
            baseline[rid] = row
        original_obj, original_data = receipt(state['counts']['response_receipt'])
        original_summary = original_data.get('query_summary') or {}
        original_triplet = [integer(original_summary.get(k)) for k in ['total_reviews', 'total_positive', 'total_negative']]
        check(original_triplet == [state['counts'][k] for k in ['window_total_reviews', 'window_total_positive', 'window_total_negative']], 'whole index recomputed from original homepage')
        check(original_obj['query']['date_range_start'] == start and original_obj['query']['date_range_end'] == end, 'whole original response window')
        parts = verification['partitions']
        check(parts[0]['date_range_start'] == start and parts[-1]['date_range_end'] == end, 'partition union endpoints')
        check(all(parts[i]['date_range_end'] + 1 == parts[i + 1]['date_range_start'] for i in range(len(parts) - 1)), 'integer second disjoint exhaustive partition union')
        reconstructed, combined_observed, cross_duplicates = [], {}, set()
        all_cross_snapshot_conflicts = set()
        for part in parts:
            idx, left, right = part['partition_index'], part['date_range_start'], part['date_range_end']
            before_part_errors = len(errors)
            pages = [p for p in state['pages'] if p.get('page_kind') == 'all_gap_verification' and p.get('verification_partition_index') == idx]
            check(len(pages) == part['page_count'], 'partition page count from receipts', idx)
            obj, data = receipt(part['first_summary_receipt'])
            query = obj['query']
            check(query['appid'] == appid and query['date_range_start'] == left and query['date_range_end'] == right, 'first raw partition query endpoints', idx)
            check(query['review_type'] == 0 and query['purchase_type'] == 0 and query['filter'] == 1 and query['num_per_page'] == 100 and query['languages'] == ['all'] and query['filter_offtopic_activity'] is True, 'raw partition query filter identity', idx)
            summary = data.get('query_summary') or {}
            triple = [integer(summary.get(k)) for k in ['total_reviews', 'total_positive', 'total_negative']]
            valid_first = all(n is not None for n in triple) and triple[0] == integer(data.get('total_matching')) and triple[1] + triple[2] == triple[0]
            first = dict(zip(['total', 'positive', 'negative'], triple)); first['valid'] = valid_first
            check(first == part['first_summary'], 'partition counts independently parsed', idx)
            observed, observed_conflicts, known_indices = {}, set(), []
            missing_ids = duplicate_ids = 0
            payload_valid = True; page_integrity=True
            for page in pages:
                raw_receipt, page_data = receipt(page['receipt_file'])
                page_query=raw_receipt['query']
                check(raw_receipt['query']['date_range_start'] == left and raw_receipt['query']['date_range_end'] == right, 'every raw cursor page has same partition endpoints', idx)
                check(page_query['appid']==appid and page_query['review_type']==0 and page_query['purchase_type']==0 and page_query['filter']==1 and page_query['num_per_page']==100 and page_query['languages']==['all'] and page_query['filter_offtopic_activity'] is True,'every raw cursor page has correct app and filter identity',idx)
                index = integer(page_data.get('total_matching'))
                if index is not None:
                    known_indices.append(index)
                raw_reviews=page_data.get('reviews'); qs=page_data.get('query_summary') or {}
                explicit_empty=index==0 and raw_reviews is None and all(integer(qs.get(k))==0 for k in ['total_reviews','total_positive','total_negative'])
                page_integrity=page_integrity and raw_receipt.get('http_status')==200 and (isinstance(raw_reviews,list) or explicit_empty)
                for raw in page_data.get('reviews') or []:
                    row = canonical(raw); rid = row['recommendationid']
                    if not rid:
                        missing_ids += 1
                        continue
                    created = row['timestamp_created']
                    payload_valid = payload_valid and created is not None and left <= created <= right and row['steam_purchase'] is True and isinstance(row['voted_up'], bool)
                    if rid in observed:
                        duplicate_ids += 1
                        if payload_tuple(observed[rid]) != payload_tuple(row):
                            observed_conflicts.add(rid)
                    else:
                        observed[rid] = row
            index = known_indices[0] if known_indices and len(set(known_indices)) == 1 else None
            index_integrity=len(known_indices)==len(pages) and index is not None and index==first['total']
            cached = {rid: row for rid, row in baseline.items() if row['timestamp_created'] is not None and left <= row['timestamp_created'] <= right}
            valid_cached = {rid: row for rid, row in cached.items() if row['voted_up'] is False and row['steam_purchase'] is True and not row['conflicted']}
            valid_observed = {rid: row for rid, row in observed.items() if row['timestamp_created'] is not None and left <= row['timestamp_created'] <= right and row['voted_up'] is False and row['steam_purchase'] is True and rid not in observed_conflicts}
            conflicts = {rid for rid, row in observed.items() if rid in baseline and payload_tuple(row) != payload_tuple(baseline[rid])}
            all_cross_snapshot_conflicts |= conflicts
            union = set(valid_cached) | set(valid_observed)
            coverage = bool(valid_first and len(union) == first['negative'] and len(cached) == len(valid_cached) and not conflicts and payload_valid and not missing_ids and not observed_conflicts and index_integrity and page_integrity)
            expected_values = {
                'baseline_records_in_interval': len(cached), 'baseline_valid_negative_count': len(valid_cached),
                'baseline_valid_negative_ids_sha256': signature(valid_cached), 'observed_valid_negative_count': len(valid_observed),
                'observed_valid_negative_ids_sha256': signature(valid_observed), 'negative_union_count': len(union),
                'negative_union_ids_sha256': signature(union), 'baseline_payload_conflict_ids': sorted(conflicts),
                'negative_coverage_verified': coverage, 'unique_returned': len(observed), 'index': index,
                'missing_ids': missing_ids, 'duplicate_ids_seen': duplicate_ids, 'duplicate_conflict': bool(observed_conflicts),
                'payload_valid': payload_valid,
                'all_fetched_pages_transport_and_structure_valid':bool(page_integrity),
                'all_page_indices_explicit_stable_match_first_total':bool(index_integrity),
            }
            for key, value in expected_values.items():
                check(part.get(key) == value, 'raw coverage proof: ' + key, idx)
            all_complete = index is not None and index == len(observed) and not observed_conflicts and not missing_ids and payload_valid and valid_first and index_integrity and page_integrity
            check(part['complete'] == all_complete, 'all-sentiment completeness independently distinguished', idx)
            if part['full_positive_pagination_skipped']:
                check(coverage and len(pages) >= 1 and part['stop_reason'] == 'negative_coverage_verified_positive_pagination_not_required', 'positive pages skipped only after valid negative coverage proof', idx)
                stats['partitions_skipping_unneeded_positive_pages'] += 1
            for rid, row in observed.items():
                if rid in combined_observed:
                    cross_duplicates.add(rid)
                else:
                    combined_observed[rid] = row
            reconstructed.append({'first': first, 'coverage': coverage, 'all_complete': all_complete, 'skipped': part['full_positive_pagination_skipped']})
            stats['partitions_audited'] += 1
            stats['raw_page_receipts_checked'] += len(pages)
            proof_rows.append({'frame': name, 'app_id': appid, 'window_id': state['counts'].get('window_id'), 'partition_index': idx,
                               'start': left, 'end': right, 'raw_negative_index': first['negative'], 'raw_cached_valid_negatives': len(valid_cached),
                               'raw_negative_union_count': len(union), 'negative_coverage_verified_by_raw_recompute': coverage,
                               'positive_pages_skipped': part['full_positive_pagination_skipped'], 'pass': len(errors) == before_part_errors})
        sums = [sum(p['first'][key] for p in reconstructed) for key in ['total', 'positive', 'negative']] if all(p['first']['valid'] for p in reconstructed) else [None, None, None]
        match = all(a is not None and a == b for a, b in zip(sums, original_triplet))
        check(verification['all_three_partition_indices_match_original_whole'] == match, 'all three original index sums independently recomputed')
        if not match:
            check(not any(p['skipped'] for p in reconstructed), 'inconsistent index sums force full-pagination fallback')
        coverage_complete = match and all(p['coverage'] for p in reconstructed) and not cross_duplicates
        check(verification['negative_coverage_complete_after_partition_checks'] == coverage_complete, 'full negative coverage from raw segment proofs')
        check(sorted(verification['cross_partition_duplicate_ids']) == sorted(cross_duplicates), 'cross partition duplicate audit')
        check(sorted(verification['baseline_payload_conflict_ids']) == sorted(all_cross_snapshot_conflicts), 'cross snapshot payload conflict audit')
        if any(p['skipped'] for p in reconstructed):
            check(verification['all_sentiment_complete'] is False, 'negative coverage never labelled complete positive corpus')
        if state['summary']['negative_retrieval_complete'] is True:
            check(coverage_complete, 'new complete negative claim requires full raw coverage proof')
        if len(errors) == initial_errors:
            stats['optimized_game_windows_passed'] += 1
        receipt.cache_clear()
    result = {'audit_scope': 'cached-negative coverage optimization independently recomputed from original API bodies and summary indices',
              'frame': name, 'pass': not errors, 'statistics': dict(stats), 'error_count': len(errors), 'errors': errors[:100],
              'does_not_claim_full_positive_review_corpus': True}
    (out / 'gap_raw_coverage_qa.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    path = out / 'gap_raw_coverage_qa_by_partition.csv'
    if proof_rows:
        with path.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(proof_rows[0])); writer.writeheader(); writer.writerows(proof_rows)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--directories', nargs='+', default=['primary']); args = parser.parse_args()
    results = [validate_directory(name) for name in args.directories]
    if any(not result['pass'] for result in results):
        raise SystemExit(1)
