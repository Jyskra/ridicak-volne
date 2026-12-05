import {
  chooseAnswer, createSession, currentProgress, emptyProgress, expireSession, finishSession, progressSummary,
  GROUPS, isTrackableQuestion, officialVideoUrl, prepareCatalogue, recordSession, recordVideoAnswer, remainingMs,
  reviewedExplanation, reviewSession,
  scoreSession, supportsSessionVersion, TOPICS, validateProgress, validateSession,
} from "./model.mjs";
import { approvedExplanations } from "./explanations.mjs";
import { releases } from "./releases.mjs";

const STORAGE_KEY = "ridicak-volne-preview-v1";
const DAY_GOAL = 10;
const PAGE_SIZE = 12;
const routes = new Set(["domu", "trenink", "otazky", "pokrok", "projekt", "zmeny", "zkouska", "chyby", "lekce", "vysledek"]);
const titles = {
  practice: "Procvičování",
  timed: "Trénink na čas",
  mistakes: "Oprava chyb",
};

const main = document.querySelector("main");
const footer = document.querySelector(".site-footer");
const zoom = document.querySelector("#image-zoom");
const zoomFrame = zoom.querySelector(".zoom-frame");
const zoomScale = zoom.querySelector("#zoom-scale");
let dataset;
let questions;
let groupBIds;
let catalogueEntries;
let hasReviewedExplanations = false;
let state = emptyState();
let storageProblem = false;
let notice = "";
let cataloguePage = 0;
let timerThreshold = null;
let displayedPage = "domu";
const dateFormat = new Intl.DateTimeFormat("cs-CZ", { dateStyle: "long" });
const shortDateFormat = new Intl.DateTimeFormat("cs-CZ", { dateStyle: "medium" });
const questionNumber = new Intl.NumberFormat("cs-CZ");

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function route() {
  const [page] = location.hash.slice(1).split("?");
  if (page === "obsah") return displayedPage;
  return routes.has(page) ? page : "domu";
}

function go(page) {
  if (location.hash === "#" + page) render(true);
  else location.hash = page;
}

function heading(title, description = "") {
  return `<header class="page-header">
    <h1 tabindex="-1">${escapeHtml(title)}</h1>
    ${description ? `<p>${escapeHtml(description)}</p>` : ""}
  </header>`;
}

function button(label, action, options = {}) {
  const { primary = false, disabled = false, value = "" } = options;
  return `<button type="button" class="button ${primary ? "primary" : "secondary"}"
    data-action="${action}" data-value="${escapeHtml(value)}"${disabled ? " disabled" : ""}>${escapeHtml(label)}</button>`;
}

function emptyState() {
  return { progress: emptyProgress(), session: null, index: 0, marked: [], showExplanations: true };
}

function readState() {
  const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
  if (stored === null) return emptyState();
  const progress = validateProgress(stored.progress);
  const session = supportsSessionVersion(dataset, stored.session?.datasetVersion)
    ? validateSession(stored.session, dataset)
    : null;
  const index = Number.isSafeInteger(stored.index) && stored.index >= 0
    ? Math.min(stored.index, (session?.questionIds.length ?? 1) - 1)
    : 0;
  const marked = Array.isArray(stored.marked) && session
    ? [...new Set(stored.marked.filter((id) => session.questionIds.includes(id)))]
    : [];
  return { progress, session, index, marked, showExplanations: stored.showExplanations !== false };
}

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    storageProblem = true;
  }
}

function persistResult(session) {
  state.session = session;
  state.progress = recordSession(state.progress, session, dataset);
  saveState();
}

function countToday() {
  const today = new Date().toDateString();
  return state.progress.history
    .filter((entry) => new Date(entry.finishedAt).toDateString() === today)
    .reduce((sum, entry) => sum + entry.correct + entry.incorrect, 0);
}

function activeNotice() {
  if (state.session?.status !== "active") return "";
  return `<p class="notice">Máš rozpracovanou sadu. <a href="#lekce">Vrátit se k otázkám</a></p>`;
}

function practiceBreakdown() {
  const { regular, video, sourceOnly } = dataset.questionCounts;
  return [
    `${questionNumber.format(regular)} k běžnému procvičování`,
    ...(video ? [`${questionNumber.format(video)} s videem v katalogu`] : []),
    ...(sourceOnly ? [`${questionNumber.format(sourceOnly)} pouze v eTestech`] : []),
  ].join(" · ");
}

function groupBPracticeBreakdown() {
  const { groupBRegular, groupBVideo } = dataset.questionCounts;
  const regular = `${questionNumber.format(groupBRegular)} k běžnému procvičování`;
  return groupBVideo ? `${regular} · ${questionNumber.format(groupBVideo)} s videem v katalogu` : regular;
}

function progressRows({ seen, correct, total, mistakes }) {
  const today = countToday();
  return `<dl class="progress-list">
    <div class="progress-row"><dt>Denní cíl</dt><dd>${questionNumber.format(today)} / ${DAY_GOAL}</dd></div>
    <div class="progress-row"><dt>Probrané otázky z katalogu</dt><dd>${questionNumber.format(seen)} / ${questionNumber.format(total)}</dd></div>
    <div class="progress-row"><dt>Naposledy správně</dt><dd>${questionNumber.format(correct)}</dd></div>
    <div class="progress-row"><dt>K zopakování</dt><dd>${questionNumber.format(mistakes)}</dd></div>
  </dl>`;
}

