import { postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { state, S } from "../../_core/state.js";
import {
  PIPELINE_BOOKED_STEP,
  PIPELINE_FOLLOW_UP_STEP,
  PIPELINE_NEW_STEP,
  PIPELINE_NO_ANSWER_STEP,
  PIPELINE_DIALED_STEP,
  PIPELINE_LOCKED_STEP_KEYS,
  PIPELINE_SEND_INFO_STEP,
  LAST_CALL_DISPOSITION_FIELD,
  getPipelineStepKeys,
  getPipelineSteps,
  byId,
  callbackCountdown,
  initials,
  pipelineCountdown,
  pipelineReadyAt,
} from "../../_core/format.js";

const LEGACY_PIPELINE_STEP_MAP = {
  dialed: PIPELINE_NO_ANSWER_STEP,
  call_1: PIPELINE_FOLLOW_UP_STEP,
  email_1: PIPELINE_FOLLOW_UP_STEP,
  linkedin_add: PIPELINE_FOLLOW_UP_STEP,
  call_2: PIPELINE_FOLLOW_UP_STEP,
  email_2: PIPELINE_FOLLOW_UP_STEP,
  linkedin_message: PIPELINE_FOLLOW_UP_STEP,
  call_3: PIPELINE_FOLLOW_UP_STEP,
  email_3: PIPELINE_FOLLOW_UP_STEP,
  any_channel: PIPELINE_FOLLOW_UP_STEP,
  qualified: PIPELINE_FOLLOW_UP_STEP,
};
import { renderTranscriptEntries } from "../../_core/transcript.js";
import { formatPhoneNumber } from "../../_core/phone.js";
import {
  leadNotes,
  leadMarketingTouches,
  persistLeadNotes,
  persistMarketingTouches,
  touchTimestampFromDateInput,
} from "../../_core/notes.js";
import { showToast } from "../../_core/notify.js";
import { setDashboardTab } from "../../_core/navigation.js";
import { render } from "../../core.js";
import {
  columnOverdueCount,
  daysInStatusBadge,
  dueToneClass,
  formatDueLabel,
  sortPipelineCards,
} from "./card-next-action.js";
import { mountPipelineActionRow } from "./pipeline-actions-ui.js";
import { pipelineDragNeedsPicker, promptPipelineDragFields } from "./pipeline-drag-picker.js";
import { mountPipelineCardFields } from "./pipeline-card-fields.js";
import { mountPipelineTagPills } from "./pipeline-card-tags.js";
import { openLeadDetail } from "../_prospects/lead-detail.js";

let draggedLeadId = null;
let lastPipelineBoardSignature = null;

const PIPELINE_CARD_STATE_CLASSES = [
  "pipeline-card-state-ready",
  "pipeline-card-state-callback-ready",
  "pipeline-card-state-waiting",
  "pipeline-card-state-disqualified",
  "pipeline-card-state-booked",
];

function openPipelinePanelIds(className) {
  return new Set(
    [...document.querySelectorAll(`${className}[open]`)]
      .map((node) => node.closest(".pipeline-card")?.dataset.leadId)
      .filter(Boolean),
  );
}

const MARKETING_TOUCH_KINDS = [
  { key: "called", label: "Called", tone: "called" },
  { key: "emailed", label: "Emailed", tone: "emailed" },
  { key: "linkedin", label: "LinkedIn", tone: "linkedin" },
  { key: "mailed", label: "Mailed", tone: "mailed" },
];

function touchKindDef(key) {
  return MARKETING_TOUCH_KINDS.find((item) => item.key === key) || {
    key,
    label: key,
    tone: "default",
  };
}

function formatTouchDateLine(at) {
  const d = new Date(at);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function buildMarketingTouchesSection(lead, freshLead, touchesOpen) {
  const details = document.createElement("details");
  details.className = "pipeline-card-touches pipeline-card-touches-inner";
  details.open = touchesOpen;

  const touchCount = leadMarketingTouches(lead).length;
  const summary = document.createElement("summary");
  summary.textContent = touchCount ? `Touches · ${touchCount}` : "Touches";

  const body = document.createElement("div");
  body.className = "pipeline-card-touches-body";

  const controls = document.createElement("div");
  controls.className = "pipeline-touch-controls";

  const dateWrap = document.createElement("div");
  dateWrap.className = "pipeline-touch-date-wrap";
  const dateLabel = document.createElement("span");
  dateLabel.className = "pipeline-touch-date-label";
  dateLabel.textContent = "Touch date";
  const dateInput = document.createElement("input");
  dateInput.type = "date";
  dateInput.className = "pipeline-touch-date-input";
  const today = new Date();
  dateInput.value = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  dateWrap.append(dateLabel, dateInput);

  const addRow = document.createElement("div");
  addRow.className = "pipeline-touch-add-row";
  for (const kind of MARKETING_TOUCH_KINDS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `pipeline-touch-add-btn pipeline-touch-kind-${kind.tone}`;
    btn.textContent = kind.label;
    btn.title = `Add ${kind.label} on selected date`;
    btn.addEventListener("click", async (event) => {
      event.stopPropagation();
      const at = touchTimestampFromDateInput(dateInput.value);
      const current = [...leadMarketingTouches(freshLead()), { kind: kind.key, at }];
      const ok = await persistMarketingTouches(freshLead(), current, btn);
      if (ok) render();
    });
    stopCardBubble(btn);
    addRow.append(btn);
  }

  controls.append(dateWrap, addRow);

  const timeline = document.createElement("div");
  timeline.className = "pipeline-touch-timeline-list";
  timeline.setAttribute("aria-live", "polite");

  const orderedForDisplay = (() => {
    const raw = leadMarketingTouches(freshLead());
    return raw
      .map((touch, storageIndex) => ({ touch, storageIndex }))
      .sort((a, b) => a.touch.at - b.touch.at);
  })();

  if (!orderedForDisplay.length) {
    const empty = document.createElement("p");
    empty.className = "pipeline-touch-timeline-empty";
    empty.textContent = "No touches logged. Pick a date and tap a channel above.";
    timeline.append(empty);
  } else {
    for (let index = 0; index < orderedForDisplay.length; index += 1) {
      const { touch, storageIndex } = orderedForDisplay[index];
      const def = touchKindDef(touch.kind);
      const step = document.createElement("div");
      step.className = "pipeline-touch-timeline-step";

      const node = document.createElement("button");
      node.type = "button";
      node.className = `pipeline-touch-node pipeline-touch-kind-${def.tone}`;
      const labelEl = document.createElement("span");
      labelEl.className = "pipeline-touch-node-label";
      labelEl.textContent = def.label;
      const dateEl = document.createElement("span");
      dateEl.className = "pipeline-touch-node-date";
      dateEl.textContent = formatTouchDateLine(touch.at);
      node.append(labelEl, dateEl);
      node.title = `${def.label} — ${formatTouchDateLine(touch.at)} · click to remove`;
      node.addEventListener("click", async (event) => {
        event.stopPropagation();
        const raw = leadMarketingTouches(freshLead());
        const next = raw.filter((_, j) => j !== storageIndex);
        const ok = await persistMarketingTouches(freshLead(), next, node);
        if (ok) render();
      });
      stopCardBubble(node);
      step.append(node);

      if (index < orderedForDisplay.length - 1) {
        const connector = document.createElement("span");
        connector.className = "pipeline-touch-connector";
        connector.setAttribute("aria-hidden", "true");
        step.append(connector);
      }
      timeline.append(step);
    }
  }

  body.append(controls, timeline);
  details.append(summary, body);
  stopCardBubble(details);
  stopCardBubble(summary);
  stopCardBubble(body);
  stopCardBubble(controls);
  stopCardBubble(dateInput);
  return details;
}

function pipelineStepsNow() {
  return getPipelineSteps();
}

function pipelineStepIndex(stepKey) {
  const index = pipelineStepsNow().findIndex((item) => item.key === stepKey);
  return index >= 0 ? index : -1;
}

function isForwardPipelineMove(fromStep, toStep) {
  const from = pipelineStepIndex(fromStep);
  const to = pipelineStepIndex(toStep);
  if (from < 0 || to < 0) return false;
  return to > from;
}

function forwardMoveBlocked(lead, fromStep, toStep) {
  if (!isForwardPipelineMove(fromStep, toStep)) return false;
  return pipelineCardVisualState(lead, fromStep) === "waiting";
}

function isWaitingForNextPipelineStep(lead, step, now = Date.now()) {
  if (step !== PIPELINE_NO_ANSWER_STEP || lead?.status !== "dialed" || !lead.scheduled_until) {
    return false;
  }
  const callbackDue = Date.parse(lead.scheduled_until);
  return !Number.isNaN(callbackDue) && now < callbackDue;
}

export function pipelineCardVisualState(lead, step, now = Date.now()) {
  const status = lead?.status;
  if (status === "closed") return "disqualified";
  if (status === "booked") return "booked";
  if (status === "proposal_sent") return "ready";
  if ((status === "dialed" || status === "contact_engaged" || status === "qualified") && isWaitingForNextPipelineStep(lead, step, now)) {
    return "waiting";
  }
  if (status === "dialed") return "callback-ready";
  if (status === "contact_engaged" || status === "qualified") return "ready";
  return "waiting";
}

function pipelineTimerLabel(lead, step, enteredAt, now = Date.now()) {
  if (step === PIPELINE_NO_ANSWER_STEP && lead.status === "dialed") {
    if (!lead.scheduled_until) return "Callback — ready to dial";
    const due = Date.parse(lead.scheduled_until);
    if (Number.isNaN(due)) return "Callback — ready to dial";
    if (now >= due) return "Callback — ready to dial";
    return `Callback ${callbackCountdown(lead.scheduled_until, now)}`;
  }
  return pipelineCountdown(step, enteredAt, now);
}

function applyPipelineCardState(card, lead, step, now = Date.now()) {
  const visual = pipelineCardVisualState(lead, step, now);
  card.classList.remove(...PIPELINE_CARD_STATE_CLASSES);
  card.classList.add(`pipeline-card-state-${visual}`);
  card.dataset.pipelineVisualState = visual;
}

function openProspectInTable(lead) {
  const search = byId("searchInput");
  if (search) search.value = lead.contact_name || lead.phone || "";
  setDashboardTab("prospects");
  render();
}

function stopCardBubble(node) {
  for (const eventName of ["click", "mousedown", "pointerdown"]) {
    node.addEventListener(eventName, (event) => event.stopPropagation());
  }
  node.addEventListener("dragstart", (event) => event.stopPropagation());
}

function sendInfoEnteredAt(lead) {
  const history = lead.status_history || [];
  for (let index = history.length - 1; index >= 0; index -= 1) {
    if (history[index].to_status === "contact_engaged") return history[index].changed_at;
  }
  return lead.created_at || null;
}

function callbackEnteredAt(lead) {
  const history = lead.status_history || [];
  for (let index = history.length - 1; index >= 0; index -= 1) {
    if (history[index].to_status === "dialed") return history[index].changed_at;
  }
  return lead.scheduled_until || lead.created_at || null;
}

export function effectivePipelineStep(lead) {
  if (!lead || lead.archived_at) return null;
  if (lead.status === "closed" && lead.archived_at) return null;
  const stored = String(lead.pipeline_status || "").trim();
  if (LEGACY_PIPELINE_STEP_MAP[stored]) return LEGACY_PIPELINE_STEP_MAP[stored];
  if (getPipelineStepKeys().includes(stored)) return stored;
  return PIPELINE_NEW_STEP;
}

export function pipelineStepEnteredAt(lead, step) {
  const storedStep = String(lead.pipeline_step || "").trim();
  if (storedStep === step && lead.pipeline_step_entered_at) {
    return lead.pipeline_step_entered_at;
  }
  const history = lead.pipeline_history || [];
  for (let index = history.length - 1; index >= 0; index -= 1) {
    if (history[index].step === step) return history[index].entered_at;
  }
  if (step === PIPELINE_FOLLOW_UP_STEP && (lead.status === "contact_engaged" || lead.status === "qualified")) {
    return sendInfoEnteredAt(lead);
  }
  if (step === PIPELINE_NO_ANSWER_STEP && lead.status === "dialed") {
    return callbackEnteredAt(lead);
  }
  return null;
}

function pipelineLeads() {
  return state.leads.filter((lead) => !lead.archived_at && effectivePipelineStep(lead) !== null);
}

function pipelineClosedLeads() {
  return state.leads.filter((lead) => lead.status === "closed");
}

function isWrongNumberLead(lead) {
  return String(lead[LAST_CALL_DISPOSITION_FIELD] || "").trim() === "wrong_number";
}

export function pipelineBoardSignature() {
  const rev = String(state.pipeline_revision ?? "");
  const closedSig = pipelineClosedLeads().map((lead) => [
    lead.id,
    lead.status,
    lead[LAST_CALL_DISPOSITION_FIELD],
    leadNotes(lead),
  ].join("|")).join("\n");
  return [rev, "closed:", closedSig, ...pipelineLeads().map((lead) => {
    const step = effectivePipelineStep(lead) || "";
    const touches = leadMarketingTouches(lead)
      .map((t) => `${t.kind}:${t.at}`)
      .join(";");
    return [
      lead.id,
      lead.status,
      step,
      lead.pipeline_step_entered_at,
      lead.scheduled_until,
      lead[LAST_CALL_DISPOSITION_FIELD],
      pipelineStepEnteredAt(lead, step),
      leadNotes(lead),
      lead.decision_maker,
      lead.decision_maker_title,
      lead.direct_line,
      lead.project_name,
      lead.expected_turnover_date,
      lead.scope_notes,
      lead.next_action,
      lead.next_action_date,
      lead.source,
      lead.lead_tier,
      lead.town,
      lead.buyer_type,
      lead.transcript?.length || 0,
      touches,
    ].join("|");
  })].join("\n");
}

function pipelineBoardBusy() {
  if (document.activeElement?.closest?.(".pipeline-card-notes-editor")) return true;
  if (document.activeElement?.closest?.(".pipeline-touch-date-input")) return true;
  if (document.activeElement?.closest?.(".pipeline-card-fields")) return true;
  return false;
}

function sortLeadsInStep(leads) {
  return sortPipelineCards(leads);
}

function buildCard(lead, step, cardOpen, notesOpen, transcriptOpen, touchesOpen) {
  const card = document.createElement("article");
  card.className = "pipeline-card";
  card.draggable = true;
  card.dataset.leadId = lead.id;
  card.dataset.pipelineStep = step;
  card.setAttribute("role", "listitem");

  const enteredAt = pipelineStepEnteredAt(lead, step);
  const readyAt = pipelineReadyAt(step, enteredAt);
  if (readyAt) card.dataset.pipelineReadyAt = readyAt;
  applyPipelineCardState(card, lead, step);

  const freshLead = () => state.leads.find((item) => item.id === lead.id) || lead;

  const expand = document.createElement("details");
  expand.className = "pipeline-card-expand";
  expand.open = cardOpen;

  const summaryRow = document.createElement("summary");
  summaryRow.className = "pipeline-card-summary";

  const avatar = document.createElement("span");
  avatar.className = "pipeline-card-avatar";
  avatar.textContent = initials(lead.contact_name || lead.company);

  const headText = document.createElement("div");
  headText.className = "pipeline-card-head-text";

  const title = document.createElement("strong");
  title.className = "pipeline-card-title";
  title.textContent = lead.contact_name || lead.company || "Prospect";
  title.tabIndex = 0;
  title.setAttribute("role", "button");
  title.addEventListener("click", (event) => {
    event.stopPropagation();
    openLeadDetail(freshLead());
  });
  title.addEventListener("dblclick", (event) => {
    event.stopPropagation();
    openProspectInTable(lead);
  });
  title.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openProspectInTable(lead);
    }
  });

  const tagHost = document.createElement("div");
  tagHost.className = "pipeline-card-tags-host";
  mountPipelineTagPills(tagHost, freshLead());

  headText.append(title, tagHost);
  summaryRow.append(avatar, headText);
  stopCardBubble(avatar);
  stopCardBubble(headText);
  stopCardBubble(title);
  stopCardBubble(tagHost);

  const inner = document.createElement("div");
  inner.className = "pipeline-card-inner";

  const body = document.createElement("div");
  body.className = "pipeline-card-body";
  const meta = document.createElement("span");
  meta.className = "pipeline-card-meta";
  meta.textContent = [lead.company, formatPhoneNumber(lead.phone)].filter(Boolean).join(" · ");
  body.append(meta);

  const action = document.createElement("span");
  action.className = "pipeline-card-next-action";
  action.textContent = lead.next_action || "";
  body.append(action);

  const due = document.createElement("span");
  due.className = `pipeline-card-due ${dueToneClass(lead)}`;
  due.textContent = formatDueLabel(lead);
  body.append(due);

  const badge = document.createElement("span");
  badge.className = "pipeline-card-days-in-status";
  badge.textContent = daysInStatusBadge(lead);
  body.append(badge);

  if (step === "walk_booked" && lead.site_walk_at) {
    const walk = document.createElement("span");
    walk.className = "pipeline-card-walk-at";
    const when = new Date(lead.site_walk_at);
    walk.textContent = Number.isNaN(when.getTime())
      ? ""
      : `Walk ${when.toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}`;
    body.append(walk);
  }

  const timer = document.createElement("span");
  timer.className = "pipeline-card-timer";
  timer.dataset.pipelineTimer = "true";
  timer.textContent = pipelineTimerLabel(lead, step, enteredAt);
  if (step === PIPELINE_NO_ANSWER_STEP && lead.status === "dialed" && lead.scheduled_until) {
    timer.dataset.callbackUntil = lead.scheduled_until;
    timer.dataset.callbackPrefix = "Callback ";
  }

  const entered = document.createElement("time");
  entered.className = "pipeline-card-entered";
  if (enteredAt) {
    entered.dateTime = enteredAt;
    const stamp = new Date(enteredAt);
    if (!Number.isNaN(stamp.getTime())) {
      entered.textContent = `In step ${stamp.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })}`;
    }
  }

  const notesText = leadNotes(lead);
  const notesDetails = document.createElement("details");
  notesDetails.className = "pipeline-card-notes pipeline-card-notes-inner";
  notesDetails.open = notesOpen;
  const notesSummary = document.createElement("summary");
  notesSummary.textContent = notesText ? "Notes" : "Notes (empty)";

  const notesContent = document.createElement("div");
  notesContent.className = "pipeline-card-notes-content";

  const notesView = document.createElement("p");
  notesView.className = "pipeline-card-notes-body";
  notesView.textContent = notesText || "No notes yet.";

  const notesActions = document.createElement("div");
  notesActions.className = "pipeline-card-notes-actions";

  const editButton = document.createElement("button");
  editButton.type = "button";
  editButton.className = "button button-quiet pipeline-card-notes-edit";
  editButton.textContent = "Edit";

  const clearEditor = () => {
    for (const node of notesContent.querySelectorAll(".pipeline-card-notes-editor, .pipeline-card-notes-edit-actions")) {
      node.remove();
    }
  };

  const showReadNotes = () => {
    clearEditor();
    const text = leadNotes(freshLead());
    notesView.textContent = text || "No notes yet.";
    notesSummary.textContent = text ? "Notes" : "Notes (empty)";
    notesView.hidden = false;
    editButton.hidden = false;
  };

  const startEditNotes = () => {
    clearEditor();
    notesView.hidden = true;
    editButton.hidden = true;

    const editor = document.createElement("textarea");
    editor.className = "pipeline-card-notes-editor";
    editor.value = leadNotes(freshLead());
    editor.rows = 3;
    editor.placeholder = "Add notes…";
    editor.setAttribute("aria-label", `Notes for ${lead.contact_name || lead.company || "prospect"}`);

    const editActions = document.createElement("div");
    editActions.className = "pipeline-card-notes-edit-actions";

    const saveButton = document.createElement("button");
    saveButton.type = "button";
    saveButton.className = "button button-primary";
    saveButton.textContent = "Save";

    const cancelButton = document.createElement("button");
    cancelButton.type = "button";
    cancelButton.className = "button button-quiet";
    cancelButton.textContent = "Cancel";

    cancelButton.addEventListener("click", () => showReadNotes());
    saveButton.addEventListener("click", async () => {
      saveButton.disabled = true;
      cancelButton.disabled = true;
      const ok = await persistLeadNotes(freshLead(), editor.value, editor);
      if (ok) {
        showReadNotes();
        render();
      } else {
        saveButton.disabled = false;
        cancelButton.disabled = false;
      }
    });

    editActions.append(saveButton, cancelButton);
    notesContent.append(editor, editActions);
    stopCardBubble(editor);
    stopCardBubble(editActions);
    for (const button of [saveButton, cancelButton]) stopCardBubble(button);
    editor.focus();
  };

  editButton.addEventListener("click", () => startEditNotes());
  notesActions.append(editButton);
  notesContent.append(notesView, notesActions);

  notesDetails.addEventListener("toggle", () => {
    if (!notesDetails.open) showReadNotes();
  });

  notesDetails.append(notesSummary, notesContent);
  stopCardBubble(notesDetails);
  stopCardBubble(notesSummary);
  stopCardBubble(notesContent);
  stopCardBubble(notesView);
  stopCardBubble(notesActions);
  stopCardBubble(editButton);

  const transcriptCount = lead.transcript?.length || 0;
  const transcriptDetails = document.createElement("details");
  transcriptDetails.className = "pipeline-card-transcript pipeline-card-transcript-inner";
  transcriptDetails.open = transcriptOpen;
  const transcriptSummary = document.createElement("summary");
  transcriptSummary.textContent = transcriptCount
    ? `Call transcript · ${transcriptCount}`
    : "Call transcript (empty)";
  const transcriptBody = document.createElement("div");
  transcriptBody.className = "pipeline-card-transcript-body";
  renderTranscriptEntries(
    transcriptBody,
    lead.transcript || [],
    "No transcript has been captured for this prospect.",
  );
  transcriptDetails.append(transcriptSummary, transcriptBody);
  stopCardBubble(transcriptDetails);
  stopCardBubble(transcriptSummary);
  stopCardBubble(transcriptBody);

  const touchesDetails = buildMarketingTouchesSection(lead, freshLead, touchesOpen);

  const fieldsHost = document.createElement("div");
  fieldsHost.className = "pipeline-card-fields-host";
  mountPipelineCardFields(lead, freshLead, fieldsHost);
  stopCardBubble(fieldsHost);

  const actionsHost = document.createElement("div");
  actionsHost.className = "pipeline-card-actions-host";
  mountPipelineActionRow(freshLead(), actionsHost);
  stopCardBubble(actionsHost);

  inner.append(body, fieldsHost, actionsHost, timer, entered, transcriptDetails, notesDetails, touchesDetails);
  expand.append(summaryRow, inner);
  card.append(expand);
  stopCardBubble(expand);
  stopCardBubble(summaryRow);
  stopCardBubble(inner);

  card.addEventListener("dragstart", (event) => {
    if (event.target.closest(
      "textarea, button, a, input, select, .pipeline-card-fields, .pipeline-card-notes-inner, .pipeline-card-transcript-inner, .pipeline-card-touches-inner",
    )) {
      event.preventDefault();
      return;
    }
    draggedLeadId = lead.id;
    card.classList.add("is-dragging");
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", lead.id);
  });
  card.addEventListener("dragend", () => {
    draggedLeadId = null;
    card.classList.remove("is-dragging");
    for (const column of document.querySelectorAll(".pipeline-column")) {
      column.classList.remove("is-drop-target");
    }
  });
  return card;
}

