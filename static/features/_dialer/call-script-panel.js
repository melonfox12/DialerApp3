import { postJson, request } from "../../_core/api.js";
import { dialerEls, setDialerText } from "../../_core/format.js";
import { showToast } from "../../_core/notify.js";
import {
  activeCallLeadForScript,
  mergeCallScriptWithProspect,
} from "./call-script-merge.js";
import { formatCallScriptHtml } from "./call-script-format.js";

const vocabulary = JSON.parse(document.getElementById("vocabulary").textContent);

const MODE_STORAGE_KEY = "prospect-desk-script-mode";
const ENABLED_STORAGE_KEY = "prospect-desk-script-enabled";
const MODE_SIMPLE = "simple";
const MODE_ADVANCED = "advanced";

function builtInScriptBody() {
  const text = vocabulary.defaultCallScriptBody;
  return typeof text === "string" ? text : "";
}

function defaultPanelPayload() {
  return {
    industries: vocabulary.callScriptIndustries || [],
    prospect_types: vocabulary.callScriptProspectTypes || [],
    variations: vocabulary.callScriptVariations || [],
    industry: vocabulary.defaultCallScriptIndustry || "",
    prospect_type: vocabulary.defaultCallScriptProspectType || "",
    variation: vocabulary.defaultCallScriptVariation || 1,
    body: builtInScriptBody(),
  };
}

const panel = {
  industries: [],
  prospect_types: [],
  variations: [],
  industry: "",
  prospect_type: "",
  variation: 1,
  body: "",
  templateBody: "",
  formattedMerged: "",
  loaded: false,
  loading: false,
  mode: MODE_SIMPLE,
  displayEnabled: true,
};

let bound = false;
let saveTimer = null;
let switching = false;

function readStoredMode() {
  const stored = localStorage.getItem(MODE_STORAGE_KEY);
  return stored === MODE_ADVANCED ? MODE_ADVANCED : MODE_SIMPLE;
}

function readStoredDisplayEnabled() {
  const stored = localStorage.getItem(ENABLED_STORAGE_KEY);
  if (stored === "false") return false;
  if (stored === "true") return true;
  return true;
}

function scriptKey(industry, prospectType, variation) {
  return `${industry}|${prospectType}|${variation}`;
}

function selectionFromUi() {
  const industry = dialerEls("callScriptIndustry")[0]?.value;
  const prospectType = dialerEls("callScriptProspectType")[0]?.value;
  const variation = dialerEls("callScriptVariation")[0]?.value;
  return { industry, prospectType, variation };
}

function setSelectOptions(select, options, value) {
  if (!select) return;
  const normalizedValue = String(value ?? "");
  select.replaceChildren(...options.map((item) => {
    const option = document.createElement("option");
    option.value = String(item.key);
    option.textContent = item.label;
    return option;
  }));
  if (options.some((item) => String(item.key) === normalizedValue)) {
    select.value = normalizedValue;
  }
}

function syncEditorsFrom(source) {
  if (!source) return;
  for (const editor of dialerEls("callScriptEditor")) {
    if (editor === source) continue;
    editor.value = source.value;
    editor.dataset.scriptKey = source.dataset.scriptKey;
    editor.dataset.savedValue = source.dataset.savedValue;
    editor.dataset.mergedDisplayValue = source.dataset.mergedDisplayValue || "";
  }
}

function syncSelectsFrom(source) {
  if (!source) return;
  const peerId = source.id;
  for (const peer of dialerEls(peerId)) {
    if (peer === source) continue;
    peer.value = source.value;
  }
}

function isSimpleMode() {
  return panel.mode === MODE_SIMPLE;
}

function applyModeChrome() {
  const filtersBlock = document.getElementById("callScriptFiltersBlock");
  const simpleBtn = document.getElementById("callScriptModeSimple");
  const advancedBtn = document.getElementById("callScriptModeAdvanced");
  const displayToggle = document.getElementById("callScriptDisplayToggle");
  const advanced = panel.mode === MODE_ADVANCED;

  if (simpleBtn) {
    simpleBtn.setAttribute("aria-pressed", advanced ? "false" : "true");
    simpleBtn.classList.toggle("is-active", !advanced);
  }
  if (advancedBtn) {
    advancedBtn.setAttribute("aria-pressed", advanced ? "true" : "false");
    advancedBtn.classList.toggle("is-active", advanced);
  }
  if (filtersBlock) {
    if (advanced) {
      filtersBlock.hidden = false;
      filtersBlock.open = true;
    } else {
      filtersBlock.hidden = true;
      filtersBlock.open = false;
    }
  }
  if (displayToggle && displayToggle.checked !== panel.displayEnabled) {
    displayToggle.checked = panel.displayEnabled;
  }
  for (const editor of dialerEls("callScriptEditor")) {
    editor.readOnly = !advanced;
    editor.classList.toggle("call-script-editor-readonly", !advanced);
    editor.classList.toggle("call-script-editor--advanced-only", !advanced);
  }
  const formatted = document.getElementById("callScriptFormatted");
  if (formatted) {
    formatted.hidden = advanced;
    formatted.classList.toggle("call-script-formatted--simple-only", !advanced);
  }
  applyDisplayChrome();
}

