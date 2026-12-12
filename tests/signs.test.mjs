import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { emptyState, importBackup, backup, restore } from "../web/assets/storage.mjs";
import { activity } from "../web/assets/study.mjs";
import {
  emptySigns,
  see,
  record,
  status,
  restoreSigns,
  summary,
  review,
  recommend,
  lessons,
  search,
} from "../web/assets/sign-study.mjs";
import { indexCards, question, levels, groups } from "../web/assets/sign-quiz.mjs";
import { scenes } from "../web/assets/sign-scenes.mjs";

const { cards } = JSON.parse(readFileSync(new URL("../web/data/signs.json", import.meta.url)));
const index = indexCards(cards);
const start = Date.UTC(2026, 11, 12, 12);
const day = 86400000;
function seeded(seed = 1234) {
  return () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
}

test("all approved signs occur exactly once in level lessons, categories and totals", () => {
  const sets = levels.flatMap((_, i) => lessons(cards.filter((c) => c.level === i + 1)));
  assert.ok(sets.every((set) => set.length >= 8 && set.length <= 15));
  assert.deepEqual(sets.flat(), cards);
  assert.deepEqual(Object.keys(index.categories), Object.keys(groups));
  assert.equal(Object.values(index.categories).flat().length, cards.length);
  assert.equal(index.byId.size, cards.length);
  assert.equal(summary(cards, emptySigns(), start).fresh, cards.length);
  assert.equal(cards[0].id, "P6");
  assert.ok(
    cards.every(
      (s, i) =>
        s.score <= 100 && (!i || cards[i - 1].score >= s.score) && (s.priority.risk < 5 || s.level <= 2),
    ),
  );
  for (const s of cards) for (const peer of s.similar) assert.ok(index.byId.get(peer).similar.includes(s.id));
});

test("prediction and spaced practice require time and different skills, errors reset progress", () => {
  const b = emptySigns(),
    id = "P6";
  see(b, id);
  const c = b.cards[id];
  assert.equal(status(c, start), "learning");
  record(b, id, "name", true, null, start);
  assert.equal(c.due, start + day);
  record(b, id, "picture", true, null, start + 3000);
  assert.equal(c.stage, 1);
  assert.deepEqual(c.modes, ["name"]);
  record(b, id, "name", true, null, c.due);
  assert.equal(c.due, start + 4 * day);
  record(b, id, "name", true, null, c.due);
  assert.equal(status(c, c.last), "learning");
  record(b, id, "scene", true, null, c.due);
  assert.equal(status(c, c.last), "known");
  assert.equal(status(c, c.due), "review");
  record(b, id, "picture", false, "P4", c.due);
  assert.equal(c.stage, 0);
  assert.equal(c.run, 0);
  assert.equal(c.errors.picture, 1);
  assert.equal(c.mix.P4, 1);
  assert.equal(c.due, c.last + 600000);
  const retry = question(index, index.byId.get(id), "review", c, seeded());
  assert.equal(retry.type, "picture");
  assert.ok(retry.options.some((o) => o.sign.id === "P4"));
  assert.equal(summary(cards, b, c.due).review, 1);
  assert.deepEqual(summary(cards, b, c.due).confusions, [[id, "P4", 1]]);
  for (let j = 0; j < 30; j++) record(b, id, "sprint", true, null, c.last + 30000);
  assert.equal(c.stage, 0);
  assert.equal(c.history.length, 20);
  assert.equal(status(c, c.last), "review");
  assert.deepEqual(restoreSigns(b), b);
});

test("recommended path honors actual lesson boundaries and interleaves due and new signs", () => {
  const b = emptySigns();
  const first = recommend(cards, b, start);
  assert.equal(first.mode, "learn");
  for (const s of first.pool.slice(1)) record(b, s.id, "name", true, null, start);
  assert.deepEqual(recommend(cards, b, start).pool, [first.pool[0]]);
  record(b, "P6", "name", false, "P4", start);
  assert.ok(!review(cards, b, start).some((s) => s.id === "P6"));
  const next = recommend(cards, b, start + 600000);
  assert.equal(next.mode, "review");
  assert.equal(next.pool[0].id, "P6");
  assert.ok(next.pool.some((s) => !b.cards[s.id]));
  const pool = review(cards, b, start + day, 8, seeded());
  assert.equal(new Set(pool).size, 8);
  assert.ok(pool.some((s) => !b.cards[s.id]));
  assert.ok(pool.some((s) => b.cards[s.id]));
  assert.deepEqual(review(cards, emptySigns(), start, 3), cards.slice(0, 3));
});