function bindColumnDrop(column, stepKey) {
  column.addEventListener("dragover", (event) => {
    if (!draggedLeadId) return;
    const lead = state.leads.find((item) => item.id === draggedLeadId);
    const fromStep = lead ? effectivePipelineStep(lead) : null;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    column.classList.add("is-drop-target");
  });
  column.addEventListener("dragleave", (event) => {
    if (event.currentTarget.contains(event.relatedTarget)) return;
    column.classList.remove("is-drop-target");
  });
  column.addEventListener("drop", async (event) => {
    event.preventDefault();
    column.classList.remove("is-drop-target");
    const leadId = event.dataTransfer.getData("text/plain") || draggedLeadId;
    if (!leadId) return;
    const lead = state.leads.find((item) => item.id === leadId);
    if (!lead) return;
    const storedStep = String(lead.pipeline_step || "").trim();
    const previous = effectivePipelineStep(lead);
    if (previous === stepKey && storedStep === stepKey) return;
    if (!storedStep && stepKey === PIPELINE_FOLLOW_UP_STEP && previous === PIPELINE_FOLLOW_UP_STEP && lead.status === "contact_engaged") {
      return;
    }
    if (stepKey === PIPELINE_NO_ANSWER_STEP && lead.status === "dialed" && previous === PIPELINE_NO_ANSWER_STEP) {
      return;
    }
    const fromStep = effectivePipelineStep(lead);
    column.classList.add("is-saving");
    try {
      let extra = {};
      if (pipelineDragNeedsPicker(stepKey)) {
        const picked = await promptPipelineDragFields(stepKey);
        if (picked === null) return;
        extra = picked;
      }
      const result = await postJson(`/api/leads/${encodeURIComponent(leadId)}/pipeline`, { step: stepKey, ...extra });
      await applyMutationPayload(result);
      render();
      const label = pipelineStepsNow().find((item) => item.key === stepKey)?.label || stepKey;
      showToast(`${lead.contact_name || lead.phone}: ${label}`);
    } catch (error) {
      showToast(error.message, true);
    } finally {
      column.classList.remove("is-saving");
    }
  });
}

