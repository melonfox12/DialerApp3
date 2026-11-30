import { byId } from "./format.js";

export const CRM_TABLE_PAGE_SIZE = 50;

export function prospectTableQueryParams() {
  const status = byId("statusFilter")?.value || "all";
  const stateCode = (byId("stateFilter")?.value || "").trim();
  return { status, state: stateCode };
}

export function buildLeadsCatalogUrl(offset = 0, limit = CRM_TABLE_PAGE_SIZE) {
  const { status, state: stateCode } = prospectTableQueryParams();
  const params = new URLSearchParams();
  params.set("offset", String(offset));
  params.set("limit", String(limit));
  if (status && status !== "all") params.set("status", status);
  if (stateCode) params.set("state", stateCode);
  return `/api/leads?${params.toString()}`;
}