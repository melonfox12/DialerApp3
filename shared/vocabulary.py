"""Single definitions for statuses, dispositions, metrics, stages, timezones, and setting keys."""

import json
from datetime import date

from shared.prospect_schema import LEAD_TIERS
from shared.prospect_tags import BUYER_TYPE_OPTIONS, PROSPECT_TAG_TYPES, SAMPLE_TOWNS
from shared.pipeline_lifecycle import (
    DEFAULT_PIPELINE_STATUS,
    PIPELINE_STATUSES,
    QUOTE_LOST_REASONS,
    SITE_WALK_BOOKED_DISPOSITION,
    pipeline_steps_for_board,
)

STATUSES = (
    {"key": "new", "label": "New", "color": "--muted", "className": "neutral"},
    {"key": "agent_use", "label": "Agent use", "color": "--muted", "className": "neutral"},
    {"key": "dialed", "label": "Callback (timer)", "color": "--callback", "className": "callback"},
    {"key": "moved_up", "label": "Moved up (qualified)", "color": "--blue", "className": "info"},
    {"key": "disqualified", "label": "Disqualified", "color": "--red", "className": "negative"},
)
STATUS_KEYS = tuple(item["key"] for item in STATUSES)
# Default CRM table page size (GET /api/leads).
CRM_TABLE_PAGE_SIZE = 50
# CRM table, imports, and dialer (subset for in-call buttons: STATUS_CALL_OUTCOME).
CRM_STATUS_KEYS = STATUS_KEYS
CRM_STATUS_LABELS = {item["key"]: item["label"] for item in STATUSES}
# Statuses that no longer exist. A stored record that still carries one is read as the status that replaced it.
LEGACY_STATUSES = {
    "interested": "disqualified",
    "not_interested": "disqualified",
    "do_not_call": "disqualified",
    "call": "dialed",
    "send_info": "moved_up",
    "contact_engaged": "moved_up",
    "qualified": "moved_up",
    "booked": "moved_up",
    "proposal_sent": "moved_up",
    "closed": "disqualified",
    "no_answer_disqualified": "disqualified",
}

# Never auto-dialed from the pool.
NEVER_DIAL_STATUSES = ("moved_up", "disqualified")
AGENT_USE_STATUS = "agent_use"
AGENT_RESERVED_NAME_FIELD = "agent_reserved_name"
AGENT_RESERVED_ID_FIELD = "agent_reserved_id"
AGENT_POOL_SIZE = 50
AI_AGENT_POOLS_JSON_KEY = "AI_AGENT_POOLS_JSON"
AI_AGENT_PLAYBOOKS_JSON_KEY = "AI_AGENT_PLAYBOOKS_JSON"

PLAYBOOK_TARGET_ROLES = ("receptionist", "decision_maker", "either")

VOICE_PROFILE_HUMAN_BROWSER = "human_browser"
VOICE_PROFILE_AI_CARTESIA = "cartesia_line"
VOICE_PROFILES = (VOICE_PROFILE_HUMAN_BROWSER, VOICE_PROFILE_AI_CARTESIA)

TRANSCRIPT_SOURCE_TWILIO = "twilio"
TRANSCRIPT_SOURCE_CARTESIA = "cartesia"
CARTESIA_TTS_MODEL = "sonic-3.6"
CARTESIA_SANDBOX_SAMPLE_RATE = 24000
# Shown in CRM call-status menus (dial workflow only).
USER_SELECTABLE_CRM_STATUS_KEYS = ("new", "dialed", "moved_up", "disqualified")
# Auto-dial pool modes on the Dialer (timezone filter stacks on top).
CALLBACK_DIAL_POOL_STATUS = "callbacks"
DIAL_POOL_STATUSES = ("new",)
DEFAULT_DIAL_POOL_STATUS = "new"
DEFAULT_BUSINESS_TYPE = "pest control"
DIAL_BUSINESS_TYPE_OPTIONS = (
    {"key": "pest control", "label": "Pest control"},
    {"key": "hvac", "label": "HVAC"},
)
DIAL_BUSINESS_TYPE_KEYS = tuple(item["key"] for item in DIAL_BUSINESS_TYPE_OPTIONS)


