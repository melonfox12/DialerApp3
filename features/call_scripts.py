"""Named call script library (local JSON or Supabase bundle row)."""

import json
import threading
import uuid
from pathlib import Path

from shared.call_script_defaults import apply_default_body_if_empty
from shared.vocabulary import (
    CALL_SCRIPT_INDUSTRY_KEYS,
    CALL_SCRIPT_PROSPECT_TYPE_KEYS,
    CALL_SCRIPT_VARIATION_KEYS,
    DEFAULT_CALL_SCRIPT_INDUSTRY,
    DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
    DEFAULT_CALL_SCRIPT_VARIATION,
)

CREATE_SCRIPT_OPTION = "__create__"
MAX_SCRIPT_NAME_LEN = 120
MAX_BODY_LEN = 12000


def _normalize_industry(value):
    key = str(value or "").strip().lower()
    return key if key in CALL_SCRIPT_INDUSTRY_KEYS else DEFAULT_CALL_SCRIPT_INDUSTRY


def _normalize_prospect_type(value):
    key = str(value or "").strip().lower()
    return key if key in CALL_SCRIPT_PROSPECT_TYPE_KEYS else DEFAULT_CALL_SCRIPT_PROSPECT_TYPE


def _normalize_variation(value):
    if value is None or value == "":
        return DEFAULT_CALL_SCRIPT_VARIATION
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = DEFAULT_CALL_SCRIPT_VARIATION
    return number if number in CALL_SCRIPT_VARIATION_KEYS else DEFAULT_CALL_SCRIPT_VARIATION

# Supabase stores the whole library as one JSON blob on this synthetic key.
_LIB_INDUSTRY = "__library__"
_LIB_PROSPECT_TYPE = "__bundle__"
_LIB_VARIATION = 1


def _default_body():
    return apply_default_body_if_empty(
        "",
        DEFAULT_CALL_SCRIPT_INDUSTRY,
        DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
        DEFAULT_CALL_SCRIPT_VARIATION,
    )


def _new_script_id():
    return uuid.uuid4().hex[:12]


def _normalize_name(value, *, fallback="Script"):
    name = str(value or "").strip()
    if not name:
        return fallback
    return name[:MAX_SCRIPT_NAME_LEN]


def _script_list_item(script):
    return {"id": script["id"], "name": script["name"]}


def _find_script(scripts, script_id):
    for script in scripts:
        if script.get("id") == script_id:
            return script
    return None


def _default_library_state():
    script_id = _new_script_id()
    return {
        "active_script_id": script_id,
        "scripts": [{"id": script_id, "name": "Script 1", "body": _default_body()}],
    }


def _migrate_legacy_scripts(data):
    library = data.get("library")
    if isinstance(library, list) and library:
        active = str(data.get("active_script_id") or "").strip()
        if not active or not _find_script(library, active):
            data["active_script_id"] = library[0]["id"]
        return data
    scripts = []
    legacy = data.get("scripts")
    if isinstance(legacy, dict) and legacy:
        for index, (_key, body) in enumerate(sorted(legacy.items()), start=1):
            scripts.append(
                {
                    "id": _new_script_id(),
                    "name": f"Script {index}",
                    "body": str(body or ""),
                }
            )
    if not scripts:
        return _default_library_state()
    return {"active_script_id": scripts[0]["id"], "scripts": scripts}


def panel_payload(store, user_id, script_id=None):
    if not store:
        state = _default_library_state()
        active = _find_script(state["scripts"], state["active_script_id"])
        return {
            "scripts": [_script_list_item(item) for item in state["scripts"]],
            "script_id": active["id"],
            "name": active["name"],
            "body": active.get("body") or "",
        }
    state = store.load_library_state(user_id)
    active_id = script_id or state.get("active_script_id")
    active = _find_script(state["scripts"], active_id) or state["scripts"][0]
    return {
        "scripts": [_script_list_item(item) for item in state["scripts"]],
        "script_id": active["id"],
        "name": active["name"],
        "body": active.get("body") or "",
    }


