import assert from "node:assert/strict";
import test from "node:test";
import {
  chooseAnswer, createSession, emptyProgress, expireSession, explanationEvidence, finishSession, prepareCatalogue,
  progressSummary, recordSession, recordVideoAnswer, remainingMs, reviewedExplanation, reviewSession, sampleQuestions, scoreSession,
  validateDataset, validateProgress, validateSession,
} from "../web/assets/model.mjs";

const sourceUrl = "https://etesty.md.gov.cz/ro/DLArea/Index?id=3";

test("reviewed feedback follows the question and choice IDs and expires when the evidence changes", () => {
  const image = { src: "./media/fixture.png", sha256: "fixture", width: 20, height: 10 };
  const [original, other] = fixture().questions;
  const question = { ...original, image, choices: original.choices.map((choice) => ({ ...choice, image })) };
  const wrong = question.choices.find(({ id }) => id !== question.correctId);
  const response = { why: "Reason for this particular choice", tip: "Recognise the key detail", sourceUrl };
  const general = { text: "Why the right answer works", sourceUrl };
  const review = { verified: true, reviewedBy: "Fixture reviewer", reviewedOn: "2026-12-05",
    evidence: explanationEvidence(question), general, byChoice: { [wrong.id]: response } };
  const approvals = { [question.id]: review, [other.id]: review };

  assert.deepEqual(reviewedExplanation(question, wrong.id, approvals), response);
  assert.deepEqual(reviewedExplanation({ ...question, choices: [...question.choices].reverse() }, wrong.id, approvals), response);
  assert.deepEqual(reviewedExplanation(question, question.correctId, approvals), general);
  assert.deepEqual(reviewedExplanation(question, undefined, approvals), general);
  assert.equal(reviewedExplanation({ ...question, id: other.id }, wrong.id, approvals), null);
  const changes = [
    { ...question, revision: "new-revision" },
    { ...question, text: "New prompt" },
    { ...question, correctId: wrong.id },
    { ...question, image: { ...image, sha256: "new-digest" } },
    { ...question, media: [{ kind: "video", url: sourceUrl }] },
    { ...question, choices: question.choices.map((choice) => ({ ...choice, text: "Changed option" })) },
    { ...question, choices: question.choices.map((choice) => ({ ...choice, image: undefined })) },
  ];
  for (const changed of changes) assert.equal(reviewedExplanation(changed, wrong.id, approvals), null);
  assert.equal(reviewedExplanation(question, wrong.id, { [question.id]: { ...review, verified: false } }), null);
  assert.equal(reviewedExplanation({ ...question, explanation: { ...general, verified: true } }, wrong.id, {}), null);
  assert.deepEqual(reviewedExplanation({ ...question, explanation: { ...review, general: undefined, ...general } },
    question.correctId, {}), general);
});

test("review reports original positions and keeps unanswered questions out of the mistake set", () => {
  const dataset = fixture();
  const session = createSession(dataset, { mode: "timed", count: 3, random: () => 0, now: 1000 });
  const [right, wrong] = dataset.questions;
  const answered = chooseAnswer(chooseAnswer(session, dataset, right.id, right.correctId, 1001),
    dataset, wrong.id, wrong.choices.find(({ id }) => id !== wrong.correctId).id, 1002);
  assert.throws(() => reviewSession(answered, dataset), RangeError);
  const finished = finishSession(answered, dataset, 1003);
  const rows = reviewSession(finished, dataset);
  assert.deepEqual(rows.map(({ position, status }) => [position, status]), [
    [1, "correct"], [2, "incorrect"], [3, "unanswered"],
  ]);
  assert.deepEqual(rows.filter(({ status }) => status === "incorrect").map(({ question }) => question.id), [wrong.id]);
});

function fixture() {
  return {
    schema: 1,
    version: "fixture-v1",
    officialRelease: "2026-10-08",
    sourceUrl,
    scope: "Synthetic practice fixture",
    questions: ["q1", "q2", "q3"].map((id) => ({
      id,
      revision: "r1",
      category: "safe-driving",
      text: `Fixture ${id}`,
      choices: [
        { id: "A", text: "First option" },
        { id: "B", text: "Second option" },
        { id: "C", text: "Third option" },
      ],
      correctId: "B",
      sourceUrl,
    })),
  };
}

function start(dataset, options = {}) {
  return createSession(dataset, { id: "attempt-1", now: 1_000, random: () => 0, ...options });
}

function roundTrip(value) {
  return JSON.parse(JSON.stringify(value));
}

