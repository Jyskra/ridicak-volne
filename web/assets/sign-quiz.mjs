import { shuffle } from "./sign-study.mjs";
import { scenes } from "./sign-scenes.mjs";

export const groups = {
  A: "Výstražné",
  P: "Přednost",
  B: "Zákazové",
  C: "Příkazové",
  IZ: "Informativní zónové",
  IP: "Informativní provozní",
  IS: "Informativní směrové",
  IJ: "Informativní jiné",
  E: "Dodatkové tabulky",
  V: "Vodorovné značení",
};
export const levels = [
  "Naprosté základy",
  "Každodenní provoz",
  "Pokročilý provoz",
  "Specializované značky",
  "Kompletní znalost",
];
export const titles = {
  learn: "Nové značky",
  name: "Poznej značku",
  picture: "Vyber značku",
  pair: "Pozor na záměnu",
  scene: "Praktické situace",
  review: "Chytré opakování",
  sprint: "Rychlostní výzva",
  test: "Závěrečný test",
  check: "Ověření lekce",
  mixed: "Smíšený trénink",
};

export function indexCards(cards) {
  const byId = new Map(cards.map((s) => [s.id, s]));
  const categories = Object.fromEntries(
    Object.keys(groups).map((k) => [k, cards.filter((s) => s.category === k)]),
  );
  const names = new Set(),
    duplicates = new Set();
  for (const s of cards) {
    if (names.has(s.name)) duplicates.add(s.name);
    names.add(s.name);
  }
  return { cards, byId, categories, duplicates };
}

const situations = {
  P6: "Na vedlejší musíš vždy úplně zastavit a dát přednost, i když máš volný rozhled.",
  P4: "Na vedlejší dáváš přednost. Když je hlavní volná a máš rozhled, nemusíš zastavit.",
  P2: "Po které značce poznáš, že jsi na hlavní pozemní komunikaci?",
  B28: "Za touto značkou nesmíš ani na okamžik dobrovolně zastavit kvůli vysazení cestujícího.",
  B29: "Nesmíš tu parkovat. K okamžitému vystoupení ale můžeš na nezbytnou dobu zastavit.",
  B1: "Vjezd všech vozidel je zakázán z obou stran ulice.",
  B2: "Tímto vjezdem bys jel v protisměru jednosměrky.",
  B11: "Sem nesmí motorová vozidla. Na běžném jízdním kole můžeš pokračovat.",
  B20a: "Která značka stanoví nejvyšší dovolenou rychlost pro tento úsek?",
  P7: "Před úzkým místem dáš přednost protijedoucímu, když se bezpečně nevyhnete.",
  P8: "V úzkém místě máš přednost před protijedoucím vozidlem.",
  V12c: "Která žlutá čára u obrubníku zakazuje i zastavení k vysazení spolujezdce?",
  V12d: "Která žlutá čára u okraje dovoluje okamžité vysazení, ale zakazuje stání?",
};
const label = (s) => (s.id === "B2" ? s.name + " (do protisměru jednosměrky)" : s.name);
function compatible(a, b, pictures) {
  if (!pictures && (a.name === b.name || a.legal === b.legal)) return false;
  // The place name alone is not reliable evidence of minority-language signage.
  return ![
    ["P1", "P2"],
    ["E13", "E17"],
    ["IZ4a", "IZ4c"],
    ["IZ4b", "IZ4d"],
  ].some((set) => set.includes(a.id) && set.includes(b.id));
}
export function question(index, s, mode, card, random = Math.random) {
  let type = mode;
  if (["review", "mixed", "check", "test"].includes(mode)) {
    const skills = ["name", "picture", ...(scenes[s.id] ? ["scene"] : [])];
    const missing = skills.filter((k) => !card?.modes.includes(k));
    const practice = mode === "review";
    const focus = practice && missing.length ? missing : skills;
    type = shuffle(focus, random)[0];
    if (practice && !card?.run && card?.wrong) {
      const weakest = skills.slice().sort((a, b) => (card.errors[b] ?? 0) - (card.errors[a] ?? 0))[0];
      if (card.errors[weakest]) type = weakest;
    }
  }
  const options = [];
  let prompt, extra;
  if (type === "scene") {
    const [text, yes, no1, why1, no2, why2, second] = scenes[s.id];
    prompt = text;
    extra = index.byId.get(second);
    options.push(
      { text: yes, ok: true },
      { text: no1, why: why1, ok: false },
      { text: no2, why: why2, ok: false },
    );
  } else {
    const pictures = ["picture", "pair"].includes(type);
    // Lettered variants may share a name and a complete paragraph. Pin the exact example.
    const variant = index.duplicates.has(s.name);
    prompt = pictures
      ? (situations[s.id] ?? (variant ? s.name + " · " + s.cue : s.name + " — " + s.tip))
      : s.category === "V"
        ? "Co označuje značení na vozovce?"
        : "Jak se tato značka jmenuje?";
    const related = shuffle(
      s.similar.map((id) => index.byId.get(id)),
      random,
    );
    const confusion =
      mode === "review"
        ? Object.keys(card?.mix ?? {})
            .sort((a, b) => card.mix[b] - card.mix[a])
            .map((id) => index.byId.get(id))
            .filter(Boolean)
        : [];
    const selected = [s];
    for (const candidate of [...confusion, ...related, ...shuffle(index.categories[s.category], random)]) {
      if (selected.length === (type === "pair" ? 2 : 3)) break;
      if (selected.includes(candidate) || selected.some((a) => !compatible(a, candidate, pictures))) continue;
      if (pictures && candidate.cue === s.cue) continue;
      selected.push(candidate);
    }
    for (const c of selected) options.push({ sign: c, ok: c === s, text: pictures ? null : label(c) });
  }
  return { target: s, type, prompt, extra, options: shuffle(options, random) };
}
