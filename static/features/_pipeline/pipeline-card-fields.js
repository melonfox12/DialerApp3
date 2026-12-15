import { postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { formatPhoneNumber } from "../../_core/phone.js";
import { showToast } from "../../_core/notify.js";
import { render } from "../../core.js";
import { mountPipelineTagEditors } from "./pipeline-card-tags.js";

export function pipelineCardMissingRequired(lead) {
  const missing = [];
  if (!String(lead?.decision_maker || "").trim()) missing.push("decision_maker");
  if (!String(lead?.next_action_date || "").trim()) missing.push("next_action_date");
  return missing;
}

function stopCardBubble(node) {
  for (const eventName of ["click", "mousedown", "pointerdown"]) {
    node.addEventListener(eventName, (event) => event.stopPropagation());
  }
  node.addEventListener("dragstart", (event) => event.stopPropagation());
}

async function persistFields(lead, payload, anchor) {
  try {
    if (anchor) anchor.disabled = true;
    const result = await postJson(`/api/leads/${encodeURIComponent(lead.id)}/fields`, payload);
    await applyMutationPayload(result);
    render();
  } catch (error) {
    showToast(error.message || "Could not save", true);
  } finally {
    if (anchor) anchor.disabled = false;
  }
}

function fieldLabel(text, required) {
  const label = document.createElement("label");
  label.className = "pipeline-card-field-label";
  label.textContent = required ? `${text} *` : text;
  return label;
}

export function mountPipelineCardFields(lead, freshLead, host) {
  host.replaceChildren();
  const wrap = document.createElement("div");
  wrap.className = "pipeline-card-fields";

  const missing = new Set(pipelineCardMissingRequired(freshLead()));
  if (missing.size) {
    const banner = document.createElement("p");
    banner.className = "pipeline-card-required-banner";
    banner.textContent = "Fill required fields when you can: decision maker and next action date.";
    wrap.append(banner);
  }

  const saveRow = (payload, anchor) => persistFields(freshLead(), payload, anchor);

  const tagHost = document.createElement("div");
  tagHost.className = "pipeline-card-tag-editors-host";
  mountPipelineTagEditors(tagHost, freshLead(), {
    onSave: (payload, anchor) => saveRow(payload, anchor),
    stopBubble: stopCardBubble,
  });

  const dmRow = document.createElement("div");
  dmRow.className = "pipeline-card-field-row";
  const dmName = document.createElement("input");
  dmName.type = "text";
  dmName.className = "pipeline-card-field-input";
  dmName.placeholder = "Decision maker name";
  dmName.value = lead.decision_maker || "";
  dmName.setAttribute("aria-label", "Decision maker");
  if (missing.has("decision_maker")) dmName.classList.add("pipeline-field-required-empty");
  const dmTitle = document.createElement("input");
  dmTitle.type = "text";
  dmTitle.className = "pipeline-card-field-input";
  dmTitle.placeholder = "Title";
  dmTitle.value = lead.decision_maker_title || "";
  dmTitle.setAttribute("aria-label", "Decision maker title");
  dmRow.append(fieldLabel("Decision maker", true), dmName, dmTitle);
  const flushDm = () => {
    saveRow({ decision_maker: dmName.value, decision_maker_title: dmTitle.value }, dmName);
  };
  dmName.addEventListener("change", flushDm);
  dmTitle.addEventListener("change", flushDm);
  stopCardBubble(dmName);
  stopCardBubble(dmTitle);

  const lineRow = document.createElement("div");
  lineRow.className = "pipeline-card-field-row";
  const directLine = document.createElement("input");
  directLine.type = "tel";
  directLine.className = "pipeline-card-field-input";
  directLine.placeholder = "Direct line";
  directLine.value = lead.direct_line ? formatPhoneNumber(lead.direct_line) : "";
  directLine.setAttribute("aria-label", "Direct line");
  const sourceInput = document.createElement("input");
  sourceInput.type = "text";
  sourceInput.className = "pipeline-card-field-input";
  sourceInput.placeholder = "Lead Engine source";
  sourceInput.value = lead.source || "";
  sourceInput.setAttribute("aria-label", "Lead Engine source");
  lineRow.append(fieldLabel("Direct line · Lead Engine source", false), directLine, sourceInput);
  const flushLine = () => saveRow({ direct_line: directLine.value, source: sourceInput.value }, directLine);
  directLine.addEventListener("change", flushLine);
  sourceInput.addEventListener("change", flushLine);
  for (const node of [directLine, sourceInput]) stopCardBubble(node);

  const projectRow = document.createElement("div");
  projectRow.className = "pipeline-card-field-row";
  const projectName = document.createElement("input");
  projectName.type = "text";
  projectName.className = "pipeline-card-field-input";
  projectName.placeholder = "Project name";
  projectName.value = lead.project_name || "";
  const street = document.createElement("input");
  street.type = "text";
  street.className = "pipeline-card-field-input";
  street.placeholder = "Street address";
  street.value = lead.street || "";
  const city = document.createElement("input");
  city.type = "text";
  city.className = "pipeline-card-field-input pipeline-card-field-city";
  city.placeholder = "City";
  city.value = lead.city || "";
  const state = document.createElement("input");
  state.type = "text";
  state.className = "pipeline-card-field-input pipeline-card-field-state";
  state.placeholder = "ST";
  state.value = lead.state || "";
  const zip = document.createElement("input");
  zip.type = "text";
  zip.className = "pipeline-card-field-input pipeline-card-field-zip";
  zip.placeholder = "ZIP";
  zip.value = lead.zip || "";
  projectRow.append(fieldLabel("Project name & address", false), projectName, street, city, state, zip);
  const flushProject = () => {
    saveRow({
      project_name: projectName.value,
      street: street.value,
      city: city.value,
      state: state.value,
      zip: zip.value,
    }, projectName);
  };
  for (const input of [projectName, street, city, state, zip]) {
    input.addEventListener("change", flushProject);
    stopCardBubble(input);
  }

  const turnoverRow = document.createElement("div");
  turnoverRow.className = "pipeline-card-field-row";
  const turnover = document.createElement("input");
  turnover.type = "date";
  turnover.className = "pipeline-card-field-input";
  turnover.value = String(lead.expected_turnover_date || "").slice(0, 10);
  turnover.setAttribute("aria-label", "Expected turnover date");
  turnoverRow.append(fieldLabel("Expected turnover", false), turnover);
  turnover.addEventListener("change", () => {
    saveRow({ expected_turnover_date: turnover.value || null }, turnover);
  });
  stopCardBubble(turnover);

  const nextRow = document.createElement("div");
  nextRow.className = "pipeline-card-field-row";
  const nextAction = document.createElement("input");
  nextAction.type = "text";
  nextAction.className = "pipeline-card-field-input";
  nextAction.placeholder = "Next action";
  nextAction.value = lead.next_action || "";
  const nextDate = document.createElement("input");
  nextDate.type = "date";
  nextDate.className = "pipeline-card-field-input";
  nextDate.value = String(lead.next_action_date || "").slice(0, 10);
  if (missing.has("next_action_date")) nextDate.classList.add("pipeline-field-required-empty");
  nextRow.append(fieldLabel("Next action · date", true), nextAction, nextDate);
  const flushNext = () => {
    saveRow({ next_action: nextAction.value, next_action_date: nextDate.value || null }, nextDate);
  };
  nextAction.addEventListener("change", flushNext);
  nextDate.addEventListener("change", flushNext);
  stopCardBubble(nextAction);
  stopCardBubble(nextDate);

  const scopeRow = document.createElement("div");
  scopeRow.className = "pipeline-card-field-row";
  const scope = document.createElement("textarea");
  scope.className = "pipeline-card-field-textarea";
  scope.rows = 3;
  scope.placeholder = "Phases, square footage, call notes…";
  scope.value = lead.scope_notes || "";
  scope.setAttribute("aria-label", "Scope notes");
  scopeRow.append(fieldLabel("Scope notes", false), scope);
  scope.addEventListener("change", () => saveRow({ scope_notes: scope.value }, scope));
  stopCardBubble(scope);

  wrap.append(tagHost, dmRow, lineRow, projectRow, turnoverRow, nextRow, scopeRow);
  host.append(wrap);
  stopCardBubble(wrap);
}