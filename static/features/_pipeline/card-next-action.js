const BUSINESS_TZ = "America/New_York";

function easternDateParts(date = new Date()) {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: BUSINESS_TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(date);
}

function easternYmd(date = new Date()) {
  const parts = easternDateParts(date);
  const pick = (type) => parts.find((p) => p.type === type)?.value || "";
  return `${pick("year")}-${pick("month")}-${pick("day")}`;
}

function dueDateTime(lead) {
  const d = String(lead.next_action_date || "").trim();
  if (!d) return null;
  const t = String(lead.next_action_time || "").trim();
  if (t) {
    const stamp = Date.parse(`${d}T${t}:00`);
    if (!Number.isNaN(stamp)) return new Date(stamp);
  }
  const day = Date.parse(`${d}T12:00:00`);
  return Number.isNaN(day) ? null : new Date(day);
}

export function formatDueLabel(lead, now = new Date()) {
  const due = dueDateTime(lead);
  if (!due) return "";
  const today = easternYmd(now);
  const tomorrow = easternYmd(new Date(now.getTime() + 86400000));
  const dueDay = easternYmd(due);
  const time = String(lead.next_action_time || "").trim();
  if (dueDay === today) {
    if (time) {
      return `Today ${due.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}`;
    }
    return "Today";
  }
  if (dueDay === tomorrow) return time ? `Tomorrow ${due.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}` : "Tomorrow";
  const dateLabel = due.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  if (time) {
    return `${dateLabel} ${due.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}`;
  }
  return dateLabel;
}

export function dueSortBucket(lead, now = new Date()) {
  const due = dueDateTime(lead);
  if (!due) return { bucket: 3, ts: 0 };
  const today = easternYmd(now);
  const dueDay = easternYmd(due);
  const hasTime = Boolean(String(lead.next_action_time || "").trim());
  if (dueDay < today || (dueDay === today && hasTime && due.getTime() < now.getTime())) {
    return { bucket: 0, ts: due.getTime() };
  }
  if (dueDay === today && hasTime) {
    return { bucket: 1, ts: due.getTime() };
  }
  if (dueDay === today) {
    return { bucket: 2, ts: Date.parse(lead.pipeline_status_updated_at || "") || 0 };
  }
  return { bucket: 4, ts: due.getTime() };
}

export function dueToneClass(lead, now = new Date()) {
  const due = dueDateTime(lead);
  if (!due) return "pipeline-due-future";
  const bucket = dueSortBucket(lead, now).bucket;
  if (bucket === 0) return "pipeline-due-overdue";
  if (bucket === 1 || bucket === 2) return "pipeline-due-today";
  return "pipeline-due-future";
}

export function daysInStatusBadge(lead) {
  const entered = lead.pipeline_status_updated_at || lead.created_at;
  const start = Date.parse(entered || "");
  if (Number.isNaN(start)) return "";
  const days = Math.max(0, Math.floor((Date.now() - start) / 86400000));
  return `${days}d`;
}

export function sortPipelineCards(leads) {
  const now = new Date();
  return [...leads].sort((a, b) => {
    const left = dueSortBucket(a, now);
    const right = dueSortBucket(b, now);
    if (left.bucket !== right.bucket) return left.bucket - right.bucket;
    if (left.bucket === 0) return left.ts - right.ts;
    if (left.bucket === 1) return left.ts - right.ts;
    if (left.bucket === 2) return left.ts - right.ts;
    if (left.ts !== right.ts) return left.ts - right.ts;
    return String(a.contact_name || a.company || "").localeCompare(String(b.contact_name || b.company || ""));
  });
}

export function columnOverdueCount(leads) {
  const now = new Date();
  return leads.filter((lead) => dueSortBucket(lead, now).bucket === 0).length;
}