class LocalCallScriptsStore:
    def __init__(self, crm_path):
        path = Path(crm_path)
        if path.is_dir() or not path.suffix:
            self.path = path / "call_scripts.json"
        else:
            self.path = path.with_name("call_scripts.json")
        self.lock = threading.RLock()
        self._cache = None

    def _load(self):
        if self._cache is not None:
            return self._cache
        try:
            if self.path.is_file():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    needs_save = not (isinstance(data.get("library"), list) and data.get("library"))
                    self._cache = _migrate_legacy_scripts(data)
                    if needs_save:
                        self._save_locked()
                    return self._cache
        except (OSError, json.JSONDecodeError):
            pass
        self._cache = _default_library_state()
        self._save_locked()
        return self._cache

    def _save_locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(self._cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(self.path)

    def load_library_state(self, user_id=None):
        with self.lock:
            return json.loads(json.dumps(self._load()))

    def _persist_state(self, state):
        with self.lock:
            self._cache = state
            self._save_locked()

    def load_prefs(self, user_id=None):
        state = self.load_library_state(user_id)
        active = _find_script(state["scripts"], state.get("active_script_id")) or state["scripts"][0]
        return {
            "active_script_id": active["id"],
            "script_name": active["name"],
        }

    def set_active_script(self, user_id, script_id):
        state = self.load_library_state(user_id)
        if not _find_script(state["scripts"], script_id):
            raise ValueError("Unknown script.")
        state["active_script_id"] = script_id
        self._persist_state(state)

    def save_script_body(self, user_id, script_id, body):
        text = str(body or "")
        if len(text) > MAX_BODY_LEN:
            raise ValueError("Call script must be 12,000 characters or fewer.")
        state = self.load_library_state(user_id)
        script = _find_script(state["scripts"], script_id)
        if not script:
            raise ValueError("Unknown script.")
        script["body"] = text
        state["active_script_id"] = script_id
        self._persist_state(state)

    def rename_script(self, user_id, script_id, name):
        state = self.load_library_state(user_id)
        script = _find_script(state["scripts"], script_id)
        if not script:
            raise ValueError("Unknown script.")
        script["name"] = _normalize_name(name, fallback=script["name"])
        self._persist_state(state)

    def create_script(self, user_id, name=None):
        state = self.load_library_state(user_id)
        index = len(state["scripts"]) + 1
        script = {
            "id": _new_script_id(),
            "name": _normalize_name(name, fallback=f"Script {index}"),
            "body": "",
        }
        state["scripts"].append(script)
        state["active_script_id"] = script["id"]
        self._persist_state(state)
        return script


class SupabaseCallScriptsStore:
    def __init__(self, client):
        self.client = client
        self.lock = threading.RLock()

    def _table_missing(self, exc, name):
        message = str(exc).lower()
        return name in message and ("404" in message or "does not exist" in message or "pgrst205" in message)

    def _missing_variation_column(self, exc):
        message = str(exc).lower()
        return "variation" in message and ("column" in message or "pgrst" in message)

    def _load_bundle_json(self, user_id):
        if not user_id:
            return None
        try:
            rows = self.client.request(
                "GET",
                "call_script_entries",
                {
                    "user_id": f"eq.{user_id}",
                    "industry": f"eq.{_LIB_INDUSTRY}",
                    "prospect_type": f"eq.{_LIB_PROSPECT_TYPE}",
                    "variation": f"eq.{_LIB_VARIATION}",
                    "select": "body",
                    "limit": "1",
                },
            ) or []
        except OSError as exc:
            if self._table_missing(exc, "call_script_entries"):
                return None
            if self._missing_variation_column(exc):
                rows = self.client.request(
                    "GET",
                    "call_script_entries",
                    {
                        "user_id": f"eq.{user_id}",
                        "industry": f"eq.{_LIB_INDUSTRY}",
                        "prospect_type": f"eq.{_LIB_PROSPECT_TYPE}",
                        "select": "body",
                        "limit": "1",
                    },
                ) or []
            else:
                raise
        if not rows:
            return None
        raw = str(rows[0].get("body") or "")
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if isinstance(data, dict):
            return _migrate_legacy_scripts(data)
        return None

    def _save_bundle_json(self, user_id, state):
        if not user_id:
            raise ValueError("Sign in to save call scripts.")
        payload = {
            "user_id": user_id,
            "industry": _LIB_INDUSTRY,
            "prospect_type": _LIB_PROSPECT_TYPE,
            "variation": _LIB_VARIATION,
            "body": json.dumps(state, ensure_ascii=False),
        }
        conflict = "user_id,industry,prospect_type,variation"
        try:
            self.client.request(
                "POST",
                "call_script_entries",
                {"on_conflict": conflict},
                payload,
                "resolution=merge-duplicates,return=minimal",
            )
        except OSError as exc:
            if self._table_missing(exc, "call_script_entries"):
                raise OSError(
                    "The call_script_entries table is missing in Supabase. "
                    "Run docs/supabase/migrations/202611241230_call_scripts.sql in the SQL editor."
                ) from exc
            if self._missing_variation_column(exc):
                legacy = {
                    "user_id": user_id,
                    "industry": _LIB_INDUSTRY,
                    "prospect_type": _LIB_PROSPECT_TYPE,
                    "body": payload["body"],
                }
                self.client.request(
                    "POST",
                    "call_script_entries",
                    {"on_conflict": "user_id,industry,prospect_type"},
                    legacy,
                    "resolution=merge-duplicates,return=minimal",
                )
                return
            raise

    def load_library_state(self, user_id):
        with self.lock:
            loaded = self._load_bundle_json(user_id)
            if loaded:
                return loaded
            return _default_library_state()

    def _persist_state(self, user_id, state):
        self._save_bundle_json(user_id, state)

    def load_prefs(self, user_id):
        state = self.load_library_state(user_id)
        active = _find_script(state["scripts"], state.get("active_script_id")) or state["scripts"][0]
        return {
            "active_script_id": active["id"],
            "script_name": active["name"],
        }

    def set_active_script(self, user_id, script_id):
        state = self.load_library_state(user_id)
        if not _find_script(state["scripts"], script_id):
            raise ValueError("Unknown script.")
        state["active_script_id"] = script_id
        self._persist_state(user_id, state)

    def save_script_body(self, user_id, script_id, body):
        text = str(body or "")
        if len(text) > MAX_BODY_LEN:
            raise ValueError("Call script must be 12,000 characters or fewer.")
        state = self.load_library_state(user_id)
        script = _find_script(state["scripts"], script_id)
        if not script:
            raise ValueError("Unknown script.")
        script["body"] = text
        state["active_script_id"] = script_id
        self._persist_state(user_id, state)

    def rename_script(self, user_id, script_id, name):
        state = self.load_library_state(user_id)
        script = _find_script(state["scripts"], script_id)
        if not script:
            raise ValueError("Unknown script.")
        script["name"] = _normalize_name(name, fallback=script["name"])
        self._persist_state(user_id, state)

    def create_script(self, user_id, name=None):
        state = self.load_library_state(user_id)
        index = len(state["scripts"]) + 1
        script = {
            "id": _new_script_id(),
            "name": _normalize_name(name, fallback=f"Script {index}"),
            "body": "",
        }
        state["scripts"].append(script)
        state["active_script_id"] = script["id"]
        self._persist_state(user_id, state)
        return script


def CallScriptsStore(*, client=None, crm_path=None):
    if client is not None:
        return SupabaseCallScriptsStore(client)
    return LocalCallScriptsStore(crm_path)


def get_call_script(request):
    dialer = request.account.dialer
    store = getattr(dialer, "call_scripts_store", None)
    user_id = getattr(dialer, "account_user_id", None)
    try:
        payload = panel_payload(store, user_id)
    except OSError:
        payload = panel_payload(None, user_id)
    request.send_json(200, payload)


def post_call_script(request, data):
    try:
        dialer = request.account.dialer
        store = getattr(dialer, "call_scripts_store", None)
        if not store:
            request.send_json(400, {"error": "Call scripts are not available in this session."})
            return
        user_id = getattr(dialer, "account_user_id", None)
        create = bool(data.get("create"))
        script_id = data.get("script_id")
        name = data.get("name") if "name" in data else None
        body = data.get("body") if "body" in data else None

        state = store.load_library_state(user_id)
        active_id = state.get("active_script_id")

        if create:
            store.create_script(user_id, name=name)
            state = store.load_library_state(user_id)
            active_id = state.get("active_script_id")
        elif script_id is not None:
            store.set_active_script(user_id, str(script_id))
            active_id = str(script_id)

        if name is not None and not create:
            store.rename_script(user_id, active_id, name)
        if body is not None:
            store.save_script_body(user_id, active_id, body)

        request.send_json(200, panel_payload(store, user_id, script_id=active_id))
    except ValueError as exc:
        request._trace_error = str(exc)
        request.send_json(400, {"error": str(exc)})
    except OSError as exc:
        request.report_storage_error(exc)


ROUTES = [
    ("GET", "/api/call-script", get_call_script, "GET reads"),
    ("POST", "/api/call-script", post_call_script, "POST"),
]