function columnHint(step) {
  if (!step) return "";
  const parts = [];
  if (step.lifecycle) parts.push(step.lifecycle);
  if (step.hint) parts.push(step.hint);
  return parts.join(" · ");
}

function renderPipelineColumn(board, stepKey, stepLabel, leads, step, panelState) {
  const column = document.createElement("section");
  column.className = "pipeline-column";
  column.dataset.pipelineStep = stepKey;

  const head = document.createElement("header");
  head.className = "pipeline-column-head";
  const title = document.createElement("h3");
  title.textContent = stepLabel;
  const count = document.createElement("span");
  count.className = "pipeline-column-count";
  const inStep = sortLeadsInStep(leads.filter((lead) => effectivePipelineStep(lead) === stepKey));
  const overdue = columnOverdueCount(inStep);
  count.textContent = overdue ? `${inStep.length} · ${overdue} overdue` : String(inStep.length);
  const wait = document.createElement("span");
  wait.className = "pipeline-column-wait";
  wait.textContent = columnHint(step || { key: stepKey });
  head.append(title, count, wait);

  const list = document.createElement("div");
  list.className = "pipeline-column-list";
  list.setAttribute("role", "list");
  for (const lead of inStep) {
    list.append(buildCard(
      lead,
      stepKey,
      panelState.openCard.has(lead.id),
      panelState.openNotes.has(lead.id),
      panelState.openTranscript.has(lead.id),
      panelState.openTouches.has(lead.id),
    ));
  }

  column.append(head, list);
  bindColumnDrop(list, stepKey);
  bindColumnDrop(column, stepKey);
  board.append(column);
}

