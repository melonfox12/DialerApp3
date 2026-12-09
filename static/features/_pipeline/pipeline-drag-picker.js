import { PIPELINE_PICKER_STATUSES } from "./pipeline-constants.js";

export function pipelineDragNeedsPicker(stepKey) {
  return Boolean(PIPELINE_PICKER_STATUSES[stepKey]);
}

export function promptPipelineDragFields(stepKey) {
  const spec = PIPELINE_PICKER_STATUSES[stepKey];
  if (!spec) return Promise.resolve({});
  if (spec.type === "number") {
    const raw = window.prompt(spec.label, String(spec.defaultValue ?? ""));
    if (raw === null) return Promise.resolve(null);
    const days = parseInt(raw, 10);
    if (!Number.isFinite(days) || days < 0) throw new Error("Enter a valid number of days.");
    return { [spec.field]: days };
  }
  const raw = window.prompt(`${spec.label} (YYYY-MM-DD)`);
  if (raw === null) return Promise.resolve(null);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw.trim())) throw new Error("Use YYYY-MM-DD.");
  return { [spec.field]: raw.trim() };
}