test("validates IDs, releases, official URLs, and the explicit correct choice", () => {
  const dataset = fixture();
  assert.equal(validateDataset(dataset), dataset);
  for (const damaged of [
    { ...dataset, officialRelease: "2026-02-31" },
    { ...dataset, sourceUrl: "https://etesty.md.gov.cz.example.com/" },
    { ...dataset, sourceUrl: "https://reviewer@etesty.md.gov.cz/" },
    { ...dataset, status: "candidate-unapproved" },
    { ...dataset, questions: [dataset.questions[0], dataset.questions[0]] },
    { ...dataset, questions: [{ ...dataset.questions[0], correctId: "D" }] },
    { ...dataset, questions: [{ ...dataset.questions[0], category: "other" }] },
    { ...dataset, questions: [{ ...dataset.questions[0], choices: [{ id: "A", text: "x" }, { id: "A", text: "y" }] }] },
  ]) {
    assert.throws(() => validateDataset(damaged), TypeError);
  }
});

test("accepts image-only options with local verified metadata and rejects external or changed media paths", () => {
  const dataset = fixture();
  const checksum = "a".repeat(64);
  const image = { src: `./media/${checksum}.jpg`, sha256: checksum, width: 800, height: 600 };
  dataset.questions[0].choices[0] = { id: "A", text: "", image };
  assert.equal(validateDataset(dataset), dataset);
  for (const src of ["https://etesty.md.gov.cz/image.jpg", `./media/${"b".repeat(64)}.jpg`]) {
    dataset.questions[0].choices[0].image = { ...image, src };
    assert.throws(() => validateDataset(dataset), TypeError);
  }
});

test("restores a session from an explicitly compatible practice release", () => {
  const dataset = fixture();
  const session = start(dataset, { count: 2 });
  const updated = { ...dataset, version: "fixture-v2", compatibleVersions: [dataset.version] };
  assert.equal(validateSession(session, validateDataset(updated)), session);
  assert.throws(() => validateSession(session, { ...updated, compatibleVersions: [] }), TypeError);
});

test("keeps scoped sessions and previous revisions when adding the public catalogue", () => {
  const practice = fixture();
  practice.questions = practice.questions.slice(0, 1).map((question) => ({ ...question, id: "RP0601234" }));
  const legacySession = start(practice, { count: 1 });
  const confirmed = { ...practice.questions[0], points: 2, groups: ["B"], status: "ready" };
  const other = { ...confirmed, id: "RP0601235", groups: [] };
  const unavailable = {
    id: "RP0601236", category: "safe-driving", points: 2, text: "Video question",
    sourceUrl, groups: ["B"], status: "video",
  };
  const catalogue = {
    schema: 1, version: "catalogue-v1", officialRelease: practice.officialRelease,
    sourceUrl, examPoolComplete: false, compatibleVersions: [practice.version],
    questions: [confirmed, other, unavailable],
  };
  const merged = prepareCatalogue(practice, catalogue);
  assert.equal(merged.entries.length, 3);
  assert.equal(merged.questions.length, 2);
  assert.equal(validateSession(legacySession, merged), legacySession);
  assert.deepEqual(start(merged, { ids: [confirmed.id] }).questionIds, [confirmed.id]);
  assert.deepEqual(start(merged, { ids: [other.id] }).questionIds, [other.id]);
  assert.throws(() => start(merged, { ids: [unavailable.id] }), RangeError);
  assert.throws(() => prepareCatalogue(practice, {
    ...catalogue, questions: [{ ...confirmed, revision: "changed" }, other, unavailable],
  }), TypeError);
  assert.throws(() => prepareCatalogue(practice, {
    ...catalogue, questions: [confirmed, other, { ...unavailable, correctId: "A" }],
  }), TypeError);
});

