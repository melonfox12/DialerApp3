import { postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { state } from "../../_core/state.js";
import { dialerEls, leavesQueueForGood } from "../../_core/format.js";
import { errorText, showToast } from "../../_core/notify.js";
import { render } from "../../core.js";
import { nextProspectLabel, queueProspect } from "./queue.js";
import { openCallbackPicker } from "./callback-picker.js";

const vocabulary = JSON.parse(document.getElementById("vocabulary")?.textContent || "{}");
const SITE_WALK_BOOKED = vocabulary.siteWalkBookedDisposition || "site_walk_booked";
const CALLBACK_DISPOSITION = "callback";

const DISPOSITION_STATUS = {
  callback: "dialed",
  no_answer: "dialed",
  disqualified: "closed",
  wrong_number: "closed",
  quote_sent: "contact_engaged",
  [SITE_WALK_BOOKED]: "booked",
  booked: "booked",
};

const PRIMARY_OUTCOMES = [
  { disposition: CALLBACK_DISPOSITION, label: "Callback", className: "outcome-btn outcome-btn-engaged", needsPicker: true },
  { disposition: "no_answer", label: "No answer", className: "outcome-btn outcome-btn-no-answer" },
  { disposition: "disqualified", label: "Disqualified", className: "outcome-btn outcome-btn-disqualified" },
  { disposition: "wrong_number", label: "Wrong number", className: "outcome-btn outcome-btn-disqualified" },
];

const BOOKED_OUTCOME = {
  disposition: SITE_WALK_BOOKED,
  label: "Site Walk Booked",
  className: "outcome-btn outcome-btn-booked outcome-btn-booked-hero",
  needsPicker: true,
};

let saving = false;

function buildButton(item, lead) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = item.className;
  if (item.disposition) {
    button.dataset.disposition = item.disposition;
    const outcomeStatus = DISPOSITION_STATUS[item.disposition] || "closed";
    button.disabled = !lead || saving || leavesQueueForGood(lead, outcomeStatus);
    if (item.disposition === SITE_WALK_BOOKED && lead?.status === "booked") button.disabled = true;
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

  const bookedRow = document.createElement("div");
  bookedRow.className = "crm-outcome-buttons-booked";
  bookedRow.append(buildButton(BOOKED_OUTCOME, lead));

  for (const target of dialerEls("crmStatusTarget")) target.textContent = label;
  for (const root of dialerEls("crmStatusButtons")) {
    root.replaceChildren(primaryRow, bookedRow);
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
    else if (disposition === "no_answer") showToast(`No answer — added to callback list for ${name}`);
    else if (disposition === SITE_WALK_BOOKED) showToast(`${name}: Site walk booked!`);
    else if (disposition === CALLBACK_DISPOSITION) showToast(`${name}: Callback scheduled`);
    else if (disposition === "disqualified") showToast(`${name} marked disqualified`);
    else if (disposition === "wrong_number") showToast(`${name} tagged wrong number`);
    else showToast(`${name}: ${label}`);
  } catch (error) {
    showToast(errorText(error, "Could not save the call disposition."), true);
  } finally {
    saving = false;
    render();
  }
}