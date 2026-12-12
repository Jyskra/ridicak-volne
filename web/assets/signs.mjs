import { icon as i } from "./icons.mjs";
import { escape as e, btn } from "./views.mjs";
import { groups, levels, titles, indexCards, question } from "./sign-quiz.mjs";
import {
  lessons,
  summary,
  review,
  recommend,
  search,
  see,
  record,
  status,
  states,
  shuffle,
} from "./sign-study.mjs";
import { scenes } from "./sign-scenes.mjs";

const tones = ["teal", "blue", "purple", "orange", "sky"];
const categoryTones = {
  A: "orange",
  B: "red",
  P: "green",
  C: "blue",
  E: "purple",
  IP: "blue",
  IS: "green",
  V: "sky",
  IZ: "teal",
  IJ: "purple",
};
const b = (label, value, cls = "button", attrs = "") => btn(label, "sign", value, cls, attrs);
const link = (text, path = "", cls = "text") =>
  `<a class="${cls}" href="#znacky${path ? "/" + path : ""}">${text}</a>`;
const heading = (text) => `<h1 tabindex="-1">${text}</h1>`;
const pct = (n, total) => Math.floor((n * 100) / (total || 1)) + " %";
const bar = (n, total) => `<progress value="${n}" max="${total || 1}" aria-hidden="true"></progress>`;
const primary = (s) => (s.id === "E13" ? 1 : 0);
const art = (s, alt = "", n = primary(s)) =>
  `<img alt="${e(alt)}" src="${new URL("../data/" + s.art[n].path, import.meta.url).href}">`;
const known = (s, book) => status(book.cards[s.id]) === "known";
const tag = (s, book) =>
  `<span class="sg-tag sg-${status(book.cards[s.id])}">${states[status(book.cards[s.id])]}</span>`;
