import { arcadeSensory } from "./arcade.js";
import { syncSettingsAuthChrome } from "./auth.js";
import { postJson, refreshAudioDevices, render, request, SECRET_INPUTS, S, byId, setText, showToast, state, stopMicrophoneTest } from "../core.js";

const SECRET_FIELDS = SECRET_INPUTS;
const SAVED_SECRET_PLACEHOLDER = "Saved — leave blank to keep";

function showSecretField(id, saved) {
  const input = byId(id);
  if (input.value) return;
  input.placeholder = saved ? SAVED_SECRET_PLACEHOLDER : "";
}

function resetAuthTokenField(saved) {
  const input = byId("authTokenInput");
  if (input.dataset.edited === "1") return;
  input.value = "";
  input.readOnly = true;
  input.placeholder = saved ? SAVED_SECRET_PLACEHOLDER : "";
}

function authTokenToSave() {
  const input = byId("authTokenInput");
  if (input.dataset.edited === "1") return input.value.trim();
  return "";
}

export function syncSettingsCredentialChrome(settings) {
  const block = document.querySelector(".settings-api-stack");
  if (!block) return;
  const hide = settings && settings.credentials_managed_by_org;
  block.hidden = Boolean(hide);
  const note = document.getElementById("settingsRepCredentialNote");
  if (hide && !note) {
    const foot = document.createElement("p");
    foot.id = "settingsRepCredentialNote";
    foot.className = "form-footnote";
    foot.textContent = "Twilio and API credentials are managed by your organization owner. Other preferences below are still yours to change.";
    block.insertAdjacentElement("beforebegin", foot);
  } else if (!hide && note) {
    note.remove();
  }
}

export function applySavedSettings(settings) {
  state.settings = settings;
  syncSettingsCredentialChrome(settings);
  byId("accountSidInput").value = settings.account_sid || "";
  resetAuthTokenField(settings.has_auth_token);
  const apiKey = byId("apiKeyInput");
  apiKey.value = settings.api_key || "";
  apiKey.readOnly = true;
  byId("apiSecretInput").value = settings.api_secret || "";
  showSecretField("apiSecretInput", settings.has_api_secret);
  byId("twimlAppSidInput").value = settings.twiml_app_sid || "";
  byId("publicUrlInput").value = settings.public_base_url || "";
  byId("sessionGoalInput").value = settings.session_goal;
  byId("conversationThresholdInput").value = settings.conversation_threshold;
  byId("autoAdvanceDelayInput").value = settings.auto_advance_delay;
  byId("callingStartHourInput").value = settings.calling_start_hour;
  byId("callingEndHourInput").value = settings.calling_end_hour;
  byId("activityExportTimezoneInput").value = settings.activity_export_timezone || "America/New_York";
  byId("breakNudgeInput").value = settings.break_nudge_minutes;
  byId("openingScriptInput").value = settings.opening_script || "";
  byId("aiBridgeWssInput").value = settings.ai_bridge_wss_url || "";
  byId("aiBridgeAppInput").value = settings.ai_bridge_app_url || "http://127.0.0.1:8000";
  byId("aiBridgeSecretInput").value = "";
  byId("aiBridgeSecretInput").placeholder = settings.has_ai_bridge_secret ? SAVED_SECRET_PLACEHOLDER : "";
  byId("openaiKeyInput").value = "";
  byId("openaiKeyInput").placeholder = settings.has_openai_api_key ? SAVED_SECRET_PLACEHOLDER : "";
  byId("aiLlmModelInput").value = settings.ai_llm_model || "gpt-4o-mini";
  byId("cartesiaKeyInput").value = settings.cartesia_api_key || "";
  byId("cartesiaKeyInput").placeholder = settings.cartesia_api_key
    ? ""
    : (settings.has_cartesia_api_key ? SAVED_SECRET_PLACEHOLDER : "");
  byId("cartesiaVoiceInput").value = settings.cartesia_voice_id || "";
  byId("aiBridgeEmbeddedInput").checked = Boolean(settings.ai_bridge_embedded);
  byId("aiVoicemailDropInput").checked = Boolean(settings.ai_voicemail_drop);
  byId("aiVoicemailMessageInput").value = settings.ai_voicemail_message || "";
  byId("soundsEnabledInput").checked = settings.sounds_enabled;
  byId("soundVolumeInput").value = settings.sound_volume;
  setText("soundVolumeValue", `${settings.sound_volume}%`);
}

function maskSecrets() {
  for (const [id, noun] of SECRET_FIELDS) {
    const input = byId(id);
    const button = document.querySelector(`[data-reveal="${id}"]`);
    input.type = "password";
    if (!button) continue;
    button.textContent = "Show";
    button.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-label", `Show ${noun}`);
  }
}

function openSettingsLoadError(message) {
  const text = String(message || "");
  if (/failed to fetch/i.test(text)) {
    return "Cannot reach the GoDial server. Start server.py and use http://127.0.0.1:8000/";
  }
  if (/sign in with google/i.test(text)) {
    return "";
  }
  return text;
}

