import { currentProgress, progressSummary, recordSession, sampleQuestions, TOPICS } from "./model.mjs";
import { MAX, examScore } from "./exam.mjs";

const DAY = 86400000;
export const intervals = [0, 1, 3, 7, 14, 30, 60];
export const percent = (n, total) => (total ? Math.round((n / total) * 100) : null);
export const isImage = (q) => Boolean(q.image || q.choices.some((c) => c.image));
export const hasVideo = (q) => Boolean(q.videoPractice);
export const isB = (q) => q.groups.includes("B");

export function studyDataset(catalogue) {
  const questions = catalogue.trackableQuestions.map((q) => (q.videoPractice ? { ...q, ...q.videoPractice } : q));
  return { ...catalogue, questions, byId: new Map(questions.map((q) => [q.id, q])) };
}

export function complete(progress, session, dataset) {
  const updated = recordSession(progress, session, dataset);
  if (updated === progress) return progress;
  for (const id of Object.keys(session.answers)) {
    const old = currentProgress(progress, dataset.byId.get(id));
    const entry = updated.questions[id];
    // Early repetitions maintain the current box. Mastery needs spaced recall.
    const level = old?.level ?? 0;
    const advance = !old?.lastCorrect || !old.due || old.due <= session.finishedAt;
    entry.level = entry.lastCorrect ? Math.min(level + Number(advance), intervals.length - 1) : 0;
    entry.due = entry.lastCorrect && !advance ? old.due : session.finishedAt + intervals[entry.level] * DAY;
  }
  if (session.exam) Object.assign(updated.history.at(-1), { exam: true, ...examScore(session, dataset) });
  return updated;
}

export function isMastered(entry, now) {
  return entry?.level >= 3 && entry.lastCorrect && entry.due > now;
}

export function due(entry, now) {
  return Boolean(entry && (!entry.lastCorrect || !entry.due || entry.due <= now));
}

export function adaptive(pool, progress, count, now = Date.now(), random = Math.random) {
  const fresh = [],
    review = [],
    later = [];
  for (const q of sampleQuestions(pool, pool.length, random)) {
    const entry = currentProgress(progress, q);
    if (!entry) fresh.push(q);
    else if (due(entry, now)) review.push(q);
    else later.push(q);
  }
  const byDue = (a, b) => (currentProgress(progress, a).due ?? 0) - (currentProgress(progress, b).due ?? 0);
  review.sort(byDue);
  later.sort(byDue);
  const selected = [];
  let i = 0,
    j = 0;
  while (selected.length < count && (i < fresh.length || j < review.length)) {
    const useFresh = j === review.length || (i < fresh.length && selected.length % 3 === 1);
    selected.push(useFresh ? fresh[i++] : review[j++]);
  }
  return selected.concat(later.slice(0, count - selected.length));
}

// Local dates expressed as consecutive integers even across DST changes.
export function dayNumber(time) {
  const d = new Date(time);
  return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / DAY;
}
export function activity(history, now) {
  const today = dayNumber(now);
  const monday = today - ((new Date(now).getDay() + 6) % 7);
  const days = new Map();
  for (const row of history) {
    const n = row.correct + row.incorrect;
    if (!n) continue;
    const index = dayNumber(row.finishedAt);
    const day = days.get(index) ?? { n: 0, correct: 0 };
    days.set(index, { n: day.n + n, correct: day.correct + row.correct });
  }
  const week = Array.from({ length: 7 }, (_, i) => days.get(monday + i)?.n ?? 0);
  let longest = 0,
    run = 0,
    previous;
  for (const day of [...days.keys()].sort((a, b) => a - b)) {
    run = previous === day - 1 ? run + 1 : 1;
    previous = day;
    longest = Math.max(longest, run);
  }
  return {
    today,
    monday,
    days,
    week,
    todayCount: days.get(today)?.n ?? 0,
    weekCount: week.reduce((a, b) => a + b, 0),
    longest,
    streak: previous >= today - 1 ? run : 0,
  };
}

export function stats(dataset, progress, now = Date.now()) {
  const summary = progressSummary(progress, dataset);
  const topics = Object.entries(TOPICS).map(([id, name]) => {
    const pool = dataset.questions.filter((q) => q.category === id);
    const entries = pool.map((q) => currentProgress(progress, q)).filter(Boolean);
    const correct = entries.filter((e) => e.lastCorrect).length;
    return {
      id,
      name,
      total: pool.length,
      seen: entries.length,
      correct,
      mastered: entries.filter((e) => isMastered(e, now)).length,
      reviews: entries.filter((e) => due(e, now)).length,
      accuracy: percent(correct, entries.length),
    };
  });
  const sum = (key) => topics.reduce((s, t) => s + t[key], 0);
  const weak = topics.filter((t) => t.seen > t.correct).sort((a, b) => a.accuracy - b.accuracy || b.seen - a.seen);
  const exams = progress.history.filter((row) => row.exam);
  const coverage = summary.seen / summary.total;
  const fresh = (summary.seen - sum("reviews")) / summary.total;
  const mastery = topics.reduce((s, t) => s + (t.total ? t.mastered / t.total : 0), 0) / topics.length;
  const recent = exams.slice(-5);
  const score = recent.reduce((s, row) => s + row.points, 0) / (Math.max(1, recent.length) * MAX);
  const readiness = summary.seen && recent.length ? Math.round(25 * (coverage + fresh + mastery + score)) : null;
  return {
    ...summary,
    ...activity(progress.history, now),
    topics,
    weak,
    exams,
    readiness,
    mastered: sum("mastered"),
    reviews: sum("reviews"),
  };
}