function topicRows({ forB = false } = {}) {
  const counts = new Map();
  for (const { category } of forB ? dataset.groupBQuestions : dataset.entries) {
    counts.set(category, (counts.get(category) ?? 0) + 1);
  }
  return `<ul class="topic-list">${Object.entries(TOPICS).map(([id, label]) => {
    const count = counts.get(id) ?? 0;
    const row = `
        <span>${label}</span>
        <span class="topic-end"><span class="topic-count">${questionNumber.format(count)}</span><span aria-hidden="true">→</span></span>`;
    if (!count) return `<li class="topic-row"><div class="topic-unavailable"><span>${label}</span><small>Ověřuje se</small></div></li>`;
    if (forB) return `<li class="topic-row"><button type="button" class="topic-action" data-action="start"
      data-value="practice:10:${id}">${row}</button></li>`;
    return `<li class="topic-row"><a class="topic-action" href="#otazky?tema=${id}">${row}</a></li>`;
  }).join("")}</ul>`;
}

function dashboard() {
  const active = state.session?.status === "active";
  const label = active || state.progress.history.length ? "Pokračovat v procvičování" : "Začít procvičovat";
  const summary = progressSummary(state.progress, dataset);
  return `<section class="home-intro">
    <div class="home-copy">
      <p class="eyebrow">Autoškola · skupina B</p>
      <h1 tabindex="-1">Příprava na řidičák</h1>
      <p>${dataset.fullCatalogue
        ? "Procvičuj ověřené otázky pro skupinu B nebo si projdi celý věstník."
        : "Procvičuj ověřené otázky pro skupinu B."}</p>
      <div class="home-actions">
        ${active
          ? `<a class="button primary" href="#lekce">${label}</a>`
          : button(label, "start", { primary: true, value: "practice:10" })}
        <div class="home-links">
          <a href="#zkouska">Trénink na čas</a>
          <a href="#chyby">Procvičit chyby</a>
        </div>
      </div>
    </div>
    <a class="home-catalogue" href="#otazky">
      <span class="home-catalogue-label">${dataset.fullCatalogue ? "Katalog všech otázek" : "Katalog otázek"}
        <span aria-hidden="true">↗</span></span>
      <strong>${questionNumber.format(dataset.questionCounts.catalogue)}</strong>
      <span>${dataset.fullCatalogue ? "záznamů ve věstníku" : "otázek v dostupném výběru"}</span>
    </a>
  </section>
  <div class="textbook-grid">
    <section class="textbook-panel" aria-labelledby="temata">
      <header class="section-header"><h2 id="temata">Témata v katalogu</h2></header>
      ${topicRows()}
    </section>
    <section class="textbook-panel home-progress" aria-labelledby="prehled-pokroku">
      <header class="section-header"><h2 id="prehled-pokroku">Tvůj pokrok</h2><a href="#pokrok">Historie</a></header>
      <progress class="progress-track" value="${summary.seen}" max="${summary.total}" aria-label="Probrané otázky"></progress>
      ${progressRows(summary)}
    </section>
  </div>`;
}

function launcher() {
  return `${heading("Procvičování skupiny B", groupBPracticeBreakdown())}
    ${activeNotice()}
    ${hasReviewedExplanations ? `<label class="training-setting">
      <input id="show-explanations" type="checkbox"${state.showExplanations ? " checked" : ""}>
      Zobrazovat vysvětlení a tipy
    </label>` : ""}
    <div class="button-row" aria-label="Počet otázek">
      ${button("5 otázek", "start", { value: "practice:5" })}
      ${button("10 otázek", "start", { value: "practice:10", primary: true })}
      ${button("20 otázek", "start", { value: "practice:20" })}
    </div>
    <section class="stack" aria-labelledby="vyber-tema">
      <h2 id="vyber-tema">Vyber téma</h2>
      ${topicRows({ forB: true })}
    </section>`;
}

function exam() {
  const count = dataset.groupBQuestions.filter(({ category }) => category === "safe-driving").length;
  return `${heading("Trénink na čas", "Procvič si zásady bezpečné jízdy pro skupinu B s časovým limitem.")}
    ${activeNotice()}
    <section class="card stack">
      <h2>${Math.min(25, count)} otázek · 15 minut</h2>
      <p>Trénink vybírá z ${count} doložených otázek k bezpečné jízdě. Výsledek uvidíš po odevzdání.</p>
      ${button("Spustit časovaný trénink", "start", { value: "timed:25:safe-driving", primary: true })}
    </section>
    <p><a href="https://etesty.md.gov.cz/co/DLTest/SampleTest/B" target="_blank" rel="noopener noreferrer">Otevřít oficiální cvičnou zkoušku eTesty</a></p>`;
}

function mistakesView() {
  const hasMistakes = (question) => currentProgress(state.progress, question)?.lastCorrect === false;
  const regular = dataset.questions.some(hasMistakes);
  const video = dataset.videoQuestions.some(hasMistakes);
  return `${heading("Procvičit chyby", regular || video
    ? "Zopakuj si otázky, na které jsi naposledy odpověděl chybně."
    : "Po dokončeném tréninku se tu objeví otázky k zopakování.")}
    ${activeNotice()}
    <div class="button-row">
      ${regular ? button("Začít opakování", "start", { value: "mistakes:20", primary: true }) : ""}
      ${video ? `<a class="button ${regular ? "secondary" : "primary"}" href="#otazky?stav=video-mistakes">Zopakovat videootázky</a>` : ""}
      ${regular || video ? "" : '<a class="button primary" href="#trenink">Přejít k procvičování</a>'}
    </div>`;
}

