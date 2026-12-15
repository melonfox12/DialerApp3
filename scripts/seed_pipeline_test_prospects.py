#!/usr/bin/env python3
"""Import five pipeline test prospects (pipeline_status=new) via the real CSV import path."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.config import ENV_PATH, read_env

CSV_BODY = b"""Contact Name,Company,Phone,Source,Tier,Town,Buyer Type
Pipeline Test One,Riverfront GC,+12025559001,Lead Engine,A,Suffield,owner-builder
Pipeline Test Two,Summit Developers,+12025559002,Lead Engine,B,Enfield,PM
Pipeline Test Three,Harbor Construction,+12025559003,Lead Engine,C,Windsor,super
Pipeline Test Four,Oakline Builders,+12025559004,Lead Engine,D,Agawam,estimator
Pipeline Test Five,Metro Clean Site,+12025559005,Lead Engine,B,Suffield,PM
"""


def import_via_api(token: str) -> dict:
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/import",
        data=CSV_BODY,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode())
    return payload.get("import") or payload


def main() -> int:
    values = read_env(ENV_PATH)
    use_supabase = bool((values.get("SUPABASE_URL") or "").strip())

    if use_supabase:
        token = (values.get("E2E_ACCESS_TOKEN") or "").strip()
        if not token:
            print(
                "Supabase storage is configured. Start server.py, run mint_e2e_access_token.py, "
                "then re-run this script (or import the CSV from Prospects in the app).",
            )
            return 1
        try:
            info = import_via_api(token)
        except urllib.error.URLError as exc:
            print(f"Could not reach http://127.0.0.1:8000 — start server.py first. ({exc})")
            return 1
    else:
        from features._prospects.activity_events import LocalActivityEventsStore
        from features.prospects import ProspectStore
        from shared.config import CRM_PATH

        crm = ProspectStore(CRM_PATH, activity_events=LocalActivityEventsStore(CRM_PATH))
        info = crm.add_csv(CSV_BODY)

    added = info.get("added", 0)
    duplicates = info.get("duplicates", 0)
    counts = info.get("pipeline_status_counts") or {}
    print(f"Added {added} prospect(s); {duplicates} duplicate phone(s) skipped.")
    if counts:
        print("Pipeline columns:", ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
    if added:
        print("Open the Pipeline tab — cards should be in New with empty required fields highlighted.")
    elif duplicates == 5:
        print("All five phones already exist; refresh Pipeline to use existing Pipeline Test * cards.")
    return 0 if added or duplicates else 1


if __name__ == "__main__":
    raise SystemExit(main())