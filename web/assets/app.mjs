import {
  chooseAnswer,
  createSession,
  finishSession,
  prepareCatalogue,
  remainingMs,
  reviewSession,
  reviewedExplanation,
} from "./model.mjs";
import { createExam, createClock, practiceExamItems, examPools, QUOTAS } from "./exam.mjs";
import { complete, studyDataset, adaptive, hasVideo } from "./study.mjs";
import { available, expired } from "./availability.mjs";
import { emptyState, readState, saveState, STORAGE_KEY, backup, importBackup, serialize } from "./storage.mjs";
import { views, escape as e, btn, active, mediaPaths, clock } from "./views.mjs";
import { createSigns } from "./signs.mjs";
import * as explanations from "./explanations.mjs";

const $ = (sel) => document.querySelector(sel);
const main = $("main"),
  nav = $("#navigation"),
  dialog = $("dialog");
const scheme = matchMedia("(prefers-color-scheme: dark)");
// Keep loading and recovery screens legible before the catalogue is ready.
document.documentElement.dataset.theme = scheme.matches ? "dark" : "light";
const now = createClock();
const filters = () => ({ query: "", topic: "", type: "all", group: "" });
const ctx = {
  state: emptyState(),
  route: "domu",
  page: 0,
  filters: filters(),
  offline: !navigator.onLine,
  cacheStatus: "Ověřuji dostupnost…",
};
let archive,
  ds,
  view,
  toastTimer,
  unavailable = false,
  warning,
  updating = false;
let pending = null;

function toast(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 4500);
}
function modal(title, body, action, label) {
  dialog.innerHTML = `<h2 id="modal-title">${title}</h2>${body}<div class="actions">${btn(action ? "Zrušit" : "Zavřít", "close", "", "button", "autofocus")}${action ? btn(label, action, "", "button primary") : ""}</div>`;
  dialog.showModal();
}
function go(route) {
  if (location.hash === "#" + route) render(true);
  else location.hash = route;
}
function route() {
  const requested = location.hash.slice(1).split("?")[0] || "domu";
  const { state: s } = ctx;
  if (active(s) && (s.session.mode === "timed" || requested === "vysledek")) return "lekce";
  if (!active(s) && requested === "lekce") return s.session ? "vysledek" : "trenink";
  if (requested.startsWith("znacky/")) return "znacky";
  return requested === "obsah" ? ctx.route : requested;
}
function render(focus = false) {
  if (!ds) return;
  const s = ctx.state;
  const next = route();
  if (next !== ctx.route) {
    ctx.filters = filters();
    ctx.page = 0;
    ctx.onlyExams = false;
    if (dialog.open) dialog.close();
  }
  ctx.route = next;
  ctx.dark = s.theme === "dark" || (s.theme === "auto" && scheme.matches);
  document.documentElement.dataset.theme = ctx.dark ? "dark" : "light";
  const lesson = next === "lekce";
  document.body.classList.toggle("learning", lesson);
  view = views(ctx);
  nav.innerHTML = view.navigation();
  const messages = [
    unavailable
      ? "Ukládání není dostupné nebo je záznam poškozený. Původní data nepřepíšeme. Změny zůstanou pouze v této kartě."
      : "",
    ctx.offline ? "Jsi offline. Použít můžeš texty a uložené obrázky." : "",
    ctx.waiting && !active(s) ? "Nová verze je připravena. Zavři všechny karty aplikace a otevři ji znovu." : "",
    active(s) && !lesson && next !== "domu" ? 'Máš rozpracovanou sadu. <a href="#lekce">Pokračovat</a>' : "",
  ];
  main.innerHTML =
    messages
      .filter(Boolean)
      .map((m) => `<p class="notice">${m}</p>`)
      .join("") + view.screen();
  document.title = main.querySelector("h1")?.textContent.slice(0, 55) + " · Řidičák volně";
  if (next === "nastaveni" && ctx.ready && !ctx.downloading)
    checkOffline().catch(() => status("Uložené obrázky nelze ověřit."));
  if (focus) {
    window.scrollTo(0, 0);
    main.querySelector("h1")?.focus({ preventScroll: true });
  }
  showTime();
}
function read() {
  try {
    return readState(archive);
  } catch {
    unavailable = true;
    return ctx.state;
  }
}
function persist(s) {
  ctx.state = s;
  if (!unavailable) {
    try {
      saveState(s);
    } catch {
      unavailable = true;
      toast("Uložení selhalo. Zálohuj si pokrok.");
    }
  }
}
function submit(s, time) {
  s.session = finishSession(s.session, archive, time);
  s.progress = complete(s.progress, s.session, archive);
  persist(s);
  if (dialog.open) dialog.close();
  go("vysledek");
}

