"""Default call script bodies (saved until the rep edits them)."""

from shared.vocabulary import (
    DEFAULT_CALL_SCRIPT_INDUSTRY,
    DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
    DEFAULT_CALL_SCRIPT_VARIATION,
)

_DAYCARE_DECISION_MAKER_V1 = """NOTE: Before you dial, check that first name, practice type, town and both walkthrough slots are filled in (red = missing).

## 1. Opener
NOTE: Say this as soon as they say hello.
SAY: Hi {{first_name}}, it's {{rep_name}} with {{company_name}}. I'll be straight with you: this is a cold call, and I know it's your cell. Give me 20 seconds, and then you tell me if it's worth talking?
PAUSE: Most people say "go ahead."

## 2. Reason and problem question
SAY: We clean {{practice_type}}s around {{city}}. A common problem for practices is the front desk wiping down and restocking before patients come in because the night crew missed it. When that ever happens in your office, like you come in to see a dirty counter from the night before, who's usually tasked with wiping it down?
IF: "The front desk," "my staff" or "me"
  SAY: So your team ends up covering for the crew.
  GO: 3
IF: "We don't have a crew, we clean it ourselves"
  SAY: Got it. How's that working for your team?
  GO: 3
IF: "I call the cleaning company"
  SAY: How often does that happen?
  NOTE: Regularly → step 3. Rarely → use the next branch.
  GO: 3
IF: "That doesn't really happen" or "the crew handles it"
  SAY: Good, that's rare. Is your team still doing any of the cleanup, like restrooms, the waiting room or trash?
  NOTE: If yes → step 3. If no → read the line below and end the call.
  SAY: Then they're doing their job. Mind if I check back in six months?
  END: No pain
  LOG: 6-month follow-up

## 3. Open to change
SAY: How's that sitting with you? Livable, or something you'd fix if it were easy?
GO: 4

## 4. Authority
SAY: If you did change crews, is that your call, or does it go through the doctor, the partners or corporate?
IF: "It's my call"
  GO: 5
IF: Shared with a doctor or partner
  NOTE: Book a time when both can be there.
  GO: 5
IF: Someone else entirely
  SAY: Who handles it? I'll reach out to them directly.
  END: No authority
  LOG: New contact's name and email

## 5. Ready to switch now
SAY: Are you month-to-month, or on a contract? Do you know what notice it needs?
IF: Month-to-month, 30-day notice or less, or the contract ends within about 30 days
  NOTE: Ask the switch question below.
IF: "Not sure what notice it needs"
  SAY: Can you check today? If it's 30 days or less, I'll hold {{slot_1}} for you.
  NOTE: Don't book yet.
  END: Checking contract
  LOG: Callback in 1–2 days
IF: Longer than 30 days with no early exit
  SAY: When's it up? I'll call you 30 days before so you've got a number ready.
  END: Under contract
  LOG: Contract end date; callback 30 days before
SAY: If you liked what you saw and the number made sense, would you be open to switching right away? We handle the transition, so you're not paying for two crews.
IF: "Yes," "yes, if the price is right," or "probably, depends what you find"
  GO: 6
IF: "We'd wait until the contract's up"
  SAY: No problem. I'll call you 30 days before it ends.
  END: Waiting for contract end
  LOG: Contract end date; callback 30 days before
IF: "We'd have to think about switching"
  SAY: Totally fair. When would you know?
  END: Thinking it over
  LOG: Callback on the date they give
RULE: Book only when both answers pass: they can switch within about 30 days, and they say yes to switching right away.

## 6. Ask for the walkthrough
SAY: Then it's worth 10 minutes. I'll walk the space, note what's being missed, and leave you a real number. I've got {{slot_1}} or {{slot_2}}. Which is better?
IF: Neither time works
  SAY: What does your week look like, before open or after close?
GO: 7

## 7. Lock it in and end the call
SAY: Great: {{?day}} at {{?time}}, at your office on {{street}}. What's the best email for the invite? Anything I should know about parking or how to get in? Perfect, see you {{?day}}.
NOTE: Hang up first, then book it on the owner's calendar.
END: Walkthrough booked
LOG: Day, time, email, parking or entry notes

## Objections
OBJ: "How'd you get this number?" || It's listed with your practice's contact info in a business database we use. If you'd rather I not call your cell, I'll take it off right now.
OBJ: "I'm with a patient" || No problem. I'll try you at {{?time}}. Does that work?
OBJ: "How much?" || It depends on square footage and exam rooms, and I'd rather not guess wrong. Ten minutes on site and you'll have a real number: {{slot_1}} or {{slot_2}}?
OBJ: "Send me something" || Will do. What's the best email? It's tough to price without seeing the space, though. Worth 10 minutes {{?day}} morning?
OBJ: "Not interested" || Understood. Is it the timing, or are you set on cleaning for now? *One probe only, then:* Thanks, {{first_name}}. Have a good one.
"""

_BUILTIN = {
    "daycare|decision_maker|1": _DAYCARE_DECISION_MAKER_V1,
}


def default_call_script_body(industry, prospect_type, variation):
    industry = str(industry or "").strip().lower()
    prospect_type = str(prospect_type or "").strip().lower()
    try:
        variation = int(variation)
    except (TypeError, ValueError):
        variation = DEFAULT_CALL_SCRIPT_VARIATION
    key = f"{industry}|{prospect_type}|{variation}"
    if key == f"{DEFAULT_CALL_SCRIPT_INDUSTRY}|{DEFAULT_CALL_SCRIPT_PROSPECT_TYPE}|{DEFAULT_CALL_SCRIPT_VARIATION}":
        return _DAYCARE_DECISION_MAKER_V1
    return _BUILTIN.get(key, "")


def apply_default_body_if_empty(body, industry, prospect_type, variation):
    text = str(body or "")
    if text.strip():
        return text
    return default_call_script_body(industry, prospect_type, variation)