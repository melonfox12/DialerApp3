import { localDateTimeParts, localDateTimeToUtc, timezoneFor } from "../../_core/time.js";

const TIME_SLOTS = [];
for (let hour = 8; hour <= 17; hour += 1) {
  for (const minute of [0, 30]) {
    if (hour === 17 && minute === 30) break;
    TIME_SLOTS.push({ hour, minute });
  }
}

let popover = null;
let anchor = null;
let leadContext = null;
let viewYear = 0;
let viewMonth = 0;
let selectedDay = 0;
let selectedSlot = null;
let onConfirm = null;

function ensurePopover() {
  if (popover) return popover;
  popover = document.createElement("div");
  popover.className = "callback-schedule-popover";
  popover.setAttribute("role", "dialog");
  popover.setAttribute("aria-modal", "true");
  popover.setAttribute("aria-label", "Schedule callback");
  popover.hidden = true;
  popover.innerHTML = `
    <div class="callback-schedule-head">
      <strong>Schedule callback</strong>
      <button type="button" class="button button-quiet callback-schedule-close" aria-label="Close">×</button>
    </div>
    <div class="callback-schedule-body"></div>
    <div class="callback-schedule-actions">
      <button type="button" class="button button-quiet callback-schedule-cancel">Cancel</button>
      <button type="button" class="button button-primary callback-schedule-confirm">Set callback</button>
    </div>
  `;
  const body = popover.querySelector(".callback-schedule-body");
  body.innerHTML = `
    <nav class="callback-schedule-month" aria-label="Calendar month">
      <button type="button" class="button button-quiet callback-schedule-prev" aria-label="Previous month">‹</button>
      <span class="callback-schedule-month-label"></span>
      <button type="button" class="button button-quiet callback-schedule-next" aria-label="Next month">›</button>
    </nav>
    <div class="callback-schedule-weekdays" aria-hidden="true">
      <span>Su</span><span>Mo</span><span>Tu</span><span>We</span><span>Th</span><span>Fr</span><span>Sa</span>
    </div>
    <div class="callback-schedule-days" role="grid" aria-label="Choose date"></div>
    <p class="callback-schedule-time-label">Time</p>
    <div class="callback-schedule-times" role="listbox" aria-label="Choose time"></div>
  `;
  document.body.append(popover);

  popover.querySelector(".callback-schedule-close").addEventListener("click", closeCallbackPicker);
  popover.querySelector(".callback-schedule-cancel").addEventListener("click", closeCallbackPicker);
  popover.querySelector(".callback-schedule-prev").addEventListener("click", () => shiftMonth(-1));
  popover.querySelector(".callback-schedule-next").addEventListener("click", () => shiftMonth(1));
  popover.querySelector(".callback-schedule-confirm").addEventListener("click", confirmSelection);

  document.addEventListener("pointerdown", (event) => {
    if (!popover || popover.hidden) return;
    if (popover.contains(event.target) || anchor?.contains(event.target)) return;
    closeCallbackPicker();
  });
  document.addEventListener("keydown", (event) => {
    if (popover?.hidden) return;
    if (event.key === "Escape") closeCallbackPicker();
  });
  return popover;
}

function shiftMonth(delta) {
  viewMonth += delta;
  if (viewMonth < 0) {
    viewMonth = 11;
    viewYear -= 1;
  } else if (viewMonth > 11) {
    viewMonth = 0;
    viewYear += 1;
  }
  paintCalendar();
}

function slotLabel({ hour, minute }) {
  const period = hour >= 12 ? "PM" : "AM";
  const h = hour % 12 || 12;
  return `${h}:${String(minute).padStart(2, "0")} ${period}`;
}

function defaultSelection(lead) {
  const timeZone = timezoneFor(lead?.timezone);
  const now = localDateTimeParts(new Date(), timeZone);
  const y = Number(now.year);
  const m = Number(now.month) - 1;
  const d = Number(now.day);
  let hour = Number(now.hour);
  let minute = Number(now.minute) <= 30 ? 30 : 0;
  if (Number(now.minute) > 30) hour += 1;
  if (hour < 8) hour = 8;
  if (hour > 17 || (hour === 17 && minute > 0)) {
    const tomorrow = new Date(Date.UTC(y, m, d + 1));
    return {
      viewYear: tomorrow.getUTCFullYear(),
      viewMonth: tomorrow.getUTCMonth(),
      selectedDay: tomorrow.getUTCDate(),
      selectedSlot: { hour: 9, minute: 0 },
    };
  }
  const snapped = TIME_SLOTS.find((s) => s.hour === hour && s.minute === minute)
    || TIME_SLOTS.find((s) => s.hour > hour || (s.hour === hour && s.minute >= minute))
    || TIME_SLOTS[0];
  return { viewYear: y, viewMonth: m, selectedDay: d, selectedSlot: snapped };
}

