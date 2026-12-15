const vocabulary = JSON.parse(document.getElementById("vocabulary")?.textContent || "{}");

export const TAG_TIERS = vocabulary.prospectTagTiers || ["A", "B", "C", "D"];
export const TAG_TOWNS = vocabulary.prospectTagSampleTowns || [];
export const BUYER_TYPES = vocabulary.prospectBuyerTypes || [
  { key: "owner_builder", label: "Owner-builder" },
  { key: "pm", label: "PM" },
  { key: "super", label: "Super" },
  { key: "estimator", label: "Estimator" },
];

function buyerLabel(key) {
  const k = String(key || "").trim();
  const hit = BUYER_TYPES.find((item) => item.key === k);
  return hit ? hit.label : k ? k.replace(/_/g, " ") : "No role";
}

export function pipelineTagDisplay(lead) {
  const tier = TAG_TIERS.includes(lead?.lead_tier) ? lead.lead_tier : "C";
  const town = String(lead?.town || "").trim() || String(lead?.city || "").trim();
  const buyer = String(lead?.buyer_type || "").trim();
  return {
    tier: { kind: "tier", value: tier, label: `Tier ${tier}` },
    town: { kind: "town", value: town, label: town || "No town" },
    buyer: { kind: "buyer", value: buyer, label: buyerLabel(buyer) },
  };
}

function pillClass(tag) {
  const empty = !tag.value;
  if (tag.kind === "tier") {
    const letter = String(tag.value || "c").toLowerCase();
    return `pipeline-tag pipeline-tag--tier pipeline-tag--tier-${letter}${empty ? " pipeline-tag--empty" : ""}`;
  }
  if (tag.kind === "town") {
    return `pipeline-tag pipeline-tag--town${empty ? " pipeline-tag--empty" : ""}`;
  }
  const slug = String(tag.value || "unset").replace(/_/g, "-");
  return `pipeline-tag pipeline-tag--buyer pipeline-tag--buyer-${slug}${empty ? " pipeline-tag--empty" : ""}`;
}

export function mountPipelineTagPills(host, lead) {
  host.replaceChildren();
  const row = document.createElement("div");
  row.className = "pipeline-card-tags";
  row.setAttribute("aria-label", "Prospect tags");
  const tags = pipelineTagDisplay(lead);
  for (const tag of [tags.tier, tags.town, tags.buyer]) {
    const pill = document.createElement("span");
    pill.className = pillClass(tag);
    pill.textContent = tag.label;
    pill.title = tag.kind === "tier" ? "Tier" : tag.kind === "town" ? "Town" : "Buyer type";
    row.append(pill);
  }
  host.append(row);
  return row;
}

export function mountPipelineTagEditors(host, lead, { onSave, stopBubble }) {
  host.replaceChildren();
  const wrap = document.createElement("div");
  wrap.className = "pipeline-card-tag-editors";

  const tierSelect = document.createElement("select");
  tierSelect.className = "pipeline-card-field-input";
  tierSelect.setAttribute("aria-label", "Tier tag");
  for (const tier of TAG_TIERS) {
    const opt = document.createElement("option");
    opt.value = tier;
    opt.textContent = `Tier ${tier}`;
    tierSelect.append(opt);
  }
  tierSelect.value = TAG_TIERS.includes(lead.lead_tier) ? lead.lead_tier : "C";

  const townInput = document.createElement("input");
  townInput.type = "text";
  townInput.className = "pipeline-card-field-input";
  townInput.placeholder = "Town";
  townInput.setAttribute("aria-label", "Town tag");
  townInput.value = lead.town || "";
  if (TAG_TOWNS.length) townInput.setAttribute("list", "pipeline-town-suggestions");

  const buyerSelect = document.createElement("select");
  buyerSelect.className = "pipeline-card-field-input";
  buyerSelect.setAttribute("aria-label", "Buyer type tag");
  const emptyOpt = document.createElement("option");
  emptyOpt.value = "";
  emptyOpt.textContent = "Buyer type…";
  buyerSelect.append(emptyOpt);
  for (const item of BUYER_TYPES) {
    const opt = document.createElement("option");
    opt.value = item.key;
    opt.textContent = item.label;
    buyerSelect.append(opt);
  }
  buyerSelect.value = String(lead.buyer_type || "");

  const flush = (anchor) => {
    onSave(
      { lead_tier: tierSelect.value, town: townInput.value, buyer_type: buyerSelect.value },
      anchor,
    );
  };
  tierSelect.addEventListener("change", () => flush(tierSelect));
  townInput.addEventListener("change", () => flush(townInput));
  buyerSelect.addEventListener("change", () => flush(buyerSelect));

  const label = document.createElement("span");
  label.className = "pipeline-card-field-label";
  label.textContent = "Tags (tier · town · buyer type)";

  wrap.append(label, tierSelect, townInput, buyerSelect);
  host.append(wrap);
  if (stopBubble) {
    for (const node of [wrap, tierSelect, townInput, buyerSelect]) stopBubble(node);
  }
}