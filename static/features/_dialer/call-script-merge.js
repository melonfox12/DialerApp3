import { state } from "../../_core/state.js";
import { byId } from "../../_core/format.js";

/** Prospect on the line or in wrap-up — script follows this lead. */
export function activeCallLeadForScript() {
  return state.active_lead || state.pending_outcome || state.next_lead || null;
}

function firstNameFromText(text) {
  const trimmed = String(text || "").trim();
  if (!trimmed) return "";
  return trimmed.split(/\s+/)[0];
}

function repFirstName() {
  const email = byId("accountEmail")?.textContent?.trim() || "";
  const local = email.split("@")[0] || "";
  const piece = local.split(/[._-]/)[0] || "";
  if (!piece) return "your rep";
  return piece.charAt(0).toUpperCase() + piece.slice(1).toLowerCase();
}

function repCompany() {
  const org = state.team_roster?.org_name;
  if (org && String(org).trim()) return String(org).trim();
  return "our company";
}

function practiceTypePhrase(lead) {
  const raw = String(lead?.category || lead?.business_type || "").trim();
  if (raw) return raw.toLowerCase();
  const company = String(lead?.company || "").trim();
  if (company) return company;
  return "";
}

function townPhrase(lead) {
  const city = String(lead?.city || "").trim();
  if (city) return city;
  const stateCode = String(lead?.state || "").trim();
  if (stateCode) return stateCode;
  return "";
}

function streetPhrase(lead) {
  const street = String(lead?.street || lead?.address || "").trim();
  if (street) return street;
  const city = String(lead?.city || "").trim();
  return city || "";
}

function nextWalkthroughSlots() {
  const now = new Date();
  const morning = new Date(now);
  morning.setDate(morning.getDate() + 1);
  morning.setHours(8, 0, 0, 0);
  const afternoon = new Date(now);
  afternoon.setDate(afternoon.getDate() + 2);
  afternoon.setHours(16, 30, 0, 0);
  const fmt = (date) =>
    date.toLocaleString([], {
      weekday: "short",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  return [fmt(morning), fmt(afternoon)];
}

function callbackTimePhrase() {
  const later = new Date();
  later.setHours(later.getHours() + 2, 0, 0, 0);
  return later.toLocaleString([], { hour: "numeric", minute: "2-digit" });
}

export function callScriptMergeContext(lead) {
  const slots = nextWalkthroughSlots();
  const first =
    firstNameFromText(lead?.decision_maker)
    || firstNameFromText(lead?.contact_name)
    || firstNameFromText(lead?.company)
    || "";
  const slot1 = slots[0];
  const slot2 = slots[1];
  const slotParts = slot1.split(", ");
  const day = slotParts[0] || "";
  const time = slotParts.length > 1 ? slotParts[slotParts.length - 1] : "";
  return {
    first_name: first,
    rep_name: repFirstName(),
    company_name: repCompany(),
    practice_type: practiceTypePhrase(lead),
    city: townPhrase(lead),
    street: streetPhrase(lead),
    slot_1: slot1,
    slot_2: slot2,
    slot: slot1,
    day,
    time,
    callback_time: callbackTimePhrase(),
    // Legacy bracket keys
    first,
    rep: repFirstName(),
    company: repCompany(),
    practiceType: practiceTypePhrase(lead),
    town: townPhrase(lead),
    slot1,
    slot2,
    callbackTime: callbackTimePhrase(),
  };
}

const BRACKET_TOKEN_ROWS = [
  ["[First]", (ctx) => ctx.first_name],
  ["[Rep]", (ctx) => ctx.rep_name],
  ["[Company]", (ctx) => ctx.company_name],
  ["[practice type]", (ctx) => ctx.practice_type],
  ["[Town]", (ctx) => ctx.city],
  ["[Street]", (ctx) => ctx.street],
  ["[slot 1]", (ctx) => ctx.slot_1],
  ["[slot 2]", (ctx) => ctx.slot_2],
  ["[slot]", (ctx) => ctx.slot_1],
  ["[Day]", (ctx) => ctx.day],
  ["[day]", (ctx) => ctx.day],
  ["[Time]", (ctx) => ctx.time],
  ["[time]", (ctx) => ctx.callback_time],
];

const MUSTACHE_FIELDS = {
  first_name: (ctx) => ctx.first_name,
  first: (ctx) => ctx.first_name,
  rep_name: (ctx) => ctx.rep_name,
  rep: (ctx) => ctx.rep_name,
  company_name: (ctx) => ctx.company_name,
  company: (ctx) => ctx.company_name,
  practice_type: (ctx) => ctx.practice_type,
  city: (ctx) => ctx.city,
  town: (ctx) => ctx.city,
  street: (ctx) => ctx.street,
  slot_1: (ctx) => ctx.slot_1,
  slot_2: (ctx) => ctx.slot_2,
  slot: (ctx) => ctx.slot_1,
  day: (ctx) => ctx.day,
  time: (ctx) => ctx.time,
  callback_time: (ctx) => ctx.callback_time,
};

const MISSING_LABELS = {
  first_name: "first name",
  rep_name: "rep name",
  company_name: "company",
  practice_type: "practice type",
  city: "city",
  street: "street",
  slot_1: "walkthrough slot 1",
  slot_2: "walkthrough slot 2",
  day: "day",
  time: "time",
};

const MUSTACHE_RE = /\{\{(\??)([\w_]+)\}\}/g;

/** Filled only when a prospect is on the line (or in wrap-up / up next). */
const LEAD_FIELDS = new Set([
  "first_name",
  "first",
  "practice_type",
  "city",
  "town",
  "street",
]);

function hasProspectLead(lead) {
  if (!lead || typeof lead !== "object") return false;
  return Boolean(
    lead.id
    || lead.lead_id
    || String(lead.company || "").trim()
    || String(lead.decision_maker || "").trim()
    || String(lead.contact_name || "").trim(),
  );
}

function missingMarker(field, optional) {
  const label = MISSING_LABELS[field] || field.replace(/_/g, " ");
  return optional ? `〔${label}〕` : `【${label}】`;
}

function resolveField(field, ctx) {
  const resolver = MUSTACHE_FIELDS[field];
  if (!resolver) return "";
  return String(resolver(ctx) || "").trim();
}

export function mergeCallScriptWithProspect(template, lead) {
  const body = String(template || "");
  if (!body) return body;
  const onLead = hasProspectLead(lead);
  const ctx = callScriptMergeContext(lead || {});
  let merged = body;
  for (const [token, resolve] of BRACKET_TOKEN_ROWS) {
    const value = String(resolve(ctx) || "").trim();
    const replacement = value || (onLead ? `【${token}】` : token);
    merged = merged.split(token).join(replacement);
  }
  merged = merged.replace(MUSTACHE_RE, (_, optionalFlag, field) => {
    const value = resolveField(field, ctx);
    if (value) return value;
    const optional = Boolean(optionalFlag);
    if (!onLead && LEAD_FIELDS.has(field)) {
      return `{{${optionalFlag}${field}}}`;
    }
    if (!onLead) {
      return missingMarker(field, optional);
    }
    return missingMarker(field, optional);
  });
  return merged;
}