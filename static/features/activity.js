import { request } from "../_core/api.js";
import { downloadActivityCsv, easternTodayIso, presetActivityRange } from "../_core/activity-export.js";
import { byId } from "../_core/format.js";
import { focusProspect } from "./_prospects/table.js";
import { registerRenderer } from "../_core/registry.js";
import { S } from "../_core/state.js";

let logDays = [];
let logTotals = {};
let statsReliableFrom = "";
let dayDetail = null;
let dayFilter = "all";

const BADGE_LABELS = {
  dial: "Dial",
  conversation: "Conversation",
  followup: "Follow-up",
  walk_booked: "Walk booked",
};

const FILTER_MAP = {
  all: () => true,
  dials: (row) => row.badges?.includes("dial"),
  conversations: (row) => row.badges?.includes("conversation"),
  followups: (row) => row.badges?.includes("followup"),
  walks: (row) => row.badges?.includes("walk_booked"),
};

function activityPathDay() {
  const match = window.location.pathname.match(/^\/activity\/(\d{4}-\d{2}-\d{2})\/?$/);
  return match ? match[1] : "";
}

function formatDisplayDate(iso) {
  const date = new Date(`${iso}T12:00:00`);
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

function formatTime(iso, timeZone) {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("en-US", {
      hour: "numeric",
      minute: "2-digit",
      timeZone: timeZone || "America/New_York",
    }).format(new Date(iso));
  } catch {
    return "—";
  }
}

