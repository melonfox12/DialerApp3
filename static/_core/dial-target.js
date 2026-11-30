import { state } from "./state.js";
import { formatPhoneNumber } from "./phone.js";

export function prospectCallForLead(leadId) {
  if (!leadId) return null;
  return (state.in_flight || []).find((call) => call.lead_id === leadId || call.lead?.id === leadId) || null;
}

export function dialAltForLead(lead) {
  if (!lead) return false;
  const call = prospectCallForLead(lead.id);
  if (call?.dial_line === "alt") return true;
  if (state.active_lead?.id === lead.id && state.active_dial_line === "alt") return true;
  if (state.next_lead?.id === lead.id && state.next_dial_line === "alt") return true;
  return false;
}

export function dialedNumberForLead(lead) {
  if (!lead) return "";
  const call = prospectCallForLead(lead.id);
  if (call?.dialed_phone) return call.dialed_phone;
  if (state.active_lead?.id === lead.id && state.active_dialed_phone) return state.active_dialed_phone;
  if (state.next_lead?.id === lead.id && state.next_dial_phone) return state.next_dial_phone;
  if (dialAltForLead(lead)) return lead.alt_phone || "";
  return lead.phone || "";
}

export function dialTargetLabel(lead) {
  if (!dialAltForLead(lead)) return "";
  const phone = formatPhoneNumber(dialedNumberForLead(lead));
  return phone ? `Alt phone · ${phone}` : "Alt phone";
}