test("legacy backups, new backups and daily activity keep question statistics independent", () => {
  const s = emptyState();
  s.daily = 22;
  s.saved = ["RP1601012"];
  const old = structuredClone(s);
  delete old.signs;
  assert.deepEqual(restore(old), s);
  record(s.signs, "P6", "name", true, null, start);
  record(s.signs, "P4", "sprint", false, "P6", start);
  s.signs.saved.push("P6");
  const result = importBackup(backup(s));
  assert.deepEqual(result, s);
  assert.deepEqual(result.progress, old.progress);
  assert.equal(activity([...result.progress.history, ...result.signs.days], start).todayCount, 2);
  assert.equal(result.signs.days.length, 1);
  result.signs.cards.P6.stage = 9;
  assert.throws(() => restore(result));
  assert.throws(() => restoreSigns({ ...emptySigns(), saved: ["<bad>"] }));
});

test("alias, code, Czech diacritics, knowledge, sorting, favourites and category filters", () => {
  const b = emptySigns();
  b.saved.push("P6");
  see(b, "B29");
  const find = (f) => search(cards, b, f, start).map((s) => s.id);
  assert.ok(find({ query: "stop" }).includes("P6"));
  assert.deepEqual(find({ query: " P 6 " }), ["P6"]);
  assert.ok(find({ query: "zakaz stani", category: "B" }).includes("B29"));
  assert.deepEqual(find({ state: "learning" }), ["B29"]);
  assert.deepEqual(find({ level: "L1", state: "saved" }), ["P6"]);
  assert.deepEqual(find({ category: "P", sort: "id" }), ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]);
  assert.equal(find({ category: "V" }).length, index.categories.V.length);
  assert.equal(find({ query: "xxxyyy" }).length, 0);
});

test("every quiz uses one key, distinct labels or graphics, plausible pairs and varied answer positions", () => {
  const rand = seeded();
  for (const mode of ["name", "picture", "pair", "sprint", "test", "mixed", "check", "review"]) {
    const positions = Array(mode === "pair" ? 2 : 3).fill(0);
    for (const s of cards)
      for (let round = 0; round < 6; round++) {
        const q = question(index, s, mode, undefined, rand);
        assert.ok(q.prompt);
        assert.equal(q.options.length, positions.length, s.id + " " + mode);
        assert.equal(q.options.filter((o) => o.ok).length, 1);
        positions[q.options.findIndex((o) => o.ok)]++;
        assert.equal(new Set(q.options.map((o) => o.text ?? o.sign.art[0].sha256)).size, positions.length);
        if (q.type !== "scene") {
          assert.equal(q.options.find((o) => o.ok).sign.id, s.id);
          if (mode === "pair") assert.ok(s.similar.includes(q.options.find((o) => !o.ok).sign.id), s.id);
        }
      }
    for (const p of positions) assert.ok(Math.abs(p / (cards.length * 6) - 1 / positions.length) < 0.05);
  }
});

test("every driving scenario has distinct responses, specific corrections and the intended combination", () => {
  for (const [id, scene] of Object.entries(scenes)) {
    const q = question(index, index.byId.get(id), "scene", null, seeded());
    assert.equal(q.extra?.id, scene[6]);
    for (const answer of q.options) {
      assert.equal(typeof answer.ok, "boolean");
      const b = emptySigns();
      record(b, id, q.type, answer.ok, null, start);
      assert.deepEqual(restoreSigns(JSON.parse(JSON.stringify(b))), b);
    }
    assert.equal(new Set(q.options.map((o) => o.text)).size, 3);
    assert.equal(q.options.find((o) => o.ok).text, scene[1]);
    assert.ok(q.options.filter((o) => !o.ok).every((o) => o.why?.length > 15));
  }
});