// Always re-read within the lock. A stale button cannot act on a different attempt.
function change(edit, focus = false) {
  const before = ctx.state;
  return serialize(() => {
    const s = unavailable ? structuredClone(ctx.state) : read();
    const time = now(s.session);
    if (active(s) && s.session.deadline) {
      if (time >= s.session.deadline) return submit(s, time);
      s.session.checkedAt = time;
    }
    if (
      s.session?.id !== before.session?.id ||
      s.session?.status !== before.session?.status ||
      s.index !== before.index
    ) {
      ctx.state = s;
      render();
      toast("Sada se změnila v jiné kartě.");
      return;
    }
    if (edit(s, time) === false) return;
    persist(s);
    render(focus);
  });
}
function showTime() {
  const { session } = ctx.state;
  if (!active(ctx.state) || !session.deadline) return;
  const ms = remainingMs(session, now(session));
  const el = $("[data-clock]");
  if (el) {
    if (el.textContent !== clock(ms)) el.textContent = clock(ms);
    el.classList.toggle("red", ms <= 60000);
    const level = ms <= 10000 ? 10 : ms <= 60000 ? 60 : 0;
    if (level && warning !== level) $("[data-warning]").textContent = "Zbývá nejvýše " + level + " sekund.";
    warning = level;
  }
}
async function tick(force = false) {
  if (!active(ctx.state) || !ctx.state.session.deadline || updating) return;
  showTime();
  const { session } = ctx.state;
  const time = now(session);
  if (!force && time < session.deadline && time - (session.checkedAt ?? session.startedAt) < 5000) return;
  updating = true;
  try {
    await serialize(() => {
      const s = unavailable ? ctx.state : read();
      if (!active(s) || s.session.id !== session.id) {
        ctx.state = s;
        render();
        return;
      }
      const t = now(s.session);
      if (t >= s.session.deadline) return submit(s, t);
      s.session.checkedAt = t;
      persist(s);
    });
  } finally {
    updating = false;
  }
}

async function usable(list) {
  if (!ctx.offline) return list;
  const cached = await cachedImages();
  return list.filter((q) => !hasVideo(q) && mediaPaths(q).every((path) => cached.has(path)));
}
async function start(mode, count, list, minutes) {
  if (active(ctx.state)) {
    toast("Nejdřív dokonči rozpracovanou sadu.");
    return go("lekce");
  }
  if (unavailable && minutes) return toast("Zkouška vyžaduje funkční ukládání.");
  let options = list ?? view.pool(mode);
  if (!list && ["adaptive", "random"].includes(mode)) options = options.filter((q) => !hasVideo(q));
  options = await usable(options);
  if (!options.length)
    return toast(
      ctx.offline ? "Pro tento výběr nejsou uložená média." : "Pro tento výběr zatím nejsou žádné otázky.",
    );
  if (minutes) {
    const pools = examPools(options);
    if (Object.entries(QUOTAS).some(([topic, count]) => pools[topic].length < count)) {
      return toast(
        ctx.offline ? "Před zkouškou stáhni obrázky v nastavení." : "Pro test chybějí otázky v některém tématu.",
      );
    }
  }
  await change((s, time) => {
    if (active(s)) return false;
    if (minutes) s.session = createExam(ds, options, minutes, time);
    else {
      if (mode === "adaptive" || mode === "due") options = adaptive(options, s.progress, count, time);
      s.session = createSession(ds, {
        ids: options.map((q) => q.id),
        count,
        now: time,
        progress: s.progress,
        mode: mode === "mistakes" ? "mistakes" : "practice",
      });
    }
    s.index = 0;
    s.marked = [];
    warning = 0;
  });
  if (active(ctx.state)) go("lekce");
}

