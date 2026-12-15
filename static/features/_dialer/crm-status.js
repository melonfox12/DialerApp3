import { postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { state } from "../../_core/state.js";
import { dialerEls, leavesQueueForGood } from "../../_core/format.js";
import { errorText, showToast } from "../../_core/notify.js";
import { render } from "../../core.js";
import { nextProspectLabel, queueProspect } from "./queue.js";
import { openCallbackPicker } from "./callback-picker.js";

const vocabulary = JSON.parse(document.getElementById("vocabulary")?.textContent || "{}");
const MOVED_UP_DISPOSITION = vocabulary.movedUpDisposition || "moved_up";
const CALLBACK_DISPOSITION = "callback";
const DISQUALIFIED_DISPOSITION = "disqualified";

const DISPOSITION_STATUS = {
  callback: "dialed",
  no_answer: "dialed",
  [MOVED_UP_DISPOSITION]: "moved_up",
  moved_up: "moved_up",
  disqualified: "disqualified",
};

const PRIMARY_OUTCOMES = [
  {
    disposition: CALLBACK_DISPOSITION,
    label: "Callback (timer)",
    className: "outcome-btn outcome-btn-engaged",
    needsPicker: true,
  },
  {
    disposition: MOVED_UP_DISPOSITION,
    label: "Moved up (qualified)",
    className: "outcome-btn outcome-btn-booked",
  },
  {
    disposition: DISQUALIFIED_DISPOSITION,
    label: "Disqualified",
    className: "outcome-btn outcome-btn-disqualified",
  },
];

let saving = false;

function buildButton(item, lead) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = item.className;
  if (item.disposition) {
    button.dataset.disposition = item.disposition;
    const outcomeStatus = DISPOSITION_STATUS[item.disposition] || "disqualified";
    button.disabled = !lead || saving || leavesQueueForGood(lead, outcomeStatus);
    if (item.needsPicker) button.dataset.needsPicker = "true";
  }
  button.textContent = item.label;
  return button;
}

export function bindCrmStatus() {
  for (const root of dialerEls("crmStatusButtons")) {
    root.addEventListener("click", (event) => {
      const button = event.target.closest("[data-disposition]");
      if (!button || saving) return;
      const lead = queueProspect();
      if (!lead) return;
      const disposition = String(button.dataset.disposition || "").trim();
      if (!disposition) return;
      if (button.dataset.needsPicker === "true") {
        openCallbackPicker({
          lead,
          button,
          confirm: async ({ iso }) => {
            await saveDisposition(lead, disposition, button.textContent, iso);
          },
        });
        return;
      }
      saveDisposition(lead, disposition, button.textContent);
    });
  }
}

export function renderCrmStatus() {
  const lead = queueProspect();
  const label = lead ? nextProspectLabel(lead) : "No prospect in the queue";

  const primaryRow = document.createElement("div");
  primaryRow.className = "crm-outcome-buttons-primary";
  primaryRow.append(...PRIMARY_OUTCOMES.map((item) => buildButton(item, lead)));

  for (const target of dialerEls("crmStatusTarget")) target.textContent = label;
  for (const root of dialerEls("crmStatusButtons")) {
    root.replaceChildren(primaryRow);
  }
}

async function saveDisposition(lead, disposition, label, scheduledUntil) {
  saving = true;
  renderCrmStatus();
  const name = nextProspectLabel(lead);
  try {
    const body = { disposition };
    if (scheduledUntil) body.scheduled_until = scheduledUntil;
    const result = await postJson(`/api/leads/${encodeURIComponent(lead.id)}/status`, body);
    await applyMutationPayload(result);
    if (result.pipeline_toast) showToast(result.pipeline_toast);
    else if (disposition === "no_answer") showToast(`No answer — callback timer started for ${name}`);
    else if (disposition === CALLBACK_DISPOSITION) showToast(`${name}: Callback (timer) scheduled`);
    else if (disposition === MOVED_UP_DISPOSITION) showToast(`${name}: Moved up — pipeline set to Right person`);
    else if (disposition === DISQUALIFIED_DISPOSITION) showToast(`${name}: Disqualified — pipeline set to Lost / Not a fit`);
    else showToast(`${name}: ${label}`);
  } catch (error) {
    showToast(errorText(error, "Could not save the call disposition."), true);
  } finally {
    saving = false;
    render();
  }
}