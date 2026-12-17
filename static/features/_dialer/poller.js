import { request } from "../../_core/api.js";
import { arcadeSensory } from "../arcade.js";
import { S, seenSensoryActivity, state } from "../../_core/state.js";
import { byId } from "../../_core/format.js";
import { showToast } from "../../_core/notify.js";
import {
  applyLeadsCatalog,
  fetchLeadsCatalog,
  mergeLeadPatch,
  mergeLiveState,
} from "../../_core/sync-state.js";
import { render } from "../../core.js";
import { maybeRejoinVoice } from "./connect.js";

export function processSensoryActivity(activity) {
  const keyFor = (entry) => `${entry.timestamp || ""}:${entry.source || ""}:${entry.message || ""}`;
  if (!S.sensoryActivityPrimed) {
    activity.forEach((entry) => seenSensoryActivity.add(keyFor(entry)));
    S.sensoryActivityPrimed = true;
    return;
  }
  for (const entry of activity) {
    const key = keyFor(entry);
    if (seenSensoryActivity.has(key)) continue;
    seenSensoryActivity.add(key);
    const failedCall = /call request failed|call failed|busy signal/i.test(entry.message || "");
    if (failedCall && ["call", "error"].includes(entry.source)) arcadeSensory.reset();
  }
  if (seenSensoryActivity.size > 160) {
    const recent = activity.map(keyFor);
    seenSensoryActivity.clear();
    recent.forEach((key) => seenSensoryActivity.add(key));
  }
}

let lastPollNetworkToastAt = 0;

export async function refreshState() {
  if (S.pollBusy) return;
  S.pollBusy = true;
  try {
    const live = await request("/api/live", { quietNetwork: true });
    const prevVersion = state.leads_version;
    mergeLiveState(live);
    if (S.stopDialingBusy) {
      state.running = false;
      state.agent_ready = false;
      state.paused = false;
      state.in_flight = [];
      state.active_lead = null;
      state.pending_outcome = null;
      state.stage = "idle";
    }
    if (!Array.isArray(state.leads) || live.leads_version !== prevVersion) {
      applyLeadsCatalog(await fetchLeadsCatalog({ quietNetwork: true }));
    } else if (Array.isArray(state.leads)) {
      mergeLeadPatch(state.leads, live.active_lead);
      mergeLeadPatch(state.leads, live.pending_outcome);
    }
    if (Date.now() - S.metricsFetchedAt > 15000) {
      S.metricsFetchedAt = Date.now();
      const metricsResult = await request("/api/metrics", { quietNetwork: true }).catch(() => null);
      if (metricsResult) state.metrics = metricsResult;
    }
    processSensoryActivity(state.activity_log || []);
    if (state.running && !state.agent_ready && !S.stopDialingBusy) {
      maybeRejoinVoice().catch(() => {});
    }
    render();
  } catch (error) {
    const message = error?.message || "Poll failed";
    const offline = /failed to fetch|network error|cannot reach the godial server/i.test(message);
    if (offline) {
      const now = Date.now();
      if (now - lastPollNetworkToastAt > 30_000) {
        lastPollNetworkToastAt = now;
        showToast(message, true);
      }
    } else {
      showToast(message, true);
    }
  } finally {
    S.pollBusy = false;
  }
}

export function startPolling() {
  setInterval(() => { if (!byId("loginGate").hidden) return; refreshState(); }, 1500);
}
