"""Local JSON prospect persistence. Rules live in features.prospects."""

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path

from features._prospects.csv_export import csv_bytes_for
from features._prospects.csv_import import build_manual_lead, parse_csv
from shared.infra import utc_now
from shared.prospect_schema import (
    IMPORT_FIELDS_KEY,
    active_leads,
    import_field_slug,
    merge_import_column_catalog,
    normalize_legacy_lead,
)

PART_LINE_LIMIT = 150


def json_line_count(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").count("\n")


def lead_chunks(leads, limit=PART_LINE_LIMIT):
    chunks = []
    current = []
    for lead in leads:
        if current and json_line_count(current + [lead]) > limit:
            chunks.append(current)
            current = [lead]
        else:
            current.append(lead)
    if current or not chunks:
        chunks.append(current)
    return chunks


def read_lead_parts(directory):
    """Load prospect shards only (part-*.json). Sidecars like caller_id_queue.json stay separate."""
    leads = []
    for path in sorted(Path(directory).glob("part-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            leads.extend(data)
        elif isinstance(data, dict):
            leads.append(data)
    return leads


def write_lead_parts(directory, leads, limit=PART_LINE_LIMIT):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    chunks = lead_chunks(leads, limit)
    written = set()
    for index, chunk in enumerate(chunks, start=1):
        name = f"part-{index:02d}.json"
        path = directory / name
        temp_path = path.with_suffix(".json.tmp")
        temp_path.write_text(json.dumps(chunk, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp_path.replace(path)
        written.add(name)
    for path in directory.glob("*.json"):
        if path.name not in written:
            path.unlink()

class LocalBackend:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.leads = []
        self.revision = 0
        self._import_columns = []
        self.load()

    def _import_columns_path(self):
        if self.path.is_dir() or not self.path.suffix:
            return self.path / "import-columns.json"
        return self.path.with_name("import-columns.json")

    def _load_import_columns(self):
        path = self._import_columns_path()
        try:
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self._import_columns = [
                        item for item in data if isinstance(item, dict) and item.get("key") and item.get("label")
                    ]
                    return
        except (OSError, json.JSONDecodeError):
            pass
        self._import_columns = []

    def _save_import_columns(self):
        path = self._import_columns_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(self._import_columns, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)

    def _derive_import_columns_from_leads(self):
        entries = {}
        for lead in self.leads:
            extra = lead.get(IMPORT_FIELDS_KEY) or {}
            if not isinstance(extra, dict):
                continue
            for slug in extra:
                if slug not in entries:
                    entries[slug] = slug.replace("_", " ").title()
        return [{"key": key, "label": entries[key]} for key in sorted(entries)]

    def import_columns(self):
        with self.lock:
            if not self._import_columns:
                derived = self._derive_import_columns_from_leads()
                if derived:
                    self._import_columns = derived
            return [dict(item) for item in self._import_columns]

    def merge_import_columns(self, entries):
        with self.lock:
            self._import_columns = merge_import_column_catalog(self._import_columns, entries)
            self._save_import_columns()
            return [dict(item) for item in self._import_columns]

    def _finalize_imported_lead(self, lead):
        extras = lead.pop("_import_extra_columns", None)
        if extras:
            self.merge_import_columns(extras)
        return lead

    def _stores_parts(self):
        return self.path.is_dir() or self.path.suffix == ""

    def load(self):
        with self.lock:
            try:
                if self.path.is_dir():
                    self.leads = [normalize_legacy_lead(lead) for lead in read_lead_parts(self.path)]
                elif self.path.is_file():
                    data = json.loads(self.path.read_text(encoding="utf-8"))
                    raw = data if isinstance(data, list) else []
                    self.leads = [normalize_legacy_lead(lead) for lead in raw]
            except (OSError, json.JSONDecodeError):
                self.leads = []
            self._load_import_columns()
            self.expire_due(save=False)

    def save(self):
        with self.lock:
            if self._stores_parts():
                write_lead_parts(self.path, self.leads)
            else:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
                temp_path.write_text(json.dumps(self.leads, ensure_ascii=False, indent=2), encoding="utf-8")
                temp_path.replace(self.path)
            self.revision += 1

    def expire_due(self, save=True):
        from shared.dial_policy import expire_callback_to_new

        now = utc_now()
        changed = False
        with self.lock:
            for lead in self.leads:
                if expire_callback_to_new(lead, now):
                    changed = True
            if changed and save:
                self.save()
        return changed

    def snapshot(self):
        self.expire_due()
        with self.lock:
            return [dict(lead) for lead in self.leads]

    def snapshot_for_activity(self):
        with self.lock:
            return [dict(lead) for lead in self.leads if lead.get("id")]

    def phones_for_import_dedupe(self):
        with self.lock:
            return tuple(str(item.get("phone") or "").strip() for item in self.leads if item.get("phone"))

    def timezone_groups(self, leads=None):
        counts = {}
        for lead in self.snapshot() if leads is None else leads:
            if lead["status"] != "new":
                continue
            tz = lead.get("timezone") or "Unknown"
            counts[tz] = counts.get(tz, 0) + 1
        return sorted(counts.items(), key=lambda item: (item[0] == "Unknown", -item[1], item[0]))

    def csv_bytes(self):
        return csv_bytes_for(self.snapshot())

    def add_lead(self, payload):
        with self.lock:
            self.expire_due(save=False)
            lead = build_manual_lead(payload, self.phones_for_import_dedupe())
            self._finalize_imported_lead(lead)
            if not lead.get("id"):
                lead["id"] = str(uuid.uuid4())
            self.leads.append(lead)
            self.save()
            return dict(lead)

    def add_csv(self, data):
        with self.lock:
            self.expire_due(save=False)
            leads, info = parse_csv(data, self.phones_for_import_dedupe())
            if info.get("extra_columns"):
                self.merge_import_columns(info["extra_columns"])
            for lead in leads:
                if not lead.get("id"):
                    lead["id"] = str(uuid.uuid4())
            self.leads.extend(leads)
            self.save()
            info["added"] = len(leads)
            info["total"] = len(active_leads(self.leads))
            info["import_columns"] = self.import_columns()
            return info



    def leads_locked(self):
        return self.leads

    def expire_locked(self, leads):
        self.expire_due(save=False)

    def save_locked(self, lead):
        for index, item in enumerate(self.leads):
            if item["id"] == lead["id"]:
                self.leads[index] = lead
        self.save()

    def bump_revision(self):
        self.revision += 1

    def fetch_page(self, offset, limit, *, status="all", state_code="", archive_mode="active"):
        from shared.vocabulary import canonical_status

        offset = max(0, int(offset))
        limit = max(1, min(200, int(limit)))
        rows = [dict(lead) for lead in self.leads if lead.get("id")]
        if archive_mode == "active":
            rows = active_leads(rows)
        elif archive_mode == "archived":
            rows = [lead for lead in rows if lead.get("archived_at")]
        else:
            pass
        if status and status != "all":
            rows = [lead for lead in rows if canonical_status(lead.get("status")) == status]
        if state_code:
            wanted = state_code.strip().upper()
            rows = [
                lead for lead in rows
                if str(lead.get("state") or "").strip().upper() == wanted
            ]
        total = len(rows)
        page = [dict(lead) for lead in rows[offset : offset + limit]]
        return {
            "rows": page,
            "total": total,
            "has_more": offset + len(page) < total,
        }

    def remove(self, lead_id):
        with self.lock:
            lead = next((item for item in self.leads if item["id"] == lead_id), None)
            if lead is None:
                raise KeyError("Prospect not found")
            lead["archived_at"] = utc_now().isoformat()
            self.save()