def resolve_dial_business_type(value):
    """Map API or UI text to a dial-pool industry filter. Empty string means no filter."""
    text = str(value or "").strip()
    folded = text.casefold()
    if not folded or folded in ("all", "any"):
        return ""
    return text


def dial_business_type_label(key):
    folded = str(key or "").strip().casefold()
    for item in DIAL_BUSINESS_TYPE_OPTIONS:
        if item["key"].casefold() == folded:
            return item["label"]
    return str(key or "").strip()
DIAL_POOL_STATUS_LABELS = {"new": "New", CALLBACK_DIAL_POOL_STATUS: "Callbacks"}
# Stored on the prospect when a call disposition is chosen (dialer + CRM sync).
LAST_CALL_DISPOSITION_FIELD = "last_call_disposition"
CALLBACK_QUEUED_AT_FIELD = "callback_queued_at"
# Five or more dials with no live contact → closed (dial-cap rule).
NO_ANSWER_DISQUALIFY_MIN_DIALS = 5
# Back-compat name for imports/tests that referenced the old cap constant.
MAX_DIAL_ATTEMPTS_BEFORE_DISQUALIFY = NO_ANSWER_DISQUALIFY_MIN_DIALS

LEGACY_CONNECTED_ANSWERS = ("human", "unknown")
NOT_CONNECTED_CALL_ANSWERS = (
    "no_answer",
    "voicemail",
    "skipped",
    "race_lost",
    "cancelled",
    "dead_line",
)
# Connect, pool, and cap rules: shared.dial_policy (imports these constants).
# No-answer / machine / busy redial cooldown and lead card due (hours).
NO_ANSWER_COOLDOWN_HOURS = 4
NO_PICKUP_CALLBACK_HOURS = NO_ANSWER_COOLDOWN_HOURS
LEGACY_NO_PICKUP_CALLBACK_HOURS = 48
CALLBACK_TIMER_MIGRATION_SHIFT_HOURS = LEGACY_NO_PICKUP_CALLBACK_HOURS - NO_PICKUP_CALLBACK_HOURS
# Legacy name kept for imports; automatic no-pickup callbacks use NO_PICKUP_CALLBACK_HOURS.
DROPPED_CALLBACK_MINUTES = NO_PICKUP_CALLBACK_HOURS * 60
CALLBACK_TIMER_MIGRATION_FIELD = "callback_timer_48h_to_2h"
# CRM extra field: JSON array of {kind, at} marketing touch events (pipeline card timeline).
MARKETING_TOUCHES_FIELD = "Marketing touches"
# One-time backfill: Nov 5 dials + New + created that day → static Callback.
NOV5_2026_STATIC_CALLBACK_DATE = "2026-11-05"
NOV5_2026_STATIC_CALLBACK_MIGRATION_FLAG = "nov5_2026_static_callback_v2"
NOV5_2026_STATIC_CALLBACK_SETTING = "NOV5_2026_STATIC_CALLBACK_DONE"

DISPOSITION_TO_STATUS = {
    "callback": "dialed",
    "follow_up": "dialed",
    "no_answer": "dialed",
    "busy": "dialed",
    "voicemail": "dialed",
    "call_later": "dialed",
    "moved_up": "moved_up",
    "send_info": "moved_up",
    "qualified": "moved_up",
    SITE_WALK_BOOKED_DISPOSITION: "moved_up",
    "booked": "moved_up",
    "quote_sent": "moved_up",
    "disqualified": "disqualified",
    "wrong_number": "disqualified",
    "not_interested": "disqualified",
    "do_not_call": "disqualified",
}

