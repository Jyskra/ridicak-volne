import { icon as i } from "./icons.mjs";
import {
  currentProgress,
  officialVideoUrl,
  reviewedExplanation,
  reviewSession,
  TOPICS,
  GROUPS,
  scoreSession,
} from "./model.mjs";
import { isB, isImage, hasVideo, percent, due, stats, activity } from "./study.mjs";
import { expired } from "./availability.mjs";
import { MAX, PASS, SIZE, QUOTAS, examScore } from "./exam.mjs";
import { releases } from "./releases.mjs";

export const escape = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const e = escape;
export const num = (n) => n.toLocaleString("cs-CZ");
const date = (v, options = { dateStyle: "medium" }) => new Date(v).toLocaleDateString("cs-CZ", options);
export const clock = (ms) =>
  [Math.floor(Math.ceil(ms / 1000) / 60), Math.ceil(ms / 1000) % 60].map((n) => String(n).padStart(2, "0")).join(":");
function pct(n, total) {
  if (!total) return "—";
  if (n > 0 && n < total && percent(n, total) === 0) return "&lt; 1 %";
  if (n < total && percent(n, total) === 100) return "&gt; 99 %";
  return percent(n, total) + " %";
}
const external = (url, label) =>
  `<a href="${e(url)}" target="_blank" rel="noopener noreferrer">${label} ${i("external-link", 15)}</a>`;
const official = external("https://etesty.md.gov.cz/et/etest/b", "Oficiální test B");
const nav = [
  ["domu", "house", "Přehled"],
  ["trenink", "book-open", "Trénink"],
  ["zkouska", "clipboard-check", "Zkouška"],
  ["znacky", "signpost", "Dopravní značky"],
  ["otazky", "library", "Katalog"],
  ["pokrok", "chart-no-axes-column", "Statistiky"],
];
const more = [
  ["chyby", "circle-x", "Moje chyby"],
  ["ulozene", "bookmark", "Uložené"],
];
const help = [
  ["projekt", "circle-help", "Nápověda"],
  ["nastaveni", "settings", "Nastavení"],
];
const styles = {
  "road-rules": ["book-open", "blue"],
  "safe-driving": ["shield-check", "teal"],
  "signs-signals": ["triangle-alert", "orange"],
  "traffic-situations": ["signpost", "purple"],
  "vehicle-conditions": ["car-front", "sky"],
  "related-regulations": ["scroll-text", "green"],
  "first-aid": ["heart-pulse", "red"],
};
const badge = (icon, tone) => `<span class="badge ${tone}">${i(icon, 23)}</span>`;
const meter = (n, total) =>
  `<progress aria-hidden="true" value="${Math.min(n, total)}" max="${total || 1}"></progress>`;
const ring = (n, total, label, tone = "teal") =>
  `<div class="ring ${tone}"><svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="44"/><circle cx="50" cy="50" r="44" pathLength="100" stroke-dasharray="${Math.min((n / total) * 100, 100)} 100"/></svg><strong>${label}</strong></div>`;
export const btn = (label, action, value = "", cls = "button", attrs = "") =>
  `<button type="button" class="${cls}" data-action="${action}" data-value="${e(value)}" ${attrs}>${label}</button>`;
const iconBtn = (icon, label, action, value = "", attrs = "") =>
  btn(i(icon), action, value, "icon", `title="${label}" aria-label="${label}" ${attrs}`);
const link = (route, label, cls = "button") => `<a class="${cls}" href="#${route}">${label}</a>`;
const head = (title, desc = "", right = "") =>
  `<div class="pagehead"><div><h1 tabindex="-1">${title}</h1>${desc ? `<p>${desc}</p>` : ""}</div>${right}</div>`;
const empty = (icon, title, desc, action = "") =>
  `<div class="empty panel">${badge(icon, "teal")}<h2>${title}</h2><p>${desc}</p>${action}</div>`;
const section = (title, extra = "") => `<div class="line"><h2>${title}</h2>${extra}</div>`;
const opt = (value, text, selected) =>
  `<option value="${value}" ${selected === value ? "selected" : ""}>${e(text)}</option>`;
const tile = (icon, color, label, hint, action, value) =>
  btn(
    `${badge(icon, color)}<span><b>${label}</b><small>${hint}</small></span>${i("chevron-right", 18)}`,
    action,
    value,
    "tile",
  );
const days = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"];
export const PAGE = 12;
export const mediaPaths = (q) => [q, ...q.choices].filter((item) => item.image).map((item) => item.image.src);
export const active = (s) => s.session?.status === "active";
const practiceNames = { practice: "Procvičování", mistakes: "Oprava chyb", timed: "Trénink na čas" };
const title = (s) => (s.exam ? "Orientační zkouška" : practiceNames[s.mode]);