function formatTalk(seconds) {
  if (seconds == null) return "—";
  const value = Number(seconds);
  if (!Number.isFinite(value) || value <= 0) return "0:00";
  const m = Math.floor(value / 60);
  const s = value % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function renderStatTile(label, value) {
  const tile = document.createElement("div");
  tile.className = "stat-tile";
  tile.innerHTML = `<span class="stat-label">${label}</span><strong class="stat-value">${value}</strong>`;
  return tile;
}

function renderTotalsRow(container, totals) {
  if (!container) return;
  container.replaceChildren(
    renderStatTile("Dials", totals.dials ?? 0),
    renderStatTile("Conversations", totals.conversations_30s ?? 0),
    renderStatTile("Follow-ups", totals.followups_added ?? 0),
    renderStatTile("Site walks", totals.walkthroughs_booked ?? 0),
  );
}

async function fetchLogRange() {
  const from = byId("activityRangeFrom")?.value;
  const to = byId("activityRangeTo")?.value || from;
  if (!from) return;
  const payload = await request(`/api/activity/days?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
  logDays = payload.days || [];
  logTotals = payload.totals || {};
  statsReliableFrom = payload.stats_reliable_from || "";
  renderActivityLog();
}

function renderActivityLog() {
  const body = byId("activityLogBody");
  const notice = byId("activityFollowupNotice");
  const tab = byId("activityTabPanel");
  const dayPanel = byId("activityDayPanel");
  if (!body || !tab) return;
  if (activityPathDay()) return;
  tab.hidden = false;
  if (dayPanel) dayPanel.hidden = true;
  renderTotalsRow(byId("activityTotalsRow"), logTotals);
  if (notice && statsReliableFrom) {
    const unreliable = logDays.some((row) => row.date < statsReliableFrom);
    notice.hidden = !unreliable;
    if (unreliable) {
      notice.textContent = `Follow-up counts not tracked before ${formatDisplayDate(statsReliableFrom)}.`;
    }
  }
  body.replaceChildren();
  for (const row of logDays) {
    const tr = document.createElement("tr");
    tr.className = "activity-log-row";
    tr.tabIndex = 0;
    tr.dataset.date = row.date;
    const cells = [
      formatDisplayDate(row.date),
      row.dials,
      row.conversations_30s,
      row.followups_added,
      row.walkthroughs_booked,
    ];
    for (const text of cells) {
      const td = document.createElement("td");
      td.textContent = String(text);
      tr.append(td);
    }
    const exportCell = document.createElement("td");
    const exportBtn = document.createElement("button");
    exportBtn.type = "button";
    exportBtn.className = "button button-quiet activity-row-export";
    exportBtn.title = "Export day";
    exportBtn.setAttribute("aria-label", `Export ${row.date}`);
    exportBtn.textContent = "⬇";
    exportBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      void downloadActivityCsv({ from: row.date, to: row.date });
    });
    exportCell.append(exportBtn);
    tr.append(exportCell);
    tr.addEventListener("click", (event) => {
      if (event.target.closest(".activity-row-export")) return;
      window.history.pushState({}, "", `/activity/${row.date}`);
      void openDayDetail(row.date);
    });
    tr.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        window.history.pushState({}, "", `/activity/${row.date}`);
        void openDayDetail(row.date);
      }
    });
    body.append(tr);
  }
}

async function openDayDetail(iso) {
  dayFilter = "all";
  const tab = byId("activityTabPanel");
  const dayPanel = byId("activityDayPanel");
  if (tab) tab.hidden = true;
  if (dayPanel) dayPanel.hidden = false;
  const payload = await request(`/api/activity/days/${encodeURIComponent(iso)}/actions`);
  dayDetail = payload;
  renderDayDetail();
}

function renderDayDetail() {
  if (!dayDetail) return;
  const heading = byId("activityDayHeading");
  if (heading) heading.textContent = formatDisplayDate(dayDetail.date);
  renderTotalsRow(byId("activityDaySummary"), dayDetail.summary || {});
  renderDayFilters();
  renderDayActions();
}

function renderDayFilters() {
  const root = byId("activityDayFilters");
  const summary = dayDetail?.summary || {};
  const actions = dayDetail?.actions || [];
  const counts = {
    all: actions.length,
    dials: actions.filter(FILTER_MAP.dials).length,
    conversations: actions.filter(FILTER_MAP.conversations).length,
    followups: actions.filter(FILTER_MAP.followups).length,
    walks: actions.filter(FILTER_MAP.walks).length,
  };
  if (!root) return;
  root.replaceChildren();
  const choices = [
    ["all", "All", counts.all],
    ["dials", "Dials", summary.dials ?? counts.dials],
    ["conversations", "Conversations", summary.conversations_30s ?? counts.conversations],
    ["followups", "Follow-ups", summary.followups_added ?? counts.followups],
    ["walks", "Walks booked", summary.walkthroughs_booked ?? counts.walks],
  ];
  for (const [key, label, count] of choices) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `activity-filter-chip${dayFilter === key ? " active" : ""}`;
    button.textContent = `${label} (${count})`;
    button.addEventListener("click", () => {
      dayFilter = key;
      renderDayFilters();
      renderDayActions();
    });
    root.append(button);
  }
}

function actionLabel(action) {
  if (action === "callback_scheduled") return "Callback scheduled";
  if (action === "walk_booked") return "Site walk booked";
  return "Call";
}

function renderDayActions() {
  const body = byId("activityDayActionsBody");
  if (!body || !dayDetail) return;
  const tz = dayDetail.timezone || "America/New_York";
  const predicate = FILTER_MAP[dayFilter] || FILTER_MAP.all;
  body.replaceChildren();
  for (const row of (dayDetail.actions || []).filter(predicate)) {
    const tr = document.createElement("tr");
    const leadCell = document.createElement("td");
    if (row.lead_id) {
      const link = document.createElement("button");
      link.type = "button";
      link.className = "button button-quiet activity-lead-link";
      link.textContent = [row.lead_name, row.lead_company].filter(Boolean).join(" · ") || "Lead";
      link.addEventListener("click", () => focusProspect(row.lead_id));
      leadCell.append(link);
    } else {
      leadCell.textContent = "—";
    }
    const cells = [
      formatTime(row.time_iso, tz),
      leadCell,
      actionLabel(row.action),
      row.disposition_label || "—",
      formatTalk(row.talk_seconds),
    ];
    for (const item of cells) {
      if (item instanceof HTMLElement) {
        tr.append(item);
      } else {
        const td = document.createElement("td");
        td.textContent = item;
        tr.append(td);
      }
    }
    const badgeCell = document.createElement("td");
    badgeCell.className = "activity-badges";
    for (const badge of row.badges || []) {
      const span = document.createElement("span");
      span.className = "activity-badge";
      span.textContent = BADGE_LABELS[badge] || badge;
      badgeCell.append(span);
    }
    tr.append(badgeCell);
    body.append(tr);
  }
}

export function syncActivityRoute() {
  const iso = activityPathDay();
  if (iso) {
    void openDayDetail(iso);
    return;
  }
  if (S.dashboardTab === "activity") {
    void fetchLogRange();
  }
}

export function bindActivity() {
  const fromInput = byId("activityRangeFrom");
  const toInput = byId("activityRangeTo");
  if (fromInput && toInput && !fromInput.value) {
    presetActivityRange("month", fromInput, toInput);
  }
  fromInput?.addEventListener("change", () => { void fetchLogRange(); });
  toInput?.addEventListener("change", () => { void fetchLogRange(); });
  byId("activityExportRangeButton")?.addEventListener("click", () => {
    const from = fromInput?.value;
    const to = toInput?.value || from;
    if (from) void downloadActivityCsv({ from, to });
  });
  byId("activityExportTodayButton")?.addEventListener("click", () => {
    const day = easternTodayIso();
    void downloadActivityCsv({ from: day, to: day });
  });
  byId("activityDayExportButton")?.addEventListener("click", () => {
    if (dayDetail?.date) void downloadActivityCsv({ from: dayDetail.date, to: dayDetail.date });
  });
  byId("activityDayBack")?.addEventListener("click", (event) => {
    event.preventDefault();
    window.history.pushState({}, "", "/activity");
    syncActivityRoute();
  });
  window.addEventListener("popstate", () => syncActivityRoute());
  registerRenderer(() => {
    if (S.dashboardTab === "activity") syncActivityRoute();
  }, "end", "activity");
}