function renderClosedArchiveColumn(board, label, leads, stepKey, panelState) {
  const column = document.createElement("section");
  column.className = "pipeline-column pipeline-column-archive";
  column.dataset.pipelineStep = stepKey;

  const head = document.createElement("header");
  head.className = "pipeline-column-head";
  const title = document.createElement("h3");
  title.textContent = label;
  const count = document.createElement("span");
  count.className = "pipeline-column-count";
  count.textContent = String(leads.length);
  const wait = document.createElement("span");
  wait.className = "pipeline-column-wait";
  wait.textContent = "Not in dial pools";
  head.append(title, count, wait);

  const list = document.createElement("div");
  list.className = "pipeline-column-list";
  list.setAttribute("role", "list");
  for (const lead of leads) {
    list.append(buildCard(
      lead,
      stepKey,
      panelState.openCard.has(lead.id),
      panelState.openNotes.has(lead.id),
      panelState.openTranscript.has(lead.id),
      panelState.openTouches.has(lead.id),
    ));
  }
  column.append(head, list);
  board.append(column);
}

export function renderPipelineBoard() {
  if (S.dashboardTab !== "pipeline") return;
  const board = byId("pipelineBoard");
  const archiveBoard = byId("pipelineArchiveBoard");
  const empty = byId("pipelineBoardEmpty");
  if (!board) return;

  const leads = pipelineLeads();
  const closed = pipelineClosedLeads();
  const panelState = {
    openCard: openPipelinePanelIds(".pipeline-card-expand"),
    openNotes: openPipelinePanelIds(".pipeline-card-notes"),
    openTranscript: openPipelinePanelIds(".pipeline-card-transcript"),
    openTouches: openPipelinePanelIds(".pipeline-card-touches"),
  };
  const onBoard = leads.length + closed.length;
  byId("pipelineBoardSummary").textContent = onBoard === 1 ? "1 on board" : `${onBoard} on board`;
  empty.hidden = onBoard > 0;
  board.hidden = leads.length === 0;
  board.replaceChildren();

  for (const step of pipelineStepsNow()) {
    renderPipelineColumn(board, step.key, step.label, leads, step, panelState);
  }

  if (archiveBoard) {
    archiveBoard.replaceChildren();
    const disqualified = closed.filter((lead) => !isWrongNumberLead(lead));
    const wrongNumbers = closed.filter((lead) => isWrongNumberLead(lead));
  const archiveSummary = byId("pipelineArchiveSummary");
    if (archiveSummary) {
      const parts = [];
      if (disqualified.length) parts.push(`${disqualified.length} disqualified`);
      if (wrongNumbers.length) parts.push(`${wrongNumbers.length} wrong number`);
      archiveSummary.textContent = parts.length ? parts.join(" · ") : "Empty";
    }
    if (disqualified.length) renderClosedArchiveColumn(archiveBoard, "Disqualified", disqualified, "disqualified", panelState);
    if (wrongNumbers.length) renderClosedArchiveColumn(archiveBoard, "Wrong number", wrongNumbers, "wrong_number", panelState);
  }
}