test("catalogue totals include video exercises, and their answers stay outside regular sessions", () => {
  const practice = fixture();
  practice.questions = [{ ...practice.questions[0], id: "RP0601234" }];
  const regular = { ...practice.questions[0], points: 2, groups: ["B"], status: "ready" };
  const video = {
    id: "RP0601235", category: "safe-driving", points: 2, text: "Vidíš překážku?",
    sourceUrl, groups: ["B"], status: "video",
    media: [{ kind: "video", slot: "prompt", url: "https://etesty.md.gov.cz/binary_content_storage/Q_123.mp4" }],
    videoPractice: { correctId: "v1", choices: [{ id: "v1", text: "Ano." }, { id: "v2", text: "Ne." }] },
  };
  const unavailable = { ...video, id: "RP0601236", videoPractice: undefined, groups: [] };
  const source = {
    schema: 1, version: "catalogue-v1", officialRelease: practice.officialRelease,
    sourceUrl, examPoolComplete: false, compatibleVersions: [practice.version],
    questions: [regular, video, unavailable],
  };
  const dataset = prepareCatalogue(practice, source);
  assert.deepEqual(dataset.questionCounts, {
    catalogue: 3, regular: 1, video: 1, trackable: 2, groupBRegular: 1, groupBVideo: 1, sourceOnly: 1,
  });
  assert.equal(prepareCatalogue(practice, null).questionCounts.trackable, 1);
  const session = start(dataset, { mode: "timed", count: 25 });
  assert.deepEqual(session.questionIds, [regular.id]);
  assert.equal(progressSummary(emptyProgress(), dataset).total, 2);

  const wrong = recordVideoAnswer(emptyProgress(), dataset, video.id, "v2", 1500, "video-attempt");
  assert.equal(validateProgress(roundTrip(wrong)).questions[video.id].lastCorrect, false);
  assert.deepEqual(progressSummary(wrong, dataset), { total: 2, seen: 1, correct: 0, mistakes: 1, weaknesses: 0 });
  assert.equal(wrong.history[0].incorrect, 1);
  assert.equal(recordVideoAnswer(wrong, dataset, video.id, "v2", 1500, "video-attempt"), wrong);
  assert.throws(() => recordVideoAnswer(wrong, dataset, unavailable.id, "v2"), TypeError);
  assert.throws(() => recordVideoAnswer(wrong, dataset, video.id, "unknown"), TypeError);
  assert.throws(() => start(dataset, { mode: "mistakes", progress: wrong }), RangeError);

  const corrected = recordVideoAnswer(wrong, dataset, video.id, "v1", 2000, "video-retry");
  assert.deepEqual(progressSummary(corrected, dataset), { total: 2, seen: 1, correct: 1, mistakes: 0, weaknesses: 0 });
  assert.equal(corrected.questions[video.id].incorrectCount, 1);
  const updated = prepareCatalogue(practice, { ...source, version: "catalogue-v2" });
  assert.equal(progressSummary(corrected, updated).seen, 1);
  const changed = prepareCatalogue(practice, { ...source, questions: [regular, { ...video, text: "Nové zadání" }, unavailable] });
  assert.equal(progressSummary(corrected, changed).seen, 0);
});

test("partial Fisher–Yates samples every ordered pair with equal probability", () => {
  const questions = Object.freeze(["A", "B", "C"]);
  const combinations = [];
  for (let first = 0; first < 3; first += 1) {
    for (let second = 0; second < 2; second += 1) {
      const draws = [(first + 0.5) / 3, (second + 0.5) / 2];
      const sample = sampleQuestions(questions, 2, () => draws.shift());
      combinations.push(sample.join(""));
    }
  }
  assert.deepEqual(combinations.sort(), ["AB", "AC", "BA", "BC", "CA", "CB"]);
  assert.throws(() => sampleQuestions(questions, 2, () => 1), RangeError);
  assert.throws(() => sampleQuestions(questions, 4), RangeError);
});

test("sessions preserve an injectable selection order without changing official choices", () => {
  const dataset = fixture();
  const selected = start(dataset, { count: 2, random: () => 0.9 });
  assert.deepEqual(selected.questionIds, ["q3", "q1"]);
  assert.deepEqual(start(dataset, { count: 2, random: () => 0.9 }), selected);
  assert.deepEqual(dataset.questions[2].choices.map(({ id }) => id), ["A", "B", "C"]);
  assert.deepEqual(start(dataset, { count: 50 }).questionIds, ["q1", "q2", "q3"]);
});

test("updates valid choices immutably and scores only the final selected answers", () => {
  const dataset = fixture();
  const active = start(dataset);
  let answered = chooseAnswer(active, dataset, "q1", "A", 1_001);
  assert.deepEqual(active.answers, {});
  assert.equal(chooseAnswer(answered, dataset, "q1", "A", 1_002), answered);
  answered = chooseAnswer(answered, dataset, "q1", "B", 1_003);
  answered = chooseAnswer(answered, dataset, "q2", "C", 1_004);
  const finished = finishSession(answered, dataset, 1_005);
  assert.deepEqual(scoreSession(finished, dataset), { total: 3, correct: 1, incorrect: 1, unanswered: 1 });
  assert.throws(() => chooseAnswer(finished, dataset, "q3", "A", 1_006), RangeError);
});

test("rejects question and choice IDs outside the active selection", () => {
  const dataset = fixture();
  const session = start(dataset, { count: 1 });
  assert.throws(() => chooseAnswer(session, dataset, "q3", "B", 1_001), RangeError);
  assert.throws(() => chooseAnswer(session, dataset, "q1", "D", 1_001), RangeError);
  assert.throws(() => chooseAnswer(session, dataset, "q1", "B", 999), RangeError);
});

