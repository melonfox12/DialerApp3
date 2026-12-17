"""Supabase prospect persistence (normalized columns)."""

import threading
from datetime import datetime

from features._prospects.csv_export import csv_bytes_for
from features._prospects.csv_import import build_manual_lead, parse_csv
from shared.infra import utc_now
from shared.prospect_schema import (
    IMPORT_FIELDS_KEY,
    active_leads,
    db_payload_from_lead,
    merge_import_column_catalog,
    row_from_db,
)

_ACTIVE_FILTER = "archived_at.is.null"


class SupabaseBackend:
    def __init__(self, client, user_id=None):
        self.client = client
        self.user_id = user_id
        self.lock = threading.RLock()
        self._cache = None
        self.revision = 0
        self._import_columns = []
        self._import_columns_from_labels = {}

    def _scope(self, params=None):
        scoped = dict(params or {})
        if self.user_id:
            scoped["user_id"] = f"eq.{self.user_id}"
        return scoped

    def _touch(self):
        self.revision += 1
        self._import_columns = []

    def _derive_import_columns(self, leads):
        labels = dict(self._import_columns_from_labels)
        for lead in leads:
            extra = lead.get(IMPORT_FIELDS_KEY) or {}
            if not isinstance(extra, dict):
                continue
            for slug in extra:
                labels.setdefault(slug, slug.replace("_", " ").title())
        return [{"key": key, "label": labels[key]} for key in sorted(labels)]

    def import_columns(self):
        with self.lock:
            if not self._import_columns:
                self._import_columns = self._derive_import_columns(self._all())
            return [dict(item) for item in self._import_columns]

    def merge_import_columns(self, entries):
        with self.lock:
            for entry in entries or []:
                if isinstance(entry, dict) and entry.get("key"):
                    self._import_columns_from_labels[str(entry["key"])] = str(entry.get("label") or entry["key"])
            self._import_columns = merge_import_column_catalog(self.import_columns(), entries or [])
            return [dict(item) for item in self._import_columns]

    def _finalize_imported_lead(self, lead):
        extras = lead.pop("_import_extra_columns", None)
        if extras:
            self.merge_import_columns(extras)
        return lead

    def bump_revision(self):
        self._touch()

    def _fetch(self):
        params = self._scope({
            "select": "*",
            "archived_at": "is.null",
            "order": "lead_tier.asc,lead_score.desc.nullslast,signal_date.desc.nullslast",
        })
        rows = self.client.select_all("prospects", params)
        leads = []
        for row in rows:
            if not isinstance(row, dict):
                raise OSError("Supabase contains an invalid prospect record.")
            leads.append(row_from_db(row))
        return leads

    def _all(self):
        if self._cache is None:
            self._cache = self._fetch()
        return self._cache

    def _write(self, lead):
        payload = db_payload_from_lead(lead, user_id=self.user_id)
        rows = self.client.request(
            "PATCH",
            "prospects",
            self._scope({"id": f"eq.{lead['id']}"}),
            payload,
            "return=representation",
        )
        if not rows:
            raise KeyError("Prospect not found")
        return row_from_db(rows[0])

    def _insert(self, lead):
        payload = db_payload_from_lead(lead, user_id=self.user_id, for_insert=True)
        rows = self.client.request(
            "POST",
            "prospects",
            None,
            payload,
            "return=representation",
        )
        if not rows:
            raise OSError("Supabase did not return the new prospect.")
        row = rows[0] if isinstance(rows, list) else rows
        created = row_from_db(row)
        lead.update(created)
        return created

    def _expire(self, leads):
        from shared.dial_policy import expire_callback_to_new

        now = utc_now()
        for lead in leads:
            if expire_callback_to_new(lead, now):
                self._write(lead)
                self._touch()

    def snapshot(self):
        with self.lock:
            leads = active_leads(self._all())
            self._expire(leads)
            return [dict(lead) for lead in leads]

    def snapshot_for_activity(self):
        with self.lock:
            params = self._scope({"select": "*"})
            rows = self.client.select_all("prospects", params)
            leads = []
            for row in rows:
                if isinstance(row, dict):
                    leads.append(row_from_db(row))
            return leads

    def phones_for_import_dedupe(self):
        with self.lock:
            params = self._scope({"select": "phone"})
            rows = self.client.select_all("prospects", params)
            phones = []
            for row in rows:
                if isinstance(row, dict):
                    phone = str(row.get("phone") or "").strip()
                    if phone:
                        phones.append(phone)
            return tuple(phones)

    def timezone_groups(self, leads=None):
        counts = {}
        for lead in self.snapshot() if leads is None else leads:
            if lead.get("status") != "new":
                continue
            timezone = lead.get("timezone") or "Unknown"
            counts[timezone] = counts.get(timezone, 0) + 1
        return sorted(counts.items(), key=lambda item: (item[0] == "Unknown", -item[1], item[0]))

    def csv_bytes(self):
        return csv_bytes_for(self.snapshot())

    def add_lead(self, payload):
        with self.lock:
            leads = self._all()
            self._expire(leads)
            lead = build_manual_lead(payload, self.phones_for_import_dedupe())
            self._finalize_imported_lead(lead)
            created = self._insert(lead)
            leads.append(created)
            self._touch()
            return dict(created)

    def add_csv(self, data):
        with self.lock:
            leads = self._all()
            self._expire(leads)
            additions, info = parse_csv(data, self.phones_for_import_dedupe())
            if info.get("extra_columns"):
                self.merge_import_columns(info["extra_columns"])
            for lead in additions:
                self._insert(lead)
            leads.extend(additions)
            info["added"] = len(additions)
            info["total"] = len(active_leads(leads))
            info["import_columns"] = self.import_columns()
            if additions:
                self._touch()
                info["import_columns"] = self.import_columns()
            return info

    def leads_locked(self):
        return self._all()

    def expire_locked(self, leads):
        self._expire(leads)

    def save_locked(self, lead):
        updated = self._write(lead)
        lead.update(updated)
        leads = self._all()
        for index, item in enumerate(leads):
            if item["id"] == lead["id"]:
                leads[index] = lead
        self._touch()

    def fetch_page(self, offset, limit, *, status="all", state_code="", archive_mode="active"):
        offset = max(0, int(offset))
        limit = max(1, min(200, int(limit)))
        params = self._scope({
            "select": "*",
            "order": "lead_tier.asc,lead_score.desc.nullslast,signal_date.desc.nullslast",
            "limit": str(limit),
            "offset": str(offset),
        })
        if archive_mode == "archived":
            params["archived_at"] = "not.is.null"
        elif archive_mode == "all":
            pass
        else:
            params["archived_at"] = "is.null"
        if status and status != "all":
            params["status"] = f"eq.{status}"
        if state_code:
            params["state"] = f"eq.{state_code.strip().upper()}"
        rows = self.client.request("GET", "prospects", params) or []
        leads = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            leads.append(row_from_db(row))
        has_more = len(leads) >= limit
        return {
            "rows": leads,
            "total": offset + len(leads),
            "has_more": has_more,
        }

    def remove(self, lead_id):
        with self.lock:
            archived_at = utc_now().isoformat()
            rows = self.client.request(
                "PATCH",
                "prospects",
                self._scope({"id": f"eq.{lead_id}", "select": "id"}),
                {"archived_at": archived_at},
                "return=representation",
            )
            if not rows:
                raise KeyError("Prospect not found")
            if self._cache is not None:
                for cached in self._cache:
                    if cached.get("id") == lead_id:
                        cached["archived_at"] = archived_at
                        break
            self._touch()