const toggle = (array, value) => (array.includes(value) ? array.filter((id) => id !== value) : [...array, value]);
function updateList() {
  view = views(ctx);
  $("#listing").innerHTML = view.listing();
}
async function act(button) {
  const { action, value } = button.dataset;
  if (action === "sign") return ctx.signs.act(value);
  if (action === "reload") return location.reload();
  if (action === "close") {
    pending = null;
    return dialog.close();
  }
  if (action === "zoom") {
    modal(
      "Zvětšený obrázek",
      `<div class="zoom-frame" tabindex="0" role="region" aria-label="Detail obrázku"><img src="${e(value)}" alt="${e(button.getAttribute("aria-label"))}"></div>${btn("Zvětšení 200 %", "scale", "", "button", 'aria-pressed="false"')}`,
    );
    return;
  }
  if (action === "scale") {
    button.setAttribute("aria-pressed", String($(".zoom-frame").classList.toggle("double")));
    return;
  }
  if (action === "theme")
    return change((s) => {
      s.theme = ctx.dark ? "light" : "dark";
    });
  if (action === "start") {
    const [mode, n] = value.split(":");
    return start(mode, Number(n) || 10);
  }
  if (action === "topic")
    return start(
      "adaptive",
      10,
      ds.questions.filter((q) => q.category === value),
    );
  if (action === "one") return start("practice", 1, [ds.byId.get(value)]);
  if (action === "collection") return go(value === "saved" ? "ulozene" : "chyby");
  if (action === "list") {
    const options = view
      .matches()
      .filter((q) => !expired.has(q.id) && archive.byId.has(q.id))
      .map((q) => archive.byId.get(q.id));
    return start(ctx.route === "chyby" ? "mistakes" : "practice", 10, options);
  }
  if (action === "toggle") {
    const boxes = [...main.querySelectorAll("[name=topic]")];
    const checked = boxes.some((b) => !b.checked);
    boxes.forEach((b) => (b.checked = checked));
    button.textContent = checked ? "Zrušit výběr" : "Vybrat vše";
    return;
  }
  if (action === "prev" || action === "next") {
    ctx.page += action === "next" ? 1 : -1;
    updateList();
    $("#listing").scrollIntoView();
    $("#listing button")?.focus({ preventScroll: true });
    return;
  }
  if (action === "history") {
    ctx.onlyExams = !ctx.onlyExams;
    render();
    $('[data-action="history"]').focus();
    return;
  }
  if (action === "save" || action === "mark") {
    await change((s) => {
      const key = action === "save" ? "saved" : "marked";
      s[key] = toggle(s[key], value);
      if (ctx.route === "ulozene") ctx.page = 0;
    });
    $(`[data-action="${action}"][data-value="${value}"]`)?.focus({ preventScroll: true });
    return;
  }
  const { state } = ctx;
  if (action === "repeat") {
    const list = reviewSession(state.session, archive)
      .filter((r) => r.status === "incorrect" && !expired.has(r.question.id))
      .map((r) => r.question);
    return start("practice", list.length, list);
  }
  if (action === "export") {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([backup(state)], { type: "application/json" }));
    a.download = "ridicak-volne-" + new Date().toISOString().slice(0, 10) + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    return;
  }
  if (action === "import" || action === "reset") {
    if (active(state) || unavailable) return toast("Přepsat lze jen uložená data bez rozpracované sady.");
    if (action === "import") return $("#file").click();
    pending = {
      before: backup(state),
      next: { ...emptyState(), theme: state.theme, daily: state.daily, weekly: state.weekly },
    };
    return modal(
      "Smazat pokrok?",
      "<p>Smažeš všechny odpovědi, historii i uložené otázky v tomto prohlížeči. Tuto akci nelze vrátit.</p>",
      "replace",
      "Smazat pokrok",
    );
  }
  if (action === "replace") {
    if (!pending) return;
    const { before, next } = pending;
    pending = null;
    return change((s) => {
      dialog.close();
      if (active(s) || backup(s) !== before) {
        toast("Pokrok se mezitím změnil. Zkus to znovu.");
        return false;
      }
      Object.assign(s, next);
      toast("Pokrok byl aktualizován.");
    });
  }
  if (action === "download") return download();
  if (action === "install") {
    await ctx.install.prompt();
    ctx.install = null;
    render();
    return;
  }
  if (!active(state)) return;
  if (action === "finish") {
    const missing = state.session.questionIds.length - Object.keys(state.session.answers).length;
    if (missing || state.session.deadline)
      return modal(
        "Odevzdat odpovědi?",
        `<p>Bez odpovědi <b>${missing}</b> · K návratu <b>${state.marked.length}</b></p><p>Po odevzdání už odpovědi nezměníš.</p>`,
        "submit",
        "Odevzdat",
      );
  }
  if (action === "finish" || action === "submit")
    return change((s, t) => {
      submit(s, t);
      return false;
    });
  if (action === "answer") {
    await change((s, t) => {
      const qid = s.session.questionIds[s.index];
      if (!s.session.deadline && s.session.answers[qid]) return false;
      s.session = chooseAnswer(s.session, archive, qid, value, t);
    });
    $(`[data-action="answer"][data-value="${value}"]`)?.focus({ preventScroll: true });
    const feedback = $(".feedback");
    if (feedback && feedback.getBoundingClientRect().bottom > innerHeight) {
      feedback.scrollIntoView({ block: "nearest" });
    }
    return;
  }
  if (["jump", "forward", "previous"].includes(action))
    return change((s) => {
      const index = action === "jump" ? Number(value) : s.index + (action === "forward" ? 1 : -1);
      s.index = Math.max(0, Math.min(index, s.session.questionIds.length - 1));
    }, true);
}
function failed(error) {
  console.error(error);
  toast("Akci nelze dokončit. Zkontroluj výběr a dostupnost otázek.");
}
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (button && !button.disabled) act(button).catch(failed);
});
document.addEventListener("keydown", (event) => {
  if (ctx.route === "znacky" && !dialog.open) return ctx.signs?.key(event);
  if (ctx.route !== "lekce" || dialog.open || event.altKey || event.metaKey || event.ctrlKey || event.repeat)
    return;
  const key = event.key.toLowerCase();
  const index = "abc123".indexOf(key);
  const el =
    index >= 0
      ? document.querySelectorAll('[data-action="answer"]')[index % 3]
      : $(
          { f: "[data-action=mark]", arrowleft: "[data-action=previous]", arrowright: "[data-action=forward]" }[
            key
          ] ?? "noscript",
        );
  if (el && el.tagName === "BUTTON") {
    event.preventDefault();
    el.click();
  }
});
main.addEventListener("input", (event) => {
  const { id, value } = event.target;
  if (id.startsWith("sg-")) return ctx.signs.filter(id.slice(3), value);
  if (Object.hasOwn(ctx.filters, id)) {
    ctx.filters[id] = value;
    ctx.page = 0;
    updateList();
  }
});
main.addEventListener("change", async (event) => {
  const { id, checked, value, files } = event.target;
  if (id === "theme")
    await change((s) => {
      s.theme = value;
    });
  if (id === "show-explanations" || id === "sign-explanations")
    await change((s) => {
      s.showExplanations = checked;
    });
  if (id === "file" && files.length) {
    const file = files[0];
    event.target.value = "";
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error();
      const next = importBackup(await file.text(), ds);
      pending = { before: backup(ctx.state), next };
      modal(
        "Nahradit místní pokrok?",
        `<p>V záloze je ${next.progress.history.length} pokusů. Import přepíše pokrok, uložené otázky i nastavení.</p>`,
        "replace",
        "Nahradit",
      );
    } catch {
      toast("Neplatná záloha. Pokrok zůstal beze změny.");
    }
  }
});
main.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(event.target);
  if (event.target.id === "goals") {
    change((s) => {
      s.daily = Number(data.get("daily"));
      s.weekly = Number(data.get("weekly"));
      toast("Cíle uloženy.");
    });
  }
  if (event.target.id === "custom") {
    const mode = data.get("scope");
    const list = view
      .pool(mode)
      .filter(
        (q) =>
          data.getAll("topic").includes(q.category) && (!["adaptive", "random"].includes(mode) || !hasVideo(q)),
      );
    start(mode, Number(data.get("count")), list).catch(failed);
  }
  if (event.target.id === "exam") {
    const list = practiceExamItems(ds.questions, data.has("clips"));
    start("exam", null, list, Number(data.get("minutes"))).catch(failed);
  }
});
document.addEventListener(
  "error",
  (event) => {
    if (event.target.tagName === "IMG") {
      const message = document.createElement("span");
      message.className = "notice";
      message.textContent = "Obrázek není dostupný. Zkontroluj připojení.";
      event.target.replaceWith(message);
    }
  },
  true,
);

