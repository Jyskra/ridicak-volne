import { sampleQuestions } from "./model.mjs";
import { dayNumber, intervals, percent } from "./study.mjs";

const day = 86400000;
export const modes = ["name", "picture", "pair", "scene", "sprint"];
export const states = {
  fresh: "Neprobraná",
  learning: "Rozpracovaná",
  review: "K opakování",
  known: "Zvládnutá",
};
export function emptySigns() {
  return { cards: {}, saved: [], days: [], best: 0 };
}
function blank() {
  return {
    views: 0,
    correct: 0,
    wrong: 0,
    run: 0,
    last: 0,
    due: 0,
    stage: 0,
    modes: [],
    errors: {},
    mix: {},
    history: [],
  };
}

// Keep records for codes that have since been removed from the current edition.
export function restoreSigns(value) {
  if (value === undefined) return emptySigns();
  const valid = (condition) => {
    if (!condition) throw new TypeError("Invalid sign progress");
  };
  const id = (key) => typeof key === "string" && /^[A-Z]{1,3}\d{1,3}[a-z]?$/.test(key);
  const number = (n) => Number.isSafeInteger(n) && n >= 0 && n <= 8640000000000000;
  const object = (o) => o && typeof o === "object" && !Array.isArray(o);
  const mode = (key) => modes.includes(key);
  const counts = (o, test) => object(o) && Object.entries(o).every(([k, n]) => test(k) && number(n));
  valid(object(value) && number(value.best) && Array.isArray(value.saved) && value.saved.every(id));
  valid(
    Array.isArray(value.days) &&
      value.days.length <= 366 &&
      value.days.every((d) => object(d) && number(d.finishedAt) && number(d.correct) && number(d.incorrect)),
  );
  valid(object(value.cards));
  for (const [key, c] of Object.entries(value.cards)) {
    valid(
      id(key) &&
        object(c) &&
        ["views", "correct", "wrong", "run", "last", "due", "stage"].every((k) => number(c[k])),
    );
    valid(
      c.stage < intervals.length && c.stage <= c.run && c.run <= c.correct && c.views >= c.correct + c.wrong,
    );
    valid(Array.isArray(c.modes) && c.modes.every(mode) && counts(c.errors, mode) && counts(c.mix, id));
    valid(
      Array.isArray(c.history) &&
        c.history.length <= 20 &&
        c.history.every((h) => object(h) && number(h.at) && mode(h.type) && typeof h.ok === "boolean"),
    );
  }
  return value;
}
export function status(c, now = Date.now()) {
  if (!c?.views) return "fresh";
  if (c.due && c.due <= now) return "review";
  return c.stage >= 3 && new Set(c.modes).size >= 2 ? "known" : "learning";
}
export function see(book, id) {
  const c = (book.cards[id] ??= blank());
  c.views++;
}
export function record(book, id, type, ok, other, at) {
  const c = (book.cards[id] ??= blank());
  c.views++;
  c.last = at;
  c.history = [...c.history, { at, type, ok }].slice(-20);
  if (ok) c.correct++;
  else {
    c.wrong++;
    c.errors[type] = (c.errors[type] ?? 0) + 1;
    if (other && other !== id) c.mix[other] = (c.mix[other] ?? 0) + 1;
  }
  // The sprint records accuracy and errors but cannot promote a card.
  if (!ok) {
    c.stage = 0;
    c.run = 0;
    c.modes = [];
    c.due = at + 10 * 60000;
  } else if (type === "sprint") {
    if (!c.due) c.due = at + 10 * 60000;
  } else {
    c.run++;
    if (!c.due || at >= c.due) {
      c.stage = Math.min(c.stage + 1, intervals.length - 1);
      const skill = type === "pair" ? "picture" : type;
      c.modes = [...new Set([...c.modes, skill])];
      c.due = at + intervals[c.stage] * day;
    }
  }
  const today = dayNumber(at);
  let row = book.days.find((d) => dayNumber(d.finishedAt) === today);
  if (!row) {
    row = { finishedAt: at, correct: 0, incorrect: 0 };
    book.days.push(row);
    book.days = book.days.slice(-366);
  }
  row[ok ? "correct" : "incorrect"]++;
}
export const shuffle = (pool, random = Math.random) => sampleQuestions(pool, pool.length, random);
export function lessons(pool) {
  const n = Math.ceil(pool.length / 12);
  return Array.from({ length: n }, (_, i) =>
    pool.slice(Math.floor((i * pool.length) / n), Math.floor(((i + 1) * pool.length) / n)),
  );
}
export function summary(pool, book, now) {
  const totals = {
    known: 0,
    review: 0,
    fresh: 0,
    learning: 0,
    correct: 0,
    wrong: 0,
    total: pool.length,
    confusions: [],
  };
  const ids = new Set(pool.map((s) => s.id));
  for (const s of pool) {
    const c = book.cards[s.id];
    totals[status(c, now)]++;
    if (!c) continue;
    totals.correct += c.correct;
    totals.wrong += c.wrong;
    for (const [id, n] of Object.entries(c.mix)) if (ids.has(id)) totals.confusions.push([s.id, id, n]);
  }
  totals.confusions.sort((a, b) => b[2] - a[2]);
  totals.accuracy = percent(totals.correct, totals.correct + totals.wrong);
  return totals;
}
export function review(pool, book, now, count = 12, random = Math.random) {
  const priority = (s) => {
    const c = book.cards[s.id];
    if (!c?.last) return (c?.views ? 2 : 1) + s.score / 200;
    if (c.due > now && !c.run && now - c.last < 600000) return -1;
    const mistakes = (c.wrong + Object.keys(c.mix).length) / (1 + c.correct + c.wrong);
    return (c.due && c.due <= now ? 6 : c.run ? 0 : 3) + mistakes + Math.min(1, (now - c.last) / day);
  };
  const scores = new Map(pool.map((s) => [s.id, priority(s)]));
  const ranked = shuffle(pool, random).sort((a, b) => scores.get(b.id) - scores.get(a.id));
  const due = ranked.filter((s) => status(book.cards[s.id], now) === "review");
  const unseen = ranked.filter((s) => !book.cards[s.id]?.last);
  if (due.length >= count && unseen.length && count > 3)
    return [...due.slice(0, count - 2), ...unseen.slice(0, 2)];
  return ranked.slice(0, count);
}
export function recommend(pool, book, now) {
  const due = pool.filter((s) => status(book.cards[s.id], now) === "review");
  const fresh = pool.filter((s) => !book.cards[s.id]?.last);
  if (due.length)
    return {
      mode: "review",
      pool: [...review(due, book, now, 10), ...fresh.slice(0, Math.min(3, 12 - Math.min(10, due.length)))],
    };
  if (fresh.length) {
    const lesson = lessons(pool.filter((s) => s.level === fresh[0].level)).find((set) =>
      set.includes(fresh[0]),
    );
    return { mode: "learn", pool: lesson.filter((s) => !book.cards[s.id]?.last) };
  }
  return { mode: "review", pool: review(pool, book, now) };
}

export const fold = (text) =>
  text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "");
export function search(pool, book, f, now) {
  const query = fold(f.query ?? "");
  const exactCode = pool.some((s) => s.id.toLowerCase() === query);
  const list = pool.filter(
    (s) =>
      (!f.category || f.category === s.category) &&
      (!f.level || Number(f.level.replace("L", "")) === s.level) &&
      (!f.state ||
        (f.state === "saved" ? book.saved.includes(s.id) : status(book.cards[s.id], now) === f.state)) &&
      (!query ||
        (exactCode
          ? s.id.toLowerCase() === query
          : [s.id, s.name, ...s.aliases].some((v) => fold(v).includes(query)))),
  );
  if (["id", "name"].includes(f.sort))
    list.sort((a, b) => a[f.sort].localeCompare(b[f.sort], "cs", { numeric: true }));
  return list;
}