export async function openSettings() {
  syncSettingsAuthChrome(null);
  let settings = null;
  try {
    settings = await request("/api/settings");
  } catch (error) {
    const note = openSettingsLoadError(error?.message);
    if (note) showToast(note, true);
  }
  try {
    if (settings) {
      applySavedSettings(settings);
      maskSecrets();
    }
    arcadeSensory.syncControls();
    await refreshAudioDevices();
    byId("settingsDialog").showModal();
    if (settings) {
      applySavedSettings(settings);
      requestAnimationFrame(() => applySavedSettings(settings));
    }
  } catch (error) {
    showToast(error.message, true);
  }
}

function settingsPayload() {
  const managed = state.settings?.credentials_managed_by_org;
  const payload = {
    session_goal: byId("sessionGoalInput").value,
    conversation_threshold: byId("conversationThresholdInput").value,
    auto_advance_delay: byId("autoAdvanceDelayInput").value,
    calling_start_hour: byId("callingStartHourInput").value,
    calling_end_hour: byId("callingEndHourInput").value,
    activity_export_timezone: byId("activityExportTimezoneInput").value,
    break_nudge_minutes: byId("breakNudgeInput").value,
    opening_script: byId("openingScriptInput").value,
    ai_llm_model: byId("aiLlmModelInput").value,
    sounds_enabled: byId("soundsEnabledInput").checked,
    sound_volume: byId("soundVolumeInput").value,
  };
  if (!managed) {
    Object.assign(payload, {
      account_sid: byId("accountSidInput").value,
      auth_token: authTokenToSave(),
      api_key: byId("apiKeyInput").value,
      api_secret: byId("apiSecretInput").value,
      twiml_app_sid: byId("twimlAppSidInput").value,
      public_base_url: byId("publicUrlInput").value,
      ai_bridge_wss_url: byId("aiBridgeWssInput").value,
      ai_bridge_app_url: byId("aiBridgeAppInput").value,
      ai_bridge_secret: byId("aiBridgeSecretInput").value,
      openai_api_key: byId("openaiKeyInput").value,
      cartesia_api_key: byId("cartesiaKeyInput").value,
      cartesia_voice_id: byId("cartesiaVoiceInput").value.trim(),
      ai_bridge_embedded: byId("aiBridgeEmbeddedInput").checked,
      ai_voicemail_drop: byId("aiVoicemailDropInput").checked,
      ai_voicemail_message: byId("aiVoicemailMessageInput").value,
    });
  }
  return payload;
}

export function bindSettings() {
  byId("settingsButton").addEventListener("click", openSettings);
  byId("loginGateSettingsButton")?.addEventListener("click", openSettings);
  byId("apiKeyInput").addEventListener("focus", (event) => {
    event.target.readOnly = false;
  });
  const authToken = byId("authTokenInput");
  const unlockAuthToken = (event) => {
    event.currentTarget.readOnly = false;
  };
  authToken.addEventListener("pointerdown", unlockAuthToken);
  authToken.addEventListener("focus", unlockAuthToken);
  authToken.addEventListener("input", (event) => {
    const typed = event.isTrusted && event.inputType && event.inputType !== "insertReplacementText";
    if (typed) event.target.dataset.edited = "1";
  });
  for (const [id, noun] of SECRET_FIELDS) {
    const button = document.querySelector(`[data-reveal="${id}"]`);
    button?.addEventListener("click", () => {
      const input = byId(id);
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      button.textContent = reveal ? "Hide" : "Show";
      button.setAttribute("aria-pressed", reveal ? "true" : "false");
      button.setAttribute("aria-label", `${reveal ? "Hide" : "Show"} ${noun}`);
    });
  }
  byId("settingsDialog").addEventListener("close", () => {
    if (S.micTestRecorder?.state === "recording") {
      stopMicrophoneTest().catch((error) => showToast(error.message, true));
    }
  });
  byId("closeSettings").addEventListener("click", () => byId("settingsDialog").close());
  byId("cancelSettings").addEventListener("click", () => byId("settingsDialog").close());
  byId("settingsForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = byId("settingsForm").querySelector("[type=submit]");
    submit.disabled = true;
    try {
      const settings = await postJson("/api/settings", settingsPayload());
      delete byId("authTokenInput").dataset.edited;
      applySavedSettings(settings);
      maskSecrets();
      byId("settingsDialog").close();
      render();
      const cartesiaSaved = settings.has_cartesia_api_key;
      const voiceId = (settings.cartesia_voice_id || "").trim();
      let detail = cartesiaSaved ? " Cartesia key is on file for AI speech." : "";
      if (voiceId) detail += ` Voice id …${voiceId.slice(-8)}.`;
      showToast(
        (settings.account_email ? `Settings saved for ${settings.account_email}` : "Dialer settings saved") + detail,
      );
    } catch (error) {
      showToast(error.message, true);
    } finally {
      submit.disabled = false;
    }
  });
  byId("soundVolumeInput").addEventListener("input", (event) => {
    setText("soundVolumeValue", `${event.target.value}%`);
  });
}
