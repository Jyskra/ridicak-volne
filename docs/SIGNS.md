# Dopravní značky

Modul používá navigaci, motivy, transakce úložiště, zálohy, denní aktivitu a verzování PWA stávající aplikace. Vstup je na `#znacky`. Tréninkové úlohy jsou místní výukový obsah. Ověřená vazba na věstník spustí samostatnou sadu v původním tréninku.

## Rozsah a kontrolní součet

Zdrojem je [vyhláška 294/2015 Sb.](https://e-sbirka.gov.cz/sb/2015/294/2025-07-01) a pro obecná pravidla [zákon 361/2000 Sb.](https://e-sbirka.gov.cz/sb/2000/361). Pro 12. 12. 2026 vyšlo znění `SB-2015-00294_2025-07-01`, dokument 1879745 účinný od 1. 7. 2025. Export e-Sbírky je z 11. 12. 2026.

| Příloha | Kódy | Počet |
| --- | --- | ---: |
| 1 | Výstražné A | 44 |
| 2 | Přednost P | 8 |
| 3 | Zákazové B | 40 |
| 4 | Příkazové C | 34 |
| 5.1 | Zónové IZ | 22 |
| 5.2 | Provozní IP | 47 |
| 5.3 | Směrové IS | 73 |
| 5.4 | Jiné informativní IJ | 28 |
| 6 | Dodatkové tabulky E | 33 |
| 8 | Vodorovné V | 40 |
| **Celkem** | **Oficiální kódy** | **369** |

Počítá se jeden záznam na oficiální kód. Písmenové varianty se samostatným kódem mají vlastní ID. Odlišná čísla, texty a další ukázky jednoho kódu jsou u jedné karty. Piktogramy přílohy 7, signály a dopravní zařízení nejsou samostatné značky ve vymezeném katalogu. Z 371 původních TIFF vzniklo 394 místních WebP. Kde příloha skládá směrové varianty pod sebe, import rozdělí vyobrazení podle pořadí kódů. Nesouhlas počtu pásů import zastaví. E 13 používá ve výuce vzor s textem, protože druhé vyobrazení připomíná E 17.

`id` je kód bez mezer, například `P6`. `category` rozlišuje i všechny čtyři informativní podkategorie. `legal` obsahuje text z příslušného řádku, s normalizovanými mezerami. `source`, `fragment` a `art` odkazují na přílohu, fragment a originály s otisky. Datum, edice a právní režim patří celé verzi. Podrobnosti jsou v [pravidlech pro data](../DATA_LICENSE.md). `cue`, `tip` a případný `example` jsou autorské učební pomůcky. Zjednodušená situace nepokrývá všechny možné kombinace místní úpravy.

## Jak bezpečně aktualizovat katalog

Použij Python s balíčky z `requirements-pipeline.txt` a Pillow 13.0.0 jako v CI. Z kořene projektu lze spustit rychlou kontrolu bez sítě.

    python -m pip install -r requirements-pipeline.txt Pillow==13.0.0
    python -m pipeline.signs
    python -m unittest discover -s pipeline/tests -v
    node --test tests/*.test.mjs
    node scripts/build.mjs
    python tests/browser_smoke.py

Poslední krok vyžaduje Playwright a Chromium. Nastavení popisuje [TESTING.md](TESTING.md). Python kontroluje úplnost vůči schválenému soupisu, jedinečnost ID a hlavních obrázků, zdrojové adresy, skutečné dekódování, otisky, přebytečné soubory, vazby a shodu s výpočtem kurzu. Sestavení znovu ověří každý místní obrázek. CI tyto kontroly provádí v existujících sadách.

Pro novou kontrolu zdroje spusť samostatný příkaz.

    python -m pipeline.signs --source .work/esbirka

Stáhne přibližně 2 GB [komprimovaných exportů e-Sbírky](https://opendata.eselpoint.cz/datove-sady-esbirka/) 001, 003, 004 a 010 a příslušné obrazové předlohy. Zvolí právě jedno účinné znění. Pro opakování nad již staženými soubory lze přidat `--reuse --date 2026-12-12`. Při kontrole nového vydání vynech `--reuse`. Při změně formátu zkontroluj členění tabulek, sloučené buňky i vyobrazení.

1. Ve vypsané složce `.work/sign-review-*` otevři `changes.json`. Obsahuje předchozí i novou edici a seznamy nových, odstraněných a změněných kódů. Porovnává se kód, kategorie, název, právní text a otisky původních obrázků. Přesun nezměněného textu do další edice sám změnou významu není. `source.json` ukládá zdrojové řádky ještě před doplněním kurzu.
2. Zkontroluj právní změny včetně obecných ustanovení mimo tabulky. Při přidání nebo zrušení kódu se sestavení učební části zastaví až po vytvoření reportu. Uprav `pipeline/sign_notes.txt`, dvojice a profily v `pipeline/sign_course.py`, případně situace, varianty a vazby na věstník. Znovu spusť kontrolu s `--reuse`.
3. Porovnej originály, čitelnost výřezů, chování v příkladech a odpovědi. Po kontrole přenes pouze prověřené `signs.json` a `signs/` do `web/data/` a `sign_reference.json` do `pipeline/`. Odstraň jen skutečně zrušené obrázky. Přidej záznam do `web/assets/releases.mjs` a spusť testy. Kandidát se do aplikace nepřepíše automaticky. Publikaci schvaluje správce přes pull request.
4. U shodného kódu zachovej ID. U přečíslování před schválením posuď migraci podle významu. Data o vyřazených kódech zůstanou v záloze a do současných počtů se nezahrnou.

## Pořadí výuky a přesnost podkladů

`PROFILES` používá pět hodnot od 1 do 5 v pořadí město, mimo obec, dálnice, bezpečnost a relevance pro začátečníka skupiny B. Specifičtější profil přepisuje skupinový. Hodnoty vyjadřují pedagogický úsudek. Nejde o změřenou pravděpodobnost výskytu ani o pořadí v ČR.

- [Plzeň, SVSMP, Svislé DZ](https://opendata.plzen.eu/public/opendata/detail/6) poskytuje místní inventář k 6. 10. 2026. Doslovná shoda `OZNACENI` dává například 1 804 výskytů P 4, 1 482 P 2 a 87 P 6. Jde o záznamy v pasportu, výskyt při jízdě závisí na trase. Město upozorňuje na možnou neaktuálnost silnic I. až III. třídy. U 222 odpovídajících kódů používáme pásma 1–9, 10–49, 50–149, 150–399 a 400+. Městská složka je ze tří čtvrtin odhad a z jedné čtvrtiny pásmo. Chybějící údaje nesnižují skóre.
- Pro kontrolu stáhni ze zdroje `dz_svisle_GEOJSON.zip` a přidej `--city cesta/k/archivu.zip`. Původní SHA-256 je `847bb4017f4056cab84652ddeffd2eb21194af15321c2e34a379502877032c8c`. Bez `--source` se pásma porovnají, s ním vzniknou kandidátní pásma do složky revize. Kurz do schválení používá dosavadní `pipeline/sign_city.json`. Po změně pásem přepočítej kandidáta.
- Další místní pasporty a [OpenStreetMap](https://wiki.openstreetmap.org/wiki/Key:traffic_sign) neposkytly srovnatelné reprezentativní pokrytí všech druhů silnic. Jejich data se nešíří ani nezapočítávají.
- `pipeline/sign_questions.json` mapuje vizuálně přiřazené obrázky v otázkách na kód a přesnou revizi otázky. V této verzi jde o 113 otázek k 84 značkám. U těchto vazeb chybí doklad o skupině B. Zvyšují jistotu podkladů, jejich počet nezvyšuje zkouškové skóre. Filtr aplikace vynechá změněné či neaktivní otázky. Novou vazbu kontroluj proti konkrétnímu obrázku i zadání. Shoda klíčových slov nestačí.

Odhad četnosti skládá město 40 %, ostatní silnice mimo obec 35 % a dálnice 25 %. Skóre na stupnici do 100 je dvacetinásobek váženého průměru četnosti (45 %), bezpečnosti (35 %) a zkouškové relevance (20 %). Jedenáct základů začíná STOP a má pevné pořadí. Bezpečnost 5 zaručí nejméně 76 bodů. Hranice úrovní jsou 82, 66, 52 a 40. Pro každou kartu je vidět odůvodnění i rozklad. Jistota je střední při souběhu městského podkladu a vazby na věstník, jinak omezená.

## Učení a pokrok

Pět úrovní má 34 lekcí po 9 až 12 značkách. Základní trénink střídá názvy, obrázky a dostupné praktické situace. Sada neduplikuje cílovou značku. Generátor míchá odpovědi, porovnává příbuzné kódy a u shodných názvů rozlišuje konkrétní vzory. Správnost situací vychází z předem napsaných možností s vlastními opravami. V závěrečném testu a časové výzvě se chyby ukážou až ve výsledku.

Každá odpověď se ihned zapíše do `state.signs` v existujícím úložišti. Prohlížení se eviduje odděleně od odpovědí. Po chybě se postup vrátí na začátek a další termín je za deset minut. Včasné správné vybavení prodlužuje interval na 1, 3, 7, 14, 30 a 60 dní. Předčasné odpovědi termín neposunou. Zvládnutí vyžaduje alespoň tři úspěchy v termínu a dva typy úloh. Dvojice se počítá jako obrázek. Správná odpověď na čas nezvyšuje stupeň. Doporučení upřednostní splatné položky, slabé typy otázek a konkrétní záměny, přimíchá nové značky a při výuce respektuje hranice lekcí.

Ukládá se posledních 20 odpovědí na značku, souhrny chyb a nejvýše 366 dní aktivity. Starší zálohy dostanou prázdnou část pro značky. Po obnovení stránky se zachovají odpovědi a termíny, rozběhnutá výuková sada značek se ukončí. Časovač původní zkoušky funguje samostatně. PWA při instalaci stáhne asi 8 MiB obrázků značek a katalog. Odkazy na právní zdroje potřebují síť.
