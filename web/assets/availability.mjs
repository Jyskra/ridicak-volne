// Exclude expired records from new attempts only. Keep the approved source and
// compatible sessions intact. See docs/CATALOGUE_AUDIT.md for evidence.
export const expired = new Map([
  ["RP0605025", { record: 1742, validTo: "2026-12-12T00:00:00" }],
  ["RP0605400", { record: 2374, validTo: "2026-12-12T00:00:00" }],
  ["RP0606036", { record: 2607, validTo: "2026-12-12T00:00:00" }],
  ["RP0606038", { record: 2609, validTo: "2026-12-12T00:00:00" }],
  ["RP0606039", { record: 2610, validTo: "2026-12-12T00:00:00" }],
  ["RP0606040", { record: 2611, validTo: "2026-12-12T00:00:00" }],
  ["RP0606063", { record: 2657, validTo: "2026-12-12T00:00:00" }],
  ["RP0606065", { record: 2659, validTo: "2026-12-12T00:00:00" }],
  ["RP0606247", { record: 3059, validTo: "2026-12-12T00:00:00" }],
  ["RP0606355", { record: 2885, validTo: "2026-12-12T00:00:00" }],
  ["RP0810002", { record: 3474, validTo: "2026-12-12T00:00:00" }],
  ["RP2306014", { record: 5576, validTo: "2026-12-12T00:00:00" }],
]);
export function available(dataset) {
  const questions = dataset.questions.filter((q) => !expired.has(q.id));
  const videos = questions.filter((q) => q.videoPractice).length;
  return {
    ...dataset,
    questions,
    trackableQuestions: questions,
    counts: {
      catalogue: dataset.entries.length,
      total: questions.length,
      regular: questions.length - videos,
      videos,
      b: questions.filter((q) => q.groups.includes("B")).length,
      inactive: dataset.questions.length - questions.length,
    },
  };
}