const date = (ts) =>
  new Date(ts).toLocaleString("cs-CZ", {
    day: "numeric",
    month: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
const goIcon = i("arrow-right", 18);
const external = (href, label) =>
  `<a href="${e(href)}" target="_blank" rel="noopener noreferrer">${label} ${i("external-link", 15)}</a>`;
const pageSize = 16;
const modes = [
  ["name", "focus", "blue", "K obrázku vyber název."],
  ["picture", "images", "purple", "K popisu najdi obrázek."],
  ["pair", "repeat-2", "orange", "Rozliš dvě podobné značky."],
  ["scene", "steering-wheel", "teal", "Rozhodni se jako za volantem."],
  ["review", "brain-circuit", "purple", "Vrať se k chybám a termínům."],
  ["sprint", "timer", "red", "Kolik jich poznáš za 60 sekund?"],
  ["mixed", "shuffle", "sky", "Náhodná sada z celého katalogu."],
  ["test", "graduation-cap", "green", "Ověř všechny nebo jen probrané."],
];
const section = (title, body) => `<section class="panel sg-section"><h2>${title}</h2>${body}</section>`;

export function createSigns(data, ctx, { change, go, render, start, toast }) {
  const index = indexCards(data.cards);
  const { cards, byId, categories } = index;
  const book = () => ctx.state.signs;
  const course = levels.map((_, n) => lessons(cards.filter((c) => c.level === n + 1)));
  const path = () => location.hash.slice(1).split("/");
  const plan = () => recommend(cards, book(), Date.now());
  let filters = {},
    page = 0,
    round = null;
  const filtered = () => search(cards, book(), filters, Date.now());
  const count = (pool) => pool.filter((c) => known(c, book())).length;
  const activeQuestions = new Map(ctx.ds.questions.map((q) => [q.id, q]));
  const official = (s) =>
    Object.entries(s.related)
      .map(([id, revision]) =>
        activeQuestions.get(id)?.revision === revision ? activeQuestions.get(id) : null,
      )
      .filter(Boolean);
  const relatedButton = (s) =>
    official(s).length ? b("Otázky MD · " + official(s).length, "official:" + s.id) : "";
  function shortcut() {
    const stats = summary(cards, book());
    return link(
      `<span class="sg-mini">${art(byId.get("P6"))}${art(byId.get("IP6"))}</span><span class="grow"><b>Dopravní značky</b><small>${stats.known} z ${cards.length} zvládnuto · ${stats.review} k opakování</small></span>${goIcon}`,
      "",
      "panel sg-shortcut row",
    );
  }
  function progress(stats, a) {
    const lines = [
      ["book-open", "Viděno", stats.total - stats.fresh],
      ["repeat-2", "K opakování", stats.review],
      ["target", "Přesnost", stats.accuracy === null ? "—" : stats.accuracy + " %"],
      ["timer", "Rekord za minutu", book().best],
    ];
    return section(
      "Moje značky",
      `<div class="row sg-total"><div class="ring teal"><svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="44"/><circle cx="50" cy="50" r="44" pathLength="100" stroke-dasharray="${(100 * stats.known) / cards.length} 100"/></svg><strong>${pct(stats.known, cards.length)}</strong></div><div><strong>${stats.known} / ${cards.length}</strong><small>zvládnutých značek</small></div></div>
    ${lines.map(([icon, label, n]) => `<div class="row sg-number">${i(icon, 18)}<span class="grow">${label}</span><b>${n}</b></div>`).join("")}
    <div class="sg-daily"><div class="line"><b>Denní cíl</b><span>${a.todayCount} / ${ctx.state.daily}</span></div>${bar(Math.min(a.todayCount, ctx.state.daily), ctx.state.daily)}<small>Odpovědi v otázkách i značkách</small></div>`,
    );
  }
  function insights(stats) {
    const weak = cards
      .filter((s) => book().cards[s.id]?.wrong && !known(s, book()))
      .sort((a, b) => book().cards[b.id].wrong - book().cards[a.id].wrong);
    return (
      section(
        "Co se plete",
        stats.confusions.length
          ? stats.confusions
              .slice(0, 3)
              .map(([id, other, n]) =>
                b(
                  `<span class="sg-double">${art(byId.get(id))}${art(byId.get(other))}</span><span class="grow">${id} a ${other}<small>${n}× zaměněno</small></span>${i("chevron-right", 17)}`,
                  "compare:" + id + ":" + other,
                  "sg-row",
                ),
              )
              .join("")
          : "<p>Po první záměně tu uvidíš obě značky vedle sebe.</p>",
      ) +
      (weak.length
        ? section(
            "Na co se zaměřit",
            weak
              .slice(0, 3)
              .map((s) => mini(s))
              .join("") + b("Procvičit slabiny", "weak", "button primary"),
          )
        : "")
    );
  }
  function categoryTable() {
    return section(
      "Pokrok podle kategorií",
      Object.entries(groups)
        .map(([key, title]) => {
          const pool = categories[key],
            n = count(pool);
          return b(
            `<span class="sg-catpic">${art(pool[0])}</span><span class="grow"><span class="line"><b>${title}</b><small>${n} / ${pool.length}</small></span>${bar(n, pool.length)}</span>${i("chevron-right", 16)}`,
            "category:" + key,
            "sg-row " + categoryTones[key],
          );
        })
        .join(""),
    );
  }
  function modeTiles(list = modes) {
    return `<div class="sg-modes">${list.map(([mode, icon, tone, hint]) => b(`<span class="badge ${tone}">${i(icon, 23)}</span><span class="grow"><b>${titles[mode]}</b><small>${hint}</small></span>${i("chevron-right", 17)}`, "run:" + mode, "sg-row panel")).join("")}</div>`;
  }
  function home(a) {
    const stats = summary(cards, book()),
      next = plan();
    const upcoming = next.pool[0];
    const level = upcoming.level;
    const current = course[level - 1].findIndex((list) => list.includes(upcoming));
    const reviewDue = stats.review > 0;
    return `<div class="pagehead">${heading("Dopravní značky")}<div class="row sg-actions">${link("Procvičování", "trenink", "text")}${link(i("library") + " Katalog značek", "katalog", "button")}</div></div>
   <div class="dashboard sg-board"><div class="left">
    <section class="drive sg-hero"><div><div class="eyebrow">${i("route", 18)} Úroveň ${level} · Lekce ${current + 1}</div>
    <h2>${reviewDue ? "Čas na opakování" : next.mode === "learn" ? levels[level - 1] : "Udrž si znalosti"}</h2>
    <p>${next.pool.length} ${next.pool.length === 1 ? "značka" : next.pool.length < 5 ? "značky" : "značek"} · ${next.mode === "learn" ? "výuka a kvíz" : "chytrý výběr"}</p>
    ${b("Pokračovat v učení " + goIcon, "continue", "button primary")}</div><span class="sg-post" aria-hidden="true">${art(byId.get("P6"))}</span></section>
    <section class="sg-path"><div class="line"><h2>Výuková cesta</h2>${b("Ověřit znalosti", "level:" + level, "text")}</div>
    <div class="panel sg-levels">${course
      .map((sets, j) => {
        const pool = sets.flat(),
          n = count(pool);
        return b(
          `<span class="sg-level">${j + 1}</span><span class="grow"><b>${levels[j]}</b><small>${sets.length} ${sets.length < 5 ? "lekce" : "lekcí"} · ${n} / ${pool.length} zvládnuto</small>${bar(n, pool.length)}</span><span class="sg-double">${art(pool[0])}${art(pool[1])}</span>${i("chevron-right", 18)}`,
          "level:" + (j + 1),
          "sg-row " + tones[j],
        );
      })
      .join("")}</div></section>
    <section class="sg-practice"><div class="line"><h2>Procvičování</h2>${link("Všechny režimy " + i("chevron-right", 16), "trenink")}</div>${modeTiles(modes.slice(0, 6))}</section>
    ${categoryTable()}</div>
    <aside>${progress(stats, a)}${insights(stats)}${options()}</aside></div>`;
  }
  function options() {
    return `<details class="panel sg-help"><summary>Jak se značky učit</summary><p>Kartičky tě seznámí se značkou. Ověření tě pustí rovnou ke kvízu. Pro zvládnutí odpověz správně alespoň ve dvou typech úloh a ve třech kolech s odstupem. Po chybě se značka vrátí za deset minut.</p><p>Četnost odhadujeme pro město, silnice mimo obec a dálnici. Využíváme i ${external("https://opendata.plzen.eu/public/opendata/detail/6", "pasport Plzně")}. Nejde o celostátní statistiku.</p></details>
  <label class="check sg-setting"><input type="checkbox" id="sign-explanations" ${ctx.state.showExplanations ? "checked" : ""}>Vysvětlovat odpovědi</label>`;
  }
  function sub(title, extra = "", back = "") {
    return `<div class="sg-back">${link(i("arrow-left", 17) + " Dopravní značky", back)}</div><div class="pagehead">${heading(title)}${extra}</div>`;
  }
  function levelScreen(n) {
    const sets = course[n - 1];
    return (
      sub(levels[n - 1], b("Ověřit celou úroveň", "check:" + n)) +
      `<div class="sg-sets">${sets
        .map((list, j) => {
          const done = list.filter((s) => book().cards[s.id]?.correct).length;
          return `<section class="panel stack ${tones[n - 1]}"><div class="line"><h2>Lekce ${j + 1}</h2><small>${done} / ${list.length} správně</small></div><div class="sg-strip">${list.map((s) => link(art(s, s.name), "detail/" + s.id)).join("")}</div>${bar(done, list.length)}
     <div class="actions">${b(done === list.length ? "Opakovat" : "Učit se", "learn:" + n + ":" + j, "button primary")}${b("Ověřit bez výuky", "check:" + n + ":" + j)}</div></section>`;
        })
        .join("")}</div>`
    );
  }
  function select(id, title, choices) {
    return `<label>${title}<select id="sg-${id}">${Object.entries(choices)
      .map(([k, v]) => `<option value="${k}" ${filters[id] === k ? "selected" : ""}>${v}</option>`)
      .join("")}</select></label>`;
  }
  function catalogue() {
    return (
      sub(
        "Katalog značek",
        b(i("bookmark", 18) + " Oblíbené", "saved", "button", `aria-pressed="${filters.state === "saved"}"`),
      ) +
      `<div class="sg-filters"><label>Hledat<input type="search" id="sg-query" placeholder="STOP, přechod, P 6…" value="${e(filters.query ?? "")}"></label>
  ${select("category", "Kategorie", { "": "Všechny", ...groups })}
  ${select("level", "Priorita", { "": "Všechny úrovně", ...Object.fromEntries(levels.map((v, j) => ["L" + (j + 1), j + 1 + " · " + v])) })}
  ${select("state", "Znalost", { "": "Všechny", ...states, saved: "Oblíbené" })}
  ${select("sort", "Řazení", { score: "Doporučené", id: "Podle kódu", name: "Podle názvu" })}</div><div id="sg-list">${listing()}</div>`
    );
  }
  function listing() {
    const list = filtered();
    const pages = Math.ceil(list.length / pageSize);
    page = Math.max(0, Math.min(page, pages - 1));
    return `<div class="line sg-count"><span role="status">${list.length} z ${cards.length} značek</span><div class="row">${b("Zrušit filtry", "clear", "text")}${list.length ? b("Procvičit výběr", "filtered", "button primary") : ""}</div></div>
    <div class="sg-grid">${list
      .slice(page * pageSize, page * pageSize + pageSize)
      .map((s) =>
        link(
          `<div class="line"><b>${s.code}</b>${book().saved.includes(s.id) ? i("bookmark", 18) : ""}</div><div class="sg-thumb">${art(s)}</div><span class="grow">${e(s.name)}</span>${tag(s, book())}`,
          "detail/" + s.id,
          "panel sg-card " + categoryTones[s.category],
        ),
      )
      .join("")}</div>
    ${pages > 1 ? `<div class="pagination sg-pages">${b(i("chevron-left") + " Zpět", "page:-1", "button", page ? "" : "disabled")}${page + 1} / ${pages}${b("Další " + i("chevron-right"), "page:1", "button", page + 1 < pages ? "" : "disabled")}</div>` : ""}
    ${list.length ? "" : "<p>Výběru neodpovídá žádná značka. Zkus změnit kategorii nebo hledaný výraz.</p>"}`;
  }
  function mini(s) {
    return link(
      `<span class="sg-catpic">${art(s)}</span><span class="grow"><b>${e(s.name)}</b><small>${s.code}</small></span>${i("chevron-right", 17)}`,
      "detail/" + s.id,
      "sg-row",
    );
  }
  function evidence(s) {
    const p = s.priority;
    const place = ["ve městě", "mimo obec", "na dálnici"][p.roads.indexOf(Math.max(...p.roads))];
    const reason = p.foundation
      ? "Patří k základům pro první jízdy."
      : p.risk === 5
        ? "Chybná reakce může vést k vážné nehodě, proto má značka přednost i při menším výskytu."
        : p.roads.every((n) => n === p.roads[0])
          ? "Odhad výskytu je stejný pro všechny typy silnic."
          : `Nejvyšší odhad výskytu má ${place}.`;
    return `${s.example ? `<details><summary>Jak se změní pravidlo s jiným číslem?</summary><p>${e(s.example)}</p></details>` : ""}<details><summary>Význam a výjimky podle vyhlášky</summary><p>${e(s.legal)}</p>
  ${s.art.length > 1 ? `<div class="sg-variants">${s.art.map((_, j) => (j === primary(s) ? "" : art(s, "Další vyobrazení z přílohy " + (j + 1), j))).join("")}</div>` : ""}
  <p>${external(s.source, "Vyhláška 294/2015 Sb.")} · ${external("https://e-sbirka.gov.cz/sb/2000/361", "Pravidla provozu")}</p><small>${e(data.rights)} · ${external(s.art[primary(s)].url, "Předloha")} · Ověřeno ${new Date(data.checked).toLocaleDateString("cs-CZ")}</small></details>
  <details><summary>Proč je v úrovni ${s.level}</summary><p>${reason} Pedagogický odhad četnosti má váhu 45 %, bezpečnost 35 % a význam pro skupinu B 20 %. Přednost mají základy a kritické situace.</p>
  <p>Odhad na škále 1 až 5 · město ${p.roads[0].toLocaleString("cs-CZ")}, mimo obec ${p.roads[1]}, dálnice ${p.roads[2]}. Bezpečnost ${p.risk}, zkouška ${p.exam.toLocaleString("cs-CZ")}. Jistota odhadu je ${p.confidence}.</p>
  <small>${p.cityBand ? "Zahrnuje místní podklad z Plzně. " : ""}Jde o výukové pořadí, nikoli naměřenou četnost v ČR.</small></details>`;
  }
  function learnCard(s) {
    return `<div class="sg-study"><div class="sg-art">${art(s, s.name)}</div><div class="sg-copy"><small>${s.code} · ${groups[s.category]}</small><h2>${e(s.name)}</h2><p>${e(s.cue)}</p><p class="sg-tip"><b>Za volantem</b> ${e(s.tip)}</p></div></div>`;
  }
  function detail(s) {
    const saved = book().saved.includes(s.id),
      c = book().cards[s.id];
    return (
      sub("Detail značky", link(i("library") + " Katalog", "katalog", "button")) +
      `<div class="dashboard"><div class="panel sg-detail">${learnCard(s)}
    <div class="actions">${b("Procvičit", "one:" + s.id, "button primary")}${b(i("bookmark", 17) + (saved ? " Uloženo" : " Uložit"), "save:" + s.id, "button", `aria-pressed="${saved}"`)}${relatedButton(s)}</div>
    ${official(s).length ? "<small>Otázky z věstníku MD napříč skupinami. Zařazení do skupiny B nemusí být doložené.</small>" : ""}
    ${evidence(s)}</div><aside>${section("Moje znalost", tag(s, book()) + `<p>Správně ${c?.correct ?? 0} · Chyby ${c?.wrong ?? 0}</p><small>Zobrazení ${c?.views ?? 0} · Série ${c?.run ?? 0}</small><small>${c?.due ? "Opakování " + date(c.due) : "Bez naplánovaného opakování"}</small>`)}
    ${section("Podobné značky", s.similar.map((id) => mini(byId.get(id))).join(""))}${b("Procvičit kategorii", "group:" + s.category)}</aside></div>`
    );
  }
  function feedback(q, choice) {
    const s = q.target,
      answer = q.options.find((x) => x.ok),
      another = choice.sign;
    const other =
      choice.ok && q.type === "pair" ? q.options.find((x) => !x.ok).sign : !choice.ok ? another : null;
    const why = choice.why || (other ? `${other.code} · ${other.name}. ${other.cue} ${other.tip}` : "");
    return `<div class="sg-feedback ${choice.ok ? "green" : "red"}" tabindex="-1" role="status">
    <b>${choice.ok ? "Správně" : "Správná odpověď"} · ${e(answer.text || s.name)}</b>
    ${
      ctx.state.showExplanations
        ? `${why ? `<div class="row">${other ? `<span class="sg-catpic">${art(other, other.name)}</span>` : ""}<p><b>${choice.ok ? "Pro srovnání" : "Proč tahle odpověď neplatí"}</b> ${e(why)}</p></div>` : ""}
    <div class="row"><span class="sg-catpic">${art(s, s.name)}</span><p><b>Podle čeho to příště poznáš</b> ${e(s.cue)} ${e(s.tip)}</p></div>`
        : ""
    }</div>`;
  }
  function result() {
    const { answers, mode } = round;
    const mistakes = answers.filter((r) => !r.choice.ok);
    const correct = answers.length - mistakes.length;
    const links = [...new Set(answers.flatMap((a) => official(a.q.target)))];
    return `<div class="sg-lesson">${sub("Výsledek tréninku")}<div class="panel sg-detail"><small>${titles[mode]} · Výukové úlohy</small>
   <div class="sg-result"><strong>${correct} / ${answers.length}</strong><b>${answers.length ? pct(correct, answers.length) : "—"} správně</b></div>
   ${bar(correct, answers.length)}
   ${mode === "sprint" ? `<p>Osobní rekord za 60 sekund · ${book().best}</p>` : ""}
   <p>${mistakes.length ? "Nejdřív si zopakuj chyby. Podrobnosti najdeš u každé značky." : "Pro dlouhodobé zvládnutí se ke značkám vrať i v dalších dnech."}</p>
   <div class="actions">${mistakes.length ? b("Procvičit chyby", "retry", "button primary") : b("Pokračovat v učení", "continue", "button primary")}${b("Zkusit znovu", "again")}${links.length ? b("Související otázky MD · " + links.length, "links") : ""}</div></div>
   ${mistakes.length ? section("Chyby v této sadě", mistakes.map(({ q, choice }) => `<details><summary>${art(q.target)} ${q.target.code} · ${e(q.target.name)}</summary><p>${e(q.prompt)}</p><p>Tvoje volba · ${e(choice.text || choice.sign.name)}</p>${feedback(q, choice)}${relatedButton(q.target)}</details>`).join("")) : ""}</div>`;
  }
  function training() {
    if (round.done) return result();
    const { pool, pos, mode, q, choice } = round;
    const s = pool[pos],
      last = pos === pool.length - 1,
      sprint = mode === "sprint";
    const top = `<div class="line"><small>Výuková sada · mimo otázky MD</small>${link("Ukončit " + i("x", 16))}</div>
    <div class="line">${heading(titles[mode])}<b>${sprint ? `<span id="sg-timer">${remaining()} s</span> · ${round.correct} správně` : pos + 1 + " / " + pool.length}</b></div>
    ${bar(sprint ? 60 - remaining() : pos + 1, sprint ? 60 : pool.length)}`;
    if (mode === "learn")
      return `<div class="sg-lesson">${top}<div class="panel sg-detail">${learnCard(s)}
   <div class="line sg-controls">${b(i("chevron-left") + " Zpět", "previous", "button", pos ? "" : "disabled")}${b((last ? "Ověřit znalosti" : "Další značka") + goIcon, "forward", "button primary")}</div>
   ${evidence(s)}</div>${!last ? b("Přejít rovnou na kvíz", "quiz", "text") : ""}</div>`;
    const visual = !q.options[0].text;
    const scene = q.type === "scene";
    const alt = scene ? s.name : s.cue;
    return `<div class="sg-lesson">${top}<section class="panel sg-question">
    <h2>${e(q.prompt)}</h2>
    ${visual ? "" : `<div class="sg-quiz-art ${q.extra ? "sg-combo" : ""}">${q.extra && (s.category === "E" || s.id === "C1") ? art(q.extra, q.extra.name) + art(s, alt) : art(s, alt) + (q.extra ? art(q.extra, q.extra.name) : "")}</div>`}
    <div class="sg-choices ${visual ? "sg-pictures" : ""}">${q.options
      .map((o, j) => {
        const state = choice ? (o.ok ? "right" : choice === o ? "wrong" : "") : "";
        return b(
          `<span>${state ? i(o.ok ? "check" : "x", 19) : j + 1}</span>${o.text ? e(o.text) : art(o.sign, "Možnost " + (j + 1) + ". " + o.sign.cue)}${state ? `<span class="sr">${o.ok ? "Správná odpověď" : "Chybná odpověď"}</span>` : ""}`,
          "answer:" + pos + ":" + j,
          "sg-choice " + state,
          choice ? 'aria-disabled="true"' : "",
        );
      })
      .join("")}</div>
    ${choice ? feedback(q, choice) + `<div class="sg-next">${b((last ? "Výsledek" : "Další otázka") + goIcon, "forward", "button primary")}</div>` : ""}
    </section><small class="keys">1–3 · výběr odpovědi ${sprint ? "" : " &nbsp; → · dál"}</small></div>`;
  }
  function screen(a) {
    const [, part, id] = path();
    if (part === "lekce" && round) return training();
    if (part === "katalog") return catalogue();
    if (part === "detail" && byId.has(id)) return detail(byId.get(id));
    if (part === "uroven" && course[Number(id) - 1]) return levelScreen(Number(id));
    if (part === "trenink")
      return (
        sub("Procvičování značek", link("Katalog značek", "katalog", "button")) +
        `<div class="stack">${modeTiles()}${categoryTable()}${options()}</div>`
      );
    if (part === "test") {
      const seen = cards.filter((s) => book().cards[s.id]?.views);
      return (
        sub(titles.test) +
        section(
          "Jak velkou sadu chceš?",
          `<p>Každou značku ověříš jednou. Bez časového limitu. Výsledek se nepočítá do zkoušek MD.</p><div class="actions">${b("Probrané · " + seen.length, "exam:seen", "button primary", seen.length ? "" : "disabled")}${b("Celý katalog · " + cards.length, "exam:all")}${b("Krátký test · 25", "exam:short")}</div>`,
        )
      );
    }
    return home(a);
  }
  function prepare(r, storage) {
    r.choice = null;
    if (r.pos >= r.pool.length) {
      r.done = true;
      return;
    }
    const s = r.pool[r.pos];
    if (r.mode === "learn") see(storage, s.id);
    else r.q = question(index, s, r.mode, storage.cards[s.id]);
  }
  async function begin(mode, pool) {
    if (!pool.length) return toast("Pro tento výběr nejsou dostupné značky.");
    await change((state, time) => {
      round = {
        mode,
        pool,
        pos: 0,
        correct: 0,
        answers: [],
        deadline: mode === "sprint" ? time + 60000 : null,
      };
      prepare(round, state.signs);
    });
    go("znacky/lekce");
  }
  function remaining() {
    return Math.max(0, Math.ceil((round.deadline - Date.now()) / 1000));
  }
  function tick() {
    if (!round?.deadline || round.done || remaining() || round.closing) {
      const timer = document.getElementById("sg-timer");
      if (timer && round?.deadline) {
        timer.textContent = remaining() + " s";
        document.querySelector(".sg-lesson>progress").value = 60 - remaining();
      }
      return;
    }
    const r = round;
    r.closing = true;
    change((state) => {
      if (r !== round) return false;
      r.done = true;
      state.signs.best = Math.max(state.signs.best, r.correct);
    });
  }
  async function answer(pos, j) {
    const r = round;
    if (!r || r.done || r.pos !== pos || r.choice || !r.q) return;
    await change((state, time) => {
      if (r.pos !== pos || r.done || r.choice || r !== round || (r.deadline && time >= r.deadline))
        return false;
      const q = r.q,
        choice = q.options[j];
      record(state.signs, q.target.id, q.type, choice.ok, choice.sign?.id, time);
      r.answers.push({ q, choice });
      if (choice.ok) r.correct++;
      if (["test", "sprint"].includes(r.mode)) {
        r.pos++;
        prepare(r, state.signs);
        if (r.deadline) state.signs.best = Math.max(state.signs.best, r.correct);
      } else r.choice = choice;
    });
    if (r.choice) {
      document.querySelector(".sg-feedback")?.focus({ preventScroll: true });
      document.querySelector(".sg-next")?.scrollIntoView({ block: "nearest" });
    } else {
      document.querySelector("h1")?.focus({ preventScroll: true });
      if (!r.deadline || r.done) window.scrollTo(0, 0);
    }
  }
  function run(mode) {
    if (mode === "test") return go("znacky/test");
    if (mode === "review") return begin(mode, review(cards, book(), Date.now()));
    if (mode === "scene")
      return begin(mode, shuffle(Object.keys(scenes).map((id) => byId.get(id))).slice(0, 10));
    if (mode === "pair") {
      const pool = cards.filter((s) => s.similar.some((key) => byId.get(key).similar.includes(s.id)));
      return begin(mode, shuffle(pool).slice(0, 10));
    }
    return begin(mode, shuffle(cards).slice(0, mode === "sprint" ? cards.length : 12));
  }
  function filter(k, v) {
    filters[k] = v;
    page = 0;
    document.getElementById("sg-list").innerHTML = listing();
  }
  async function act(value) {
    const [action, x, y] = value.split(":");
    if (action === "continue") {
      const next = plan();
      return begin(next.mode, next.pool);
    }
    if (action === "run") return run(x);
    if (action === "level") return go("znacky/uroven/" + x);
    if (action === "learn" || action === "check") {
      const sets = course[Number(x) - 1],
        pool = y === undefined ? sets.flat() : sets[Number(y)];
      return begin(action, action === "learn" ? pool : shuffle(pool));
    }
    if (action === "quiz") return begin("check", shuffle(round.pool));
    if (action === "weak")
      return begin(
        "review",
        shuffle(cards.filter((s) => book().cards[s.id]?.wrong && !known(s, book()))).slice(0, 12),
      );
    if (action === "compare") {
      const s = byId.get(x),
        other = byId.get(y);
      return begin("pair", [
        { ...s, similar: [y] },
        { ...other, similar: [x] },
      ]);
    }
    if (action === "answer") return answer(Number(x), Number(y));
    if (action === "forward" || action === "previous") {
      const r = round,
        pos = r.pos;
      if (
        r.done ||
        (r.mode !== "learn" && !r.choice) ||
        (action === "previous" && (!pos || r.mode !== "learn"))
      )
        return;
      if (round.mode === "learn" && action === "forward" && round.pos === round.pool.length - 1)
        return begin("check", shuffle(round.pool));
      return change((state) => {
        if (r !== round || r.pos !== pos) return false;
        round.pos += action === "forward" ? 1 : -1;
        prepare(round, state.signs);
      }, true);
    }
    if (action === "category") {
      filters = { category: x };
      page = 0;
      return go("znacky/katalog");
    }
    if (action === "group") return begin("mixed", shuffle(categories[x]));
    if (action === "filtered") return begin("mixed", shuffle(filtered()));
    if (action === "exam")
      return begin(
        "test",
        shuffle(cards.filter((s) => x !== "seen" || book().cards[s.id]?.views)).slice(
          0,
          x === "short" ? 25 : cards.length,
        ),
      );
    if (action === "one") return begin("mixed", [byId.get(x)]);
    if (action === "save") {
      await change((state) => {
        const list = state.signs.saved;
        state.signs.saved = list.includes(x) ? list.filter((id) => id !== x) : [...list, x];
      });
      document.querySelector('[data-value="save:' + x + '"]')?.focus({ preventScroll: true });
      return;
    }
    if (action === "official" || action === "links") {
      const qs =
        action === "links"
          ? [...new Set(round.answers.flatMap((a) => official(a.q.target)))]
          : official(byId.get(x));
      return start("practice", qs.length, qs);
    }
    if (action === "retry")
      return begin("review", shuffle(round.answers.filter((r) => !r.choice.ok).map((r) => r.q.target)));
    if (action === "again") return begin(round.mode, shuffle(round.pool));
    if (action === "saved") filters.state = filters.state === "saved" ? "" : "saved";
    if (action === "clear") filters = {};
    if (action === "page") page += Number(x);
    else page = 0;
    render(true);
  }
  function key(event) {
    if (
      path()[1] !== "lekce" ||
      !round ||
      round.done ||
      event.repeat ||
      event.ctrlKey ||
      event.metaKey ||
      event.altKey
    )
      return;
    const value =
      event.key === "ArrowRight"
        ? "forward"
        : event.key === "ArrowLeft"
          ? "previous"
          : /^[1-3]$/.test(event.key)
            ? "answer:" + round.pos + ":" + (Number(event.key) - 1)
            : null;
    const target = value && document.querySelector('[data-action="sign"][data-value="' + value + '"]');
    if (target) {
      event.preventDefault();
      target.click();
    }
  }
  function onRoute() {
    const [route, part, id] = path();
    if (location.hash === "#obsah") return;
    if (route !== "znacky" || part !== "lekce") round = null;
    if (route === "znacky" && part === "detail" && byId.has(id) && ctx.route === "znacky") {
      return change((state) => see(state.signs, id));
    }
  }
  return { shortcut, screen, act, key, tick, filter, onRoute };
}