let allImages = [];
async function cachedImages() {
  if (!("caches" in window)) return new Set();
  const names = (await caches.keys()).filter((key) => key.startsWith("ridicak-volne-preview-"));
  const cached = new Set();
  for (const name of names) {
    const paths = await (await caches.open(name)).keys();
    for (const request of paths) cached.add(request.url);
  }
  return new Set(allImages.filter((path) => cached.has(new URL(path, location.href).href)));
}
function status(text) {
  ctx.cacheStatus = text;
  if ($("#cache-status")) $("#cache-status").textContent = text;
}
async function checkOffline() {
  const images = await cachedImages();
  status(
    `Aplikace je připravena offline včetně dopravních značek. Uloženo ${images.size} z ${allImages.length} obrázků otázek.`,
  );
}
async function download() {
  if (!navigator.serviceWorker?.controller)
    return toast("Offline režim zatím není připravený. Počkej na instalaci nebo obnov stránku.");
  ctx.downloading = true;
  render();
  try {
    const cached = await cachedImages();
    const missing = allImages.filter((path) => !cached.has(path));
    for (let n = 0; n < missing.length; n += 3) {
      status(`Stahuji obrázky · ${n} / ${missing.length}`);
      await Promise.all(
        missing.slice(n, n + 3).map(async (path) => {
          const response = await fetch(path);
          if (!response.ok || !response.headers.get("content-type")?.startsWith("image/")) throw new Error();
          await response.arrayBuffer();
        }),
      );
    }
    await checkOffline();
    if ((await cachedImages()).size !== allImages.length) throw new Error("Incomplete cache");
  } catch {
    status("Stahování se přerušilo. Už uložené obrázky zůstávají dostupné.");
  } finally {
    ctx.downloading = false;
    if (ctx.route === "nastaveni") {
      const button = $('[data-action="download"]');
      if (button) button.disabled = ctx.offline;
    }
  }
}
async function offlineSetup() {
  try {
    const registration = await navigator.serviceWorker.register("./sw.js");
    const waiting = () => {
      // A first installation can briefly be waiting without an older worker.
      if (registration.active && registration.waiting && !ctx.waiting) {
        ctx.waiting = true;
        toast("Aktualizace je připravena. Dokonči sadu a zavři všechny karty aplikace.");
      }
    };
    registration.addEventListener("updatefound", () =>
      registration.installing?.addEventListener("statechange", waiting),
    );
    waiting();
    if (registration.installing)
      registration.installing.addEventListener("statechange", () => {
        if (!registration.active && !registration.installing)
          status("Offline instalace selhala. Obnov stránku s připojením.");
      });
    await navigator.serviceWorker.ready;
    ctx.ready = true;
    await checkOffline();
  } catch {
    status("Offline režim není v tomto prohlížeči dostupný.");
  }
}
addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  ctx.install = event;
  if (ctx.route === "nastaveni") render();
});
addEventListener("hashchange", () => {
  if (location.hash !== "#obsah") render(true);
  ctx.signs?.onRoute()?.catch(failed);
});
addEventListener("storage", (event) => {
  if (!ds || event.key !== STORAGE_KEY || unavailable) return;
  const next = read();
  const old = ctx.state;
  ctx.state = next;
  // Avoid moving keyboard focus for timer checkpoints from another tab.
  if (
    active(next) &&
    active(old) &&
    old.session.id === next.session.id &&
    next.index === old.index &&
    JSON.stringify([next.session.answers, next.marked, next.saved]) ===
      JSON.stringify([old.session.answers, old.marked, old.saved])
  )
    return;
  if (dialog.open) dialog.close();
  render();
});
document.addEventListener("visibilitychange", () => tick(true));
addEventListener("pageshow", (event) => {
  if (ds && event.persisted) {
    ctx.state = read();
    render();
    tick(true);
  }
});
for (const type of ["online", "offline"])
  addEventListener(type, () => {
    ctx.offline = !navigator.onLine;
    render();
  });
