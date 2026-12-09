const vocabulary = JSON.parse(document.getElementById("vocabulary")?.textContent || "{}");

export const QUOTE_LOST_REASONS = vocabulary.quoteLostReasons || [
  "Price",
  "Timing",
  "Went with another sub",
  "No response",
  "Other",
];

export const PIPELINE_PICKER_STATUSES = {
  schedule_mobilize: { field: "job_start_date", label: "Job start date", type: "date" },
  clean: { field: "clean_last_day", label: "Clean last day", type: "date" },
  invoice_paid: { field: "payment_terms_days", label: "Payment terms (days)", type: "number", defaultValue: 30 },
};