const schema = 1;
export const TOPICS = {
  "road-rules": "Pravidla provozu",
  "safe-driving": "Zásady bezpečné jízdy",
  "signs-signals": "Dopravní značky a signály",
  "traffic-situations": "Řešení dopravních situací",
  "vehicle-conditions": "Podmínky provozu vozidel",
  "related-regulations": "Související předpisy",
  "first-aid": "Zdravotnická příprava",
};
const modes = new Set(["practice", "mistakes", "timed"]);
const imagePath = /^\.\/media\/([a-f0-9]{64})\.(jpg|jpeg|png|gif|webp)$/;
const completionStates = new Set(["submitted", "expired"]);
export const topicPoints = {
  "road-rules": 2, "safe-driving": 2, "signs-signals": 1, "traffic-situations": 4,
  "vehicle-conditions": 1, "related-regulations": 2, "first-aid": 1,
};
export const GROUPS = ["A", "B", "C", "D"];
const catalogueStatuses = new Set(["ready", "missing", "disputed", "inactive", "video", "media", "layout"]);

function isRecord(value) {
  if (value === null || typeof value !== "object") return false;
  const prototype = Object.getPrototypeOf(value);
  return prototype === Object.prototype || prototype === null;
}

function isText(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function isId(value) {
  return typeof value === "string" && /^[a-z0-9][a-z0-9._:-]*$/i.test(value);
}

function isUnsignedInteger(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function isOfficialUrl(value) {
  if (!isText(value)) return false;
  try {
    const url = new URL(value);
    return url.origin === "https://etesty.md.gov.cz" && !url.username && !url.password;
  } catch {
    return false;
  }
}

function isReleaseDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function validImage(image) {
  return isRecord(image) && typeof image.sha256 === "string" && typeof image.src === "string" &&
    imagePath.exec(image.src)?.[1] === image.sha256 && Number.isSafeInteger(image.width) && image.width > 0 &&
    Number.isSafeInteger(image.height) && image.height > 0 && image.width * image.height <= 16_000_000;
}

function validContent(entry) {
  return typeof entry.text === "string" && (isText(entry.text) || validImage(entry.image)) &&
    (entry.image === undefined || validImage(entry.image));
}

export function validateDataset(dataset) {
  if (
    !isRecord(dataset) || dataset.schema !== schema || !isId(dataset.version) ||
    (dataset.status !== undefined && dataset.status !== "approved-practice") ||
    !isReleaseDate(dataset.officialRelease) || !isOfficialUrl(dataset.sourceUrl) ||
    !isText(dataset.scope) || !Array.isArray(dataset.questions) || !dataset.questions.length
  ) {
    throw new TypeError("Invalid practice dataset metadata");
  }

  if (dataset.compatibleVersions !== undefined &&
      (!Array.isArray(dataset.compatibleVersions) || !dataset.compatibleVersions.every(isId))) {
    throw new TypeError("Invalid compatible dataset versions");
  }
  const questionIds = new Set();
  for (const question of dataset.questions) {
    if (
      !isRecord(question) || !isId(question.id) || questionIds.has(question.id) ||
      !isId(question.revision) || !Object.hasOwn(TOPICS, question.category) || !validContent(question) ||
      !isOfficialUrl(question.sourceUrl) || !Array.isArray(question.choices) ||
      ![2, 3].includes(question.choices.length)
    ) {
      throw new TypeError("Invalid or repeated practice question");
    }
    questionIds.add(question.id);

    const choiceIds = new Set();
    for (const choice of question.choices) {
      if (!isRecord(choice) || !isId(choice.id) || !validContent(choice) || choiceIds.has(choice.id)) {
        throw new TypeError(`Invalid or repeated choice for ${question.id}`);
      }
      choiceIds.add(choice.id);
    }
    if (!choiceIds.has(question.correctId)) {
      throw new TypeError(`Invalid correct choice for ${question.id}`);
    }
    if (question.explanation !== undefined &&
        (!isRecord(question.explanation) || question.explanation.verified !== true ||
         !isText(question.explanation.text) || !isOfficialUrl(question.explanation.sourceUrl))) {
      throw new TypeError(`Invalid verified explanation for ${question.id}`);
    }
  }
  return dataset;
}

export function officialVideoUrl(question) {
  if (!Array.isArray(question.media)) return undefined;
  return question.media.find((asset) =>
    asset?.kind === "video" && asset.slot === "prompt" &&
    typeof asset.url === "string" &&
    /^https:\/\/etesty\.md\.gov\.cz\/binary_content_storage\/[a-z0-9_-]+\.mp4$/i.test(asset.url),
  )?.url;
}

export function explanationEvidence(question) {
  const image = (asset) => asset && [asset.src, asset.sha256, asset.width, asset.height];
  const choices = question.choices.map((choice) => [choice.id, choice.text, image(choice.image)]);
  choices.sort(([left], [right]) => left < right ? -1 : Number(left > right));
  return JSON.stringify([
    question.id, question.revision, question.text, question.correctId, image(question.image), question.media, choices,
  ]);
}

function isExplanationSource(value) {
  if (!isText(value)) return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password;
  } catch {
    return false;
  }
}

export function reviewedExplanation(question, selected, approvals) {
  const entry = Object.hasOwn(approvals, question.id) ? approvals[question.id] : question.explanation;
  if (!isRecord(entry) || entry.verified !== true || !isText(entry.reviewedBy) || !isReleaseDate(entry.reviewedOn) ||
      entry.evidence !== explanationEvidence(question)) return null;

  const responses = entry.byChoice;
  const response = selected !== question.correctId && isRecord(responses) && Object.hasOwn(responses, selected) &&
    question.choices.some(({ id }) => id === selected) ? responses[selected] : null;
  if (isRecord(response) && isText(response.why) && isText(response.tip) && isExplanationSource(response.sourceUrl)) {
    return response;
  }

  const general = entry.general ?? entry;
  return isRecord(general) && isText(general.text) && isExplanationSource(general.sourceUrl)
    ? { text: general.text, sourceUrl: general.sourceUrl } : null;
}

function validVideoPractice(question) {
  const practice = question.videoPractice;
  return question.status === "video" && Boolean(officialVideoUrl(question)) && isRecord(practice) &&
    Array.isArray(practice.choices) && [2, 3].includes(practice.choices.length) &&
    practice.choices.every((choice) => isRecord(choice) && isId(choice.id) && isText(choice.text)) &&
    new Set(practice.choices.map(({ id }) => id)).size === practice.choices.length &&
    practice.choices.some(({ id }) => id === practice.correctId);
}

function videoRevision(question) {
  const { text, media, videoPractice } = question;
  const evidence = JSON.stringify([text, media, videoPractice.choices.map(({ id, text }) => [id, text]),
    videoPractice.correctId]);
  // Video entries have no source revision. Encode the exact evidence so unrelated catalogue changes preserve progress.
  const bytes = new TextEncoder().encode(evidence);
  const encoded = btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(""));
  return "video-" + encoded.replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export function isTrackableQuestion(question) {
  return question.status === "ready" || Boolean(question.videoPractice);
}

function catalogueDataset(dataset, entries, fullCatalogue) {
  const groupBQuestions = dataset.questions.filter(({ groups }) => groups.includes("B"));
  const videoQuestions = entries.filter(({ videoPractice }) => videoPractice);
  const trackableQuestions = entries.filter(isTrackableQuestion);
  const questionCounts = {
    catalogue: entries.length,
    regular: dataset.questions.length,
    video: videoQuestions.length,
    trackable: trackableQuestions.length,
    groupBRegular: groupBQuestions.length,
    groupBVideo: videoQuestions.filter(({ groups }) => groups.includes("B")).length,
    sourceOnly: entries.length - trackableQuestions.length,
  };
  return { ...dataset, entries, fullCatalogue, groupBQuestions, videoQuestions, trackableQuestions, questionCounts };
}

export function prepareCatalogue(practice, catalogue) {
  validateDataset(practice);
  if (catalogue === null) {
    const entries = practice.questions.map((question) => ({
      ...question, points: topicPoints[question.category], groups: ["B"], status: "ready",
    }));
    return catalogueDataset({ ...practice, questions: entries }, entries, false);
  }
  if (!isRecord(catalogue) || catalogue.schema !== schema || !isId(catalogue.version) ||
      catalogue.officialRelease !== practice.officialRelease || !isOfficialUrl(catalogue.sourceUrl) ||
      catalogue.examPoolComplete !== false || !Array.isArray(catalogue.questions) ||
      !Array.isArray(catalogue.compatibleVersions) || !catalogue.compatibleVersions.includes(practice.version)) {
    throw new TypeError("Invalid catalogue provenance");
  }
  const entries = new Map();
  for (const question of catalogue.questions) {
    if (!isRecord(question) || !/^[A-Z]{2}[0-9]{7}$/.test(question.id) || entries.has(question.id) ||
        typeof question.text !== "string" || !Object.hasOwn(TOPICS, question.category) ||
        question.points !== topicPoints[question.category] || !isOfficialUrl(question.sourceUrl) ||
        !catalogueStatuses.has(question.status) || !Array.isArray(question.groups) ||
        !question.groups.every((group) => GROUPS.includes(group)) ||
        new Set(question.groups).size !== question.groups.length) {
      throw new TypeError("Invalid catalogue entry");
    }
    if (question.status !== "ready" && (question.choices !== undefined || question.correctId !== undefined)) {
      throw new TypeError("Unverified answers cannot enter the catalogue");
    }
    if (question.videoPractice !== undefined && !validVideoPractice(question)) {
      throw new TypeError(`Invalid external video practice for ${question.id}`);
    }
    entries.set(question.id, question.videoPractice ? { ...question, revision: videoRevision(question) } : question);
  }
  for (const previous of practice.questions) {
    const current = entries.get(previous.id);
    if (current?.status !== "ready" || !current.groups.includes("B") || current.revision !== previous.revision ||
        current.category !== previous.category || JSON.stringify(current.image) !== JSON.stringify(previous.image) ||
        current.text !== previous.text || current.correctId !== previous.correctId ||
        JSON.stringify(current.choices) !== JSON.stringify(previous.choices)) {
      throw new TypeError(`Catalogue changes a previously approved revision: ${previous.id}`);
    }
  }
  const allQuestions = [...entries.values()];
  const dataset = validateDataset({
    ...practice,
    version: catalogue.version,
    sourceUrl: catalogue.sourceUrl,
    compatibleVersions: catalogue.compatibleVersions,
    questions: allQuestions.filter((question) => question.status === "ready"),
  });
  return catalogueDataset(dataset, allQuestions, true);
}

export function sampleQuestions(questions, count, random = Math.random) {
  if (!isUnsignedInteger(count) || count > questions.length) {
    throw new RangeError("Sample size exceeds the question pool");
  }
  const shuffled = questions.slice();
  for (let index = 0; index < count; index += 1) {
    const value = random();
    if (!Number.isFinite(value) || value < 0 || value >= 1) {
      throw new RangeError("Random value must be in [0, 1)");
    }
    const swap = index + Math.floor(value * (shuffled.length - index));
    [shuffled[index], shuffled[swap]] = [shuffled[swap], shuffled[index]];
  }
  return shuffled.slice(0, count);
}

export function emptyProgress() {
  return { schema, questions: {}, history: [] };
}

export function validateProgress(progress) {
  if (
    !isRecord(progress) || progress.schema !== schema || !isRecord(progress.questions) ||
    !Array.isArray(progress.history)
  ) {
    throw new TypeError("Invalid practice progress");
  }
  for (const [id, question] of Object.entries(progress.questions)) {
    if (
      !isId(id) || !isRecord(question) || !isId(question.revision) ||
      !isUnsignedInteger(question.correctCount) || !isUnsignedInteger(question.incorrectCount) ||
      !isUnsignedInteger(question.correctCount + question.incorrectCount) ||
      typeof question.lastCorrect !== "boolean" ||
      (question.lastCorrect ? question.correctCount === 0 : question.incorrectCount === 0)
    ) {
      throw new TypeError(`Invalid progress for ${id}`);
    }
  }

  const attemptIds = new Set();
  for (const attempt of progress.history) {
    if (
      !isRecord(attempt) || !isId(attempt.id) || attemptIds.has(attempt.id) ||
      !isId(attempt.datasetVersion) || !modes.has(attempt.mode) ||
      !completionStates.has(attempt.status) || (attempt.status === "expired" && attempt.mode !== "timed") ||
      !isUnsignedInteger(attempt.startedAt) || !isUnsignedInteger(attempt.finishedAt) ||
      attempt.finishedAt < attempt.startedAt || !isUnsignedInteger(attempt.total) || !attempt.total ||
      !isUnsignedInteger(attempt.correct) || !isUnsignedInteger(attempt.incorrect) ||
      !isUnsignedInteger(attempt.unanswered) || attempt.correct + attempt.incorrect + attempt.unanswered !== attempt.total
    ) {
      throw new TypeError("Invalid or repeated history attempt");
    }
    attemptIds.add(attempt.id);
  }
  return progress;
}

export function currentProgress(progress, question) {
  const entry = Object.hasOwn(progress.questions, question.id) ? progress.questions[question.id] : null;
  return entry?.revision === question.revision ? entry : null;
}

export function progressSummary(progress, dataset) {
  let seen = 0;
  let correct = 0;
  let mistakes = 0;
  let weaknesses = 0;
  const trackableQuestions = dataset.trackableQuestions ?? dataset.questions;
  for (const question of trackableQuestions) {
    const entry = currentProgress(progress, question);
    if (!entry) continue;
    seen += 1;
    if (entry.lastCorrect) {
      correct += 1;
    } else {
      mistakes += 1;
      if (entry.incorrectCount >= 2) weaknesses += 1;
    }
  }
  return { total: trackableQuestions.length, seen, correct, mistakes, weaknesses };
}

function newId() {
  if (typeof globalThis.crypto.randomUUID === "function") return globalThis.crypto.randomUUID();
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function createSession(dataset, {
  mode = "practice",
  count = 10,
  now = Date.now(),
  durationMs = 15 * 60 * 1000,
  random = Math.random,
  progress = emptyProgress(),
  category = null,
  ids = null,
  id = newId(),
} = {}) {
  if (!modes.has(mode) || !isId(id) || !isUnsignedInteger(now) || !isUnsignedInteger(count) || !count) {
    throw new TypeError("Invalid practice session options");
  }
  let deadline = null;
  if (mode === "timed") {
    if (!isUnsignedInteger(durationMs) || !durationMs || !isUnsignedInteger(now + durationMs)) {
      throw new TypeError("Invalid session duration");
    }
    deadline = now + durationMs;
  }

  const eligible = mode === "mistakes"
    ? dataset.questions.filter((question) => currentProgress(progress, question)?.lastCorrect === false)
    : dataset.questions;
  if (ids !== null && !Array.isArray(ids)) throw new TypeError("Invalid practice question selection");
  const selectedIds = ids === null ? null : new Set(ids);
  const pool = eligible.filter((question) => (category === null || question.category === category) &&
    (selectedIds === null || selectedIds.has(question.id)));
  if (!pool.length) throw new RangeError("No eligible questions");

  const questionIds = sampleQuestions(pool, Math.min(count, pool.length), random).map(({ id: questionId }) => questionId);
  return {
    schema, id, datasetVersion: dataset.version, mode, questionIds, answers: {},
    startedAt: now, deadline, status: "active", finishedAt: null,
  };
}

export function supportsSessionVersion(dataset, version) {
  return version === dataset.version || (dataset.compatibleVersions ?? []).includes(version);
}

function findSessionQuestions(session, dataset) {
  if (!supportsSessionVersion(dataset, session.datasetVersion)) {
    throw new TypeError("Session requires a different dataset version");
  }
  const pool = new Map(dataset.questions.map((question) => [question.id, question]));
  const selected = new Map();
  for (const id of session.questionIds) {
    if (!pool.has(id) || selected.has(id)) throw new TypeError("Invalid or repeated session question ID");
    selected.set(id, pool.get(id));
  }
  return selected;
}

function checkedSessionQuestions(session, dataset) {
  if (
    !isRecord(session) || session.schema !== schema || !isId(session.id) || !modes.has(session.mode) ||
    !Array.isArray(session.questionIds) || !session.questionIds.length ||
    !isRecord(session.answers) || !isUnsignedInteger(session.startedAt)
  ) {
    throw new TypeError("Invalid practice session");
  }
  const timed = session.mode === "timed";
  if (timed ? !isUnsignedInteger(session.deadline) || session.deadline <= session.startedAt : session.deadline !== null) {
    throw new TypeError("Invalid session deadline");
  }
  if (session.status === "active") {
    if (session.finishedAt !== null) throw new TypeError("Active session cannot have a finish time");
  } else if (
    !completionStates.has(session.status) || !isUnsignedInteger(session.finishedAt) ||
    session.finishedAt < session.startedAt ||
    (session.status === "expired" && (!timed || session.finishedAt !== session.deadline)) ||
    (session.status === "submitted" && timed && session.finishedAt >= session.deadline)
  ) {
    throw new TypeError("Invalid session completion time or state");
  }

  const questions = findSessionQuestions(session, dataset);
  for (const [questionId, choiceId] of Object.entries(session.answers)) {
    if (!hasChoice(questions.get(questionId), choiceId)) throw new TypeError("Invalid saved session answer");
  }
  return questions;
}

export function validateSession(session, dataset) {
  checkedSessionQuestions(session, dataset);
  return session;
}

function hasChoice(question, choiceId) {
  return question?.choices.some(({ id }) => id === choiceId) ?? false;
}

function checkTimestamp(session, now) {
  if (!isUnsignedInteger(now) || now < session.startedAt) {
    throw new RangeError("Session clock precedes its start or has an invalid value");
  }
}

export function remainingMs(session, now = Date.now()) {
  if (session.deadline === null) return null;
  return Math.max(0, session.deadline - Math.max(now, session.startedAt));
}

export function chooseAnswer(session, dataset, questionId, choiceId, now = Date.now()) {
  const questions = checkedSessionQuestions(session, dataset);
  checkTimestamp(session, now);
  if (session.status !== "active" || remainingMs(session, now) === 0) {
    throw new RangeError("The session no longer accepts answers");
  }
  if (!hasChoice(questions.get(questionId), choiceId)) {
    throw new RangeError("Choice is not part of this session question");
  }
  if (Object.hasOwn(session.answers, questionId) && session.answers[questionId] === choiceId) return session;
  return { ...session, answers: { ...session.answers, [questionId]: choiceId } };
}

export function expireSession(session, dataset, now = Date.now()) {
  validateSession(session, dataset);
  if (session.status !== "active") return session;
  checkTimestamp(session, now);
  if (remainingMs(session, now) !== 0) return session;
  return { ...session, status: "expired", finishedAt: session.deadline };
}

export function finishSession(session, dataset, now = Date.now()) {
  const current = expireSession(session, dataset, now);
  if (current.status !== "active") return current;
  return { ...current, status: "submitted", finishedAt: now };
}

export function scoreSession(session, dataset) {
  const questions = checkedSessionQuestions(session, dataset);
  if (session.mode === "timed" && session.status === "active") {
    throw new RangeError("Active timed sessions cannot be scored");
  }
  return scoreAnswers(session.answers, questions);
}

export function reviewSession(session, dataset) {
  if (!completionStates.has(session.status)) throw new RangeError("Only finished sessions can be reviewed");
  const questions = checkedSessionQuestions(session, dataset);
  return session.questionIds.map((id, index) => {
    const question = questions.get(id);
    const selected = Object.hasOwn(session.answers, id) ? session.answers[id] : undefined;
    const status = selected === undefined ? "unanswered" : selected === question.correctId ? "correct" : "incorrect";
    return { question, selected, status, position: index + 1 };
  });
}

function scoreAnswers(answers, questions) {
  let correct = 0;
  let incorrect = 0;
  for (const [questionId, choiceId] of Object.entries(answers)) {
    if (questions.get(questionId).correctId === choiceId) correct += 1;
    else incorrect += 1;
  }
  return { total: questions.size, correct, incorrect, unanswered: questions.size - correct - incorrect };
}

export function recordSession(progress, session, dataset) {
  if (!completionStates.has(session.status)) throw new RangeError("Only finished sessions can update progress");
  const selected = checkedSessionQuestions(session, dataset);
  const { id, datasetVersion, mode, startedAt, finishedAt, status } = session;
  return recordAttempt(progress, session.answers, selected, { id, datasetVersion, mode, startedAt, finishedAt, status });
}

export function recordVideoAnswer(progress, dataset, questionId, choiceId, now = Date.now(), id = newId()) {
  const question = dataset.videoQuestions.find((entry) => entry.id === questionId);
  if (!question || !hasChoice(question.videoPractice, choiceId) || !isUnsignedInteger(now) || !isId(id)) {
    throw new TypeError("Invalid catalogue video answer");
  }
  const selected = new Map([[questionId, { ...question, correctId: question.videoPractice.correctId }]]);
  return recordAttempt(progress, { [questionId]: choiceId }, selected, {
    id, datasetVersion: dataset.version, mode: "practice", startedAt: now, finishedAt: now, status: "submitted",
  });
}

function recordAttempt(progress, answers, selected, metadata) {
  if (progress.history.some(({ id }) => id === metadata.id)) return progress;
  const questions = { ...progress.questions };
  for (const [questionId, choiceId] of Object.entries(answers)) {
    const question = selected.get(questionId);
    const previous = currentProgress(progress, question);
    const lastCorrect = question.correctId === choiceId;
    questions[questionId] = {
      revision: question.revision,
      correctCount: (previous?.correctCount ?? 0) + Number(lastCorrect),
      incorrectCount: (previous?.incorrectCount ?? 0) + Number(!lastCorrect),
      lastCorrect,
    };
  }

  const attempt = { ...metadata, ...scoreAnswers(answers, selected) };
  return { schema, questions, history: [...progress.history, attempt] };
}
