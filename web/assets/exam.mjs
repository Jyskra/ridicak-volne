import { createSession, sampleQuestions, topicPoints, reviewSession } from "./model.mjs";

// § 17, vyhláška 167/2002 Sb. Scope and format are separate decisions.
export const QUOTAS = {
  "road-rules": 10,
  "safe-driving": 4,
  "signs-signals": 3,
  "traffic-situations": 3,
  "vehicle-conditions": 2,
  "related-regulations": 2,
  "first-aid": 1,
};
export const PASS = 43;
export const MAX = Object.entries(QUOTAS).reduce((sum, [topic, n]) => sum + n * topicPoints[topic], 0);
export const SIZE = Object.values(QUOTAS).reduce((a, b) => a + b, 0);

export function practiceExamItems(active, includeClips = false) {
  return active.filter(
    (q) => (q.category !== "safe-driving" || q.groups.includes("B")) && (includeClips || !q.videoPractice),
  );
}

export function examPools(questions) {
  const pools = Object.fromEntries(Object.keys(QUOTAS).map((topic) => [topic, []]));
  const ids = new Set();
  for (const q of questions) {
    if (!Object.hasOwn(pools, q.category) || q.points !== topicPoints[q.category] || ids.has(q.id) || !q.correctId)
      throw new Error("Invalid exam pool");
    ids.add(q.id);
    pools[q.category].push(q);
  }
  return pools;
}

export function drawExam(pools, random = Math.random) {
  return Object.entries(QUOTAS).flatMap(([topic, count]) => sampleQuestions(pools[topic], count, random));
}

export function createExam(dataset, pool, minutes, now = Date.now(), random = Math.random) {
  if (![30, 60].includes(minutes)) throw new RangeError("Invalid exam time");
  const drawn = drawExam(examPools(pool), random);
  const base = createSession(
    { ...dataset, questions: drawn },
    { mode: "timed", count: SIZE, now, durationMs: minutes * 60000, random: () => 0 },
  );
  return { ...base, exam: true };
}

export function assertExam(session, questions) {
  if (!session.exam) return;
  if (
    session.exam !== true ||
    session.mode !== "timed" ||
    ![1800000, 3600000].includes(session.deadline - session.startedAt)
  )
    throw new Error("Invalid exam");
  const pools = examPools(session.questionIds.map((id) => questions.get(id)));
  if (Object.entries(QUOTAS).some(([topic, n]) => pools[topic].length !== n))
    throw new Error("Invalid exam quotas");
}

export function pointsFor(review) {
  const points = review.reduce((sum, item) => sum + (item.status === "correct" ? item.question.points : 0), 0);
  return { points, passed: points >= PASS };
}

export function examScore(session, dataset) {
  if (!session.exam) throw new Error("Not an exam");
  return pointsFor(reviewSession(session, dataset));
}

// Wall time advances during sleep. Monotonic time prevents a slower or rewound
// wall clock from buying time. After a reload only the persisted floor survives.
export function createClock(wall = Date.now, mono = () => performance.now()) {
  let id, anchor, origin;
  return (session) => {
    const now = wall(),
      tick = mono();
    if (session?.status !== "active") return now;
    if (session.id !== id) {
      id = session.id;
      anchor = Math.max(now, session.startedAt, session.checkedAt ?? 0);
      origin = tick;
    }
    const floor = Math.max(session.startedAt, session.checkedAt ?? 0, anchor + Math.floor(tick - origin));
    if (session.deadline && now + 1000 < floor) return session.deadline;
    if (now > floor) {
      anchor = now;
      origin = tick;
    }
    return Math.max(now, floor);
  };
}
