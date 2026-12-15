const vocabulary = JSON.parse(document.getElementById("vocabulary")?.textContent || "{}");

export const QUOTE_LOST_REASONS = vocabulary.quoteLostReasons || [
  "Price",
  "Timing",
  "Went with another sub",
  "No response",
  "Other",
];

export const PIPELINE_PICKER_STATUSES = {
  scheduled: { field: "job_start_date", label: "Job start date", type: "date" },
};