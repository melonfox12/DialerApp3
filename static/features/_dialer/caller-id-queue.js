import { postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { showToast } from "../../_core/notify.js";
import { state } from "../../_core/state.js";
import { dialerEl, dialerEls } from "../../_core/format.js";
import { render } from "../../core.js";

const LINE_OPTIONS_MAX = 10;

function summaryLabel(lines, capacity) {
  const count = Math.max(1, Number(lines) || 1);
  const noun = count === 1 ? "line" : "lines";
  const cap = Number(capacity) || count;
  if (cap < LINE_OPTIONS_MAX) {
    return `${count} ${noun} · ${cap} IDs`;
  }
  return `${count} ${noun}`;
}

function renderLineOptions(listEl) {
  const selected = Number(state.parallel_dial_lines) || 1;
  listEl.replaceChildren(...Array.from({ length: LINE_OPTIONS_MAX }, (_, index) => {
    const value = index + 1;
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "parallel-lines-option";
    button.classList.toggle("is-selected", value === selected);
    button.setAttribute("role", "menuitemradio");
    button.setAttribute("aria-checked", value === selected ? "true" : "false");
    button.dataset.lines = String(value);
    button.textContent = value === 1 ? "1 prospect at a time" : `${value} prospects at once`;
    item.appendChild(button);
    return item;
  }));
}

let menuBound = false;
let documentCloseBound = false;

export function renderCallerIdQueueMenu() {
  const lines = state.parallel_dial_lines || 1;
  const capacity = state.caller_id_capacity || lines;
  const dialing = Boolean(state.running && state.in_flight?.length);
  for (const summary of dialerEls("dialerCallerIdQueueSummary")) {
    summary.textContent = summaryLabel(lines, capacity);
  }
  for (const list of dialerEls("dialerCallerIdQueueList")) {
    renderLineOptions(list);
  }
  for (const menu of dialerEls("dialerCallerIdQueueMenu")) {
    menu.classList.toggle("is-live", dialing);
  }
}

async function chooseParallelDialLines(lines) {
  const previous = Number(state.parallel_dial_lines) || 1;
  if (lines === previous) return;
  try {
    await applyMutationPayload({
      state: await postJson("/api/parallel-lines", { lines }),
    });
    render();
  } catch (error) {
    state.parallel_dial_lines = previous;
    renderCallerIdQueueMenu();
    showToast(error.message, true);
  }
}

function closePanel(panel, button) {
  if (!panel) return;
  panel.hidden = true;
  button?.setAttribute("aria-expanded", "false");
}

function openPanel(panel, button) {
  if (!panel) return;
  renderCallerIdQueueMenu();
  panel.hidden = false;
  button?.setAttribute("aria-expanded", "true");
}

export function bindCallerIdQueueMenu() {
  if (menuBound) return;
  menuBound = true;
  const roots = dialerEls("dialerCallerIdQueueMenu");
  if (!roots.length) return;
  if (!documentCloseBound) {
    documentCloseBound = true;
    document.addEventListener("click", (event) => {
      if (event.target.closest(".caller-id-queue-menu")) return;
      for (const root of dialerEls("dialerCallerIdQueueMenu")) {
        const button = root.querySelector(".caller-id-queue-button");
        const panel = root.querySelector(".caller-id-queue-panel");
        closePanel(panel, button);
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      for (const root of dialerEls("dialerCallerIdQueueMenu")) {
        const panel = root.querySelector(".caller-id-queue-panel");
        if (panel && !panel.hidden) {
          const button = root.querySelector(".caller-id-queue-button");
          closePanel(panel, button);
          button?.focus();
        }
      }
    });
  }
  for (const root of roots) {
    const button = root.querySelector(".caller-id-queue-button");
    const panel = root.querySelector(".caller-id-queue-panel");
    const list = root.querySelector(".caller-id-queue-list, .parallel-lines-list");
    button?.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!panel) return;
      const open = panel.hidden;
      if (open) openPanel(panel, button);
      else closePanel(panel, button);
    });
    list?.addEventListener("click", (event) => {
      const option = event.target.closest(".parallel-lines-option");
      if (!option || option.disabled) return;
      event.stopPropagation();
      const lines = Number(option.dataset.lines);
      if (!lines) return;
      closePanel(panel, button);
      void chooseParallelDialLines(lines);
    });
  }
}

export function dialerCallerIdQueueRoot() {
  return dialerEl("dialerCallerIdQueueMenu");
}