function paintCalendar() {
  const monthLabel = popover.querySelector(".callback-schedule-month-label");
  const daysHost = popover.querySelector(".callback-schedule-days");
  monthLabel.textContent = new Date(viewYear, viewMonth, 1).toLocaleDateString(undefined, {
    month: "long",
    year: "numeric",
  });
  daysHost.replaceChildren();
  const firstDow = new Date(viewYear, viewMonth, 1).getDay();
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
  const timeZone = timezoneFor(leadContext?.timezone);
  const todayParts = localDateTimeParts(new Date(), timeZone);
  const todayKey = `${todayParts.year}-${todayParts.month}-${todayParts.day}`;

  for (let i = 0; i < firstDow; i += 1) {
    const pad = document.createElement("span");
    pad.className = "callback-schedule-day callback-schedule-day--pad";
    pad.setAttribute("aria-hidden", "true");
    daysHost.append(pad);
  }
  for (let day = 1; day <= daysInMonth; day += 1) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "callback-schedule-day";
    button.textContent = String(day);
    button.setAttribute("role", "gridcell");
    const key = `${viewYear}-${String(viewMonth + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
    if (key === todayKey) button.dataset.today = "true";
    if (day === selectedDay) button.dataset.selected = "true";
    if (key < todayKey) {
      button.disabled = true;
      button.classList.add("callback-schedule-day--past");
    } else {
      button.addEventListener("click", () => {
        selectedDay = day;
        paintCalendar();
      });
    }
    daysHost.append(button);
  }
}

function isPastSlot(slot) {
  if (!leadContext || !selectedDay) return false;
  const timeZone = timezoneFor(leadContext.timezone);
  const today = localDateTimeParts(new Date(), timeZone);
  const selectedKey = `${viewYear}-${String(viewMonth + 1).padStart(2, "0")}-${String(selectedDay).padStart(2, "0")}`;
  const todayKey = `${today.year}-${today.month}-${today.day}`;
  if (selectedKey !== todayKey) return false;
  const nowH = Number(today.hour);
  const nowM = Number(today.minute);
  return slot.hour < nowH || (slot.hour === nowH && slot.minute <= nowM);
}

function paintTimes() {
  const host = popover.querySelector(".callback-schedule-times");
  host.replaceChildren();
  for (const slot of TIME_SLOTS) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "callback-schedule-slot";
    button.textContent = slotLabel(slot);
    button.setAttribute("role", "option");
    const past = isPastSlot(slot);
    if (past) button.disabled = true;
    if (selectedSlot && selectedSlot.hour === slot.hour && selectedSlot.minute === slot.minute) {
      button.dataset.selected = "true";
      button.setAttribute("aria-selected", "true");
    }
    if (!past) {
      button.addEventListener("click", () => {
        selectedSlot = slot;
        paintTimes();
      });
    }
    host.append(button);
  }
}

function positionPopover() {
  if (!anchor || !popover) return;
  const rect = anchor.getBoundingClientRect();
  const margin = 8;
  popover.style.top = `${rect.bottom + margin + window.scrollY}px`;
  popover.style.left = `${Math.max(12, rect.left + window.scrollX)}px`;
}

function buildLocalValue() {
  if (!selectedSlot || !selectedDay) return "";
  const month = String(viewMonth + 1).padStart(2, "0");
  const day = String(selectedDay).padStart(2, "0");
  const hour = String(selectedSlot.hour).padStart(2, "0");
  const minute = String(selectedSlot.minute).padStart(2, "0");
  return `${viewYear}-${month}-${day}T${hour}:${minute}`;
}

async function confirmSelection() {
  if (!leadContext || !onConfirm) return;
  const localValue = buildLocalValue();
  if (!localValue || !selectedSlot) return;
  const timeZone = timezoneFor(leadContext.timezone);
  let scheduledUntil;
  try {
    scheduledUntil = localDateTimeToUtc(localValue, timeZone);
  } catch {
    return;
  }
  const confirmBtn = popover.querySelector(".callback-schedule-confirm");
  confirmBtn.disabled = true;
  try {
    await onConfirm({ lead: leadContext, scheduledUntil, localValue, timeZone });
    closeCallbackPicker();
  } finally {
    confirmBtn.disabled = false;
  }
}

export function closeCallbackPicker() {
  if (!popover) return;
  popover.hidden = true;
  anchor?.removeAttribute("aria-expanded");
  anchor = null;
  leadContext = null;
  onConfirm = null;
}

export function openCallbackPicker({ lead, button, confirm }) {
  if (!lead || !button) return;
  ensurePopover();
  anchor = button;
  leadContext = lead;
  onConfirm = confirm;
  const defaults = defaultSelection(lead);
  viewYear = defaults.viewYear;
  viewMonth = defaults.viewMonth;
  selectedDay = defaults.selectedDay;
  selectedSlot = defaults.selectedSlot;
  paintCalendar();
  paintTimes();
  popover.hidden = false;
  positionPopover();
  button.setAttribute("aria-expanded", "true");
  popover.querySelector(".callback-schedule-confirm").focus();
}