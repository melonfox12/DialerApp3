import { postJson, request } from "../../_core/api.js";
import { dialerEls, setDialerText } from "../../_core/format.js";
import { showToast } from "../../_core/notify.js";

const CREATE_VALUE = "__create__";

const panel = {
  scripts: [],
  script_id: "",
  name: "",
  body: "",
  loaded: false,
  loading: false,
  bodyEditing: false,
};

let bound = false;
let saveTimer = null;
let switching = false;

function defaultPanelPayload() {
  return {
    scripts: [{ id: "builtin", name: "Script 1" }],
    script_id: "builtin",
    name: "Script 1",
    body: "",
  };
}

function setSelectOptions(select, scripts, activeId) {
  if (!select) return;
  const options = [];
  const createOption = document.createElement("option");
  createOption.value = CREATE_VALUE;
  createOption.textContent = "+ New script";
  options.push(createOption);
  for (const script of scripts) {
    const option = document.createElement("option");
    option.value = String(script.id);
    option.textContent = script.name || "Script";
    options.push(option);
  }
  select.replaceChildren(...options);
  const normalized = String(activeId ?? "");
  if (scripts.some((item) => String(item.id) === normalized)) {
    select.value = normalized;
  }
}

function syncEditorsFrom(source) {
  if (!source) return;
  for (const editor of dialerEls("callScriptEditor")) {
    if (editor === source) continue;
    editor.value = source.value;
    editor.dataset.savedValue = source.dataset.savedValue;
    editor.dataset.scriptId = source.dataset.scriptId;
  }
}

function syncSelectsFrom(source) {
  if (!source) return;
  for (const peer of dialerEls("callScriptPicker")) {
    if (peer === source) continue;
    peer.value = source.value;
  }
}

function setBodyEditing(enabled) {
  const editing = Boolean(enabled);
  panel.bodyEditing = editing;
  for (const toggle of dialerEls("callScriptEditToggle")) {
    toggle.setAttribute("aria-pressed", editing ? "true" : "false");
    toggle.setAttribute("aria-label", editing ? "Stop editing script text" : "Edit script text");
    toggle.title = editing ? "Done editing" : "Edit script text";
  }
  for (const editor of dialerEls("callScriptEditor")) {
    editor.readOnly = !editing;
    editor.classList.toggle("call-script-editor-readonly", !editing);
    if (!editing && document.activeElement === editor) {
      editor.blur();
    }
  }
}

function syncNameInputsFrom(source) {
  if (!source) return;
  for (const input of dialerEls("callScriptName")) {
    if (input === source) continue;
    input.value = source.value;
    input.dataset.savedValue = source.dataset.savedValue;
    input.dataset.scriptId = source.dataset.scriptId;
  }
}

function applyPanelPayload(payload) {
  if (!payload) return;
  panel.scripts = payload.scripts || [];
  panel.script_id = payload.script_id || "";
  panel.name = payload.name || "";
  panel.body = payload.body ?? "";
  panel.loaded = true;

  for (const select of dialerEls("callScriptPicker")) {
    setSelectOptions(select, panel.scripts, panel.script_id);
  }
  for (const input of dialerEls("callScriptName")) {
    const dirty = input.value !== (input.dataset.savedValue ?? "");
    if ((document.activeElement === input || dirty) && !switching) {
      input.dataset.scriptId = panel.script_id;
      continue;
    }
    input.value = panel.name;
    input.dataset.savedValue = panel.name;
    input.dataset.scriptId = panel.script_id;
  }
  for (const editor of dialerEls("callScriptEditor")) {
    const dirty = editor.value !== (editor.dataset.savedValue ?? "");
    if ((document.activeElement === editor || dirty) && !switching) {
      editor.dataset.scriptId = panel.script_id;
      continue;
    }
    editor.value = panel.body;
    editor.dataset.savedValue = panel.body;
    editor.dataset.scriptId = panel.script_id;
  }
}

async function flushSave(editor, nameInput) {
  if (switching) return;
  const scriptId = editor?.dataset.scriptId || panel.script_id;
  if (!scriptId) return;

  const body = editor?.value ?? "";
  const name = nameInput?.value ?? panel.name;
  const bodyDirty = body !== (editor?.dataset.savedValue ?? "");
  const nameDirty = name !== (nameInput?.dataset.savedValue ?? "");
  if (!bodyDirty && !nameDirty) return;

  setDialerText("callScriptSaveState", "Saving…");
  try {
    const payload = await postJson("/api/call-script", {
      script_id: scriptId,
      ...(nameDirty ? { name } : {}),
      ...(bodyDirty ? { body } : {}),
    });
    if (bodyDirty && editor) {
      editor.dataset.savedValue = payload.body ?? body;
    }
    if (nameDirty && nameInput) {
      nameInput.dataset.savedValue = payload.name ?? name;
    }
    applyPanelPayload(payload);
    setDialerText("callScriptSaveState", "Saved");
    syncEditorsFrom(editor);
    if (nameInput) syncNameInputsFrom(nameInput);
    const editorStillDirty = editor && editor.value !== (editor.dataset.savedValue ?? "");
    const nameStillDirty = nameInput && nameInput.value !== (nameInput.dataset.savedValue ?? "");
    if (editorStillDirty || nameStillDirty) {
      queueSave();
    }
  } catch (error) {
    setDialerText("callScriptSaveState", "Save failed");
    showToast(error.message, true);
  }
}

