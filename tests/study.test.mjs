import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  prepareCatalogue,
  createSession,
  finishSession,
  chooseAnswer,
  emptyProgress,
  expireSession,
  currentProgress,
} from "../web/assets/model.mjs";
import { studyDataset, complete, activity, adaptive, stats, isMastered } from "../web/assets/study.mjs";
import {
  practiceExamItems,
  createClock,
  drawExam,
  examPools,
  pointsFor,
  createExam,
  examScore,
  assertExam,
} from "../web/assets/exam.mjs";
import { emptyState, restore, backup, importBackup } from "../web/assets/storage.mjs";

const data = (name) => JSON.parse(readFileSync(new URL("../web/data/" + name + ".json", import.meta.url)));
const practice = data("practice"),
  catalogue = data("catalogue");
const model = prepareCatalogue(practice, catalogue);
const ds = studyDataset(model);
const [q] = ds.questions;
test("10,000 seeded draws from real data including external clips", () => {
  let seed = 123456;
  const random = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  const pools = examPools(ds.questions);
  const seen = new Set();
  for (let i = 0; i < 10000; i++) {
    const items = drawExam(pools, random);
    assert.equal(new Set(items.map((item) => item.id)).size, 25);
    assert.equal(
      items.reduce((s, item) => s + item.points, 0),
      50,
    );
    const counts = {};
    for (const item of items) {
      seen.add(item.id);
      counts[item.category] = (counts[item.category] ?? 0) + 1;
    }
    assert.deepEqual(counts, {
      "road-rules": 10,
      "safe-driving": 4,
      "signs-signals": 3,
      "traffic-situations": 3,
      "vehicle-conditions": 2,
      "related-regulations": 2,
      "first-aid": 1,
    });
  }
  assert.equal(seen.size, ds.questions.length);
  assert.throws(() => drawExam(examPools(model.groupBQuestions)));
});
test("43 passes, 42 fails, timed sessions do not expose live results", () => {
  for (const target of [42, 43]) {
    let session = createExam(ds, model.questions, 60, 100);
    assertExam(session, ds.byId);
    assert.throws(() => examScore(session, ds));
    let lost = 50 - target;
    for (const id of session.questionIds) {
      const item = ds.byId.get(id);
      if (item.points <= lost) lost -= item.points;
      else session = chooseAnswer(session, ds, id, item.correctId, 200);
    }
    session = finishSession(session, ds, 300);
    assert.deepEqual(examScore(session, ds), { points: target, passed: target === 43 });
    const progress = complete(emptyProgress(), session, ds);
    assert.equal(restore({ progress, session }, ds).progress.history[0].points, target);
    assert.equal(complete(progress, session, ds), progress);
  }
  assert.equal(pointsFor([{ status: "incorrect", question: q }]).points, 0);
});
test("old practice revision, flags and deadline survive migration, backups omit active session", () => {
  const old = practice.questions[0];
  const session = createSession(practice, { mode: "timed", count: 1, ids: [old.id] });
  const state = restore({ progress: emptyProgress(), session, index: 0, marked: [old.id] }, ds);
  assert.equal(state.session.deadline, session.deadline);
  assert.deepEqual(state.marked, [old.id]);
  assert.deepEqual(importBackup(backup(state), ds), emptyState());
  for (const bad of [
    { daily: -1 },
    { saved: ["<script>"] },
    { progress: { schema: 1, history: [{}], questions: {} } },
    { theme: '" onclick' },
  ]) {
    assert.throws(() => importBackup(JSON.stringify({ ...JSON.parse(backup(state)), ...bad }), ds));
  }
});
test("clock rewind, monotonic progress, reload and expiry", () => {
  let wall = 5000,
    mono = 0;
  const now = createClock(
    () => wall,
    () => mono,
  );
  const session = createExam(ds, ds.questions, 30, wall);
  assert.equal(now(session), 5000);
  mono += 800;
  assert.equal(now(session), 5800);
  wall = 1000;
  assert.equal(expireSession(session, ds, now(session)).status, "expired");
  const restored = createClock(
    () => 9000,
    () => 0,
  );
  assert.equal(restored({ ...session, checkedAt: 14000 }), session.deadline);
});
test("mistakes, early repetitions, due dates, mastery, coverage and revised questions", () => {
  let progress = emptyProgress(),
    now = 1;
  function answer(correct) {
    let s = createSession(ds, { ids: [q.id], now });
    s = chooseAnswer(s, ds, q.id, q.choices.find((c) => (c.id === q.correctId) === correct).id, now);
    progress = complete(progress, finishSession(s, ds, now), ds);
  }
  answer(false);
  assert.equal(stats(ds, progress, now).mistakes, 1);
  assert.equal(adaptive(ds.questions, progress, 5)[0].id, q.id);
  answer(true);
  answer(true);
  assert.equal(progress.questions[q.id].level, 1);
  for (let i = 0; i < 2; i++) {
    now = progress.questions[q.id].due;
    answer(true);
  }
  assert.ok(isMastered(progress.questions[q.id], now));
  assert.equal(currentProgress(progress, { ...q, revision: "changed" }), null);
  assert.equal(stats(ds, progress, now).total, model.questionCounts.trackable);
  assert.equal(stats(ds, progress, now).mastered, 1);
  assert.equal(stats(ds, progress, now).readiness, null);
  assert.ok(!adaptive(ds.questions, progress, 10, now).includes(q));
  answer(false);
  assert.equal(stats(ds, progress, now).mastered, 0);
  assert.deepEqual(importBackup(backup({ ...emptyState(), progress }), ds).progress, progress);
});
test("empty attempts never extend a streak", () => {
  const now = new Date(2026, 9, 26, 12).getTime();
  const result = activity(
    [1, 2, 4, 0].map((day) => ({ finishedAt: now - day * 86400000, correct: Number(day > 0), incorrect: 0 })),
    now,
  );
  assert.equal(result.streak, 2);
  assert.equal(result.weekCount, 0);
});
test("bad catalogue metadata, points and changed approved images fail closed", () => {
  for (const change of [{ points: 3 }, { category: "abc" }, { id: ds.questions[1].id }]) {
    const bad = structuredClone(catalogue);
    Object.assign(bad.questions[0], change);
    assert.throws(() => prepareCatalogue(practice, bad));
  }
  const bad = structuredClone(catalogue);
  delete bad.questions.find((i) => i.id === practice.questions.find((j) => j.image).id).image;
  assert.throws(() => prepareCatalogue(practice, bad));
});