function applyDisplayChrome() {
  const show = panel.displayEnabled;
  const advanced = panel.mode === MODE_ADVANCED;
  const formatted = document.getElementById("callScriptFormatted");
  if (formatted) {
    formatted.hidden = !show || advanced;
    formatted.classList.toggle("call-script-formatted-off", !show || advanced);
  }
  for (const editor of dialerEls("callScriptEditor")) {
    editor.hidden = !show || !advanced;
    editor.classList.toggle("call-script-editor-off", !show || !advanced);
  }
}

function applySimplePanel() {
  const payload = defaultPanelPayload();
  panel.industry = payload.industry;
  panel.prospect_type = payload.prospect_type;
  panel.variation = payload.variation;
  panel.body = builtInScriptBody();
  panel.templateBody = panel.body;
  panel.industries = payload.industries;
  panel.prospect_types = payload.prospect_types;
  panel.variations = payload.variations;
  panel.loaded = true;
  for (const select of dialerEls("callScriptIndustry")) {
    setSelectOptions(select, panel.industries, panel.industry);
  }
  for (const select of dialerEls("callScriptProspectType")) {
    setSelectOptions(select, panel.prospect_types, panel.prospect_type);
  }
  for (const select of dialerEls("callScriptVariation")) {
    setSelectOptions(select, panel.variations, panel.variation);
  }
  setDialerText("callScriptSaveState", "");
  refreshCallScriptMergeDisplay();
}

function refreshCallScriptMergeDisplay() {
  if (!panel.loaded) return;
  const formatted = document.getElementById("callScriptFormatted");
  if (!panel.displayEnabled) {
    if (formatted) formatted.innerHTML = "";
    panel.formattedMerged = "";
    for (const editor of dialerEls("callScriptEditor")) {
      if (document.activeElement === editor && !switching) continue;
      editor.value = "";
    }
    return;
  }
  const lead = activeCallLeadForScript();
  const template = panel.templateBody ?? panel.body ?? "";
  const merged = mergeCallScriptWithProspect(template, lead);
  const key = scriptKey(panel.industry, panel.prospect_type, panel.variation);
  if (formatted && isSimpleMode() && panel.formattedMerged !== merged) {
    const scrollTop = formatted.scrollTop;
    formatted.innerHTML = formatCallScriptHtml(merged);
    panel.formattedMerged = merged;
    formatted.scrollTop = scrollTop;
  }
  for (const editor of dialerEls("callScriptEditor")) {
    if (document.activeElement === editor && !switching) continue;
    editor.value = merged;
    editor.dataset.scriptKey = key;
    editor.dataset.savedValue = template;
    editor.dataset.mergedDisplayValue = merged;
  }
}

async function flushSave(editor) {
  if (!editor || switching || isSimpleMode()) return;
  const { industry, prospectType, variation } = selectionFromUi();
  if (!industry || !prospectType || !variation) return;
  const raw = editor.value;
  if (raw === editor.dataset.savedValue) return;
  if (raw === editor.dataset.mergedDisplayValue) return;
  setDialerText("callScriptSaveState", "Saving…");
  try {
    const payload = await postJson("/api/call-script", {
      industry,
      prospect_type: prospectType,
      variation: Number(variation) || variation,
      body: raw,
    });
    applyPanelPayload(payload);
    setDialerText("callScriptSaveState", "Saved");
    syncEditorsFrom(editor);
  } catch (error) {
    setDialerText("callScriptSaveState", "Save failed");
    showToast(error.message, true);
  }
}

function applyPanelPayload(payload) {
  if (!payload) return;
  panel.industries = payload.industries || [];
  panel.prospect_types = payload.prospect_types || [];
  panel.variations = payload.variations || [];
  panel.industry = payload.industry || panel.industry;
  panel.prospect_type = payload.prospect_type || panel.prospect_type;
  panel.variation = payload.variation ?? panel.variation ?? 1;
  panel.body = payload.body ?? "";
  panel.templateBody = panel.body;
  panel.loaded = true;
  for (const select of dialerEls("callScriptIndustry")) {
    setSelectOptions(select, panel.industries, panel.industry);
  }
  for (const select of dialerEls("callScriptProspectType")) {
    setSelectOptions(select, panel.prospect_types, panel.prospect_type);
  }
  for (const select of dialerEls("callScriptVariation")) {
    setSelectOptions(select, panel.variations, panel.variation);
  }
  refreshCallScriptMergeDisplay();
}

