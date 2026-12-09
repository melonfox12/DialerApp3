import { postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { openCallbackPicker } from "../_dialer/callback-picker.js";
import { showToast } from "../../_core/notify.js";
import { render } from "../../core.js";
import { QUOTE_LOST_REASONS } from "./pipeline-constants.js";

async function runAction(leadId, action, payload = {}) {
  const result = await postJson(`/api/leads/${encodeURIComponent(leadId)}/pipeline-action`, {
    action,
    ...payload,
  });
  await applyMutationPayload(result);
  render();
  return result.lead;
}

export function pipelineActionsForLead(lead) {
  if (!lead || lead.archived_at) {
    return [{ action: "unarchive", label: "Unarchive" }];
  }
  const status = String(lead.pipeline_status || "lead").trim();
  const actions = [];
  if (status === "site_walk_booked") {
    actions.push({ action: "walk_done", label: "Walk Done" });
    actions.push({ action: "reschedule_walk", label: "Reschedule Walk", picker: "datetime" });
  }
  if (status === "estimating") {
    actions.push({ action: "quote_sent", label: "Quote Sent" });
  }
  if (status === "quote_sent") {
    actions.push({ action: "quote_followed_up", label: "Followed Up" });
    actions.push({ action: "quote_accepted", label: "Quote Accepted" });
    actions.push({ action: "quote_lost", label: "Quote Lost", picker: "lost_reason" });
  }
  return actions;
}

function lostReasonPick() {
  return new Promise((resolve) => {
    const value = window.prompt(
      `Lost reason:\n${QUOTE_LOST_REASONS.map((item, index) => `${index + 1}. ${item}`).join("\n")}\n\nEnter reason text:`,
      "Price",
    );
    resolve(value);
  });
}

export async function executePipelineAction(lead, spec, anchor) {
  try {
    if (spec.picker === "datetime") {
      openCallbackPicker({
        lead,
        button: anchor,
        confirm: async ({ iso }) => {
          await runAction(lead.id, "reschedule_walk", { site_walk_at: iso });
          showToast("Walk rescheduled");
        },
      });
      return;
    }
    if (spec.picker === "lost_reason") {
      const reason = await lostReasonPick();
      if (!reason) return;
      await runAction(lead.id, "quote_lost", { lost_reason: reason.trim() });
      showToast("Quote marked lost");
      return;
    }
    await runAction(lead.id, spec.action);
    showToast(spec.label);
  } catch (error) {
    showToast(error.message || "Action failed", true);
  }
}

export function mountPipelineActionRow(lead, host) {
  host.replaceChildren();
  const row = document.createElement("div");
  row.className = "pipeline-card-actions";
  for (const spec of pipelineActionsForLead(lead)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button button-quiet pipeline-card-action-btn";
    button.textContent = spec.label;
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      executePipelineAction(lead, spec, button);
    });
    row.append(button);
  }
  if (row.childElementCount) host.append(row);
}