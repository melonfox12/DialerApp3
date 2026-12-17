import { request } from "./api.js";
import { state } from "./state.js";
import { CRM_TABLE_PAGE_SIZE, buildLeadsCatalogUrl } from "./leads-catalog.js";
import { ensurePipelineRuntimeFromCatalog } from "../features/_pipeline/pipeline-steps.js";

/** Merge dialer snapshot fields without wiping cached lead rows. */
export function mergeLiveState(live) {
  if (!live) return;
  const leads = state.leads;
  const pool = state.pool;
  const timezoneGroups = state.timezone_groups;
  const counts = state.counts;
  const pipelineSteps = state.pipeline_steps;
  const pipelineRevision = state.pipeline_revision;
  const leadsPagination = state.leads_pagination;
  const stateOptions = state.state_options;
  const importColumns = state.import_columns;
  Object.assign(state, live);
  if (!Object.prototype.hasOwnProperty.call(live, "leads")) state.leads = leads;
  if (!Object.prototype.hasOwnProperty.call(live, "pool")) state.pool = pool;
  if (!Object.prototype.hasOwnProperty.call(live, "timezone_groups")) state.timezone_groups = timezoneGroups;
  if (!Object.prototype.hasOwnProperty.call(live, "counts")) state.counts = counts;
  if (!Object.prototype.hasOwnProperty.call(live, "pipeline_steps")) state.pipeline_steps = pipelineSteps;
  if (!Object.prototype.hasOwnProperty.call(live, "pipeline_revision")) state.pipeline_revision = pipelineRevision;
  if (!Object.prototype.hasOwnProperty.call(live, "leads_pagination")) state.leads_pagination = leadsPagination;
  if (!Object.prototype.hasOwnProperty.call(live, "state_options")) state.state_options = stateOptions;
  if (!Object.prototype.hasOwnProperty.call(live, "import_columns")) state.import_columns = importColumns;
  if (live.pipeline_steps?.length) {
    state.pipeline_steps = live.pipeline_steps;
    state.pipeline_revision = live.pipeline_revision ?? state.pipeline_revision;
    ensurePipelineRuntimeFromCatalog(live);
  }
}

export function mergeLeadPatch(leads, patch) {
  if (!patch?.id || !Array.isArray(leads)) return;
  const index = leads.findIndex((lead) => lead.id === patch.id);
  if (index >= 0) leads[index] = patch;
  else leads.push(patch);
}

function mergeLeadRows(catalog, { append = false } = {}) {
  const rows = catalog.leads || [];
  if (append) {
    const seen = new Set(state.leads.map((lead) => lead.id));
    for (const lead of rows) {
      if (!seen.has(lead.id)) {
        state.leads.push(lead);
        seen.add(lead.id);
      }
    }
    return;
  }
  state.leads = rows;
}

export function applyLeadsCatalog(catalog, { append = false } = {}) {
  if (!catalog) return;
  state.leads_version = catalog.leads_version;
  mergeLeadRows(catalog, { append });
  state.leads_pagination = catalog.leads_pagination ?? (append ? state.leads_pagination : null);
  if (Array.isArray(catalog.state_options)) state.state_options = catalog.state_options;
  if (Array.isArray(catalog.pipeline_steps) && catalog.pipeline_steps.length) {
    state.pipeline_steps = catalog.pipeline_steps;
    state.pipeline_revision = catalog.pipeline_revision ?? state.pipeline_revision;
    ensurePipelineRuntimeFromCatalog(catalog);
  }
  state.archived_dials = catalog.archived_dials || [];
  state.dials_version = catalog.dials_version ?? state.dials_version;
  state.dial_records = catalog.dial_records || [];
  state.dial_records_version = catalog.dial_records_version ?? state.dial_records_version;
  state.pool = catalog.pool || [];
  state.global_dialer_pool = catalog.global_dialer_pool || catalog.pool || [];
  state.global_dialer_pool_count = state.global_dialer_pool.length;
  state.timezone_groups = catalog.timezone_groups || [];
  state.business_type_options = catalog.business_type_options || [];
  state.counts = catalog.counts || state.counts;
  if (Array.isArray(catalog.import_columns)) state.import_columns = catalog.import_columns;
}

export async function fetchLeadsCatalog(options = {}) {
  const offset = options.offset ?? 0;
  const limit = options.limit ?? CRM_TABLE_PAGE_SIZE;
  const { quietNetwork = false } = options;
  return request(buildLeadsCatalogUrl(offset, limit), { quietNetwork });
}

export async function refreshLeadsIfStale(expectedVersion) {
  if (expectedVersion === undefined || expectedVersion === state.leads_version) {
    if (Array.isArray(state.leads)) return;
  }
  applyLeadsCatalog(await fetchLeadsCatalog({ offset: 0 }), { append: false });
}

/** After a mutation: merge slim state, patch one lead, reload catalog when CRM revision moved. */
export async function applyMutationPayload(payload) {
  const before = state.leads_version;
  if (payload?.state) mergeLiveState(payload.state);
  if (payload?.state?.pipeline_steps?.length) {
    state.pipeline_steps = payload.state.pipeline_steps;
    state.pipeline_revision = payload.state.pipeline_revision ?? state.pipeline_revision;
    ensurePipelineRuntimeFromCatalog(payload.state);
  }
  if (payload?.lead) mergeLeadPatch(state.leads, payload.lead);
  const after = payload?.state?.leads_version ?? state.leads_version;
  if (!Array.isArray(state.leads) || after !== before) {
    applyLeadsCatalog(await fetchLeadsCatalog({ offset: 0 }), { append: false });
  }
}

export async function loadAppState() {
  const live = await request("/api/live");
  mergeLiveState(live);
  await refreshLeadsIfStale(live.leads_version);
}