# Metric buckets (legacy keys in metrics store).
OUTCOME_METRIC = {
    "new": "dials",
    "dialed": "call_later",
    "moved_up": "interested",
    "disqualified": "disqualified",
    "contact_engaged": "interested",
    "qualified": "interested",
    "booked": "booked",
    "proposal_sent": "interested",
    "closed": "disqualified",
}
# In-call CRM buttons map stored status → call-log outcome tag.
STATUS_CALL_OUTCOME = {
    "dialed": "callback",
    "moved_up": "moved_up",
    "disqualified": "disqualified",
}
DEFAULT_OUTCOME_METRIC = "disqualified"

METRIC_KEYS = (
    "booked",
    "call_later",
    "connected",
    "disqualified",
    "interested",
    "dials",
    "failed",
    "talk_seconds",
    "voicemail",
)

# Performance page. A conversation is a connected call at least this long.
CONVERSATION_MIN_SECONDS = 30
# Daily Activity Log: callback_scheduled events are authoritative from this Eastern date.
STATS_RELIABLE_FROM_DATE = date(2026, 12, 9)
# Tags the agent puts on a connected call. "booked" also marks the prospect booked.
CALL_OUTCOMES = (
    {"key": "not_interested", "label": "Disqualified"},
    {"key": "gatekeeper", "label": "Gatekeeper"},
    {"key": "send_info", "label": "Send info"},
    {"key": "callback", "label": "Callback"},
    {"key": "booked", "label": "Booked"},
)
CALL_OUTCOME_KEYS = tuple(item["key"] for item in CALL_OUTCOMES)
PERFORMANCE_RANGES = ("day", "week", "month")
DEFAULT_PERFORMANCE_RANGE = "week"
DEFAULT_DAILY_CONVERSATION_GOAL = 30
DEFAULT_DAILY_TALK_GOAL_MINUTES = 60
# Connect-rate heatmap: hidden below the unlock count, and a cell is muted below the bucket minimum.
HEATMAP_UNLOCK_DIALS = 100
HEATMAP_MIN_BUCKET_DIALS = 10
DAILY_GOAL_MAX_MINUTES = 720
# Beyond this many days the all-time trend groups by week.
TREND_DAILY_LIMIT_DAYS = 84

STAGES = ("idle", "dialing", "ringing", "connected", "wrapup", "paused")
CALL_STATES = ("creating", "calling agent", "ringing", "live", "cancelled", "ended", "skipped")

# CRM pipeline kanban — nine lifecycle columns (keys == pipeline_status).
PIPELINE_NEW_STEP = "new"
PIPELINE_NO_ANSWER_STEP = "new"
PIPELINE_FOLLOW_UP_STEP = "new"
PIPELINE_BOOKED_STEP = "walk_booked"
PIPELINE_DIALED_STEP = PIPELINE_NEW_STEP
PIPELINE_SEND_INFO_STEP = PIPELINE_FOLLOW_UP_STEP
PIPELINE_CRM_STATUS_KEYS = ()
PIPELINE_STEPS = tuple(pipeline_steps_for_board())
PIPELINE_STEP_KEYS = tuple(item["key"] for item in PIPELINE_STEPS)
PIPELINE_FIRST_STEP = PIPELINE_STEP_KEYS[0] if PIPELINE_STEP_KEYS else DEFAULT_PIPELINE_STATUS
PIPELINE_WAIT_BY_KEY = {item["key"]: item["wait_hours"] for item in PIPELINE_STEPS}


def pipeline_wait_hours(step_key):
    return PIPELINE_WAIT_BY_KEY.get(str(step_key or "").strip(), PIPELINE_WAIT_BY_KEY[PIPELINE_FIRST_STEP])


