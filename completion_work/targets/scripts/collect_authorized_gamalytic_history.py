"""Acquire raw game histories only with a user-supplied authorized API key.

Default: inspect the full existing mature candidate queue, make no requests.
Execution requires --execute and the named environment variable. A 401/403
ends the run; this program never fabricates keys or substitutes public-list
totals for history. Authentication headers are never serialized or printed.
No account creation, subscription purchase, or credential setup is performed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parents[1]
FIELDS = "steamId,name,itemType,itemCode,price,firstReleaseDate,releaseDate,EAReleaseDate,earlyAccessExitDate,history"
BASE_URL = "https://api.gamalytic.com/game/"


def atomic_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--queue", type=Path, default=ROOT / "fullscale_work/registry/mature_paid_acquisition_queue.csv")
    p.add_argument("--output", type=Path, default=HERE / "authorized_history_raw")
    p.add_argument("--key-env", default="GAMALYTIC_API_KEY")
    p.add_argument("--execute", action="store_true")
    p.add_argument("--minimum-request-gap", type=float, default=0.25)
    p.add_argument("--max-new-requests", type=int, default=None,
                   help="Optional execution budget only; the candidate universe remains complete.")
    a = p.parse_args()
    if a.minimum_request_gap < 0.125:
        p.error("Request gap must be at least 0.125 seconds; the documented ceiling is 600 requests/minute.")
    with a.queue.open(encoding="utf-8-sig", newline="") as f:
        queue = list(csv.DictReader(f))
    ids = sorted({int(r.get("appid") or r.get("app_id")) for r in queue})
    preferred_path = HERE / "official_utc_interval_candidates.csv"
    preferred = set()
    if preferred_path.exists():
        with preferred_path.open(encoding="utf-8-sig", newline="") as f:
            preferred = {int(r["app_id"]) for r in csv.DictReader(f)}
    ids.sort(key=lambda x: (x not in preferred, x))
    a.output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "status": "dry_run_no_requests" if not a.execute else "executing_authorized_requests",
        "candidate_games": len(ids), "candidate_upper_cap": None,
        "priority_known_interval_games": len(preferred.intersection(ids)),
        "queue_path": str(a.queue),
        "queue_sha256": hashlib.sha256(a.queue.read_bytes()).hexdigest(),
        "endpoint_template": BASE_URL + "{appid}",
        "fields": FIELDS,
        "authentication": "api-key header from user supplied environment variable; never logged",
        "daily_history_access_prerequisite": "A valid plan with rights covering the requested historical dates",
        "request_gap_seconds": a.minimum_request_gap,
        "max_new_requests_execution_budget": a.max_new_requests,
        "precision_note": "Raw response acquisition does not establish day-end semantics or real sales.",
    }
    atomic_json(a.output / "acquisition_plan.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
    if not a.execute:
        return
    token = os.environ.get(a.key_env)
    if not token:
        raise SystemExit("No authorized Gamalytic API credential was supplied. No requests were made.")
    new_requests = 0
    next_allowed = 0.0
    for aid in ids:
        path = a.output / f"{aid}.json"
        receipt_path = a.output / f"{aid}.receipt.json"
        if path.exists() and receipt_path.exists():
            prior = json.loads(receipt_path.read_text())
            if prior.get("http_status") == 200 and prior.get("sha256") == hashlib.sha256(path.read_bytes()).hexdigest():
                continue
        if a.max_new_requests is not None and new_requests >= a.max_new_requests:
            break
        query = urllib.parse.urlencode({"fields": FIELDS, "include_pre_release_history": "true"})
        url = BASE_URL + str(aid) + "?" + query
        for attempt in range(1, 4):
            if a.max_new_requests is not None and new_requests >= a.max_new_requests:
                raise SystemExit("This run's request budget was reached; the full queue remains available for resumption.")
            delay = next_allowed - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            next_allowed = time.monotonic() + a.minimum_request_gap
            fetched = dt.datetime.now(dt.timezone.utc).isoformat()
            req = urllib.request.Request(url, headers={"api-key": token, "User-Agent": "AcademicSteamWindowResearch/2.0"})
            new_requests += 1
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    body, status, headers = response.read(), response.status, dict(response.headers)
            except urllib.error.HTTPError as error:
                body, status, headers = error.read(), error.code, dict(error.headers)
            except (OSError, TimeoutError) as error:
                atomic_json(receipt_path, {"app_id": aid, "url": url, "fetched_at_utc": fetched,
                                          "http_status": None, "error_type": type(error).__name__,
                                          "attempt": attempt})
                if attempt < 3:
                    next_allowed = max(next_allowed, time.monotonic() + 10 * attempt)
                    continue
                break
            receipt = {"app_id": aid, "url": url, "fetched_at_utc": fetched,
                       "http_status": status, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                       "attempt": attempt, "headers": {k: v for k, v in headers.items() if k.lower() in ("date", "content-type", "retry-after")}}
            if token.encode() in body:
                receipt["validation_error"] = "credential_echo_detected_response_body_not_saved"
                atomic_json(receipt_path, receipt)
                raise SystemExit("The provider unexpectedly echoed a credential; response content was not saved and collection stopped.")
            if status == 200:
                data = json.loads(body)
                returned_id = data.get("steamId", data.get("id")) if isinstance(data, dict) else None
                if returned_id is not None and int(returned_id) != aid:
                    receipt["validation_error"] = "returned_appid_mismatch"
                    atomic_json(receipt_path, receipt)
                    raise SystemExit("Returned app ID mismatch; acquisition stopped for inspection.")
                receipt["history_field_present"] = isinstance(data, dict) and "history" in data
                path.write_bytes(body)
                atomic_json(receipt_path, receipt)
                if not receipt["history_field_present"]:
                    raise SystemExit("The authorized response did not include history; acquisition stopped for schema/access inspection.")
                break
            receipt["response_body"] = body.decode("utf-8", "replace")[:2000]
            atomic_json(receipt_path, receipt)
            if status in (401, 403):
                raise SystemExit("Authentication or plan access was rejected; collection stopped. No bypass attempted.")
            if status == 429:
                try:
                    delay = max(60.0, float(headers.get("Retry-After", "60")))
                except ValueError:
                    delay = 60.0
                next_allowed = max(next_allowed, time.monotonic() + delay)
                if attempt < 3:
                    continue
                raise SystemExit("Rate limit persisted after bounded retries; collection stopped.")
            if status >= 500 and attempt < 3:
                next_allowed = max(next_allowed, time.monotonic() + 10 * attempt)
                continue
            break
        if new_requests and new_requests % 100 == 0:
            print(json.dumps({"new_requests": new_requests, "last_app_id": aid}), flush=True)
    print(json.dumps({"new_requests_this_run": new_requests, "candidate_games": len(ids)}), flush=True)


if __name__ == "__main__":
    main()