function clockText(ms) {
  const seconds = Math.ceil(ms / 1000);
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function imageMarkup(image, label) {
  return `<img src="${image.src}" alt="${label}" width="${image.width}" height="${image.height}">`;
}

function zoomButton(image, label, withImage = false) {
  return `<button type="button" class="media-button" data-action="zoom" data-value="${image.src}"
    data-label="${label}" aria-label="Zvětšit · ${label.toLocaleLowerCase("cs")}">
    ${withImage ? imageMarkup(image, label) : ""}<span>${withImage ? "Zvětšit obrázek" : "Zvětšit"}</span>
  </button>`;
}

function setZoomScale(magnified) {
  zoomScale.setAttribute("aria-pressed", String(magnified));
  zoomFrame.classList.toggle("is-magnified", magnified);
  zoomFrame.scrollLeft = (zoomFrame.scrollWidth - zoomFrame.clientWidth) / 2;
  zoomFrame.scrollTop = (zoomFrame.scrollHeight - zoomFrame.clientHeight) / 2;
}

zoomScale.addEventListener("click", () => {
  setZoomScale(zoomScale.getAttribute("aria-pressed") !== "true");
});

function explanation(question, selected, { inResults = false } = {}) {
  if (!state.showExplanations || (state.session?.mode === "timed" && state.session.status === "active")) return "";
  const entry = reviewedExplanation(question, selected, approvedExplanations);
  if (!entry) return "";
  const content = "why" in entry
    ? `<div><strong>Proč tahle odpověď neplatí</strong><p>${escapeHtml(entry.why)}</p></div>
       <div><strong>Podle čeho to příště poznáš</strong><p>${escapeHtml(entry.tip)}</p></div>`
    : `<div><strong>Proč je správná odpověď tahle</strong><p>${escapeHtml(entry.text)}</p></div>`;
  return `<aside class="notice explanation">
    ${inResults ? "<h3>Proč</h3>" : ""}
    <p class="explanation-label">Vysvětlení Řidičáku volně</p>
    ${content}
    <a href="${escapeHtml(entry.sourceUrl)}" target="_blank" rel="noopener noreferrer">Zdroj vysvětlení</a>
  </aside>`;
}

function mapButton(session, id, index) {
  const answered = Object.hasOwn(session.answers, id);
  const current = index === state.index;
  const marked = state.marked.includes(id);
  let style = "";
  let status = "nezodpovězená";
  let icon = "";
  if (answered) {
    if (session.mode === "timed") {
      style = "is-answered";
      status = "zodpovězená";
    } else {
      const correct = session.answers[id] === questions.get(id).correctId;
      style = correct ? "is-correct" : "is-incorrect";
      status = correct ? "správně" : "chybně";
      icon = correct ? "✓" : "×";
    }
  }
  return `<button type="button" class="map-button ${style}${marked ? " is-marked" : ""}"
    data-action="jump" data-value="${index}"${current ? ' aria-current="step"' : ""}
    aria-label="Otázka ${index + 1}, ${status}${marked ? ", označená" : ""}">
    ${index + 1}${icon ? `<span aria-hidden="true">${icon}</span>` : ""}
  </button>`;
}

function lesson() {
  if (!state.session) return launcher();
  if (state.session.status !== "active") return results();
  const session = state.session;
  const timed = session.mode === "timed";
  const questionId = session.questionIds[state.index];
  const question = questions.get(questionId);
  const selected = session.answers[questionId];
  const hasSelection = selected !== undefined;
  const showFeedback = !timed && hasSelection;
  const isCorrect = selected === question.correctId;
  const isMarked = state.marked.includes(questionId);
  const last = state.index === session.questionIds.length - 1;

  const choices = question.choices.map((choice, index) => {
    const letter = String.fromCharCode(65 + index);
    const chosen = choice.id === selected;
    const correct = showFeedback && choice.id === question.correctId;
    const incorrect = showFeedback && chosen && !correct;
    const label = `Obrázek k možnosti ${letter}`;
    return `<div class="choice-option">
      <button type="button" class="choice${chosen ? " is-selected" : ""}${correct ? " is-correct" : ""}${incorrect ? " is-incorrect" : ""}"
        data-action="answer" data-value="${escapeHtml(choice.id)}" aria-pressed="${chosen}"${showFeedback ? ' aria-disabled="true"' : ""}>
        <span class="choice-key">${letter}</span>
        <span class="choice-text">${escapeHtml(choice.text)}${choice.image ? imageMarkup(choice.image, label) : ""}</span>
        ${correct ? '<span class="choice-state">Správně</span>' : ""}
        ${incorrect ? '<span class="choice-state">Chybně</span>' : ""}
      </button>
      ${choice.image ? zoomButton(choice.image, label) : ""}
    </div>`;
  }).join("");

  const nav = session.questionIds.map((id, index) => mapButton(session, id, index)).join("");

  return `<div class="lesson-layout"><section class="question-shell" aria-label="${titles[session.mode]}">
    <div class="question-meta">
      <span class="question-badge" aria-hidden="true">${state.index + 1}</span>
      <span class="question-status${isMarked ? " is-marked" : ""}">${titles[session.mode]} · Otázka ${state.index + 1} z ${session.questionIds.length}${isMarked ? " · Označená" : ""}</span>
      ${timed ? `<span class="timer" role="timer" aria-label="Zbývající čas" data-clock>${clockText(remainingMs(session))}</span>` : ""}
    </div>
    ${timed ? '<p class="sr-only" aria-live="polite" data-clock-warning></p>' : ""}
    <h1 class="question-title" tabindex="-1">${escapeHtml(question.text) || "Otázka s obrázkem"}</h1>
    ${question.image ? `<figure class="question-media">${zoomButton(question.image, "Obrázek k zadání", true)}</figure>` : ""}
    <div class="choice-list" role="group" aria-label="Možnosti odpovědi">${choices}</div>
    ${showFeedback ? `<p class="notice answer-feedback ${isCorrect ? "is-correct" : "is-incorrect"}" role="status">
      ${isCorrect ? "<strong>Správná odpověď.</strong>"
        : "<strong>Chybná odpověď.</strong> Správná možnost je označená výše."}
    </p>${explanation(question, selected)}` : ""}
    <nav class="question-actions" aria-label="Navigace v otázkách">
      ${button("Předchozí", "previous", { disabled: state.index === 0 })}
      ${button(last ? "Odevzdat" : "Další otázka", last ? "finish" : "next",
        { primary: true, disabled: !timed && !hasSelection })}
      <button type="button" class="button${isMarked ? " is-marked" : ""}" data-action="mark"
        aria-pressed="${isMarked}">${isMarked ? "Zrušit označení" : "Označit otázku"}</button>
      ${!last ? button("Ukončit a vyhodnotit", "finish") : ""}
    </nav>
  </section>
  <nav class="lesson-index" aria-label="Přehled otázek">
    <h2>Otázky</h2>
    <div class="question-map">${nav}</div>
  </nav></div>`;
}

function videoPracticeForm(question) {
  const { choices } = question.videoPractice;
  return `<details class="video-practice">
    <summary>Odpovědět po přehrání videa</summary>
    <div class="choice-list" role="group" aria-label="Možnosti odpovědi k videu" data-video-question="${question.id}">
      ${choices.map((choice, index) => `<button type="button" class="choice" data-action="video-answer" data-value="${escapeHtml(choice.id)}">
        <span class="choice-key">${String.fromCharCode(65 + index)}</span><span class="choice-text">${escapeHtml(choice.text)}</span>
        <span class="choice-state" hidden></span>
      </button>`).join("")}
      <p class="sr-only" role="status"></p>
    </div>
  </details>`;
}

function answerVideoQuestion(button) {
  const group = button.closest("[data-video-question]");
  const questionId = group?.dataset.videoQuestion;
  const practice = catalogueEntries.get(questionId)?.videoPractice;
  if (!practice || button.getAttribute("aria-disabled") === "true") return;
  state.progress = recordVideoAnswer(state.progress, dataset, questionId, button.dataset.value);
  saveState();
  const correct = button.dataset.value === practice.correctId;
  for (const choice of group.querySelectorAll("button")) {
    const matches = choice.dataset.value === practice.correctId;
    choice.setAttribute("aria-disabled", "true");
    choice.classList.toggle("is-correct", matches);
    choice.classList.toggle("is-incorrect", !correct && choice === button);
    if (matches || choice === button) {
      const label = choice.querySelector(".choice-state");
      label.textContent = matches ? "Správně" : "Tvoje odpověď";
      label.hidden = false;
    }
  }
  const result = group.querySelector("[role=status]");
  result.className = `notice ${correct ? "is-correct" : "is-incorrect"}`;
  result.textContent = correct ? "Správná odpověď." : "Chybná odpověď. Správná možnost je označená výše.";
  const filter = main.querySelector("#question-filter").value;
  if (filter === "unseen" || (correct && ["mistakes", "video-mistakes"].includes(filter))) {
    group.closest(".catalogue-item").addEventListener("toggle", () => updateCatalogue({ focusPagination: true }), { once: true });
  }
}

function item(question) {
  const videoUrl = officialVideoUrl(question);
  const videoPractice = videoUrl && question.videoPractice;
  const status = {
    missing: "Druhý oficiální záznam nebyl dostupný.",
    disputed: "Oficiální záznamy se v některém poli rozcházejí.",
    inactive: "Otázka je mimo interval platnosti uvedený ve zdroji.",
    video: videoPractice ? "Po přehrání videa na eTestech můžeš odpovědět tady v katalogu." : "Otázka vyžaduje video. Otevři ji v oficiálních eTestech.",
    media: "Potřebné médium se nepodařilo ověřit nebo zpřístupnit.",
    layout: "Otázka potřebuje způsob zobrazení z oficiálních eTestů.",
  }[question.status];
  const meta = `<p class="catalogue-meta">
    <span>${TOPICS[question.category]}</span>
    <span>${question.points} ${question.points === 1 ? "bod" : "body"}</span>
  </p>`;
  const group = `<span class="catalogue-group">${question.groups.length
    ? `Ověřeno pro ${question.groups.join(", ")}` : "Skupina neověřená"}</span>`;
  return `<details class="catalogue-item">
    <summary><span class="question-code">${escapeHtml(question.id)}</span><strong>${escapeHtml(question.text) || "Otázka s médiem"}</strong>
      ${videoPractice ? '<span class="catalogue-source-label">Procvičování s videem</span>'
        : status ? '<span class="catalogue-source-label">Pouze v eTestech</span>' : ""}
      ${group}
    </summary>
    ${meta}
    ${status ? `<p class="notice">${status}</p>` : `
    ${question.image ? `<figure class="question-media">${zoomButton(question.image, "Obrázek k zadání", true)}</figure>` : ""}
    <ol type="A" class="answer-review">
      ${question.choices.map((choice, index) => `<li${choice.id === question.correctId ? ' class="is-correct"' : ""}>
        ${escapeHtml(choice.text)}
        ${choice.image ? zoomButton(choice.image, `Obrázek k možnosti ${String.fromCharCode(65 + index)}`, true) : ""}
        ${choice.id === question.correctId ? "<strong>Správná odpověď</strong>" : ""}
      </li>`).join("")}
    </ol>
    ${explanation(question)}`}
    <div class="catalogue-actions button-row">
      ${!status ? button("Procvičit otázku", "catalogue-one", { value: question.id, primary: true }) : ""}
      ${videoUrl ? `<a class="button ${videoPractice ? "primary" : "secondary"}" href="${escapeHtml(videoUrl)}"
        target="_blank" rel="noopener noreferrer">Přehrát video na eTestech</a>` : ""}
      <a href="${escapeHtml(status ? `${question.sourceUrl}#:~:text=${question.id}` : question.sourceUrl)}"
        target="_blank" rel="noopener noreferrer">${status ? "Otevřít v oficiálních eTestech" : "Oficiální zdroj"}</a>
    </div>
    ${videoPractice ? videoPracticeForm(question) : ""}
  </details>`;
}

function resultAnswer(question, choiceId, label, style) {
  const choice = question.choices.find(({ id }) => id === choiceId);
  return `<div class="result-answer ${style}">
    <h3>${label}</h3>
    ${choice.text ? `<p>${escapeHtml(choice.text)}</p>` : ""}
    ${choice.image ? zoomButton(choice.image, `Obrázek – ${label.toLocaleLowerCase("cs")}`, true) : ""}
  </div>`;
}

function resultQuestion({ question, selected, status, position }) {
  return `<details class="result-question">
    <summary><span class="result-question-number"><span class="sr-only">Otázka </span>${position}</span>
      <strong>${escapeHtml(question.text) || "Otázka s obrázkem"}</strong></summary>
    <div class="result-question-detail">
      ${question.image ? `<figure class="question-media">${zoomButton(question.image, "Obrázek k zadání", true)}</figure>` : ""}
      ${status === "incorrect" ? resultAnswer(question, selected, "Tvoje odpověď", "is-incorrect") : ""}
      ${status === "unanswered" ? '<p class="result-unanswered">Tvoje odpověď: bez odpovědi</p>' : ""}
      ${resultAnswer(question, question.correctId, "Správná odpověď", "is-correct")}
      ${selected !== undefined ? explanation(question, selected, { inResults: true }) : ""}
      <a class="result-source" href="${escapeHtml(question.sourceUrl)}" target="_blank" rel="noopener noreferrer">
        Oficiální zdroj · ${escapeHtml(question.id)}</a>
    </div>
  </details>`;
}

function resultGroup(label, items) {
  if (!items.length) return "";
  return `<details class="result-group">
    <summary>${label} (${items.length})</summary>
    ${items.map(resultQuestion).join("")}
  </details>`;
}

function results() {
  const session = state.session;
  if (!session) return launcher();
  if (session.status === "active") return lesson();
  const { total, correct, incorrect, unanswered } = scoreSession(session, dataset);
  const reviewed = reviewSession(session, dataset);
  const wrong = reviewed.filter(({ status }) => status === "incorrect");
  const repeatLabel = incorrect === 1 ? "Zopakovat 1 chybu"
    : incorrect <= 4 ? `Zopakovat ${incorrect} chyby` : `Zopakovat ${incorrect} chyb`;
  return `<div class="results">
    <header class="result-summary">
      <h1 tabindex="-1">Výsledek tréninku</h1>
      <p class="result-score"><strong>${correct}</strong> z ${total} správně</p>
      <p class="result-counts">${incorrect} chybně · ${unanswered} bez odpovědi</p>
      ${session.status === "expired" ? '<p class="result-expired">Čas vypršel. Odpovědi jsou vyhodnocené.</p>' : ""}
      <div class="result-actions button-row">
        ${wrong.length ? button(repeatLabel, "repeat-mistakes", { primary: true }) : ""}
        <a class="button ${wrong.length ? "secondary" : "primary"}" href="#trenink">Další trénink</a>
      </div>
    </header>
    <div class="result-review">
      ${wrong.length ? `<section class="result-errors" aria-labelledby="chybne-otazky">
        <h2 id="chybne-otazky">Chybné otázky (${wrong.length})</h2>
        ${wrong.map(resultQuestion).join("")}
      </section>` : ""}
      ${resultGroup("Správné otázky", reviewed.filter(({ status }) => status === "correct"))}
      ${resultGroup("Nezodpovězené otázky", reviewed.filter(({ status }) => status === "unanswered"))}
    </div>
  </div>`;
}

function catalogue() {
  const params = new URLSearchParams(location.hash.split("?")[1]);
  const topic = params.get("tema");
  const filter = params.get("stav");
  return `${heading("Katalog otázek", dataset.fullCatalogue
    ? practiceBreakdown()
    : "Zatím je dostupný ověřený výběr pro skupinu B.")}
    <div class="catalogue-toolbar">
      <label>Najít otázku <input id="query" type="search" placeholder="Znění nebo kód otázky" autocomplete="off"></label>
      <label>Téma <select id="topic-filter">
        <option value="all">Všechna témata</option>
        ${Object.entries(TOPICS).map(([id, label]) => `<option value="${id}"${topic === id ? " selected" : ""}>${label}</option>`).join("")}
      </select></label>
      <label>Ověřená skupina <select id="group-filter">
        <option value="all">Všechny skupiny</option>
        ${GROUPS.map((group) => `<option value="${group}">Skupina ${group}</option>`).join("")}
        <option value="unknown">Skupina neověřená</option>
      </select></label>
      <label>Stav <select id="question-filter">
        <option value="all">Všechny</option>
        <option value="ready">K běžnému procvičování</option>
        <option value="video">Procvičování s videem</option>
        <option value="source">Pouze oficiální zdroj</option>
        <option value="unseen">Ještě neprocvičené</option>
        <option value="mistakes">Poslední odpověď chybná</option>
        <option value="video-mistakes"${filter === "video-mistakes" ? " selected" : ""}>Chybné videootázky</option>
      </select></label>
    </div>
    <div class="catalogue-summary">
      <p aria-live="polite" id="catalogue-count"></p>
      ${button("Procvičit z výběru", "catalogue-start", { primary: true })}
    </div>
    <div class="catalogue" id="catalogue-list"></div>
    <nav class="button-row" aria-label="Stránky katalogu" id="catalogue-pages"></nav>`;
}

function fold(value) {
  return value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("cs");
}

function catalogueMatches() {
  const terms = fold(main.querySelector("#query").value.trim()).split(/\s+/).filter(Boolean);
  const filter = main.querySelector("#question-filter").value;
  const topic = main.querySelector("#topic-filter").value;
  const group = main.querySelector("#group-filter").value;
  return dataset.entries.filter((question) => {
    if (topic !== "all" && topic !== question.category) return false;
    if (group === "unknown" ? question.groups.length : group !== "all" && !question.groups.includes(group)) return false;
    if (filter === "ready" && question.status !== "ready") return false;
    if (filter === "video" && !question.videoPractice) return false;
    if (filter === "source" && isTrackableQuestion(question)) return false;
    const current = currentProgress(state.progress, question);
    if (filter === "unseen" && (current || !isTrackableQuestion(question))) return false;
    if (filter === "mistakes" && current?.lastCorrect !== false) return false;
    if (filter === "video-mistakes" && (!question.videoPractice || current?.lastCorrect !== false)) return false;
    if (!terms.length) return true;
    const searchable = fold([question.id, question.text, ...(question.choices ?? question.videoPractice?.choices ?? []).map(({ text }) => text)].join(" "));
    return terms.every((term) => searchable.includes(term));
  });
}

function updateCatalogue({ focusPagination = false } = {}) {
  if (!main.querySelector("#query")) return;
  const matches = catalogueMatches();
  const pages = Math.ceil(matches.length / PAGE_SIZE);
  cataloguePage = Math.max(0, Math.min(cataloguePage, pages - 1));
  const start = cataloguePage * PAGE_SIZE;
  const list = main.querySelector("#catalogue-list");
  list.innerHTML = matches.length
    ? matches.slice(start, start + PAGE_SIZE).map(item).join("")
    : '<p class="empty">Pro tento výběr jsem nenašel žádnou otázku.</p>';
  const count = main.querySelector("#catalogue-count");
  const first = questionNumber.format(start + 1);
  const last = questionNumber.format(Math.min(start + PAGE_SIZE, matches.length));
  count.textContent = matches.length
    ? `${first}–${last} z ${questionNumber.format(matches.length)} otázek`
    : "0 otázek";
  count.tabIndex = -1;
  main.querySelector('[data-action="catalogue-start"]').disabled = !matches.some(({ status }) => status === "ready");
  main.querySelector("#catalogue-pages").innerHTML = pages > 1
    ? button("Předchozí stránka", "catalogue-prev", { disabled: cataloguePage === 0 })
      + button("Další stránka", "catalogue-next", { disabled: cataloguePage === pages - 1 })
    : "";
  if (focusPagination) count.focus();
}

function progress() {
  const history = state.progress.history.slice().reverse();
  const { catalogue, trackable, video, sourceOnly } = dataset.questionCounts;
  let description = "Výsledky zůstávají v prohlížeči na tomto zařízení.";
  if (sourceOnly) {
    description = `Do pokroku se počítá ${questionNumber.format(trackable)} z ${questionNumber.format(catalogue)} otázek s odpovědí v aplikaci.`;
  } else if (video) {
    description = "Pokrok napříč katalogem zahrnuje běžné procvičování i odpovědi na videootázky.";
  }
  return `${heading("Tvůj pokrok", description)}
    ${progressRows(progressSummary(state.progress, dataset))}
    <section class="stack" aria-labelledby="historie">
      <h2 id="historie">Historie tréninků</h2>
      ${history.length ? `<ol class="history-list">${history.map((entry) => `<li>
        <strong>${titles[entry.mode]}</strong>
        <time datetime="${new Date(entry.finishedAt).toISOString()}">${shortDateFormat.format(entry.finishedAt)}</time>
        <span>${entry.correct} / ${entry.total} správně</span>
      </li>`).join("")}</ol>` : '<p class="empty">Dokonči první trénink a tady uvidíš výsledek.</p>'}
    </section>`;
}

function about() {
  const paperSource = dataset.paperQuestionCount ? ` · <a href="https://etesty.md.gov.cz/ro/PrintPaperTests"
    target="_blank" rel="noopener noreferrer">Papírové vzory eTesty</a>` : "";
  return `${heading("Nápověda a zdroje", "Řidičák volně je nezávislý a bezplatný projekt pro přípravu do autoškoly.")}
    <section class="card stack">
      <h2>Ověřené otázky</h2>
      <p>${practiceBreakdown()}. Rozsah úplné zkoušky pro skupinu B se ještě ověřuje.</p>
      <dl>
        <dt>Otázky v katalogu</dt><dd>${questionNumber.format(dataset.questionCounts.catalogue)}</dd>
        <dt>Ověřený výběr pro skupinu B</dt><dd>${groupBPracticeBreakdown()}</dd>
        <dt>Vydání věstníku</dt><dd>${dateFormat.format(new Date(dataset.officialRelease + "T12:00:00Z"))}</dd>
        <dt>Verze otázek</dt><dd>${escapeHtml(dataset.version)}</dd>
      </dl>
      <p><a href="https://etesty.md.gov.cz/ro/Home/" target="_blank" rel="noopener noreferrer">Oficiální lekce eTesty</a>${paperSource} · <a href="https://github.com/Jyskra/ridicak-volne" target="_blank" rel="noopener noreferrer">Zdrojový kód</a></p>
      <h2>Offline a soukromí</h2>
      <p>Po prvním úplném načtení lze procvičovat ověřený výběr B offline. Obrázky ostatních otázek se ukládají při prvním zobrazení. Pokrok zůstává v tomto prohlížeči.</p>
      <p>Na telefonu si web můžeš přidat na plochu přes nabídku prohlížeče.</p>
    </section>`;
}

function changelog() {
  const entries = releases.map((release) => !dataset.fullCatalogue || !release.catalogue ? release : {
    ...release,
    app: [...release.app, "Přehled celého katalogu, hledání podle kódu či slov a filtr skupiny."],
    questions: [...release.questions, "Katalog zpřístupnil otázky z celého věstníku napříč skupinami."],
  });
  return `${heading("Co se změnilo")}
    <div class="changelog">${entries.map(({ date, app, questions: changes }) => `<article class="release-entry">
      <h2><time datetime="${date}">${dateFormat.format(new Date(date + "T12:00:00Z"))}</time></h2>
      <section><h3>Aplikace</h3><ul>${app.map((entry) => `<li>${escapeHtml(entry)}</li>`).join("")}</ul></section>
      ${changes.length ? `<section><h3>Sada otázek</h3><ul>${changes.map((entry) => `<li>${escapeHtml(entry)}</li>`).join("")}</ul></section>` : ""}
    </article>`).join("")}</div>`;
}

const views = {
  domu: dashboard, trenink: launcher, zkouska: exam, chyby: mistakesView, otazky: catalogue,
  pokrok: progress, projekt: about, zmeny: changelog, lekce: lesson, vysledek: results,
};

function render(focus = false) {
  if (!dataset) return;
  const page = route();
  displayedPage = page;
  const activeLesson = ["lekce", "vysledek"].includes(page) && state.session?.status === "active";
  footer.hidden = activeLesson;
  document.querySelector(".site-nav").hidden = activeLesson && state.session.mode === "timed";
  if (zoom.open) zoom.close();
  const navPage = ["lekce", "vysledek", "zkouska", "chyby"].includes(page) ? "trenink" : page;
  for (const link of document.querySelectorAll(".nav-link")) {
    if (link.hash === "#" + navPage) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  main.innerHTML = `${storageProblem ? '<p class="notice" role="status">Ukládání v tomto prohlížeči je nedostupné. Pokrok nemusí přežít zavření stránky.</p>' : ""}
    ${notice ? `<p class="notice" role="alert">${escapeHtml(notice)}</p>` : ""}${views[page]()}`;
  if (page === "otazky") updateCatalogue();
  if (focus) main.querySelector("h1")?.focus({ preventScroll: true });
}

function updateClock() {
  if (state.session?.status !== "active" || state.session.mode !== "timed") return;
  const updated = expireSession(state.session, dataset);
  if (updated.status === "expired") {
    persistResult(updated);
    if (route() === "lekce") go("vysledek");
    else render();
    return;
  }
  const clock = main.querySelector("[data-clock]");
  if (!clock) return;
  const remaining = remainingMs(updated);
  const text = clockText(remaining);
  if (clock.textContent !== text) clock.textContent = text;
  clock.classList.toggle("is-urgent", remaining <= 60_000);
  const threshold = remaining <= 10_000 ? 10 : remaining <= 60_000 ? 60 : null;
  if (threshold !== null && threshold !== timerThreshold) {
    main.querySelector("[data-clock-warning]").textContent =
      threshold === 60 ? "Zbývá méně než minuta." : "Zbývá nejvýše 10 sekund.";
  }
  timerThreshold = threshold;
}

function start(value, ids = null) {
  if (state.session?.status === "active") {
    go("lekce");
    return;
  }
  const [mode, count, category = null] = value.split(":");
  state.session = createSession(dataset, { mode, count: Number(count), progress: state.progress, category,
    ids: ids ?? (mode === "mistakes" ? null : groupBIds) });
  state.index = 0;
  state.marked = [];
  timerThreshold = null;
  saveState();
  go("lekce");
}

main.addEventListener("click", (event) => {
  const element = event.target.closest("button[data-action]");
  if (!element || element.disabled) return;
  const { action, value } = element.dataset;
  if (action === "reload") {
    location.reload();
    return;
  }
  if (!dataset) return;
  notice = "";
  try {
    updateClock();
    if (action === "video-answer") return answerVideoQuestion(element);
    if (action === "start") return start(value);
    if (action === "catalogue-start") {
      return start("practice:10", catalogueMatches().filter(({ status }) => status === "ready").map(({ id }) => id));
    }
    if (action === "catalogue-one" && catalogueEntries.get(value)?.status === "ready") {
      return start("practice:1", [value]);
    }
    if (action === "zoom" && element.isConnected) {
      const image = zoom.querySelector("img");
      image.src = value;
      image.alt = element.dataset.label;
      zoom.showModal();
      setZoomScale(false);
      return;
    }
    if (action === "repeat-mistakes") {
      if (!element.isConnected || !state.session || state.session.status === "active") return;
      const ids = reviewSession(state.session, dataset).filter(({ status }) => status === "incorrect")
        .map(({ question }) => question.id);
      if (ids.length) start(`practice:${ids.length}`, ids);
      return;
    }
    if (action === "catalogue-next" || action === "catalogue-prev") {
      cataloguePage += action === "catalogue-next" ? 1 : -1;
      updateCatalogue({ focusPagination: true });
      return;
    }
    const session = state.session;
    if (session?.status !== "active") return;
    const questionId = session.questionIds[state.index];
    if (action === "answer") {
      if (session.mode !== "timed" && Object.hasOwn(session.answers, questionId)) return;
      state.session = chooseAnswer(session, dataset, questionId, value);
      saveState();
      render();
      const answeredButton = [...main.querySelectorAll('[data-action="answer"]')]
        .find((choice) => choice.dataset.value === value);
      answeredButton?.focus({ preventScroll: true });
      return;
    }
    if (action === "mark") {
      state.marked = state.marked.includes(questionId)
        ? state.marked.filter((id) => id !== questionId)
        : [...state.marked, questionId];
      saveState();
      render();
      main.querySelector('[data-action="mark"]')?.focus({ preventScroll: true });
      return;
    }
    if (action === "finish") {
      if (session.questionIds.some((id) => !Object.hasOwn(session.answers, id)) &&
          !window.confirm("Některé otázky jsou bez odpovědi. Chceš trénink ukončit?")) return;
      persistResult(finishSession(session, dataset));
      go("vysledek");
      return;
    }
    const index = action === "jump" ? Number(value) : state.index + (action === "previous" ? -1 : 1);
    state.index = Math.min(session.questionIds.length - 1, Math.max(0, index));
    saveState();
    render(true);
    main.scrollIntoView({ block: "start" });
  } catch {
    updateClock();
    notice = "Tuto akci se nepodařilo dokončit. Zkus to znovu.";
    render();
  }
});

main.addEventListener("input", (event) => {
  if (event.target.id === "show-explanations") {
    state.showExplanations = event.target.checked;
    saveState();
    return;
  }
  if (!["query", "question-filter", "topic-filter", "group-filter"].includes(event.target.id)) return;
  cataloguePage = 0;
  updateCatalogue();
});

window.addEventListener("hashchange", () => {
  if (location.hash === "#obsah") return;
  notice = "";
  cataloguePage = 0;
  render(true);
  window.scrollTo(0, 0);
});
window.addEventListener("storage", (event) => {
  if (!dataset || (event.key !== STORAGE_KEY && event.key !== null)) return;
  try {
    state = readState();
    render();
    updateClock();
  } catch {
    storageProblem = true;
    render();
  }
});
document.addEventListener("visibilitychange", () => {
  if (dataset) updateClock();
});
window.setInterval(() => {
  if (dataset) updateClock();
}, 300);

async function init() {
  try {
    const load = async (path) => {
      const response = await fetch(new URL(path, import.meta.url));
      if (!response.ok) throw new Error("Dataset unavailable");
      return response.json();
    };
    const [practice, catalogue] = await Promise.all([load("../data/practice.json"), load("../data/catalogue.json")]);
    dataset = prepareCatalogue(practice, catalogue);
    questions = new Map(dataset.questions.map((question) => [question.id, question]));
    catalogueEntries = new Map(dataset.entries.map((question) => [question.id, question]));
    groupBIds = dataset.groupBQuestions.map(({ id }) => id);
    hasReviewedExplanations = dataset.questions.some((question) =>
      reviewedExplanation(question, undefined, approvedExplanations) ||
      question.choices.some(({ id }) => reviewedExplanation(question, id, approvedExplanations)));
    const date = footer.querySelector("time");
    date.dateTime = releases.find(({ questions: changes }) => changes.length).date;
    date.textContent = dateFormat.format(new Date(date.dateTime + "T12:00:00Z"));
  } catch {
    main.innerHTML = `${heading("Otázky se nepodařilo načíst", "Zkontroluj připojení a zkus stránku načíst znovu.")}
      ${button("Načíst znovu", "reload", { primary: true })}`;
    return;
  }
  try {
    state = readState();
  } catch {
    storageProblem = true;
  }
  updateClock();
  render();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register(new URL("./sw.js", document.baseURI)).catch(() => {
      if (route() === "projekt") {
        notice = "Offline režim se v tomto prohlížeči nepodařilo zapnout.";
        render();
      }
    });
  }
}

init();