def pipeline_step_to_status(step_key):
    """CRM dial-pool status is independent of pipeline_status; drag only updates pipeline_status."""
    k = str(step_key or "").strip()
    from shared.pipeline_lifecycle import map_legacy_pipeline_value

    k = map_legacy_pipeline_value(k)
    if k == "lead":
        return "new"
    if k in ("site_walk_booked", "estimating", "quote_sent", "contract_deposit", "schedule_mobilize"):
        return "contact_engaged"
    if k in ("clean", "inspect", "invoice_paid", "follow_up"):
        return "contact_engaged"
    return "new"

TIMEZONE_NAMES = {
    "Eastern": "America/New_York",
    "Central": "America/Chicago",
    "Mountain": "America/Denver",
    "Pacific": "America/Los_Angeles",
    "Alaska": "America/Anchorage",
    "Hawaii": "Pacific/Honolulu",
}
TIMEZONE_ALIASES = {
    "eastern": "Eastern", "est": "Eastern", "edt": "Eastern", "et": "Eastern",
    "america/new_york": "Eastern", "america/detroit": "Eastern", "america/indianapolis": "Eastern",
    "central": "Central", "cst": "Central", "cdt": "Central", "ct": "Central",
    "america/chicago": "Central",
    "mountain": "Mountain", "mst": "Mountain", "mdt": "Mountain", "mt": "Mountain",
    "america/denver": "Mountain", "america/phoenix": "Mountain",
    "pacific": "Pacific", "pst": "Pacific", "pdt": "Pacific", "pt": "Pacific",
    "america/los_angeles": "Pacific",
    "alaska": "Alaska", "akst": "Alaska", "akdt": "Alaska", "america/anchorage": "Alaska",
    "hawaii": "Hawaii", "hst": "Hawaii", "pacific/honolulu": "Hawaii",
}
UTC_OFFSET_ZONES = {-5: "Eastern", -6: "Central", -7: "Mountain", -8: "Pacific", -9: "Alaska", -10: "Hawaii"}

# Default outbound caller ID pool (seed for local queue and Supabase bootstrap).
_LEGACY_CALLER_ID_GROUPS = (
    ("+18607354163", "+18607521887", "+18607824999"),
    ("+19206545904", "+19207827371", "+19205668506"),
    ("+15055602960", "+15053995221", "+15053703413"),
    ("+12136953093", "+12139533359", "+12137204625"),
)
DEFAULT_CALLER_ID_POOL = tuple(
    phone for group in _LEGACY_CALLER_ID_GROUPS for phone in group
)

MAX_PARALLEL_DIAL_LINES = 10
DEFAULT_PARALLEL_DIAL_LINES = 1

CALL_SCRIPT_INDUSTRIES = (
    ("daycare", "Daycare"),
    ("dental", "Dental"),
    ("general", "General"),
    ("legal", "Legal"),
    ("medical", "Medical"),
)
CALL_SCRIPT_PROSPECT_TYPES = (
    ("decision_maker", "Decision maker"),
    ("gatekeeper", "Gatekeeper"),
)
CALL_SCRIPT_VARIATIONS = (
    (1, "Variation 1"),
    (2, "Variation 2"),
    (3, "Variation 3"),
)
CALL_SCRIPT_INDUSTRY_KEYS = frozenset(key for key, _label in CALL_SCRIPT_INDUSTRIES)
CALL_SCRIPT_PROSPECT_TYPE_KEYS = frozenset(key for key, _label in CALL_SCRIPT_PROSPECT_TYPES)
CALL_SCRIPT_VARIATION_KEYS = frozenset(key for key, _label in CALL_SCRIPT_VARIATIONS)
MAX_CALL_SCRIPT_VARIATIONS = len(CALL_SCRIPT_VARIATIONS)
DEFAULT_CALL_SCRIPT_INDUSTRY = CALL_SCRIPT_INDUSTRIES[0][0]
DEFAULT_CALL_SCRIPT_PROSPECT_TYPE = CALL_SCRIPT_PROSPECT_TYPES[0][0]
DEFAULT_CALL_SCRIPT_VARIATION = CALL_SCRIPT_VARIATIONS[0][0]