scheme.addEventListener("change", () => render());
async function init() {
  const load = async (path) => {
    const response = await fetch(new URL("../data/" + path + ".json", import.meta.url));
    if (!response.ok) throw new Error("Dataset unavailable");
    return response.json();
  };
  try {
    const [practice, questions, signs] = await Promise.all([
      load("practice"),
      load("catalogue"),
      load("signs").catch(() => null),
    ]);
    const catalogue = prepareCatalogue(practice, questions);
    archive = ctx.archive = studyDataset(catalogue);
    ds = ctx.ds = available(archive);
    if (signs) ctx.signs = createSigns(signs, ctx, { change, go, render, start, toast });
    const rules = explanations.compileRules?.(explanations.approvedRules, ds.byId) ?? {};
    const approvedExplanations = (ctx.approvals = { ...rules, ...explanations.approvedExplanations });
    ctx.hasExplanations = ds.questions.some((q) =>
      q.choices.some((c) => reviewedExplanation(q, c.id, approvedExplanations)),
    );
    allImages = [...new Set(ds.questions.flatMap(mediaPaths))];
  } catch {
    main.innerHTML =
      '<section class="panel empty"><h1>Otázky se nepodařilo načíst</h1><p>Zkontroluj připojení. Tvůj pokrok zůstal uložený.</p>' +
      btn("Načíst znovu", "reload") +
      "</section>";
    return;
  }
  ctx.state = read();
  await tick(true);
  render();
  await ctx.signs?.onRoute();
  setInterval(tick, 500);
  if (ctx.signs) setInterval(ctx.signs.tick, 200);
  offlineSetup();
}
init();
