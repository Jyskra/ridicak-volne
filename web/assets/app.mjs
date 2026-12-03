import {
  chooseAnswer, createSession, emptyProgress, expireSession, finishSession, progressSummary,
  recordSession, remainingMs, scoreSession, validateDataset, validateProgress, validateSession,
} from "./model.mjs";

const STORAGE_KEY = "ridicak-volne-preview-v1";
const DAY_GOAL = 10;
const PAGE_SIZE = 12;
const routes = new Set(["domu", "trenink", "otazky", "pokrok", "projekt", "lekce", "vysledek"]);
const titles = {
  practice: "Procvičování",
  timed: "Trénink na čas",
  mistakes: "Oprava chyb",
};

const main = document.querySelector("main");
let dataset;
let questions;
let state = { progress: emptyProgress(), session: null, index: 0 };
let storageProblem = false;
let notice = "";
let cataloguePage = 0;
let timerThreshold = null;
let displayedPage = "domu";
const dateFormat = new Intl.DateTimeFormat("cs-CZ", { dateStyle: "long" });
const shortDateFormat = new Intl.DateTimeFormat("cs-CZ", { dateStyle: "medium" });

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function route() {
  const page = location.hash.slice(1);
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

function readState() {
  const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
  if (stored === null) return { progress: emptyProgress(), session: null, index: 0 };
  const progress = validateProgress(stored.progress);
  const session = stored.session?.datasetVersion === dataset.version
    ? validateSession(stored.session, dataset)
    : null;
  const index = Number.isSafeInteger(stored.index) && stored.index >= 0
    ? Math.min(stored.index, (session?.questionIds.length ?? 1) - 1)
    : 0;
  return { progress, session, index };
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
  return `<div class="notice">
    Máš rozpracované procvičování.
    <a href="#lekce">Pokračovat</a>
  </div>`;
}

function dashboard() {
  const { seen, correct, total, mistakes } = progressSummary(state.progress, dataset);
  const today = countToday();
  const active = state.session?.status === "active";
  return `<section class="hero">
    <div class="hero-copy">
      <p class="eyebrow">Oficiální otázky · Zásady bezpečné jízdy</p>
      <h1 tabindex="-1">Připrav se<br>na autoškolu.</h1>
      <p>${total} ověřených textových otázek pro skupinu B. Procvičuj vlastním tempem a vrať se k tomu, co ti dělá potíže.</p>
      <div class="hero-actions">
        ${active
          ? `<a class="button primary" href="#lekce">Pokračovat v tréninku</a>`
          : button("Začít 10 otázkami", "start", { primary: true, value: "practice:10" })}
        <a class="button secondary" href="#otazky">Prohlédnout otázky</a>
      </div>
    </div>
    <div class="hero-art" aria-hidden="true"></div>
  </section>
  <section class="stack" aria-labelledby="dnes">
    <header class="section-header"><h2 id="dnes">Dnes</h2><a href="#pokrok">Zobrazit pokrok</a></header>
    <div class="stat-grid">
      <article class="card stat">
        <h3>Denní cíl</h3><span class="stat-value">${today}<small> / ${DAY_GOAL}</small></span>
        <progress class="progress-track" value="${Math.min(today, DAY_GOAL)}" max="${DAY_GOAL}" aria-label="Denní cíl"></progress>
        <p>Odpovědi v dokončených trénincích</p>
      </article>
      <article class="card stat">
        <h3>Probrané otázky</h3><span class="stat-value">${seen}<small> / ${total}</small></span>
        <p>Naposledy správně u ${correct} otázek</p>
      </article>
      <article class="card stat">
        <h3>Otázky k zopakování</h3><span class="stat-value">${mistakes}</span>
        <p>${mistakes ? "Vrať se k posledním chybným odpovědím." : "Chyby se tu objeví po tréninku."}</p>
      </article>
    </div>
  </section>
  <p class="scope-note">Zkušební verze obsahuje textové otázky z jedné oblasti. <a href="#projekt">Rozsah a zdroje</a></p>`;
}

function launcher() {
  const { mistakes } = progressSummary(state.progress, dataset);
  return `${heading("Procvičování", "Vyber způsob tréninku, který ti dnes vyhovuje.")}
    ${activeNotice()}
    <section class="grid launcher-grid" aria-label="Režimy procvičování">
      <article class="card">
        <p class="eyebrow">Vlastním tempem</p>
        <h2>Rychlý trénink</h2>
        <p>Správnou odpověď uvidíš hned po výběru.</p>
        <div class="button-row">
          ${button("5 otázek", "start", { value: "practice:5" })}
          ${button("10 otázek", "start", { value: "practice:10", primary: true })}
          ${button("20 otázek", "start", { value: "practice:20" })}
        </div>
      </article>
      <article class="card">
        <p class="eyebrow">15 minut</p>
        <h2>Trénink na čas</h2>
        <p>25 otázek z bezpečné jízdy. Výsledek se zobrazí až po skončení.</p>
        ${button("Spustit trénink na čas", "start", { value: "timed:25" })}
      </article>
      <article class="card">
        <p class="eyebrow">Opakování</p>
        <h2>Oprava chyb</h2>
        <p>${mistakes ? `Připravené otázky k zopakování: ${mistakes}.` : "Po prvním tréninku tu najdeš otázky, které ti nevyšly."}</p>
        ${button("Zopakovat chyby", "start", { value: "mistakes:20", disabled: !mistakes })}
      </article>
    </section>
    <p class="scope-note">Časovaný trénink pokrývá jednu oblast a používá vlastní časový limit.</p>`;
}

function clockText(ms) {
  const seconds = Math.ceil(ms / 1000);
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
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
  const last = state.index === session.questionIds.length - 1;

  const choices = question.choices.map((choice, index) => {
    const chosen = choice.id === selected;
    const correct = showFeedback && choice.id === question.correctId;
    const incorrect = showFeedback && chosen && !correct;
    return `<button type="button" class="choice${chosen ? " is-selected" : ""}${correct ? " is-correct" : ""}${incorrect ? " is-incorrect" : ""}"
      data-action="answer" data-value="${escapeHtml(choice.id)}" aria-pressed="${chosen}"${showFeedback ? ' aria-disabled="true"' : ""}>
      <span class="choice-key" aria-hidden="true">${String.fromCharCode(65 + index)}</span>
      <span class="choice-text">${escapeHtml(choice.text)}</span>
      ${correct ? '<span class="choice-state">Správně</span>' : ""}
      ${incorrect ? '<span class="choice-state">Chyba</span>' : ""}
    </button>`;
  }).join("");

  const nav = session.questionIds.map((id, index) => {
    const answered = Object.hasOwn(session.answers, id);
    const current = index === state.index;
    return `<button type="button" class="map-button${answered ? " is-answered" : ""}"
      data-action="jump" data-value="${index}"${current ? ' aria-current="step"' : ""}
      aria-label="Otázka ${index + 1}, ${answered ? "zodpovězená" : "nezodpovězená"}">${index + 1}</button>`;
  }).join("");

  return `<section class="question-shell" aria-label="${titles[session.mode]}">
    <div class="question-meta">
      <span class="eyebrow">${titles[session.mode]} · Otázka ${state.index + 1} z ${session.questionIds.length}</span>
      ${timed ? `<time class="timer" data-clock aria-label="Zbývající čas">${clockText(remainingMs(session))}</time>` : ""}
    </div>
    <p class="sr-only" aria-live="polite" data-clock-warning></p>
    <h1 tabindex="-1">${escapeHtml(question.text)}</h1>
    <div class="choice-list" role="group" aria-label="Možnosti odpovědi">${choices}</div>
    ${showFeedback ? `<p class="notice" role="status">${selected === question.correctId
      ? "Správná odpověď." : "Tahle odpověď není správná. Správná možnost je označená výše."}</p>` : ""}
    <div class="question-actions">
      ${button("Předchozí", "previous", { disabled: state.index === 0 })}
      ${button(last ? "Vyhodnotit" : "Další otázka", last ? "finish" : "next",
        { primary: true, disabled: !timed && !hasSelection })}
      ${!last ? button("Ukončit a vyhodnotit", "finish") : ""}
    </div>
    ${timed ? `<nav class="question-map" aria-label="Přehled otázek">${nav}</nav>` : ""}
  </section>`;
}

function item(question, { selected } = {}) {
  return `<details class="catalogue-item">
    <summary><span class="question-code">${escapeHtml(question.id)}</span><strong>${escapeHtml(question.text)}</strong></summary>
    <ol type="A" class="answer-review">
      ${question.choices.map((choice) => `<li${choice.id === question.correctId ? ' class="is-correct"' : ""}>
        ${escapeHtml(choice.text)}
        ${choice.id === question.correctId ? "<strong>Správná odpověď</strong>" : ""}
        ${choice.id === selected ? "<span>Tvoje odpověď</span>" : ""}
      </li>`).join("")}
    </ol>
    <a href="${escapeHtml(question.sourceUrl)}" target="_blank" rel="noopener noreferrer">Oficiální zdroj</a>
  </details>`;
}

function results() {
  const session = state.session;
  if (!session) return launcher();
  if (session.status === "active") return lesson();
  const { total, correct, incorrect, unanswered } = scoreSession(session, dataset);
  const mistakes = progressSummary(state.progress, dataset).mistakes;
  const description = session.status === "expired" ? "Čas vypršel. Odpovědi jsou vyhodnocené." : "Odpovědi jsou vyhodnocené.";
  return `${heading("Výsledek tréninku", description)}
    <section class="stat-grid" aria-label="Skóre">
      <article class="card stat"><h2>Správně</h2><span class="stat-value">${correct}<small> / ${total}</small></span></article>
      <article class="card stat"><h2>Chybně</h2><span class="stat-value">${incorrect}</span></article>
      <article class="card stat"><h2>Bez odpovědi</h2><span class="stat-value">${unanswered}</span></article>
    </section>
    <div class="button-row">
      <a class="button primary" href="#trenink">Další trénink</a>
      ${button("Zopakovat chyby", "start", { value: "mistakes:20", disabled: !mistakes })}
    </div>
    <section class="stack" aria-label="Kontrola odpovědí">
      <h2>Rozbor otázek</h2>
      <div class="catalogue">${session.questionIds.map((id) => item(questions.get(id), { selected: session.answers[id] })).join("")}</div>
    </section>`;
}

function catalogue() {
  return `${heading("Katalog otázek", "Procházej ověřené textové otázky ze zásad bezpečné jízdy.")}
    <div class="catalogue-toolbar">
      <label>Najít otázku <input id="query" type="search" placeholder="Znění nebo kód otázky" autocomplete="off"></label>
      <label>Stav <select id="question-filter">
        <option value="all">Všechny</option>
        <option value="unseen">Ještě neprocvičené</option>
        <option value="mistakes">Poslední odpověď chybná</option>
      </select></label>
    </div>
    <p aria-live="polite" id="catalogue-count"></p>
    <div class="catalogue" id="catalogue-list"></div>
    <nav class="button-row" aria-label="Stránky katalogu" id="catalogue-pages"></nav>`;
}

function fold(value) {
  return value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("cs");
}

function updateCatalogue({ focusPagination = false } = {}) {
  const query = main.querySelector("#query");
  if (!query) return;
  const text = fold(query.value.trim());
  const filter = main.querySelector("#question-filter").value;
  const matches = dataset.questions.filter((question) => {
    const entry = Object.hasOwn(state.progress.questions, question.id) ? state.progress.questions[question.id] : null;
    const current = entry?.revision === question.revision ? entry : null;
    if (filter === "unseen" && current) return false;
    if (filter === "mistakes" && current?.lastCorrect !== false) return false;
    return !text || fold(question.id + " " + question.text).includes(text);
  });
  const pages = Math.ceil(matches.length / PAGE_SIZE);
  cataloguePage = Math.max(0, Math.min(cataloguePage, pages - 1));
  const start = cataloguePage * PAGE_SIZE;
  const list = main.querySelector("#catalogue-list");
  list.innerHTML = matches.length
    ? matches.slice(start, start + PAGE_SIZE).map((question) => item(question)).join("")
    : '<p class="empty">Pro tento výběr jsem nenašel žádnou otázku.</p>';
  const count = main.querySelector("#catalogue-count");
  count.textContent = matches.length ? `${start + 1}–${Math.min(start + PAGE_SIZE, matches.length)} z ${matches.length} otázek` : "0 otázek";
  count.tabIndex = -1;
  main.querySelector("#catalogue-pages").innerHTML = pages > 1
    ? button("Předchozí stránka", "catalogue-prev", { disabled: cataloguePage === 0 })
      + button("Další stránka", "catalogue-next", { disabled: cataloguePage === pages - 1 })
    : "";
  if (focusPagination) count.focus();
}

function progress() {
  const { total, seen, correct, mistakes } = progressSummary(state.progress, dataset);
  const history = state.progress.history.slice().reverse();
  return `${heading("Tvůj pokrok", "Výsledky zůstávají v prohlížeči na tomto zařízení.")}
    <section class="stat-grid" aria-label="Statistiky">
      <article class="card stat"><h2>Probráno</h2><span class="stat-value">${seen}<small> / ${total}</small></span><progress class="progress-track" value="${seen}" max="${total}" aria-label="Probrané otázky"></progress></article>
      <article class="card stat"><h2>Naposledy správně</h2><span class="stat-value">${correct}</span></article>
      <article class="card stat"><h2>K zopakování</h2><span class="stat-value">${mistakes}</span></article>
    </section>
    <section class="stack" aria-labelledby="historie">
      <h2 id="historie">Historie tréninků</h2>
      ${history.length ? `<ol class="history-list">${history.map((entry) => `<li class="card">
        <strong>${titles[entry.mode]}</strong>
        <span>${shortDateFormat.format(entry.finishedAt)}</span>
        <span>${entry.correct} / ${entry.total} správně</span>
      </li>`).join("")}</ol>` : '<p class="empty">Dokonči první trénink a tady uvidíš výsledek.</p>'}
    </section>`;
}

function about() {
  return `${heading("O projektu", "Řidičák volně je nezávislý a bezplatný projekt pro přípravu do autoškoly.")}
    <section class="card stack">
      <h2>Rozsah zkušební verze</h2>
      <p>${dataset.questions.length} textových otázek z veřejné lekce zásad bezpečné jízdy pro skupinu B. Úplná zkouška skupiny B a multimediální otázky se ověřují.</p>
      <dl>
        <dt>Vydání věstníku</dt><dd>${dateFormat.format(new Date(dataset.officialRelease + "T12:00:00Z"))}</dd>
        <dt>Verze otázek</dt><dd>${escapeHtml(dataset.version)}</dd>
      </dl>
      <p><a href="${escapeHtml(dataset.sourceUrl)}" target="_blank" rel="noopener noreferrer">Oficiální lekce eTesty</a> · <a href="https://github.com/Jyskra/ridicak-volne" target="_blank" rel="noopener noreferrer">Zdrojový kód</a></p>
      <h2>Offline a soukromí</h2>
      <p>Po prvním úplném načtení může procvičování fungovat bez připojení. Odpovědi a pokrok se ukládají do tohoto prohlížeče. Vymazáním dat webu je smažeš.</p>
      <p>Na telefonu si web můžeš přidat na plochu přes nabídku prohlížeče.</p>
    </section>`;
}

const views = { domu: dashboard, trenink: launcher, otazky: catalogue, pokrok: progress, projekt: about, lekce: lesson, vysledek: results };

function render(focus = false) {
  if (!dataset) return;
  const page = route();
  displayedPage = page;
  const navPage = ["lekce", "vysledek"].includes(page) ? "trenink" : page;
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
  clock.textContent = clockText(remaining);
  const threshold = remaining <= 10_000 ? 10 : remaining <= 60_000 ? 60 : null;
  if (threshold !== null && threshold !== timerThreshold) {
    main.querySelector("[data-clock-warning]").textContent =
      threshold === 60 ? "Zbývá méně než minuta." : "Zbývá nejvýše 10 sekund.";
  }
  timerThreshold = threshold;
}

function start(value) {
  if (state.session?.status === "active") {
    go("lekce");
    return;
  }
  const [mode, count] = value.split(":");
  state.session = createSession(dataset, { mode, count: Number(count), progress: state.progress });
  state.index = 0;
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
    if (action === "start") return start(value);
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
  if (event.target.id !== "query" && event.target.id !== "question-filter") return;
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
    const response = await fetch(new URL("../data/practice.json", import.meta.url));
    if (!response.ok) throw new Error("Dataset unavailable");
    dataset = validateDataset(await response.json());
    questions = new Map(dataset.questions.map((question) => [question.id, question]));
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
    navigator.serviceWorker.register(new URL("../sw.js", import.meta.url)).catch(() => {
      if (route() === "projekt") {
        notice = "Offline režim se v tomto prohlížeči nepodařilo zapnout.";
        render();
      }
    });
  }
}

init();