test("counts down from the saved deadline and blocks an answer at the exact boundary", () => {
  const dataset = fixture();
  const active = start(dataset, { mode: "timed", durationMs: 100 });
  const restored = validateSession(roundTrip(active), dataset);
  assert.equal(remainingMs(restored, 1_099), 1);
  assert.equal(remainingMs(restored, 1_100), 0);
  assert.equal(expireSession(restored, dataset, 1_099), restored);
  const answered = chooseAnswer(restored, dataset, "q1", "B", 1_099);
  assert.throws(() => scoreSession(answered, dataset), RangeError);
  assert.throws(() => chooseAnswer(answered, dataset, "q2", "A", 1_100), RangeError);
  const expired = finishSession(answered, dataset, 100_000);
  assert.equal(expired.status, "expired");
  assert.equal(expired.finishedAt, 1_100);
  assert.equal(finishSession(expired, dataset, 101_000), expired);
  assert.deepEqual(scoreSession(expired, dataset), { total: 3, correct: 1, incorrect: 0, unanswered: 2 });
});

test("checks serialized session versions, timestamps, selected types and saved answers", () => {
  const dataset = fixture();
  const session = start(dataset, { count: 2, mode: "timed", durationMs: 100 });
  for (const damaged of [
    { ...session, datasetVersion: "unknown" },
    { ...session, deadline: 100 },
    { ...session, questionIds: ["q1", "q1"] },
    { ...session, answers: { q3: "A" } },
    { ...session, answers: { q1: "D" } },
    { ...session, status: "submitted", finishedAt: 1_100 },
    { ...session, status: "expired", finishedAt: 1_101 },
  ]) {
    assert.throws(() => validateSession(roundTrip(damaged), dataset), TypeError);
  }
});

test("records only finished attempts, deduplicates replayed writes and restores progress", () => {
  const dataset = fixture();
  const progress = emptyProgress();
  const session = start(dataset);
  const answered = chooseAnswer(session, dataset, "q1", "B", 1_001);
  assert.throws(() => recordSession(progress, answered, dataset), RangeError);
  const finished = finishSession(answered, dataset, 1_005);
  const updated = recordSession(progress, finished, dataset);
  assert.deepEqual(progress.history, []);
  const restored = validateProgress(roundTrip(updated));
  assert.equal(recordSession(restored, finished, dataset), restored);
  assert.deepEqual(restored.history[0], {
    id: "attempt-1", mode: "practice", status: "submitted", datasetVersion: "fixture-v1",
    startedAt: 1_000, finishedAt: 1_005, total: 3, correct: 1, incorrect: 0, unanswered: 2,
  });
  assert.deepEqual(progressSummary(restored, dataset), { total: 3, seen: 1, correct: 1, mistakes: 0, weaknesses: 0 });
  assert.throws(() => validateProgress({ ...restored, history: [restored.history[0], restored.history[0]] }), TypeError);
});

test("uses recent mistakes for review, detects repeated misses and resets revised questions", () => {
  const dataset = fixture();
  let progress = emptyProgress();
  assert.throws(() => start(dataset, { mode: "mistakes", progress }), RangeError);
  for (const id of ["miss-one", "miss-two"]) {
    const active = start(dataset, { id });
    const answered = chooseAnswer(active, dataset, "q1", "A", 1_001);
    progress = recordSession(progress, finishSession(answered, dataset, 1_002), dataset);
  }
  assert.deepEqual(progressSummary(progress, dataset), { total: 3, seen: 1, correct: 0, mistakes: 1, weaknesses: 1 });
  const review = start(dataset, { mode: "mistakes", progress, id: "review" });
  assert.deepEqual(review.questionIds, ["q1"]);
  const corrected = chooseAnswer(review, dataset, "q1", "B", 1_001);
  const reviewed = recordSession(progress, finishSession(corrected, dataset, 1_002), dataset);
  assert.deepEqual(progressSummary(reviewed, dataset), { total: 3, seen: 1, correct: 1, mistakes: 0, weaknesses: 0 });
  const revised = { ...dataset, version: "fixture-v2", questions: [{ ...dataset.questions[0], revision: "r2" }, ...dataset.questions.slice(1)] };
  assert.deepEqual(progressSummary(progress, revised), { total: 3, seen: 0, correct: 0, mistakes: 0, weaknesses: 0 });
  assert.throws(() => start(revised, { mode: "mistakes", progress }), RangeError);
  assert.equal(progress.history.length, 2);
});