export async function loadCallScriptPanel() {
  if (panel.loading || isSimpleMode()) return;
  panel.loading = true;
  try {
    const payload = await request("/api/call-script");
    applyPanelPayload(payload);
    setDialerText("callScriptSaveState", "");
  } catch (error) {
    if (!panel.loaded) applyPanelPayload(defaultPanelPayload());
    setDialerText("callScriptSaveState", "Could not load");
    showToast(error.message, true);
  } finally {
    panel.loading = false;
  }
}

async function changeScriptSelection(industry, prospectType, variation) {
  if (isSimpleMode()) return;
  clearTimeout(saveTimer);
  switching = true;
  const editor = dialerEls("callScriptEditor")[0];
  if (editor) await flushSave(editor);
  setDialerText("callScriptSaveState", "Loading…");
  try {
    const payload = await postJson("/api/call-script", {
      industry,
      prospect_type: prospectType,
      variation: Number(variation) || variation,
    });
    applyPanelPayload(payload);
    setDialerText("callScriptSaveState", "");
  } catch (error) {
    showToast(error.message, true);
    setDialerText("callScriptSaveState", "");
  } finally {
    switching = false;
  }
}

function setScriptMode(mode, { persist = true } = {}) {
  const next = mode === MODE_ADVANCED ? MODE_ADVANCED : MODE_SIMPLE;
  const previous = panel.mode;
  panel.mode = next;
  if (persist) localStorage.setItem(MODE_STORAGE_KEY, next);
  applyModeChrome();
  if (next === MODE_SIMPLE) {
    applySimplePanel();
    return;
  }
  if (previous === MODE_SIMPLE || !panel.loaded) {
    panel.loaded = false;
    loadCallScriptPanel();
  }
}

function setScriptDisplayEnabled(enabled, { persist = true } = {}) {
  panel.displayEnabled = Boolean(enabled);
  if (persist) {
    localStorage.setItem(ENABLED_STORAGE_KEY, panel.displayEnabled ? "true" : "false");
  }
  applyDisplayChrome();
  refreshCallScriptMergeDisplay();
}

function bindCallScriptPanelOnce() {
  if (bound) return;
  bound = true;
  panel.mode = readStoredMode();
  panel.displayEnabled = readStoredDisplayEnabled();
  applyModeChrome();
  if (panel.mode === MODE_SIMPLE) {
    applySimplePanel();
  }

  const simpleBtn = document.getElementById("callScriptModeSimple");
  const advancedBtn = document.getElementById("callScriptModeAdvanced");
  const displayToggle = document.getElementById("callScriptDisplayToggle");

  simpleBtn?.addEventListener("click", () => setScriptMode(MODE_SIMPLE));
  advancedBtn?.addEventListener("click", () => setScriptMode(MODE_ADVANCED));
  displayToggle?.addEventListener("change", () => {
    setScriptDisplayEnabled(displayToggle.checked);
  });

  for (const select of dialerEls("callScriptIndustry")) {
    select.addEventListener("change", () => {
      syncSelectsFrom(select);
      const { prospectType, variation } = selectionFromUi();
      if (!prospectType || !variation) return;
      changeScriptSelection(select.value, prospectType, variation);
    });
  }
  for (const select of dialerEls("callScriptProspectType")) {
    select.addEventListener("change", () => {
      syncSelectsFrom(select);
      const { industry, variation } = selectionFromUi();
      if (!industry || !variation) return;
      changeScriptSelection(industry, select.value, variation);
    });
  }
  for (const select of dialerEls("callScriptVariation")) {
    select.addEventListener("change", () => {
      syncSelectsFrom(select);
      const { industry, prospectType } = selectionFromUi();
      if (!industry || !prospectType) return;
      changeScriptSelection(industry, prospectType, select.value);
    });
  }
  for (const editor of dialerEls("callScriptEditor")) {
    editor.addEventListener("input", () => {
      if (isSimpleMode()) return;
      if (editor.value !== editor.dataset.mergedDisplayValue) {
        delete editor.dataset.mergedDisplayValue;
      }
      syncEditorsFrom(editor);
      clearTimeout(saveTimer);
      setDialerText("callScriptSaveState", "Editing…");
      saveTimer = setTimeout(() => flushSave(editor), 700);
    });
    editor.addEventListener("blur", () => {
      if (isSimpleMode()) return;
      clearTimeout(saveTimer);
      flushSave(editor);
    });
  }
}

export function renderCallScriptPanel() {
  bindCallScriptPanelOnce();
  if (isSimpleMode()) {
    if (!panel.loaded) applySimplePanel();
    else refreshCallScriptMergeDisplay();
    return;
  }
  if (!panel.loaded && !panel.loading) {
    loadCallScriptPanel();
    return;
  }
  refreshCallScriptMergeDisplay();
}

export function callScriptEditorFocused() {
  return dialerEls("callScriptEditor").some((editor) => editor === document.activeElement);
}