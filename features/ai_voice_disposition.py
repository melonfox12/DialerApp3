"""Map conversation to a CRM status at end of AI call."""

from features import ai_voice_llm

_ALLOWED = frozenset({"moved_up", "dialed", "disqualified", "new"})


def suggest_status(settings, messages):
    if not messages:
        return "dialed"
    prompt = (
        "Given this call transcript as JSON messages, reply with ONE word only: "
        "moved_up, dialed, disqualified, or new. "
        "Use moved_up when clear fit; disqualified when not interested or wrong number; "
        "dialed when a callback is needed; new when unclear."
    )
    try:
        raw = ai_voice_llm.chat_reply(
            settings,
            system_prompt=prompt,
            messages=[{"role": "user", "content": str(messages[-12:])}],
        )
    except ai_voice_llm.LlmError:
        return "dialed"
    key = raw.strip().lower().split()[0] if raw.strip() else "dialed"
    return key if key in _ALLOWED else "dialed"