ORG_ROLES = ("owner", "manager", "rep")
ORG_MANAGER_ROLES = ("owner", "manager")
ORG_MEMBER_STATUSES = ("active", "invited", "disabled")
DEFAULT_ORG_NAME = "My team"
TEAM_ONLINE_SECONDS = 90
TEAM_PRESENCE_WRITE_SECONDS = 10
APP_USAGE_MAX_TICK_SECONDS = 15
# Live browser session ends after this gap with no /api/live heartbeat (tab closed or idle).
APP_SESSION_GAP_SECONDS = 120
USAGE_EVENT_KINDS = (
    "session_start",
    "session_stop",
    "browser_session",
    "session_pause",
    "session_resume",
    "stage_change",
    "connect",
    "disposition",
    "tab_focus",
)
DEFAULT_USAGE_TIMELINE_MINUTES = 60
USAGE_TAB_THROTTLE_SECONDS = 30

SETTING_DEFAULTS = {
    "PIPELINE_CUSTOM_STEPS_JSON": "",
    "SESSION_GOAL": "20",
    "CONVERSATION_THRESHOLD_SECONDS": str(CONVERSATION_MIN_SECONDS),
    "AUTO_ADVANCE_DELAY_SECONDS": "3",
    "SOUNDS_ENABLED": "true",
    "SOUND_VOLUME": "35",
    "BREAK_NUDGE_MINUTES": "90",
    "CALLING_START_HOUR": "8",
    "CALLING_END_HOUR": "21",
    "OPENING_SCRIPT": "",
    "AI_AGENT_POOLS_JSON": "{}",
    "AI_AGENT_PLAYBOOKS_JSON": "{}",
    "AI_BRIDGE_WSS_URL": "",
    "AI_BRIDGE_APP_URL": "http://127.0.0.1:8000",
    "AI_BRIDGE_SECRET": "",
    "AI_BRIDGE_EMBEDDED": "false",
    "AI_BRIDGE_HOST": "0.0.0.0",
    "AI_BRIDGE_PORT": "8766",
    "CARTESIA_API_KEY": "",
    "CARTESIA_VOICE_ID": "",
    "CARTESIA_TTS_MODEL": "sonic-3.6",
    "OPENAI_API_KEY": "",
    "AI_LLM_MODEL": "gpt-4o-mini",
    "AI_VOICEMAIL_DROP": "false",
    "AI_VOICEMAIL_MESSAGE": "",
    "DAILY_GOAL_MINUTES": "60",
    "DAILY_CONVERSATION_GOAL": "30",
    # 0 turns the weekly increase off. The anchor is the local date the goal was last set.
    "DAILY_GOAL_WEEKLY_STEP_MINUTES": "0",
    "DAILY_GOAL_ANCHOR": "",
    "ACTIVITY_EXPORT_TIMEZONE": "America/New_York",
}
SETTING_KEYS = tuple(SETTING_DEFAULTS)

TWILIO_ACCOUNT_KEYS = (
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_API_KEY",
    "TWILIO_API_SECRET",
    "TWILIO_TWIML_APP_SID",
    "PUBLIC_BASE_URL",
)
# Per-user settings the server never exposes to org reps (managed by owner/manager).
SETTINGS_CREDENTIAL_ENV_KEYS = TWILIO_ACCOUNT_KEYS + (
    "AI_BRIDGE_WSS_URL",
    "AI_BRIDGE_APP_URL",
    "AI_BRIDGE_SECRET",
    "OPENAI_API_KEY",
    "CARTESIA_API_KEY",
)
SUPABASE_ENV_KEYS = (
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_ANON_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
)
REMOTE_SETTING_KEYS = TWILIO_ACCOUNT_KEYS + SETTING_KEYS + ("PIPELINE_CUSTOM_STEPS_JSON",)
ENV_KEYS = TWILIO_ACCOUNT_KEYS + SUPABASE_ENV_KEYS + SETTING_KEYS
SETTINGS_ROW_ID = "app"