export function tickPipelineTimers() {
  const now = Date.now();
  for (const node of document.querySelectorAll("[data-pipeline-timer]")) {
    const card = node.closest(".pipeline-card");
    if (!card) continue;
    const step = card.dataset.pipelineStep;
    const lead = state.leads.find((item) => item.id === card.dataset.leadId);
    if (!lead) continue;
    const enteredAt = pipelineStepEnteredAt(lead, step);
    if (step === PIPELINE_NO_ANSWER_STEP && lead.status === "dialed" && lead.scheduled_until) {
      node.textContent = pipelineTimerLabel(lead, step, enteredAt, now);
      node.dataset.callbackUntil = lead.scheduled_until;
      node.dataset.callbackPrefix = "Callback ";
    } else {
      delete node.dataset.callbackUntil;
      delete node.dataset.callbackPrefix;
      node.textContent = pipelineTimerLabel(lead, step, enteredAt, now);
    }
    const readyAt = pipelineReadyAt(step, enteredAt);
    if (readyAt) card.dataset.pipelineReadyAt = readyAt;
    const visual = pipelineCardVisualState(lead, step, now);
    if (card.dataset.pipelineVisualState !== visual) applyPipelineCardState(card, lead, step, now);
  }
}

export function renderPipelineIfStale() {
  if (S.dashboardTab !== "pipeline") return;
  if (pipelineBoardBusy()) return;
  const board = byId("pipelineBoard");
  const signature = pipelineBoardSignature();
  if (signature === lastPipelineBoardSignature && board?.childElementCount > 0) return;
  renderPipelineBoard();
  lastPipelineBoardSignature = signature;
}

export function renderPipelineBoardAndRemember() {
  renderPipelineBoard();
  lastPipelineBoardSignature = pipelineBoardSignature();
}
