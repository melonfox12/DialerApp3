import { byId, render, request, S, setUnauthorizedHandler, showToast } from "../core.js";
import { syncTeamChrome } from "./team.js";
import { drawProspectWaveform, refreshState } from "./dialer.js";
import { applySavedSettings } from "./settings.js";

let supabaseClient = null;

setUnauthorizedHandler(showLoginGate);

function isSignedIn() {
  return Boolean(S.accessToken);
}

async function waitForSupabase(maxMs = 8000) {
  const start = Date.now();
  while (!window.supabase?.createClient && Date.now() - start < maxMs) {
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
}

async function startGoogleSignIn() {
  if (!supabaseClient) {
    showToast("Google sign-in is still loading. Try again in a moment.", true);
    return;
  }
  const { error } = await supabaseClient.auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: window.location.origin + "/" },
  });
  if (error) showLoginGate(error.message);
}

async function signOutAccount() {
  S.accessToken = null;
  await supabaseClient?.auth.signOut();
  showLoginGate();
}

export function showLoginGate(message) {
  const gate = byId("loginGate");
  const error = byId("loginError");
  gate.hidden = false;
  document.querySelector(".app-shell")?.setAttribute("hidden", "hidden");
  if (message) {
    error.hidden = false;
    error.textContent = message;
  } else {
    error.hidden = true;
  }
}

export function hideLoginGate() {
  byId("loginGate").hidden = true;
  document.querySelector(".app-shell")?.removeAttribute("hidden");
}

export function syncAccountChrome(session) {
  const email = session?.user?.email || "";
  const emailEl = byId("accountEmail");
  const signOut = byId("signOutButton");
  emailEl.hidden = !email;
  signOut.hidden = !S.googleSignInConfigured || !isSignedIn();
  emailEl.textContent = email;
  syncSettingsAuthChrome(session);
}

export function syncSettingsAuthChrome(session) {
  const section = byId("settingsAuthSection");
  if (!section) return;
  section.hidden = !S.googleSignInConfigured;
  if (!S.googleSignInConfigured) return;

  const email = session?.user?.email || byId("accountEmail").textContent?.trim() || "";
  const signedIn = isSignedIn();
  const title = byId("settingsAuthTitle");
  const hint = byId("settingsAuthHint");
  const emailEl = byId("settingsAccountEmail");
  const signIn = byId("settingsSignInButton");
  const signOut = byId("settingsSignOutButton");

  title.textContent = signedIn ? "Signed in" : "Sign in";
  emailEl.hidden = !email;
  emailEl.textContent = email || "";
  signIn.hidden = signedIn || !S.googleAuthEnabled;
  signOut.hidden = !signedIn;

  if (signedIn) {
    hint.textContent = "Your prospects, settings, and call history stay tied to this Google account.";
  } else if (!S.googleAuthEnabled) {
    hint.textContent = "Sign-in is still loading. Close and reopen settings if Continue with Google does not appear.";
  } else {
    hint.textContent = "Sign in with Google to sync prospects, settings, and call history across devices.";
  }
}

export async function refreshAccountContext() {
  if (!S.googleAuthEnabled || !S.accessToken) {
    S.canManageTeam = false;
    S.orgRole = "";
    S.orgId = "";
    syncTeamChrome();
    return;
  }
  try {
    const me = await request("/api/auth/me");
    S.canManageTeam = Boolean(me.can_manage_team);
    S.orgRole = me.role || "";
    S.orgId = me.org_id || "";
    syncTeamChrome();
  } catch {
    S.canManageTeam = false;
    syncTeamChrome();
  }
}

export async function bootApp() {
  hideLoginGate();
  drawProspectWaveform(0);
  S.performanceFetchedAt = 0;
  refreshState();
  request("/api/settings").then((settings) => {
    applySavedSettings(settings);
    if (settings.credentials_managed_by_org) return;
    if (!settings.account_sid || !settings.has_auth_token || !settings.api_key || !settings.has_api_secret || !settings.twiml_app_sid || !settings.public_base_url) {
      showToast("Complete your Twilio Voice credentials and callback URL in Settings to start dialing.");
    }
  }).catch(() => {});
  refreshAccountContext().catch(() => {});
}

export async function initAuth() {
  const config = await fetch("/api/auth/config").then((response) => response.json());
  S.googleSignInConfigured = Boolean(config.google);
  if (config.google) {
    await waitForSupabase();
  }
  S.googleAuthEnabled = Boolean(config.google && window.supabase?.createClient);
  syncSettingsAuthChrome(null);
  if (!S.googleAuthEnabled) {
    await bootApp();
    return;
  }
  supabaseClient = window.supabase.createClient(config.url, config.anonKey);
  supabaseClient.auth.onAuthStateChange((_event, session) => {
    S.accessToken = session?.access_token || null;
    syncAccountChrome(session);
    refreshAccountContext().then(() => render()).catch(() => render());
  });
  const { data: { session } } = await supabaseClient.auth.getSession();
  S.accessToken = session?.access_token || null;
  syncAccountChrome(session);
  if (session) {
    await bootApp();
    return;
  }
  showLoginGate();
}

export function bindAuth() {
  byId("googleSignInButton").addEventListener("click", () => { void startGoogleSignIn(); });
  byId("settingsSignInButton")?.addEventListener("click", () => { void startGoogleSignIn(); });
  byId("signOutButton").addEventListener("click", () => { void signOutAccount(); });
  byId("settingsSignOutButton")?.addEventListener("click", () => { void signOutAccount(); });
}