SECRET_INPUTS = (
    {"id": "authTokenInput", "label": "auth token"},
    {"id": "apiSecretInput", "label": "API key secret"},
    {"id": "aiBridgeSecretInput", "label": "bridge secret"},
    {"id": "openaiKeyInput", "label": "OpenAI key"},
    {"id": "cartesiaKeyInput", "label": "Cartesia key"},
)


_STATUS_LABEL_ALIASES = {
    "callback": "dialed",
    "callback (timer)": "dialed",
    "callback (12 hour timer)": "dialed",
    "callback (2 hour timer)": "dialed",
    "moved up": "moved_up",
    "moved up (qualified)": "moved_up",
    "send info": "moved_up",
    "contact (engaged)": "moved_up",
    "contacted (engaged)": "moved_up",
    "qualified": "moved_up",
    "not interested": "disqualified",
    "do not call": "disqualified",
    "interested": "disqualified",
    "closed": "disqualified",
    "no answer (disqualified)": "disqualified",
    "call": "dialed",
    "send_info": "moved_up",
    "booked": "moved_up",
    "proposal sent": "moved_up",
}


def parse_prospect_status(value):
    """Map API, CSV, or UI text to a STATUS_KEYS value. Returns None when it cannot."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text in STATUS_KEYS:
        return text
    if text in LEGACY_STATUSES:
        return LEGACY_STATUSES[text]
    folded = text.casefold()
    if folded in _STATUS_LABEL_ALIASES:
        return _STATUS_LABEL_ALIASES[folded]
    for key, label in CRM_STATUS_LABELS.items():
        if label.casefold() == folded:
            return key
    for item in STATUSES:
        if item["label"].casefold() == folded:
            return item["key"]
    return LEGACY_STATUSES.get(text)


def agent_reserved_name(lead):
    fields = (lead or {}).get("fields") or {}
    direct = str((lead or {}).get(AGENT_RESERVED_NAME_FIELD) or fields.get(AGENT_RESERVED_NAME_FIELD) or "").strip()
    return direct


def agent_use_status_text(lead):
    """CRM label while a prospect is locked to an AI agent seat."""
    name = agent_reserved_name(lead)
    if name:
        return f"Agent {name} use"
    return CRM_STATUS_LABELS.get(AGENT_USE_STATUS, "Agent use")


def canonical_status(status):
    """The current status for a stored one. Missing or unknown labels read as new when possible."""
    if status is None:
        return "new"
    text = str(status).strip()
    if not text:
        return "new"
    parsed = parse_prospect_status(text)
    if parsed in STATUS_KEYS:
        return parsed
    return "new"


def browser_vocabulary():
    from shared.call_script_defaults import default_call_script_body

    return {
        "statuses": [dict(item) for item in STATUSES],
        "crmStatusKeys": list(CRM_STATUS_KEYS),
        "userSelectableCrmStatusKeys": list(USER_SELECTABLE_CRM_STATUS_KEYS),
        "crmStatusLabels": dict(CRM_STATUS_LABELS),
        "agentUseStatus": AGENT_USE_STATUS,
        "agentReservedNameField": AGENT_RESERVED_NAME_FIELD,
        "agentReservedIdField": AGENT_RESERVED_ID_FIELD,
        "neverDialStatuses": list(NEVER_DIAL_STATUSES),
        "dialPoolStatuses": list(DIAL_POOL_STATUSES),
        "dialPoolStatusLabels": dict(DIAL_POOL_STATUS_LABELS),
        "defaultDialPoolStatus": DEFAULT_DIAL_POOL_STATUS,
        "dialBusinessTypeOptions": [dict(item) for item in DIAL_BUSINESS_TYPE_OPTIONS],
        "dispositions": dict(DISPOSITION_TO_STATUS),
        "outcomeMetric": dict(OUTCOME_METRIC),
        "defaultOutcomeMetric": DEFAULT_OUTCOME_METRIC,
        "metricKeys": list(METRIC_KEYS),
        "callOutcomes": [dict(item) for item in CALL_OUTCOMES],
        "performanceRanges": list(PERFORMANCE_RANGES),
        "defaultPerformanceRange": DEFAULT_PERFORMANCE_RANGE,
        "conversationMinSeconds": CONVERSATION_MIN_SECONDS,
        "defaultDailyConversationGoal": DEFAULT_DAILY_CONVERSATION_GOAL,
        "defaultDailyTalkGoalMinutes": DEFAULT_DAILY_TALK_GOAL_MINUTES,
        "heatmapUnlockDials": HEATMAP_UNLOCK_DIALS,
        "heatmapMinBucketDials": HEATMAP_MIN_BUCKET_DIALS,
        "stages": list(STAGES),
        "callStates": list(CALL_STATES),
        "timezones": dict(TIMEZONE_NAMES),
        "callbackStatusHours": NO_PICKUP_CALLBACK_HOURS,
        "pipelineSteps": [dict(item) for item in PIPELINE_STEPS],
        "pipelineStatuses": [dict(item) for item in PIPELINE_STATUSES],
        "quoteLostReasons": list(QUOTE_LOST_REASONS),
        "defaultPipelineStatus": DEFAULT_PIPELINE_STATUS,
        "siteWalkBookedDisposition": SITE_WALK_BOOKED_DISPOSITION,
        "movedUpDisposition": "moved_up",
        "pipelineFirstStep": PIPELINE_FIRST_STEP,
        "pipelineNewStep": PIPELINE_NEW_STEP,
        "pipelineNoAnswerStep": PIPELINE_NO_ANSWER_STEP,
        "pipelineFollowUpStep": PIPELINE_FOLLOW_UP_STEP,
        "pipelineBookedStep": PIPELINE_BOOKED_STEP,
        "pipelineDialedStep": PIPELINE_NO_ANSWER_STEP,
        "pipelineSendInfoStep": PIPELINE_FOLLOW_UP_STEP,
        "callbackDialPoolStatus": CALLBACK_DIAL_POOL_STATUS,
        "lastCallDispositionField": LAST_CALL_DISPOSITION_FIELD,
        "pipelineCrmStatusKeys": list(PIPELINE_CRM_STATUS_KEYS),
        "prospectTagTypes": [dict(item) for item in PROSPECT_TAG_TYPES],
        "prospectTagTiers": list(LEAD_TIERS),
        "prospectTagSampleTowns": list(SAMPLE_TOWNS),
        "prospectBuyerTypes": [dict(item) for item in BUYER_TYPE_OPTIONS],
        "settingKeys": list(SETTING_KEYS),
        "secretInputs": [dict(item) for item in SECRET_INPUTS],
        "marketingTouchesField": MARKETING_TOUCHES_FIELD,
        "callScriptIndustries": [{"key": key, "label": label} for key, label in CALL_SCRIPT_INDUSTRIES],
        "callScriptProspectTypes": [{"key": key, "label": label} for key, label in CALL_SCRIPT_PROSPECT_TYPES],
        "callScriptVariations": [{"key": key, "label": label} for key, label in CALL_SCRIPT_VARIATIONS],
        "defaultCallScriptIndustry": DEFAULT_CALL_SCRIPT_INDUSTRY,
        "defaultCallScriptProspectType": DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
        "defaultCallScriptVariation": DEFAULT_CALL_SCRIPT_VARIATION,
        "defaultCallScriptBody": default_call_script_body(
            DEFAULT_CALL_SCRIPT_INDUSTRY,
            DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
            DEFAULT_CALL_SCRIPT_VARIATION,
        ),
    }


def vocabulary_json():
    return json.dumps(browser_vocabulary(), ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
