"""Re-apply one GoDial import CSV onto existing leads by phone (one-off repair).

Usage:
  python scripts/repair_godial_leads_from_csv.py <path-to.csv> +18609943015 +14135433150
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from features.accounts import AppRuntime
from features._prospects.csv_import import _blank_lead, parse_csv
from shared.prospect_schema import IMPORT_FIELDS_KEY

_PRESERVE = frozenset(
    {
        "id",
        "transcript",
        "call_log",
        "archived_at",
        "booked_at",
        "scheduled_until",
        "pipeline_history",
        "status_history",
        "tags",
    }
)


def _apply_parsed(lead: dict, parsed: dict) -> None:
    template = _blank_lead()
    for key in template:
        if key in _PRESERVE:
            continue
        if key in parsed:
            lead[key] = parsed[key]
    lead[IMPORT_FIELDS_KEY] = dict(parsed.get(IMPORT_FIELDS_KEY) or {})


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__.strip())
        return 2
    csv_path = Path(argv[1])
    phones = set(argv[2:])
    data = csv_path.read_bytes()
    parsed_leads, _info = parse_csv(data)
    by_phone = {row["phone"]: row for row in parsed_leads}
    missing = sorted(phones - set(by_phone))
    if missing:
        print("CSV has no row for:", ", ".join(missing))
        return 1

    runtime = AppRuntime().configure()
    if not runtime.local:
        print("Local CRM storage is required for this repair script.")
        return 1
    crm = runtime.local.crm
    fixed: list[str] = []
    with crm.lock:
        store = crm.backend.leads_locked()
        for lead in store:
            phone = lead.get("phone")
            if phone not in phones:
                continue
            before_source = lead.get("source"), lead.get("source_file")
            _apply_parsed(lead, by_phone[phone])
            crm.backend.save_locked(lead)
            fixed.append(f"{lead.get('company')} ({phone})")
            print(
                "updated",
                lead.get("company"),
                "| source",
                before_source,
                "->",
                (lead.get("source"), lead.get("source_file")),
            )
        crm.backend.bump_revision()
    if len(fixed) != len(phones):
        print("Warning: only updated", len(fixed), "of", len(phones), "phones")
        return 1
    print("Done:", "; ".join(fixed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))