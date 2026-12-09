import { request, postJson } from "../../_core/api.js";
import { applyMutationPayload } from "../../_core/sync-state.js";
import { state } from "../../_core/state.js";
import { byId, prospectDisplayName, createPipelineStatusSelect } from "../../_core/format.js";
import { mountPipelineActionRow, executePipelineAction, pipelineActionsForLead } from "../_pipeline/pipeline-actions-ui.js";
import { render } from "../../core.js";

let currentLeadId = null;

const WALK_LABELS = {
  walk_booked: "Booked",
  walk_rescheduled: "Rescheduled",
  walk_cancelled: "Cancelled",
  walk_completed: "Completed",
};

function freshLead() {
  return state.leads?.find((item) => item.id === currentLeadId) || null;
}

async function loadWalkHistory(leadId) {
  const body = await request(`/api/leads/${encodeURIComponent(leadId)}/walk-history`);
  return body.events || [];
}

function formatWalkWhen(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export async function openLeadDetail(lead) {
  if (!lead?.id) return;
  currentLeadId = lead.id;
  const dialog = byId("leadDetailDialog");
  if (!dialog) return;
  const title = byId("leadDetailTitle");
  const meta = byId("leadDetailMeta");
  const walkHost = byId("leadDetailWalkHistory");
  const actionsHost = byId("leadDetailActions");
  const pipelineHost = byId("leadDetailPipeline");
  title.textContent = prospectDisplayName(lead);
  meta.textContent = [lead.company, lead.phone, lead.pipeline_status].filter(Boolean).join(" · ");
  pipelineHost.replaceChildren(createPipelineStatusSelect(lead));
  mountPipelineActionRow(lead, actionsHost);
  walkHost.textContent = "Loading walk history…";
  dialog.showModal();
  try {
    const events = await loadWalkHistory(lead.id);
    walkHost.replaceChildren();
    if (!events.length) {
      walkHost.textContent = "No walk events yet.";
      return;
    }
    const list = document.createElement("ul");
    list.className = "lead-detail-walk-list";
    for (const event of events) {
      const li = document.createElement("li");
      const kind = WALK_LABELS[event.kind] || event.kind;
      const when = formatWalkWhen(event.scheduled_until || event.occurred_at);
      li.textContent = `${kind} · ${when}`;
      list.append(li);
    }
    walkHost.append(list);
  } catch {
    walkHost.textContent = "Could not load walk history.";
  }
}

export function bindLeadDetail() {
  const dialog = byId("leadDetailDialog");
  byId("closeLeadDetail")?.addEventListener("click", () => dialog?.close());
  dialog?.addEventListener("close", () => {
    currentLeadId = null;
    render();
  });
}