export function views(ctx) {
  const { ds, archive, state: s, route, page, filters, offline, hasExplanations } = ctx;
  const { session, progress } = s;
  const now = Date.now(),
    a = stats(ds, progress, now);
  if (s.signs?.days.length) Object.assign(a, activity([...progress.history, ...s.signs.days], now));
  const c = ds.counts;
  const entry = (q) => currentProgress(progress, q);
  const incorrect = (q) => entry(q)?.lastCorrect === false;
  const saved = (q) => s.saved.includes(q.id);
  const weak = (q) => a.weak.some((t) => t.id === q.category);
  const pools = {
    mistakes: incorrect,
    saved,
    weak,
    image: isImage,
    video: hasVideo,
    new: (q) => !entry(q),
    due: (q) => due(entry(q), now),
    b: isB,
  };
  const pool = (mode) => ds.questions.filter(pools[mode] ?? (() => true));
  const self = route === "chyby" ? "mistakes" : route === "ulozene" ? "saved" : "all";
  const navRoute = ["temata", "lekce", "vysledek"].includes(route) ? "trenink" : route;
  const navLink = ([id, icon, label]) =>
    `<a href="#${id}" ${navRoute === id ? 'aria-current="page"' : ""}>${i(icon, 21)}<span>${id === "znacky" ? '<span class="sg-long">Dopravní značky</span><span class="sg-mobile">Značky</span>' : label}</span>${id === "chyby" && a.mistakes ? `<small>${a.mistakes}</small>` : ""}</a>`;
  const brand = `<a class="brand" href="#domu"><img src="./icons/logo.svg" alt="" width="37" height="37"><span>Řidičák <em>volně</em></span></a>`;
  const theme = iconBtn(ctx.dark ? "sun" : "moon", ctx.dark ? "Světlý režim" : "Tmavý režim", "theme");
  function navigation() {
    if (route === "lekce" && active(s)) return "";
    return `<div class="rail">${brand}<nav aria-label="Hlavní navigace">${nav.map(navLink).join("")}</nav>
      <div class="secondary"><small>Moje otázky</small>${more.map(navLink).join("")}</div>
      <div class="bottom">${help.map(navLink).join("")}</div>
      <div class="version">${i("car-front")}<span>Autoškola <b>·</b> skupina B</span></div></div>
      <div class="mobile">${brand}<div class="row">${theme}${link("nastaveni", i("settings") + '<span class="sr">Nastavení</span>', "icon")}</div></div>`;
  }
  function goals() {
    return `<section class="panel goals">${section("Denní cíl", link("nastaveni", i("pencil", 17) + '<span class="sr">Upravit cíl</span>', "icon"))}
      <div class="goal-main">${ring(a.todayCount, s.daily, i("target", 29))}<div><strong>${num(a.todayCount)} <small>/ ${num(s.daily)}</small></strong><p>${a.todayCount >= s.daily ? "Cíl splněn" : "odpovědí dnes"}</p></div></div>
      <div class="week">${a.week.map((n, j) => `<div class="${a.today === a.monday + j ? "today" : ""}"><small>${days[j]}</small><span class="${n ? "filled" : ""}" role="img" aria-label="Počet odpovědí ${n}">${n ? i("check", 15) : ""}</span></div>`).join("")}</div></section>`;
  }
  function topics(full = false) {
    return `<div class="panel lined topics">${a.topics.map((t) => btn(`${badge(...styles[t.id])}<span class="grow"><b>${t.name}</b>${full ? `<small>${t.mastered} zvládnuto · úspěšnost ${t.accuracy === null ? "—" : t.accuracy + " %"}</small>` : ""}</span><span class="topic-count ${styles[t.id][1]}">${t.seen} / ${t.total}${meter(t.seen, t.total)}</span>${i("chevron-right", 17)}`, "topic", t.id, "tile")).join("")}</div>`;
  }
  function summary() {
    return `<section class="panel summary">${section("Pokrok v katalogu", link("pokrok", i("arrow-right") + '<span class="sr">Statistiky</span>', "icon"))}
    <strong>${pct(a.seen, a.total)}</strong>${meter(a.seen, a.total)}
    ${[
      ["book-open", "blue", "Probráno", num(a.seen) + " / " + num(a.total)],
      ["circle-check", "teal", "Naposledy správně", num(a.correct)],
      ["trophy", "purple", "Zvládnuto", num(a.mastered)],
    ]
      .map(
        ([icon, color, label, value]) =>
          `<div class="row"><span class="${color}">${i(icon, 18)}</span>${label}<b>${value}</b></div>`,
      )
      .join("")}</section>`;
  }
  function home() {
    const remaining = Math.max(0, s.daily - a.todayCount);
    const count = Math.min(remaining || 10, 10);
    const resume = active(s);
    const heading = resume ? "Pokračuj v tréninku" : remaining ? "Denní trénink" : "Cíl splněn";
    const pending = pool("due").filter((q) => !hasVideo(q)).length;
    const hint = resume
      ? `Otázka ${s.index + 1} z ${session.questionIds.length}`
      : pending
        ? `Otázky k opakování · ${num(pending)}`
        : remaining
          ? "Otázky napříč tématy."
          : "Můžeš si dát ještě jednu sadu.";
    return `${head("Přehled", "", `<div class="tools">${i("calendar-days", 18)} ${date(now, { weekday: "long", day: "numeric", month: "long" })}<span></span>${theme}</div>`)}
    <div class="dashboard"><div class="left">
      <section class="drive"><div><div class="eyebrow">${i("sparkles", 16)} ${resume ? "Rozpracováno" : "Doporučeno"}</div>
        <h2>${heading}</h2><p>${hint}</p>
        ${resume ? link("lekce", "Pokračovat " + i("arrow-right"), "button primary") : btn(`Začít trénink ${i("arrow-right", 18)}`, "start", "adaptive:" + count, "button primary")}
      </div></section>
      <section class="shortcuts">${section("Rychlá volba", link("trenink", "Všechny režimy " + i("chevron-right", 16), "text"))}
      <div class="quick">${[
        ["zkouska", "clipboard-check", "blue", "Zkouška", "Na čas"],
        ["chyby", "circle-x", "red", "Moje chyby", a.mistakes + " k opravě"],
        ["ulozene", "bookmark", "purple", "Uložené", pool("saved").length + " v seznamu"],
      ]
        .map(([id, icon, color, label, hint]) =>
          link(id, `${badge(icon, color)}<span><b>${label}</b><small>${hint}</small></span>`, "panel option"),
        )
        .join("")}</div></section>
      ${ctx.signs?.shortcut() ?? ""}
      <section class="topic-list">${section("Témata", link("temata", "Vybrat témata " + i("chevron-right", 16), "text"))}${topics()}</section>
    </div><aside>${goals()}
      <div class="panel streak">${badge("flame", "orange")}<div><b>${a.streak === 1 ? "1 den" : a.streak + " " + (a.streak > 1 && a.streak < 5 ? "dny" : "dní")} v řadě</b><small>${a.streak ? "Nejdelší série · " + a.longest : "Začni svou první sérii"}</small></div></div>
      ${summary()}${a.weak.length ? `<section class="panel">${section("Na co se zaměřit")}${tile("focus", "purple", a.weak[0].name, a.weak[0].accuracy + " % správně", "topic", a.weak[0].id)}</section>` : ""}
      <p class="fine">Pokrok zahrnuje všechna témata věstníku. ${link("projekt", "Jak počítáme otázky", "text")}</p></aside></div>`;
  }
  function training() {
    const modes = [
      ["brain-circuit", "purple", "Adaptivní trénink", "Chyby, opakování a nové otázky", "adaptive"],
      ["repeat-2", "teal", "Denní opakování", "Podle termínu", "due"],
      ["shuffle", "blue", "Náhodná sada", "Ze všech témat", "random"],
      ["layers", "sky", "Neprobrané", "Ještě bez odpovědi", "new"],
      ["circle-x", "red", "Moje chyby", "Naposledy chybně", "mistakes"],
      ["target", "orange", "Slabá témata", "Témata s chybami", "weak"],
      ["bookmark", "purple", "Uložené", "Vlastní výběr", "saved"],
      ["images", "blue", "Obrázkové", "Zadání i odpovědi", "image"],
      ["video", "teal", "Videootázky", "Přehrávání na eTestech", "video"],
      ["car-front", "green", "Doložené pro B", "Dílčí výběr z lekce a testu", "b"],
    ];
    return `${head("Procvičování", "Rychlé sady čerpají z běžných otázek všech skupin. Výběr pro B najdeš níže.")}
      <section class="panel fast">${section(i("zap") + " Rychlý trénink")}<div class="actions">${[5, 10, 20].map((n) => btn(n + " otázek", "start", "random:" + n, n === 10 ? "button primary" : "button")).join("")}${link("temata", "Vlastní sada " + i("chevron-right", 17), "text")}</div></section>
      <div class="modes">${modes
        .map(([icon, tone, label, hint, key]) => {
          const n = pool(key).filter((q) => !["adaptive", "random"].includes(key) || !hasVideo(q)).length;
          return tile(
            icon,
            tone,
            label,
            hint + " · " + num(n),
            ["mistakes", "saved"].includes(key) ? "collection" : "start",
            key,
          );
        })
        .join("")}</div>${link("temata", "Vybrat témata " + i("arrow-right"), "button primary")}`;
  }
  function custom() {
    return `${head("Vlastní sada", "Zvol témata a počet otázek. Pokud jich je méně, dostaneš všechny dostupné.")}
      <form class="panel narrow" id="custom"><fieldset><legend>Témata</legend>${a.topics.map((t) => `<label class="check"> <input name="topic" type="checkbox" value="${t.id}" checked>${t.name} <small>${t.total}</small></label>`).join("")}</fieldset>
      ${btn("Zrušit výběr", "toggle", "", "text")}<div class="inputs"><label>Počet otázek<input name="count" type="number" min="1" max="${c.total}" value="10" required></label>
      <label>Výběr<select name="scope">${[
        ["random", "Náhodné bez videí"],
        ["adaptive", "Adaptivní bez videí"],
        ["new", "Neprobrané"],
        ["image", "Obrázkové"],
        ["video", "Videa z eTestů"],
        ["b", "Doložené pro B"],
      ]
        .map((x) => opt(...x))
        .join("")}</select></label></div>
      <button class="button primary">Spustit trénink ${i("arrow-right")}</button></form>`;
  }
  function exam() {
    return `${head("Zkouška nanečisto", "Orientační test podle bodování české teoretické zkoušky.")}
      <div class="split"><div class="panel padded"><div class="row">${badge("clipboard-check", "blue")}<h2>Orientační zkouška</h2></div>
      <div class="numbers">${[
        [SIZE, "otázek"],
        [MAX, "bodů"],
        [PASS, "k úspěchu"],
      ]
        .map(([n, l]) => `<div><strong>${n}</strong>${l}</div>`)
        .join("")}</div>
      <p>Losujeme z více skupin. U zásad bezpečné jízdy vybíráme jen otázky doložené pro B. Úplný seznam pro B ministerstvo v těchto podkladech neuvádí.</p>
      <p>Čas běží i po zavření stránky. Odpovědi můžeš měnit až do odevzdání.</p>
      <form id="exam"><fieldset><legend>Časový limit</legend><label class="check"><input type="radio" name="minutes" value="30" checked>30 minut</label><label class="check"><input type="radio" name="minutes" value="60">60 minut · prodloužený čas</label></fieldset>
      <small>U skutečné zkoušky při lékařsky doložené dyslexii nebo dysgrafii.</small>
      <label class="check"><input type="checkbox" name="clips" ${offline ? "disabled" : ""}>Zařadit i videa z eTestů</label>
      <small>Videa se otevírají v nové kartě. Jejich ovládání a zastoupení se může od zkoušky lišit.</small>
      <div class="actions"><button class="button primary">Zahájit test ${i("arrow-right")}</button>${official}</div></form></div>
      <section class="panel">${section("Složení testu")}${Object.entries(QUOTAS)
        .map(
          ([id, count]) =>
            `<div class="tile">${badge(...styles[id])}<span class="grow">${TOPICS[id]}</span><b>${count} × ${ds.questions.find((q) => q.category === id).points} b.</b></div>`,
        )
        .join("")}</section></div>`;
  }

  function save(q) {
    const isSaved = saved(q);
    return iconBtn(
      "bookmark",
      isSaved ? "Odebrat z uložených" : "Uložit otázku",
      "save",
      q.id,
      `aria-pressed="${isSaved}"`,
    );
  }
  function matches() {
    const fold = (v) => v.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    const needle = fold(filters.query.trim());
    const all = self === "all" && filters.type === "all";
    const list = all ? archive.entries : pool(self);
    return list.filter(
      (q) =>
        (!filters.topic || filters.topic === q.category) &&
        (!filters.group || q.groups.includes(filters.group)) &&
        (filters.type === "all" || (filters.type === "text" ? !hasVideo(q) && !isImage(q) : pools[filters.type](q))) &&
        (!needle ||
          fold([q.id, q.text, ...(q.choices ?? q.videoPractice?.choices ?? []).map((c) => c.text)].join(" ")).includes(
            needle,
          )),
    );
  }
  function listing() {
    const items = matches();
    const eligible = items.filter((q) => !expired.has(q.id) && archive.byId.has(q.id));
    return `<div class="line"><p aria-live="polite">Nalezeno <b>${num(items.length)}</b></p>
      ${eligible.length ? btn("Procvičit výběr", "list", "", "button primary") : ""}</div>
      ${
        items.length
          ? `<div class="panel lined">${items
              .slice(page * PAGE, (page + 1) * PAGE)
              .map((item) => {
                const q = archive.byId.get(item.id);
                const inactive = expired.has(item.id) || !q;
                const detail = inactive
                  ? ""
                  : `<details class="catalogue-detail"><summary>Zobrazit odpovědi</summary>${media(q)}
          ${q.choices
            .map(
              (choice, j) => `<div class="review-answer ${choice.id === q.correctId ? "right" : ""}">
          <b>${"ABC"[j]} ${choice.id === q.correctId ? "· Správná odpověď" : ""}</b>${e(choice.text)}
          ${choice.image ? zoom(choice.image, "Obrázek k možnosti " + "ABC"[j]) : ""}</div>`,
            )
            .join("")}</details>`;
                return `<div class="tile result-row">${badge(...styles[item.category])}<div class="grow">
        <small>${item.id} · ${TOPICS[item.category]}${item.groups.length ? " · " + item.groups.join(", ") : ""}${inactive ? " · Mimo trénink" : hasVideo(q) ? " · Video" : isImage(q) ? " · Obrázek" : ""}</small>
        <b>${e(item.text)}</b>${inactive ? external(item.sourceUrl, "Věstník") : `<div class="row">${btn("Procvičit " + i("arrow-right", 16), "one", q.id, "text")}${external(q.sourceUrl, "Zdroj")}</div>${detail}`}</div>${inactive ? "" : save(q)}</div>`;
              })
              .join("")}</div>`
          : empty("search", "Žádná shoda", "Zkus jiné téma nebo kratší část zadání.")
      }
      ${items.length > PAGE ? `<div class="pagination">${btn(i("chevron-left") + " Zpět", "prev", "", "button", page ? "" : "disabled")}${page + 1} / ${Math.ceil(items.length / PAGE)}${btn("Další " + i("chevron-right"), "next", "", "button", (page + 1) * PAGE < items.length ? "" : "disabled")}</div>` : ""}`;
  }
  function catalogue() {
    const all = self === "all",
      mistakes = self === "mistakes";
    const h = all ? "Katalog otázek" : mistakes ? "Moje chyby" : "Uložené otázky";
    if (!all && !pool(self).length)
      return (
        head(h) +
        empty(
          mistakes ? "circle-check" : "bookmark",
          mistakes ? "Žádné chyby k opravě" : "Zatím tu nic nemáš",
          mistakes
            ? "Tady najdeš otázky, na které naposledy padla chybná odpověď."
            : "U otázky klepni na záložku a najdeš ji tady.",
          link("trenink", "Vybrat trénink", "button primary"),
        )
      );
    return `${head(h, all ? `Věstník pro všechny skupiny · ${num(c.catalogue)} záznamů, ${num(c.total)} k procvičování. ${link("projekt", "Podrobnosti", "text")}` : mistakes ? "Po správné odpovědi v dokončené sadě otázka ze seznamu zmizí." : "Otázky, ke kterým se chceš vrátit.")}
      <div class="filters"><label>Hledat<input type="search" id="query" placeholder="Kód, zadání nebo odpověď" value="${e(filters.query)}"></label>
      <label>Téma<select id="topic">${opt("", "Všechna témata")}${Object.entries(TOPICS)
        .map(([k, v]) => opt(k, v, filters.topic))
        .join("")}</select></label>
      <label>Typ<select id="type">${Object.entries({
        all: "Všechny",
        text: "Text",
        image: "Obrázky",
        video: "Video",
        new: "Neprobrané",
        mistakes: "Chyby",
        saved: "Uložené",
      })
        .map(([k, v]) => opt(k, v, filters.type))
        .join("")}</select></label>
      <label>Skupina<select id="group">${opt("", "Všechny")}${GROUPS.map((g) => opt(g, "Doložené pro " + g, filters.group)).join("")}</select></label></div>
      <div id="listing">${listing()}</div>`;
  }
  const image = (asset, label) =>
    `<img src="${e(asset.src)}" width="${asset.width}" height="${asset.height}" alt="${label}" loading="lazy">`;
  const zoom = (asset, label, show = true) =>
    btn(
      (show ? image(asset, label) : "") + i("expand", 18),
      "zoom",
      asset.src,
      show ? "picture" : "icon",
      `aria-label="Zvětšit · ${label}"`,
    );
  const media = (q) =>
    q.image
      ? zoom(q.image, "Obrázek k zadání")
      : hasVideo(q)
        ? `<div class="clip">${i("video")} ${offline ? "K přehrání videa je potřeba internet." : external(officialVideoUrl(q), "Přehrát video na eTestech")}<small>Po zhlédnutí se vrať sem a vyber odpověď.</small></div>`
        : "";
  function explanation(q, selected) {
    if (!s.showExplanations || !selected) return "";
    const x = reviewedExplanation(q, selected, ctx.approvals);
    if (!x || (!x.why && selected !== q.correctId)) return "";
    return `<div class="explanation">${x.why ? `<h3>Proč tahle odpověď neplatí</h3><p>${e(x.why)}</p><h3>Podle čeho to příště poznáš</h3><p>${e(x.tip)}</p>` : `<p>${e(x.text)}</p>`}${external(x.sourceUrl, "Zdroj vysvětlení")}</div>`;
  }
  function lesson() {
    if (!active(s)) return session ? results() : training();
    const { index, marked } = s,
      { questionIds: ids, answers } = session;
    const q = archive.byId.get(ids[index]),
      picked = answers[q.id],
      timed = session.mode === "timed";
    const reveal = !timed && picked,
      correct = picked === q.correctId;
    const flagged = marked.includes(q.id);
    const buttons = ids
      .map((id, j) => {
        const choice = answers[id];
        const status = !choice
          ? ""
          : timed
            ? "selected"
            : choice === archive.byId.get(id).correctId
              ? "right"
              : "wrong";
        return btn(
          `${j + 1}${status === "selected" ? i("circle-dot", 13) : status === "right" ? i("check", 13) : status === "wrong" ? i("x", 13) : ""}${marked.includes(id) ? i("flag", 12) : ""}`,
          "jump",
          j,
          "spot " + status,
          `${j === index ? 'aria-current="step"' : ""} aria-label="Otázka ${j + 1}, ${{ right: "správně", wrong: "chybně", selected: "vybráno" }[status] ?? "bez odpovědi"}${marked.includes(id) ? ", označeno" : ""}"`,
        );
      })
      .join("");
    const finish = btn("Odevzdat", "finish", "", "button primary");
    const count = Object.keys(answers).length;
    return `<div class="lesson"><div class="line lessonbar">
      ${timed ? i("timer", 23) : link("domu", i("arrow-left") + '<span class="sr">Zpět na přehled</span>', "icon")}
      <b class="grow">${title(session)}</b>${timed ? '<strong data-clock role="timer"></strong><span class="sr" data-warning aria-live="polite"></span>' : ""}
      ${iconBtn("flag", flagged ? "Zrušit označení" : "Označit k návratu", "mark", q.id, `aria-pressed="${flagged}"`)}${save(q)}</div>
      ${meter(count, ids.length)}
      <div class="split"><article><div class="qmeta"><b>Otázka ${index + 1} / ${ids.length}</b><span>${TOPICS[q.category]} · ${q.points} b.</span></div>
      ${expired.has(q.id) ? '<p class="notice">Platnost této otázky skončila. Do nového tréninku se nezařadí.</p>' : ""}
      <h1 tabindex="-1">${e(q.text)}</h1>${media(q)}
      <div class="answers">${q.choices
        .map((choice, j) => {
          const chosen = choice.id === picked;
          const mark = reveal
            ? choice.id === q.correctId
              ? "right"
              : chosen
                ? "wrong"
                : ""
            : chosen
              ? "selected"
              : "";
          const letter = "ABC"[j],
            label = "Obrázek k možnosti " + letter;
          return `<div class="choice">${btn(`<span class="letter">${letter}</span><span class="grow">${e(choice.text)}${choice.image ? image(choice.image, label) : ""}</span>${mark ? `<span class="choice-state">${i(mark === "selected" ? "circle-dot" : mark === "wrong" ? "circle-x" : "circle-check", 22)}<span class="sr">${mark === "right" ? "Správná odpověď" : mark === "wrong" ? "Chybná odpověď" : "Vybráno"}</span></span>` : ""}`, "answer", choice.id, "answer " + mark, `aria-pressed="${chosen}" ${reveal ? 'aria-disabled="true"' : ""}`)}
        ${choice.image ? zoom(choice.image, label, false) : ""}</div>`;
        })
        .join("")}</div>
      ${reveal ? `<div class="feedback ${correct ? "right" : "wrong"}" role="status"><b>${i(correct ? "circle-check" : "circle-x")}${correct ? "Správná odpověď" : "Chybná odpověď. Správně je " + "ABC"[q.choices.findIndex((x) => x.id === q.correctId)] + "."}</b>${explanation(q, picked)}</div>` : ""}
      <div class="line question-actions">${btn(i("chevron-left") + " Zpět", "previous", "", "button", index ? "" : "disabled")}
        ${index < ids.length - 1 ? btn("Další " + i("arrow-right"), "forward", "", "button primary") : finish}</div>
      <small>${q.id} ${timed ? "" : external(q.sourceUrl, "Zdroj otázky")}</small></article>
      <aside><div class="panel map"><h2>Přehled otázek</h2><p>Bez odpovědi <b>${ids.length - count}</b> · K návratu <b>${marked.length}</b></p>
      <div class="spots">${buttons}</div>${index < ids.length - 1 ? btn("Odevzdat", "finish") : ""}</div>
      <small class="keys">${i("keyboard")} A–C / 1–3 · výběr odpovědi<br>← → · pohyb mezi otázkami<br>F · označit k návratu</small></aside></div></div>`;
  }
  function results() {
    if (!session || active(s)) return active(s) ? lesson() : home();
    const score = scoreSession(session, archive),
      review = reviewSession(session, archive);
    const exam = session.exam ? examScore(session, archive) : null;
    const previous = progress.history
      .filter((r) => r.id !== session.id && r.mode === session.mode && Boolean(r.exam) === Boolean(exam))
      .at(-1);
    const mistakes = review.filter((r) => r.status === "incorrect" && !expired.has(r.question.id));
    const retry = mistakes.length
      ? btn("Procvičit chyby (" + mistakes.length + ")", "repeat", "", "button primary")
      : link(exam ? "zkouska" : "trenink", exam ? "Další test" : "Další trénink", "button primary");
    const answer = (q, id, label, cls) => {
      const item = q.choices.find((v) => v.id === id);
      return item
        ? `<div class="review-answer ${cls}"><b>${label}</b> ${e(item.text)}${item.image ? zoom(item.image, label) : ""}</div>`
        : "";
    };
    return `${head(exam ? "Výsledek orientační zkoušky" : "Výsledek tréninku", session.status === "expired" ? "Časový limit vypršel. Test byl automaticky odevzdán." : "")}
    <div class="split"><section class="panel score ${exam ? "exam" : ""}"><div class="row">${ring(exam ? exam.points : score.correct, exam ? MAX : score.total, exam ? exam.points + " / " + MAX : pct(score.correct, score.total), exam ? "blue" : "teal")}
      <div><h2>${exam ? (exam.passed ? "Prospěl" : "Neprospěl") : score.correct === score.total ? "Bez chyby" : "Úspěšnost"}</h2><p>${exam ? pct(score.correct, score.total) + " správně · " : ""}${clock(session.finishedAt - session.startedAt)}</p></div></div>
      <div class="numbers">${[
        [score.correct, "Správně", "green"],
        [score.incorrect, "Chybně", "red"],
        [score.unanswered, "Bez odpovědi", ""],
      ]
        .map(([n, label, color]) => `<div><strong class="${color}">${n}</strong>${label}</div>`)
        .join("")}</div>
      ${previous ? `<p>Minulý pokus · ${exam ? previous.points + " / " + MAX + " bodů" : pct(previous.correct, previous.total)}</p>` : ""}${retry}</section>
      <section class="panel">${section("Správně podle témat")}${Object.entries(TOPICS)
        .map(([id, name]) => {
          const items = review.filter((r) => r.question.category === id);
          return items.length
            ? `<div class="line detail"><span>${name}</span><b>${items.filter((r) => r.status === "correct").length} / ${items.length}</b></div>`
            : "";
        })
        .join("")}</section></div>
      ${["incorrect", "unanswered", "correct"]
        .map((status) => {
          const rows = review.filter((r) => r.status === status);
          if (!rows.length) return "";
          return `<details class="panel" ${status === "incorrect" ? "open" : ""}><summary>${{ incorrect: "Chyby", unanswered: "Bez odpovědi", correct: "Správně" }[status]} (${rows.length})</summary>${rows
            .map(
              ({
                question: q,
                selected,
                position,
              }) => `<article class="review"><div class="line"><small>Otázka ${position} · ${q.id}</small>${save(q)}</div><h3>${e(q.text)}</h3>${media(q)}
          ${status === "incorrect" ? answer(q, selected, "Tvoje odpověď", "wrong") : ""}${answer(q, q.correctId, "Správná odpověď", "right")}${explanation(q, selected)}${external(q.sourceUrl, "Zdroj otázky")}</article>`,
            )
            .join("")}</details>`;
        })
        .join("")}`;
  }

  function statistics() {
    const history = progress.history;
    const series = Array.from({ length: 28 }, (_, index) => a.today - 27 + index);
    const exams = a.exams.map((r) => r.points);
    const weekly = series
      .filter((_, idx) => idx % 7 === 0)
      .map((start) => {
        const week = series
          .filter((n) => n >= start && n < start + 7)
          .map((n) => a.days.get(n))
          .filter(Boolean);
        return { start, n: week.reduce((s, d) => s + d.n, 0), correct: week.reduce((s, d) => s + d.correct, 0) };
      });
    const label = (n) => date(n * 86400000, { timeZone: "UTC", day: "numeric", month: "numeric" });
    return `${head("Statistiky", "Do aktivity a cílů se počítají i značky. Pokrok v otázkách se měří zvlášť.", link("nastaveni", "Upravit cíle", "text"))}
    <div class="split"><div class="stack"><section class="panel">${section("Aktivita za 28 dní")}
      <div class="calendar">${series.map((n) => `<span class="${a.days.has(n) ? "studied" : ""}" title="${label(n)} · ${a.days.get(n)?.n ?? 0} odpovědí">${new Date(n * 86400000).getUTCDate()}<span class="sr">. den, odpovědi ${a.days.get(n)?.n ?? 0}</span></span>`).join("")}</div>
      <p>Aktuální série <b>${a.streak}</b> · nejdelší <b>${a.longest}</b> (ve dnech)</p>
      <div class="line"><b>Týdenní cíl</b> ${a.weekCount} / ${s.weekly}</div>${meter(a.weekCount, s.weekly)}
      </section>
      <section class="panel">${section("Úspěšnost po týdnech")}${weekly.map((w) => `<div class="trend blue"><small>${label(w.start)} – ${label(w.start + 6)}</small>${meter(w.correct, w.n)}<b>${pct(w.correct, w.n)}</b></div>`).join("")}<small>Podíl správných z odevzdaných odpovědí.</small></section>
      <section class="panel">${section("Připravenost")}<div class="row">${a.readiness !== null ? ring(a.readiness, 100, a.readiness + " %", "purple") : ""}<p>${a.readiness === null ? "Pro výpočet dokonči orientační zkoušku a zodpověz alespoň jednu otázku." : "Studijní ukazatel, nikoli pravděpodobnost úspěchu."}</p></div>
        <details><summary>Jak se počítá</summary><p>Čtyři části mají stejnou váhu. Počítáme podíl probraných otázek, podíl správných před termínem opakování, průměr podílů zvládnutých otázek v sedmi tématech a průměrné procento bodů z posledních pěti dostupných zkoušek. Základem je celý aktivní katalog, včetně videí.</p></details>
        ${a.weak.length ? tile("target", "orange", "Zaměř se na téma", a.weak[0].name, "topic", a.weak[0].id) : link("zkouska", "Zkusit orientační zkoušku", "text")}</section></div>
      <aside>${goals()}${ctx.signs?.shortcut() ?? ""}${summary()}<section class="panel">${section("Orientační zkoušky")}
      ${exams.length ? `<p>Průměr <b>${(exams.reduce((x, y) => x + y, 0) / exams.length).toLocaleString("cs-CZ", { maximumFractionDigits: 1 })} / ${MAX}</b></p><p>Nejlepší <b>${Math.max(...exams)} / ${MAX}</b></p>` : "<p>Zatím žádná dokončená zkouška.</p>"}</section></aside></div>
      <section>${section("Pokrok podle témat")}${topics(true)}</section>
      <section>${section("Historie", btn(ctx.onlyExams ? "Všechny pokusy" : "Jen zkoušky", "history", "", "text"))}
      <div class="panel lined history">${
        (ctx.onlyExams ? a.exams : history)
          .slice()
          .reverse()
          .map(
            (r) =>
              `<div class="tile">${badge(r.exam ? "clipboard-check" : "book-open", r.exam ? "blue" : "teal")}<div class="grow"><b>${title(r)}</b><small>${date(r.finishedAt)} · ${clock(r.finishedAt - r.startedAt)}</small></div><b>${r.exam ? r.points + " / " + MAX + " b." : r.correct + " / " + r.total}</b></div>`,
          )
          .join("") || "<p>Zatím žádné pokusy.</p>"
      }</div></section>`;
  }
  function settings() {
    return `${head("Nastavení")}<div class="split"><div class="stack"><section class="panel">${section("Vzhled a učení")}
      <label>Barevný režim<select id="theme">${[
        ["auto", "Podle zařízení"],
        ["light", "Světlý"],
        ["dark", "Tmavý"],
      ]
        .map(([key, l]) => opt(key, l, s.theme))
        .join("")}</select></label>
      ${hasExplanations ? `<label class="check"><input type="checkbox" id="show-explanations" ${s.showExplanations ? "checked" : ""}>Zobrazovat vysvětlení a tipy</label>` : ""}
      <form id="goals"><div class="inputs"><label>Odpovědí denně<input type="number" name="daily" min="1" max="1000" required value="${s.daily}"></label>
      <label>Odpovědí týdně<input type="number" name="weekly" min="1" max="7000" required value="${s.weekly}"></label></div><button class="button primary">Uložit cíle</button></form></section>
      <section class="panel">${section("Záloha pokroku")}<p>Pokrok zůstává v tomto prohlížeči. Záloha obsahuje historii, uložené otázky, pokrok ve značkách a nastavení. Rozpracovanou sadu nejdřív dokonči.</p>
      <div class="actions">${btn(i("download") + " Exportovat", "export")}${btn(i("upload") + " Importovat", "import")}<input type="file" id="file" hidden accept=".json,application/json"></div>
      ${btn("Smazat pokrok", "reset", "", "text red")}</section></div>
      <aside><section class="panel">${section("Offline režim")}<p id="cache-status" aria-live="polite">${ctx.cacheStatus}</p>
      <p>Texty a základní obrázky se ukládají při instalaci. Další obrázky můžeš stáhnout předem. Videa vyžadují internet.</p>
      <div class="stack">${btn(i("download") + " Stáhnout obrázky", "download", "", "button", offline || ctx.downloading ? "disabled" : "")}${ctx.install ? btn("Nainstalovat aplikaci", "install") : ""}</div></section>
      <section class="panel stack">${link("projekt", "Nápověda a zdroje", "text")}${link("zmeny", "Co se změnilo", "text")}${link("ulozene", "Uložené otázky", "text")}${link("chyby", "Moje chyby", "text")}</section></aside></div>`;
  }
  function helpView() {
    return `${head("Nápověda a zdroje")}<div class="stack narrow">
      <section class="panel">${section("Odkud pocházejí otázky")}
      <p>Věstník z ${date(ds.officialRelease)} obsahuje ${num(c.catalogue)} záznamů všech skupin. Z toho ${c.inactive} otázek po konci platnosti ponecháváme jen v katalogu. Pro nové sady zbývá ${num(c.regular)} běžných a ${c.videos} videootázek.</p>
      <p>U ${c.b} otázek je doložená příslušnost k B. Jde o výběr z lekce a vzorového testu. U ostatních členství ve skupině neznáme. Ani filtry jiných skupin nezaručují úplný seznam.</p>
      <div class="actions">${official}${external(ds.sourceUrl, "Elektronický věstník")}${external("https://etesty.md.gov.cz/ro/Home/", "Lekce eTestů")}</div></section>
      <section class="panel">${section("Jak funguje trénink")}<p>Rychlé a adaptivní sady vybírají z běžných otázek. Videa najdeš v samostatném režimu. Při procvičování tématu můžeš narazit i na videa. Celkový pokrok zahrnuje obě části.</p>
      <p>Chyby jsou k opakování ihned. Po úspěchu se interval prodlužuje na 1, 3, 7, 14, 30 a 60 dní. Po třech správných odpovědích s těmito odstupy počítáme otázku jako zvládnutou až do dalšího termínu. Předčasné opakování interval nezvýší.</p>
      <p>Adaptivní sada střídá opakování s novými otázkami. Cíle a série počítají jen odpovědi v dokončených sadách podle místního dne odevzdání.</p>
      <p>Na klávesnici vybírej pomocí A, B, C nebo 1, 2, 3. Šipky mění otázku, F ji označí k návratu.</p></section>
      <section class="panel">${section("Čas a práce offline")}<p>Čas testu běží i na pozadí. Při posunu hodin zpět se test může ukončit. Domácí test neposkytuje zabezpečení skutečné zkoušky.</p>
      <p>V Safari vyber Sdílet a Přidat na plochu. V Chrome otevři nabídku a zvol instalaci aplikace. Stav uložených obrázků najdeš v nastavení. Aktualizaci dokončíš zavřením všech karet a novým otevřením aplikace.</p>
      <div class="actions">${link("nastaveni", "Nastavení", "text")}${link("zmeny", "Co se změnilo", "text")}${external("https://github.com/Jyskra/ridicak-volne/issues", "Nahlásit chybu")}</div></section></div>`;
  }
  function changes() {
    return (
      head("Co se změnilo") +
      '<div class="split">' +
      ["app", "questions"]
        .map(
          (key) =>
            `<section class="panel"><h2>${key === "app" ? "Aplikace" : "Databáze otázek"}</h2>${key === "questions" ? `<p>Věstník z ${date(ds.officialRelease)} · ${num(c.catalogue)} záznamů.</p>` : ""}${releases
              .filter((r) => r[key].length)
              .map((r) => `<h3>${date(r.date)}</h3><ul>${r[key].map((item) => `<li>${e(item)}</li>`).join("")}</ul>`)
              .join("")}</section>`,
        )
        .join("") +
      "</div>"
    );
  }
  const screens = {
    domu: home,
    znacky: () =>
      ctx.signs?.screen(a) ?? head("Dopravní značky", "Načtení značek se nezdařilo. Zkus obnovit stránku."),
    trenink: training,
    temata: custom,
    zkouska: exam,
    otazky: catalogue,
    chyby: catalogue,
    ulozene: catalogue,
    lekce: lesson,
    vysledek: results,
    pokrok: statistics,
    nastaveni: settings,
    projekt: helpView,
    zmeny: changes,
  };
  return { navigation, pool, matches, listing, screen: Object.hasOwn(screens, route) ? screens[route] : home };
}