import { compileRules } from "../web/assets/explanations.mjs";
import { explanationEvidence, reviewedExplanation } from "../web/assets/model.mjs";
import { available, expired } from "../web/assets/availability.mjs";
test("reviewed templates require an exact binding for each wrong answer and pictured evidence", () => {
  const question = ds.questions.find((q) => q.image);
  const choice = question.choices.find((c) => c.id !== question.correctId).id;
  const binding = { id: question.id, choice, evidence: explanationEvidence(question) };
  const rule = {
    id: "test",
    reviewedBy: "Test",
    verified: true,
    reviewedOn: "2026-12-12",
    sourceUrl: question.sourceUrl,
    why: "reason",
    tip: "tip",
    bindings: [binding],
  };
  assert.deepEqual(Object.keys(compileRules([rule], ds.byId)), []);
  binding.visualEvidence = "Fixture only";
  const approvals = compileRules([rule], ds.byId);
  assert.equal(reviewedExplanation(question, choice, approvals).why, "reason");
  assert.equal(reviewedExplanation({ ...question, text: "other" }, choice, approvals), null);
  assert.throws(() => compileRules([rule, rule], ds.byId));
});
test("all active views use the same denominator and inactive codes remain recoverable", () => {
  const live = available(ds);
  assert.equal(live.counts.total, live.counts.regular + live.counts.videos);
  assert.equal(live.counts.total + live.counts.inactive, model.entries.length);
  assert.equal(
    stats(live, emptyProgress()).topics.reduce((n, t) => n + t.total, 0),
    live.counts.total,
  );
  assert.equal(live.counts.b, live.questions.filter((q) => q.groups.includes("B")).length);
  for (const code of expired.keys()) {
    assert.ok(ds.byId.has(code));
    assert.ok(!live.questions.some((q) => q.id === code));
  }
});

test("10,000 mixed practice exams respect the active set, scope and video opt-in", () => {
  let seed = 937;
  const random = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  for (const includeClips of [true, false]) {
    const items = practiceExamItems(available(ds).questions, includeClips);
    const pools = examPools(items);
    const seen = new Set();
    for (let i = 0; i < 5000; i++) {
      const draw = drawExam(pools, random);
      assert.equal(new Set(draw.map((q) => q.id)).size, 25);
      assert.equal(
        draw.reduce((sum, q) => sum + q.points, 0),
        50,
      );
      for (const q of draw) {
        assert.ok(!expired.has(q.id));
        assert.ok(includeClips || !q.videoPractice);
        assert.ok(q.category !== "safe-driving" || q.groups.includes("B"));
        seen.add(q.id);
      }
    }
    assert.equal(seen.size, items.length);
  }
});

test("the published expiry filter exactly matches the official evidence", () => {
  const report = JSON.parse(readFileSync(new URL("../docs/validity.json", import.meta.url)));
  assert.equal(report.edition, catalogue.officialRelease);
  assert.equal(report.listed, ds.questions.length);
  assert.equal(report.lessonUnion, available(ds).questions.length);
  assert.equal(expired.size, Object.keys(report.expired).length);
  for (const [id, { record, validTo, evidenceSha256 }] of Object.entries(report.expired)) {
    assert.match(evidenceSha256, /^[0-9a-f]{64}$/);
    assert.deepEqual(expired.get(id), { record, validTo });
  }
});
