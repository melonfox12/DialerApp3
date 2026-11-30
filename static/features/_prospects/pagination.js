import { request } from "../../_core/api.js";
import { state } from "../../_core/state.js";
import { byId } from "../../_core/format.js";
import { CRM_TABLE_PAGE_SIZE, buildLeadsCatalogUrl } from "../../_core/leads-catalog.js";
import { applyLeadsCatalog } from "../../_core/sync-state.js";
import { renderTable } from "./table.js";

export { CRM_TABLE_PAGE_SIZE } from "../../_core/leads-catalog.js";

export async function fetchLeadsCatalogPage(offset = 0, limit = CRM_TABLE_PAGE_SIZE) {
  return request(buildLeadsCatalogUrl(offset, limit));
}

export async function resetProspectsTable() {
  applyLeadsCatalog(await fetchLeadsCatalogPage(0), { append: false });
  renderTable();
}

export async function loadMoreProspects() {
  const button = byId("loadMoreProspectsButton");
  if (button?.disabled || !state.leads_pagination?.has_more) return;
  if (button) button.disabled = true;
  try {
    const offset = state.leads.length;
    applyLeadsCatalog(await fetchLeadsCatalogPage(offset), { append: true });
    renderTable();
  } finally {
    if (button) button.disabled = false;
  }
}