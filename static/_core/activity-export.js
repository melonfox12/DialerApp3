import { request } from "./api.js";
import { showToast } from "./notify.js";

export function easternTodayIso(date = new Date()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(date);
}

export function shiftDays(iso, delta) {
  const base = new Date(`${iso}T12:00:00`);
  base.setDate(base.getDate() + delta);
  return base.toISOString().slice(0, 10);
}

export async function downloadActivityCsv({ from, to, scope = "me" }) {
  const params = new URLSearchParams({ from, to, scope });
  const csv = await request(`/api/activity/daily?${params.toString()}`);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = from === to
    ? `godial-activity-${from}.csv`
    : `godial-activity-${from}_to_${to}.csv`;
  anchor.click();
  URL.revokeObjectURL(url);
}

export async function exportTodayActivity() {
  const day = easternTodayIso();
  try {
    await downloadActivityCsv({ from: day, to: day, scope: "me" });
    showToast("Activity CSV downloaded");
  } catch (error) {
    showToast(error?.message || "Activity export failed.", true);
  }
}

export function bindActivityExportControls(root) {
  const fromInput = root.querySelector("[data-activity-from]");
  const toInput = root.querySelector("[data-activity-to]");
  const scopeSelect = root.querySelector("[data-activity-scope]");
  const button = root.querySelector("[data-activity-export]");
  if (!button || !fromInput || !toInput) return;
  button.addEventListener("click", async () => {
    const from = fromInput.value;
    const to = toInput.value || from;
    const scope = scopeSelect?.value === "team" ? "team" : "me";
    try {
      await downloadActivityCsv({ from, to, scope });
      showToast("Activity CSV downloaded");
    } catch (error) {
      showToast(error?.message || "Activity export failed.", true);
    }
  });
}

export function presetActivityRange(preset, fromInput, toInput) {
  const today = easternTodayIso();
  if (preset === "today") {
    fromInput.value = today;
    toInput.value = today;
  } else if (preset === "yesterday") {
    const y = shiftDays(today, -1);
    fromInput.value = y;
    toInput.value = y;
  } else if (preset === "week") {
    fromInput.value = shiftDays(today, -6);
    toInput.value = today;
  } else if (preset === "month") {
    fromInput.value = shiftDays(today, -29);
    toInput.value = today;
  }
}