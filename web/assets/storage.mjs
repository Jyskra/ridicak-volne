import { emptyProgress, supportsSessionVersion, validateProgress, validateSession } from "./model.mjs";
import { assertExam, MAX, PASS, SIZE } from "./exam.mjs";
import { emptySigns, restoreSigns } from "./sign-study.mjs";
import { intervals } from "./study.mjs";

export const STORAGE_KEY = "ridicak-volne-preview-v1";
export const BACKUP = "ridicak-volne/2";
export function emptyState() {
  return {
    progress: emptyProgress(),
    signs: emptySigns(),
    session: null,
    index: 0,
    marked: [],
    saved: [],
    showExplanations: true,
    daily: 10,
    weekly: 70,
    theme: "auto",
  };
}

function check(condition) {
  if (!condition) throw new TypeError("Invalid study data");
}
const time = (n) => Number.isSafeInteger(n) && n >= 0 && n <= 8640000000000000;
const code = (id) => typeof id === "string" && /^[A-Z]{2}\d{7}$/.test(id);

export function restore(raw, dataset) {
  check(raw && typeof raw === "object" && !Array.isArray(raw));
  const progress = validateProgress(raw.progress);
  for (const [id, item] of Object.entries(progress.questions)) {
    check(code(id));
    if (item.level !== undefined || item.due !== undefined) {
      check(
        Number.isInteger(item.level) &&
          item.level >= 0 &&
          item.level < intervals.length &&
          item.level <= item.correctCount &&
          item.level > 0 === item.lastCorrect &&
          time(item.due),
      );
    }
  }
  for (const row of progress.history) {
    check(time(row.finishedAt));
    if (row.exam !== undefined || row.points !== undefined) {
      check(
        row.exam === true &&
          row.total === SIZE &&
          row.mode === "timed" &&
          Number.isInteger(row.points) &&
          row.points >= row.correct &&
          row.points <= Math.min(MAX, 4 * row.correct, MAX - SIZE + row.correct) &&
          row.passed === row.points >= PASS,
      );
    }
  }
  const { daily = 10, weekly = 70, theme = "auto", saved = [], showExplanations = true } = raw;
  check(
    Number.isInteger(daily) &&
      daily > 0 &&
      daily <= 1000 &&
      Number.isInteger(weekly) &&
      weekly > 0 &&
      weekly <= 7000,
  );
  check(
    ["light", "dark", "auto"].includes(theme) &&
      Array.isArray(saved) &&
      saved.every(code) &&
      typeof showExplanations === "boolean",
  );
  const state = {
    ...emptyState(),
    progress,
    daily,
    weekly,
    theme,
    saved: [...new Set(saved)],
    showExplanations,
  };
  state.signs = restoreSigns(raw.signs);
  if (raw.session && supportsSessionVersion(dataset, raw.session.datasetVersion)) {
    const session = validateSession(raw.session, dataset);
    assertExam(session, dataset.byId);
    check(time(session.startedAt) && (!session.deadline || time(session.deadline)));
    if (session.checkedAt !== undefined) check(time(session.checkedAt) && session.checkedAt >= session.startedAt);
    state.session = session;
    state.index = Number.isInteger(raw.index)
      ? Math.min(Math.max(0, raw.index), session.questionIds.length - 1)
      : 0;
    state.marked = Array.isArray(raw.marked)
      ? [...new Set(raw.marked.filter((id) => session.questionIds.includes(id)))]
      : [];
  }
  return state;
}

// Backups intentionally cannot inject a timer, or resurrect an active exam.
export function backup(state) {
  const { progress, signs, daily, weekly, theme, saved, showExplanations } = state;
  return JSON.stringify({ format: BACKUP, progress, signs, daily, weekly, theme, saved, showExplanations });
}
export function importBackup(text, dataset) {
  const payload = JSON.parse(text);
  check(payload?.format === BACKUP && !payload.session);
  return restore(payload, dataset);
}
export function readState(dataset) {
  const value = localStorage.getItem(STORAGE_KEY);
  return value === null ? emptyState() : restore(JSON.parse(value), dataset);
}
export function saveState(state) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}
export function serialize(write) {
  return navigator.locks ? navigator.locks.request(STORAGE_KEY, write) : write();
}