export async function loadCallScriptPanel() {
  if (panel.loading) return;
  panel.loading = true;
  setDialerText("callScriptSaveState", "Loading…");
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

async function selectScript(scriptId) {
  if (!scriptId || scriptId === panel.script_id) return;
  clearTimeout(saveTimer);
  setBodyEditing(false);
  switching = true;
  const editor = dialerEls("callScriptEditor")[0];
  const nameInput = dialerEls("callScriptName")[0];
  if (editor || nameInput) {
    await flushSave(editor, nameInput);
  }
  setDialerText("callScriptSaveState", "Loading…");
  try {
    const payload = await postJson("/api/call-script", { script_id: scriptId });
    applyPanelPayload(payload);
    setDialerText("callScriptSaveState", "");
  } catch (error) {
    showToast(error.message, true);
    setDialerText("callScriptSaveState", "");
  } finally {
    switching = false;
  }
}

async function createScript() {
  clearTimeout(saveTimer);
  setBodyEditing(false);
  switching = true;
  const editor = dialerEls("callScriptEditor")[0];
  const nameInput = dialerEls("callScriptName")[0];
  if (editor || nameInput) {
    await flushSave(editor, nameInput);
  }
  setDialerText("callScriptSaveState", "Creating…");
  try {
    const payload = await postJson("/api/call-script", { create: true });
    applyPanelPayload(payload);
    setDialerText("callScriptSaveState", "");
    dialerEls("callScriptName")[0]?.focus();
    dialerEls("callScriptName")[0]?.select();
  } catch (error) {
    showToast(error.message, true);
    setDialerText("callScriptSaveState", "");
  } finally {
    switching = false;
  }
}

function queueSave() {
  clearTimeout(saveTimer);
  setDialerText("callScriptSaveState", "Editing…");
  saveTimer = setTimeout(() => {
    const editor = dialerEls("callScriptEditor")[0];
    const nameInput = dialerEls("callScriptName")[0];
    flushSave(editor, nameInput);
  }, 700);
}

async function toggleBodyEditing() {
  if (panel.bodyEditing) {
    clearTimeout(saveTimer);
    const editor = dialerEls("callScriptEditor")[0];
    const nameInput = dialerEls("callScriptName")[0];
    await flushSave(editor, nameInput);
    setBodyEditing(false);
    return;
  }
  setBodyEditing(true);
  const editor = dialerEls("callScriptEditor")[0];
  editor?.focus();
}

function bindCallScriptPanelOnce() {
  if (bound) return;
  bound = true;
  setBodyEditing(false);

  for (const toggle of dialerEls("callScriptEditToggle")) {
    toggle.addEventListener("click", () => {
      toggleBodyEditing();
    });
  }

  for (const select of dialerEls("callScriptPicker")) {
    select.addEventListener("change", async () => {
      syncSelectsFrom(select);
      if (select.value === CREATE_VALUE) {
        const restoreId = panel.script_id;
        select.value = restoreId;
        syncSelectsFrom(select);
        await createScript();
        return;
      }
      selectScript(select.value);
    });
  }

  for (const input of dialerEls("callScriptName")) {
    input.addEventListener("input", () => {
      syncNameInputsFrom(input);
      queueSave();
    });
    input.addEventListener("blur", () => {
      clearTimeout(saveTimer);
      const editor = dialerEls("callScriptEditor")[0];
      flushSave(editor, input);
    });
  }

  for (const editor of dialerEls("callScriptEditor")) {
    editor.addEventListener("input", () => {
      if (editor.readOnly) return;
      syncEditorsFrom(editor);
      queueSave();
    });
    editor.addEventListener("blur", () => {
      if (!panel.bodyEditing) return;
      const next = document.activeElement;
      if (dialerEls("callScriptEditToggle").some((btn) => btn === next)) return;
      clearTimeout(saveTimer);
      const nameInput = dialerEls("callScriptName")[0];
      flushSave(editor, nameInput).then(() => setBodyEditing(false));
    });
  }
}

export function renderCallScriptPanel() {
  bindCallScriptPanelOnce();
  if (!panel.loaded && !panel.loading) {
    loadCallScriptPanel();
  }
}

export function callScriptEditorFocused() {
  const focused = document.activeElement;
  return (
    dialerEls("callScriptEditor").some((editor) => editor === focused)
    || dialerEls("callScriptName").some((input) => input === focused)
  );
}